from ..job import Job, digest, read_json

FIELDS = [
    {
        "key": "backend",
        "label": "Simulator",
        "zh": "仿真器",
        "default": "point",
        "options": ["point", "joint"],
    },
    {
        "key": "frequency",
        "label": "Carrier",
        "zh": "载频",
        "default": 3.5,
        "min": 1,
        "max": 28,
        "step": 0.1,
        "unit": "GHz",
    },
    {
        "key": "rain",
        "label": "Rain rate",
        "zh": "雨强",
        "default": 0.0,
        "min": 0,
        "max": 100,
        "step": 1,
        "unit": "mm/h",
    },
    {
        "key": "flights",
        "label": "Flights per split",
        "zh": "每个分区的飞行数",
        "default": 1,
        "min": 1,
        "max": 4,
        "step": 1,
    },
    {
        "key": "split",
        "label": "Inspect first sample in",
        "zh": "检查首个样本的分区",
        "default": "test",
        "options": ["train", "validation", "test"],
    },
    {
        "key": "seed",
        "label": "Seed",
        "zh": "随机种子",
        "default": 41271,
        "min": 0,
        "max": 2147483647,
        "step": 1,
    },
]


def run(job: Job, params: dict) -> dict:
    import csv

    import numpy as np

    from deeptelecom.benchmark import EchoTask, export_forecast
    from deeptelecom.corpus import PARTS, generate_corpus, iter_corpus, make_plan, verify_corpus

    job.progress(0.05, "Checking flight geometry, splits and clocks")
    count = params["flights"]
    split = params["split"]
    plan = make_plan(
        params["backend"],
        counts=(count, count, count),
        seed=params["seed"],
        carriers_hz=[params["frequency"] * 1e9],
        rain_mm_h=[params["rain"]],
    )
    root = job.path / "corpus"
    job.progress(0.15, f"Simulating {len(plan.flights)} flights")
    built = generate_corpus(plan, root)
    pin = built["manifest_sha256"]
    job.write("generation.json", built)
    job.progress(0.52, "Verifying the corpus index, native arrays and shard receipts")
    report = verify_corpus(root, expected_sha256=pin)
    job.write("verification.json", report)
    job.check(
        "Corpus integrity",
        report["integrity"] == report["internal_consistency"] == "PASS"
        and built["complete"]
        and built["created"] == report["shards"] == len(plan.flights),
        f"{report['shards']} verified shards",
    )
    job.check(
        "Disjoint flight sources",
        report["split_counts"] == dict.fromkeys(PARTS, count),
        report["split_counts"],
    )
    sample = next(iter_corpus(root, expected_sha256=pin, split=split))
    receipt = read_json(root / sample.key / "receipt.json")
    trace = sample.echo[0, 0]
    job.check(
        "Sample axes and clock",
        len(sample.time_s) == trace.size == receipt["samples"]
        and sample.split == split
        and sample.source == receipt["source"]
        and np.iscomplexobj(trace)
        and np.isfinite(trace).all()
        and np.all(np.diff(sample.time_s) > 0),
        f"{sample.key} · {sample.echo.shape}",
    )

    job.progress(0.77, "Exporting causal features and checking the selected sample")
    features = job.path / "features"
    task = EchoTask(snr_db=None)
    export_forecast(root, features, task)
    export = read_json(features / "task.json")
    job.check(
        "Export file digests",
        export["corpus_sha256"] == pin
        and all(digest(features / name) == sha for name, sha in export["outputs"].items()),
        f"{len(export['outputs'])} files",
    )
    with (features / "index.csv").open(encoding="utf-8", newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["split"] == split]
    with np.load(features / "test.npz", allow_pickle=False) as test:
        job.check(
            "Held-out labels excluded",
            set(test.files) == {"observed", "row_id"},
            f"{len(test['row_id'])} test windows",
        )
    first = rows[0]
    start, stop = int(first["start"]), int(first["last"]) + 1
    with np.load(features / f"{split}.npz", allow_pickle=False) as data:
        observed = data["observed"]
        job.check(
            "Feature and native echo agree",
            first["source"] == sample.source
            and first["station"] == sample.stations[0]
            and data["row_id"].tolist() == [r["id"] for r in rows]
            and observed.shape == (len(rows), task.history)
            and np.array_equal(trace[start:stop], observed[0]),
            f"{sample.source} · {sample.stations[0]} · [{start}, {stop})",
        )
    job.write(
        "inspection.json",
        {
            "shard": sample.key,
            "source": sample.source,
            "split": split,
            "stations": sample.stations,
            "axes": ["carrier", "station", "sample"],
            "shape": list(sample.echo.shape),
            "dtype": str(sample.echo.dtype),
            "carrier_hz": sample.carrier_hz.tolist(),
            "rate_hz": receipt["rate"],
            "echo_sha256": receipt["echo_sha256"],
            "window": first,
            "rms": float(np.sqrt(np.mean(abs(trace) ** 2))),
        },
    )
    return {
        "metrics": [
            {"label": "Flights", "value": len(plan.flights)},
            {"label": "Echo traces", "value": report["series"]},
            {"label": "Samples per trace", "value": trace.size},
            {"label": f"{split.capitalize()} windows", "value": len(rows)},
        ],
        "series": [
            {
                "label": f"{sample.source} · {sample.stations[0]} · first {split} window",
                "xLabel": "Time (ms)",
                "yLabel": "Echo magnitude",
                "x": (sample.time_s[start:stop] * 1000).tolist(),
                "y": abs(observed[0]).tolist(),
            }
        ],
        "notes": [
            f"{count} simulated flights per split. Each flight belongs to one split.",
            "The preview shows a clean input window. The original complex traces and clocks "
            "are in corpus/. The test feature archive excludes future values.",
        ],
    }
