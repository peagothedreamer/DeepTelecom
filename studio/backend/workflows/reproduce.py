from ..job import Job, digest, read_json

FIELDS = [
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
        "label": "Rain vs dry",
        "zh": "与无雨组对比的雨强",
        "default": 25.0,
        "min": 1,
        "max": 100,
        "step": 1,
        "unit": "mm/h",
    },
    {
        "key": "snr",
        "label": "Observation SNR",
        "zh": "观测信噪比",
        "default": 20.0,
        "min": -10,
        "max": 60,
        "step": 1,
        "unit": "dB",
    },
    {
        "key": "history",
        "label": "History",
        "zh": "历史窗口",
        "default": 123,
        "min": 24,
        "max": 251,
        "step": 1,
        "unit": "samples",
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


def _replay_batch(job, plan, root):
    from deeptelecom.api import compare_runs, replay_run
    from deeptelecom.batch import generate_batch, verified_shards

    # Recompute the same held-out trajectory under both weather settings as a standalone batch.
    selected = [item for item in plan.jobs() if item.split == "test"]
    batch = job.path / "batch"
    generated = generate_batch([item.request for item in selected], batch)
    keys = [item.record()["request_sha256"] for item in selected]
    receipts = [receipt for _, receipt in verified_shards(batch, keys)]
    job.check(
        "Batch manifest and shard receipts",
        generated == receipts and len(receipts) == 2,
        selected[0].source,
    )
    audit = []
    for item, record in zip(selected, receipts, strict=True):
        path = root / item.key
        pin = read_json(path / "receipt.json")["native_manifest_sha256"]
        result = compare_runs(
            path / "native",
            batch / record["shard"],
            expected_sha256=pin,
            candidate_sha256=record["manifest_sha256"],
        )
        audit.append({"sample": item.key, "manifest": record, "comparison": result})
    job.write("batch-audit.json", audit)
    job.check(
        "Batch vs held-out native arrays",
        all(a["comparison"]["reproducible"] for a in audit),
        ", ".join(a["comparison"]["verdict"] for a in audit),
    )

    job.progress(0.58, "Replaying the rainy batch entry from its saved configuration")
    wet = receipts[-1]
    original = batch / wet["shard"]
    replay = job.path / "replay"
    replayed = replay_run(original, replay)
    check = compare_runs(
        original,
        replay,
        expected_sha256=wet["manifest_sha256"],
        candidate_sha256=digest(replay / "run_manifest.json"),
    )
    job.write("replay-audit.json", {"replay": replayed, "comparison": check})
    job.check(
        "Independent replay",
        replayed["within_tolerance"]
        and check["reproducible"]
        and replayed["run_id"] == check["candidate"]["run_id"],
        check["verdict"],
    )
    return audit, check


def _report(job, params, batch, check, scores, verified):
    horizons = verified["horizons"]
    lines = [
        "# Echo forecasting and replay",
        "",
        f"Run `{job.path.name}` used {params['frequency']:g} GHz, seed {params['seed']} "
        f"and {params['history']} observed samples at {params['snr']:g} dB SNR.",
        "One simulated flight was assigned to each of training, validation and testing. "
        "The dry and rainy runs of a flight stayed in the same split.",
        "The results describe one held-out simulated flight. Physical validation remains unvalidated.",
        "",
        "## Recomputed batch",
        "",
        "| Rain (mm/h) | Test sample | Run manifest SHA-256 | Comparison |",
        "|---:|---|---|---|",
    ]
    for rate, item in zip([0, params["rain"]], batch, strict=True):
        lines.append(
            f"| {rate:g} | {item['sample']} | `{item['manifest']['manifest_sha256']}` "
            f"| {item['comparison']['verdict']} |"
        )
    lines.extend(
        [
            "",
            f"Replaying the rainy run gave **{check['verdict']}** over {len(check['fields'])} arrays.",
            f"The replay manifest SHA-256 is `{check['candidate']['sha256']}`.",
            "",
            f"## {verified['benchmark']}",
            "",
            f"The SDK refit {len(scores)} predictors and verified {verified['predictions']} predictions. "
            "NMSE in dB uses total squared error divided by total target energy. Lower values are better.",
            "",
            "| Method | " + " | ".join(f"{h}-step NMSE (dB)" for h in horizons) + " |",
            "|---|" + "---:|" * len(horizons),
        ]
    )
    for method, rows in scores.items():
        lines.append(f"| {method} | " + " | ".join(f"{r['nmse_db']:.6f}" for r in rows) + " |")
    lines.extend(
        [
            "",
            "## Reproduction",
            "",
            f"Corpus manifest SHA-256 `{verified['corpus_sha256']}`.",
            "The run contains the original plan, receipts, raw predictions and replay audit.",
            "From the project root, run the following command in the same Python environment.",
            "",
            "```shell",
            f"python -m studio.backend.worker --replay {job.path.name}",
            "```",
            "",
        ]
    )
    report = job.path / "report.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    job.check(
        "Report readback", report.read_text(encoding="utf-8") == "\n".join(lines), digest(report)
    )


def run(job: Job, params: dict) -> dict:
    from deeptelecom.benchmark import EchoTask, run_benchmark, verify_benchmark
    from deeptelecom.corpus import generate_corpus, make_plan, verify_corpus

    job.progress(0.05, "Building paired dry and rainy flights")
    plan = make_plan(
        "point",
        counts=(1, 1, 1),
        seed=params["seed"],
        carriers_hz=[params["frequency"] * 1e9],
        rain_mm_h=[0, params["rain"]],
    )
    root = job.path / "corpus"
    generated = generate_corpus(plan, root)
    pin = generated["manifest_sha256"]
    corpus = verify_corpus(root, expected_sha256=pin)
    job.write("corpus-audit.json", corpus)
    job.check(
        "Pinned flight corpus",
        generated["complete"] and generated["created"] == corpus["shards"] == len(plan.jobs()),
        f"{corpus['shards']} verified shards",
    )
    job.progress(0.34, "Recomputing both test conditions with the SDK batch runner")
    batch, check = _replay_batch(job, plan, root)

    job.progress(0.68, "Fitting causal predictors and scoring held-out echoes")
    task = EchoTask(history=params["history"], snr_db=params["snr"], include_clean=False)
    output = job.path / "benchmark"
    run_benchmark(root, output, task)
    job.progress(0.84, "Refitting all baselines and checking every prediction")
    verified = verify_benchmark(root, output)
    job.write("benchmark-audit.json", verified)
    metrics = read_json(output / "manifest.json")
    scores = metrics["scores"]
    job.check(
        "Independent baseline refit",
        verified["integrity"] == verified["refit"] == "PASS"
        and verified["corpus_sha256"] == pin
        and verified["predictions"] > 0,
        f"{verified['predictions']} held-out predictions",
    )
    job.check(
        "Forecast conditions",
        set(scores) == set(verified["methods"])
        and all(
            [r["horizon"] for r in rows] == verified["horizons"]
            and all(r["snr_db"] == params["snr"] and r["nmse_db"] is not None for r in rows)
            for rows in scores.values()
        ),
        verified["benchmark"],
    )
    job.progress(0.97, "Writing the run report")
    _report(job, params, batch, check, scores, verified)
    return {
        "metrics": [
            {"label": "Batch runs", "value": len(batch)},
            {"label": "Replayed arrays", "value": len(check["fields"])},
            {"label": "Baselines", "value": len(scores)},
            {"label": "Predictions", "value": verified["predictions"]},
        ],
        "series": [
            {
                "label": method.replace("_", " "),
                "xLabel": "Forecast steps",
                "yLabel": "NMSE (dB)",
                "x": verified["horizons"],
                "y": [r["nmse_db"] for r in rows],
            }
            for method, rows in scores.items()
        ],
        "notes": [
            f"{verified['benchmark']} · {params['snr']:g} dB observation SNR. Lower NMSE is better.",
            "One held-out simulated flight at two rain rates. These conditions share a trajectory.",
            f"Rainy replay verdict — {check['verdict']}. See report.md for scores and run digests.",
        ],
    }
