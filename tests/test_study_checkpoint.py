import json
import shutil
import time
from pathlib import Path

import pytest

from deeptelecom.experiments import Study, Workspace, example, load_group, study, verify_group
from deeptelecom.experiments.storage import array_path, manifest_at


def make():
    p = example()
    p.groups = [
        Study(
            id="link",
            name="Link",
            experimentId="main",
            metric="evm.metrics",
            variables={"grid.fs": [960000.0, 1920000.0], "noise.snr_db": [4.0, 12.0]},
            axis_order=["noise.snr_db", "grid.fs"],
            seed=39,
        )
    ]
    return p


def test_interrupt_cold_resume_and_tamper(tmp_path):
    p = make()
    launched = []

    def interrupt(event):
        launched.append(event)
        if event["position"] == 2:
            raise InterruptedError("operator interrupted")

    workspace = Workspace(tmp_path / "first")
    root = workspace.directory(p.id)
    with pytest.raises(InterruptedError):
        study(workspace, p, 0, "link", before_trial=interrupt)
    key = launched[0]["groupRunId"]
    before = load_group(root, key)
    assert len(before["rows"]) == 2 and before["status"] == "cancelled"
    assert [r["params"]["noise.snr_db"] for r in before["rows"]] == [4, 4]
    assert before["interruptions"][0]["runId"] == launched[-1]["runId"]
    assert manifest_at(root / "runs" / launched[-1]["runId"])["status"] == "cancelled"
    changed = make()
    changed.experiment().seed = 223
    with pytest.raises(ValueError, match="changed"):
        study(workspace, changed, 0, "link", resume=key)
    added = []
    after = study(
        Workspace(tmp_path / "first"), p, 0, "link", resume=key, before_trial=added.append
    )
    assert after["rows"][:2] == before["rows"] and [r["position"] for r in added] == [2, 3]
    assert after["status"] == "completed" and len(set(r["planKey"] for r in after["rows"])) == 4
    assert after["rows"][2]["planKey"] == before["interruptions"][0]["planKey"]
    assert after["rows"][2]["runId"] != before["interruptions"][0]["runId"]
    assert verify_group(root, key, expected_sha256=after["sha256"])["committed"] == 4
    fresh = Workspace(tmp_path / "second")
    again = study(fresh, p, 0, "link", force=True)
    assert [(r["planKey"], r["value"]) for r in after["rows"]] == [
        (r["planKey"], r["value"]) for r in again["rows"]
    ]
    for r in again["rows"]:
        assert not manifest_at(fresh.directory(p.id) / "runs" / r["runId"])["cached"]
    duplicate = Path(shutil.copytree(root, tmp_path / "copy"))
    bad = after["rows"][1]
    folder = duplicate / "runs" / bad["runId"]
    file = array_path(folder, manifest_at(folder)["outputs"]["evm"]["metrics"]["ref"])
    data = bytearray(file.read_bytes())
    data[-1] ^= 1
    file.write_bytes(data)
    with pytest.raises(ValueError, match=bad["runId"]):
        verify_group(duplicate, key)
    assert verify_group(root, key)["integrity"] == "PASS"
    summary = duplicate / "studies" / (key + ".json")
    forged = json.loads(summary.read_text())
    forged["rows"][0]["value"] = 3000
    summary.write_text(json.dumps(forged))
    with pytest.raises(ValueError, match=after["rows"][0]["planKey"]):
        load_group(duplicate, key)


def test_group_control_and_persisted_status(tmp_path):
    p = make()
    ws = Workspace(tmp_path)
    ws.save(p, 0)
    batch = ws.dispatch(dict(action="group", revision=1, groupId="link", batchSize=1))
    assert batch["status"] == "paused" and len(batch["rows"]) == 1
    key = batch["groupRunId"]
    assert ws.dispatch(dict(action="list_groups"))["groups"][0]["committed"] == 1
    assert ws.dispatch(dict(action="group_result", groupRunId=key))["sha256"] == batch["sha256"]
    result = ws.dispatch(dict(action="submit_group", revision=1, groupRunId=key))
    assert result["runId"] == key and result["groupId"] == "link"
    for _ in range(500):
        status = ws.dispatch(dict(action="status", runId=key))
        if status["status"] in ("failed", "completed"):
            break
        time.sleep(0.05)
    assert status["status"] == "completed", status
    assert ws.dispatch(dict(action="verify_group", groupRunId=key))["committed"] == 4
    with pytest.raises(ValueError, match="not resumable"):
        ws.dispatch(dict(action="resume_group", revision=1, groupRunId=key))


def test_adaptive_selection_rebuilt_after_pause(tmp_path):
    p = make()
    p.groups[0] = p.groups[0].model_copy(
        update=dict(method="bayesian", repeats=2, validation_repeats=1, budget=8)
    )
    ws = Workspace(tmp_path)
    ws.save(p, 0)
    result = ws.dispatch(dict(action="group", revision=1, groupId="link", batchSize=3))
    for n in (6, 7):
        result = ws.dispatch(
            dict(action="resume_group", revision=1, groupRunId=result["groupRunId"], batchSize=3)
        )
        assert len(result["rows"]) == n
    fresh = ws.dispatch(dict(action="group", revision=1, groupId="link", force=True))
    assert result["best"] == fresh["best"] and result["convergence"] == fresh["convergence"]
    assert [r["planKey"] for r in result["rows"]] == [r["planKey"] for r in fresh["rows"]]
    assert len(result["validation"]) == 1
