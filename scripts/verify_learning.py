"""Reproduce learning_iq, then replay two sample clocks from its own archived data.

python -m scripts.verify_learning --out outputs/learning
All observations are simulated. The auxiliary channel is decimated received signal
power, not a second independent sensor. Both projects are editable in the output workspace.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from deeptelecom.experiments import Project, Workspace, verify
from deeptelecom.experiments.learning import import_dataset


def _read(folder, record, node, port):
    item = record["outputs"][node][port]
    return np.load(folder / (item["ref"].removeprefix("sha256:") + ".npy"), allow_pickle=False)


def _validate_run(ws, project):
    path = ws.root / (project.id + ".json")
    revision = ws.save(project, 0)
    path.write_text(project.model_dump_json(indent=2), encoding="utf8")
    reloaded = Workspace(ws.root)
    sdk = reloaded.dispatch(dict(action="run", projectId=project.id, revision=revision))
    folder = ws.directory(project.id) / "runs" / sdk["runId"]
    result = {"sdk": verify(folder, sdk["sha256"])}
    command = [sys.executable] + (["-I"] if sys.flags.isolated else [])
    cli = json.loads(
        subprocess.run(
            command + ["-m", "deeptelecom", "experiment", "run", str(path), "--out", str(ws.root)],
            capture_output=True,
            check=True,
            timeout=90,
        ).stdout
    )
    result["cli"] = verify(Path(cli["folder"]), cli["sha256"])
    result["identical_outputs"] = cli["outputs"] == json.loads(json.dumps(sdk["outputs"]))
    record = json.loads((folder / "run.json").read_bytes())
    other = json.loads((Path(cli["folder"]) / "run.json").read_bytes())["environment"]
    result["identical_environment"] = record["environment"] == other
    result["sdk"]["source_sha256"] = record["environment"]["source_sha256"]
    result["cli"]["source_sha256"] = other["source_sha256"]
    result["training_inputs"] = [a["source"] for a in record["access"] if a["purpose"] == "trainer"]
    result["test_label_consumers"] = [
        a["node"] for a in record["access"] if a["role"] == "test_label"
    ]
    x, y, z, t = [
        _read(folder, sdk, "split", k) for k in ("train_x", "train_y", "test_x", "test_y")
    ]
    yhat = _read(folder, sdk, "infer", "prediction")
    penalty = record["nodes"]["fit"]["params"]["penalty"]
    n, d = x.shape
    scale = x.std(axis=0)
    scale[scale == 0] = 1.0
    # Independent augmented least squares, without the normal equations used in the node.
    design = np.vstack(((x - x.mean(axis=0)) / scale, np.eye(d) * np.sqrt(n * penalty)))
    rhs = np.vstack((y - y.mean(axis=0), np.zeros((d, y.shape[1]))))
    slopes = np.linalg.lstsq(design, rhs, rcond=None)[0]
    oracle = (z - x.mean(axis=0)) / scale @ slopes + y.mean(axis=0)
    mse = np.mean((t - oracle) ** 2)
    nmse = mse / np.mean(t**2)
    metric = _read(folder, sdk, "score", "metrics")
    result.update(
        train_rows=n,
        test_rows=len(t),
        features=d,
        max_prediction_error=float(np.max(np.abs(oracle - yhat))),
        identity_nmse=float(np.mean((z[:, :2] - t) ** 2) / np.mean(t**2)),
        nmse=float(metric[2]),
        reference_nmse=float(nmse),
        metrics_match=bool(
            np.allclose(metric, [mse, mse**0.5, nmse, len(t)], rtol=1e-10, atol=1e-13)
        ),
    )
    result["passed"] = (
        result["identical_outputs"]
        and result["identical_environment"]
        and result["metrics_match"]
        and result["max_prediction_error"] < 1e-10
        and result["nmse"] < result["identity_nmse"]
        and sorted(result["training_inputs"]) == ["split.train_x", "split.train_y"]
        and result["test_label_consumers"] == ["score"]
    )
    return result, folder, sdk


def _replay(ws, source, folder, sdk):
    project = source.model_copy(deep=True)
    project.id = "sensor_replay"
    project.name = "Simulated I/Q and causal power snapshots"
    e = project.experiment()
    e.bindings = {}
    e.node("split").params["group_rows"] = e.node("grid").params["nfft"]
    for n in list(e.nodes):
        if n.id not in {"split", "fit", "infer", "score"}:
            e.remove(n.id)
        else:
            n.position[1] = 330
    for i, (nid, kind) in enumerate(
        (
            ("iq", "dataset.features"),
            ("power", "dataset.features"),
            ("target", "dataset.targets"),
            ("sync", "learning.align"),
        )
    ):
        config = (
            {"asset": nid}
            if nid != "sync"
            else {"max_age_s": 4 / sdk["outputs"]["observed"]["data"]["fs"]}
        )
        e.add(nid, kind, **config)
        e.node(nid).position = [20 + 240 * i, 30]
    e.connect("iq.features", "sync.primary").connect("power.features", "sync.auxiliary")
    e.connect("sync.features", "split.features").connect("target.labels", "split.truth")
    root = ws.directory(project.id)
    data = _read(folder, sdk, "observed", "data")
    truth = _read(folder, sdk, "reference", "data")
    power = (data[::4] ** 2).sum(axis=1)
    archive = ws.root / "observations.npz"
    labels = ws.root / "targets.npy"
    np.savez_compressed(archive, iq=data, power=power)
    np.save(labels, truth, allow_pickle=False)
    fs = sdk["outputs"]["observed"]["data"]["fs"]
    for key, rate, columns in (("iq", fs, ["I", "Q"]), ("power", fs / 4, ["instantaneous_power"])):
        import_dataset(
            project,
            root,
            archive,
            key=key,
            asset_id=key,
            role="observation",
            origin=sdk["runId"],
            fs=rate,
            columns=columns,
        )
    import_dataset(
        project,
        root,
        labels,
        asset_id="target",
        role="ground_truth",
        origin=sdk["runId"],
        fs=fs,
        columns=["I", "Q"],
    )
    result, second, record = _validate_run(ws, project)
    aligned = _read(second, record, "sync", "features")
    result["causal_alignment"] = bool(
        np.array_equal(aligned[:, :2], data)
        and np.array_equal(aligned[:, 2], np.repeat(power, 4)[: len(data)])
    )
    result["passed"] &= result["causal_alignment"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Fresh workspace directory")
    parser.add_argument(
        "--project",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "examples" / "learning_iq.json",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    ws = Workspace(args.out)
    project = Project.load(args.project.read_bytes())
    direct, folder, sdk = _validate_run(ws, project)
    replay = _replay(ws, project, folder, sdk)
    report = dict(
        version=1,
        physicalValidation="unvalidated",
        validationLevel="simulation",
        direct=direct,
        replay=replay,
        passed=direct["passed"] and replay["passed"],
    )
    raw = json.dumps(report, allow_nan=False, indent=2)
    (ws.root / "acceptance.json").write_text(raw + "\n", encoding="utf8")
    print(raw)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
