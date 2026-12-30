from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from . import job


def test_concurrent_decisions_keep_first_complete_receipt(tmp_path):
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(
                lambda outcome: job.decide(tmp_path, outcome), ["done", "cancelled", "failed"] * 10
            )
        )
    assert len(set(results)) == 1
    ticket = tmp_path / "_private" / "decision.json"
    assert job.read_json(ticket)["outcome"] == results[0]
    assert list(ticket.parent.iterdir()) == [ticket]


def test_retry_replaces_atomically(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    job.put_json(target, {"progress": 0})
    original = Path.replace
    calls = []
    monkeypatch.setattr(job, "RENAME_DELAYS", (0,) * 10)

    def sometimes_locked(file, dest):
        calls.append(file)
        assert job.read_json(dest) == {"progress": 0}
        assert job.read_json(file) == {"progress": 1}
        if len(calls) < 9:
            raise PermissionError("state under polling")
        return original(file, dest)

    monkeypatch.setattr(Path, "replace", sometimes_locked)
    assert job.put_json(target, {"progress": 1}) == target
    assert job.read_json(target) == {"progress": 1}
    assert len(calls) == 9 and set(tmp_path.iterdir()) == {target}


def test_permanent_write_denial_preserves_state(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    job.put_json(target, {"status": "running"})
    monkeypatch.setattr(job, "RENAME_DELAYS", (0, 0))
    calls = []

    def locked(file, dest):
        calls.append(dest)
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "replace", locked)
    with pytest.raises(PermissionError, match="denied"):
        job.put_json(target, {"status": "done"})
    assert job.read_json(target) == {"status": "running"}
    assert len(calls) == 3 and set(tmp_path.iterdir()) == {target}


def test_logging_redacts_local_root():
    for value in (str(job.ROOT), job.ROOT.as_posix(), repr(str(job.ROOT))[1:-1]):
        assert job.public_message(f"{value.lower()}/outputs") == "./outputs"
    assert job.public_message(r"a\b") == r"a\b"


def test_state_poll_during_replacement(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    job.put_json(target, {"stage": "running"})
    initial = Path.read_bytes
    calls = []

    def temporarily_locked(path):
        calls.append(path)
        if len(calls) <= 4:
            raise PermissionError("file being replaced")
        return initial(path)

    monkeypatch.setattr(job, "RENAME_DELAYS", (0,) * 6)
    monkeypatch.setattr(Path, "read_bytes", temporarily_locked)
    assert job.read_json(target) == {"stage": "running"}
    assert len(calls) == 5


def _job(tmp_path, monkeypatch):
    monkeypatch.setattr(job, "RUNS", tmp_path)
    return job.Job(job.new_job({"module": "scene", "name": "Study", "params": {}}))


def test_progress_uses_counts_not_stage_weights(tmp_path, monkeypatch):
    task = _job(tmp_path, monkeypatch)
    task.progress(0.89, "Preparing")
    assert task.state["progress"] == 0 and not task.state["determinate"]
    assert task.state["work"] is None and task.state["etaSeconds"] is None
    task.progress(0.99, "Tracing", completed=0, total=8, unit="frames")
    assert task.state["stageEtaSeconds"] is None
    task.progress(0.02, "Tracing", completed=2, total=8, unit="frames")
    assert task.state["progress"] == 0.25 and task.state["determinate"]
    assert task.state["stageEtaSeconds"] is not None
    assert task.state["etaSeconds"] is None
    task.progress(None, "Coverage")
    assert task.state["stageEtaSeconds"] is None and task.state["work"] is None
    assert task.state["stages"][-1]["work"] == dict(completed=2, total=8, unit="frames")
    assert [v["stage"] for v in task.state["stages"]] == ["Queued", "Preparing", "Tracing"]
    with pytest.raises(ValueError):
        task.progress(0.2, "Coverage", completed=9, total=8, unit="frames")


def test_partial_last_batch_is_counted_only_once_finished(tmp_path, monkeypatch):
    task = _job(tmp_path, monkeypatch)
    for done, batches in ((0, 0), (100, 1), (161, 2)):
        task.progress(None, "Trajectory", completed=done, total=161, unit="frames", batch_size=100)
        assert task.state["work"]["completedBatches"] == batches
        assert task.state["work"]["batches"] == 2
    with pytest.raises(ValueError):
        task.progress(None, "Trace", completed=1, unit="frames", batch_size=0)


def test_cancellation_before_publication_is_terminal(tmp_path, monkeypatch):
    task = _job(tmp_path, monkeypatch)
    task.progress(None, "Preparing")
    assert job.decide(task.path, "cancelled") == "cancelled"
    with pytest.raises(job.JobCancelled):
        task.finish({"value": 1})
    task.fail(RuntimeError("worker was stopped"))
    assert task.state["status"] == "cancelled"
    assert not (task.path / "manifest.json").exists()
    assert job.decide(task.path, "done") == "cancelled"
