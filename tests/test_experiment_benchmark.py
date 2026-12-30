import json

import numpy as np

from deeptelecom.experiments import Workspace, verify
from scripts.verify_experiment_benchmark import benchmark


def test_moving_links_prefix_and_multirate_control(tmp_path):
    out = tmp_path / "benchmark"
    report = benchmark(out, cli=False)
    assert report["passed"] and all(item["passed"] for item in report["negative"].values())
    case = report["main"]
    assert case["guarded"]["evm"] < case["unguarded"]["evm"]
    assert case["snapshot_lag_samples"] > 1
    assert case["guarded"]["cp"] > case["snapshot_lag_samples"]
    assert case["unguarded"]["errors"] > case["guarded"]["errors"]
    assert report["control"]["checks"]["bit_balance"]["passed"]
    assert report["physicalValidation"] == "unvalidated"
    assert report == json.loads((out / "acceptance.json").read_bytes())

    # Removing every event after a service tick cannot change an earlier control decision.
    ws = Workspace(out)
    p, rev = ws.load("benchmark")
    e = p.experiment("control")
    e.schedule.events["traffic"] = e.schedule.events["traffic"][:-2]
    e.schedule.steps = 1 + round(e.schedule.events["traffic"][-1] / e.schedule.interval_s)
    first = report["control"]["sdk"]
    second = ws.dispatch(
        dict(action="run", projectId=p.id, experimentId=e.id, revision=ws.save(p, rev))
    )
    root = ws.directory(p.id) / "runs"
    verify(root / second["runId"], second["sha256"])
    folder = root / first["runId"]
    manifest = json.loads((folder / "run.json").read_bytes())
    assert {row["source"] for row in manifest["access"] if row["purpose"] == "controller"} == {
        "radio.snr"
    }
    feedback = next(row for row in manifest["access"] if row["source"] == "policy.action")
    assert feedback["initial_zeros"] == feedback["delay"] == 3
    for node, ports in second["outputs"].items():
        for key, record in ports.items():
            full = folder / (manifest["outputs"][node][key]["ref"][7:] + ".npy")
            prefix = root / second["runId"] / (record["ref"][7:] + ".npy")
            subset = np.load(prefix, allow_pickle=False)
            np.testing.assert_array_equal(subset, np.load(full, allow_pickle=False)[: len(subset)])
