from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from . import cache, catalog, job, server, solver_cache

REQUEST = {"module": "scene", "name": "Fixture", "params": {}}


@pytest.fixture(autouse=True)
def runs(tmp_path, monkeypatch):
    for mod in (catalog, job, server):
        monkeypatch.setattr(mod, "RUNS", tmp_path / "runs")


def layer(*, value=1, forced=False):
    task = job.Job(job.new_job(REQUEST, force_recompute=forced))
    return cache.Cache(task, "layer", {"input": value, "units": "m"})


def staged(tmp_path):
    folder = tmp_path / "payload"
    (folder / "nested" / "empty").mkdir(parents=True)
    (folder / "nested" / "payload.bin").write_bytes(bytes(range(16)))
    entry = layer()
    entry.store(folder)
    entry.job.check("Fixture", True)
    return entry


def finish(entry):
    entry.job.finish({"fixture": True})
    return entry.job.path


def test_snapshot_uses_canonical_temp_parent(tmp_path, monkeypatch):
    # Windows runners may supply a short TEMP name. Exercise an alias on POSIX too.
    if os.name != "nt":
        actual = tmp_path / "temp"
        actual.mkdir()
        alias = tmp_path / "alias"
        alias.symlink_to(actual, target_is_directory=True)
        monkeypatch.setattr(tempfile, "tempdir", str(alias))
    entry = layer()
    with solver_cache.snapshot(entry) as folder:
        assert folder.parent == Path(tempfile.gettempdir()).resolve(strict=True)
        (folder / "data.bin").write_bytes(b"snapshot")
    assert not folder.exists()
    assert (entry.job.path / entry.rel / "data.bin").read_bytes() == b"snapshot"


def test_hit_and_provenance_do_not_change_prior_source(tmp_path):
    first = staged(tmp_path)
    source = finish(first)
    receipt = job.digest(source / "manifest.json")
    second = layer()
    hit = second.load()
    assert hit is not None and (hit / "nested" / "empty").is_dir()
    assert (hit / "nested" / "payload.bin").read_bytes() == bytes(range(16))
    second.job.check("Fixture", True)
    path = finish(second)
    _, manifest = server.verified_run(path, match=REQUEST)
    event = manifest["cacheHits"][0]
    assert event["sourceId"] == source.name and event["manifestSha256"] == receipt
    assert event["key"] == first.key == second.key
    assert receipt == job.digest(source / "manifest.json")
    assert all(not f.startswith("_private/") for f in manifest["files"])


@pytest.mark.parametrize(
    "where", ["request", "result", "manifest", "payload", "extra", "array", "dependencies"]
)
def test_tampered_sources_are_ignored(tmp_path, where):
    entry = staged(tmp_path)
    raw = entry.job.path / "scene-channel.npz"
    raw.write_bytes(bytes(range(64)))
    deps = entry.job.write("scene-dependencies.json", {"input": 1})
    path = finish(entry)
    if where == "payload":
        (path / entry.rel / "nested" / "payload.bin").write_bytes(b"x" * 16)
    elif where == "extra":
        (path / entry.rel / "unexpected").write_bytes(b"x")
    elif where == "array":
        raw.write_bytes(bytes(reversed(range(64))))
    elif where == "dependencies":
        job.put_json(deps, {"input": 2})
    else:
        file = path / (where + ".json")
        file.write_bytes(file.read_bytes() + b" ")
    assert layer().load() is None
    if where not in {"payload", "extra"}:
        with pytest.raises(ValueError):
            server.verified_run(path, match=REQUEST)


def test_source_dep_and_input_invalidation(tmp_path, monkeypatch):
    first = staged(tmp_path)
    path = finish(first)
    assert layer(value=2).load() is None
    bypass = layer(forced=True)
    assert bypass.load() is None and bypass.key == first.key
    assert bypass.job.state["cacheMisses"][0]["reason"] == "forceRecompute"
    with monkeypatch.context() as altered:
        source = cache.sources()
        altered.setattr(cache, "sources", lambda: {**source, "new-code.py": "changed"})
        assert layer().load() is None
        with pytest.raises(ValueError, match="runtime"):
            server.verified_run(path, match=REQUEST)
    old = cache.dependencies()
    monkeypatch.setattr(cache, "dependencies", lambda: {**old, "sdk": "changed"})
    assert layer().load() is None
    with pytest.raises(ValueError, match="runtime"):
        server.verified_run(path, match=REQUEST)
    # Even though it no longer qualifies for a preview, the original is still readable.
    assert server.verified_run(path)[0] == REQUEST


def test_quality_and_device_remain_in_layer_identity():
    baseline = layer()
    task = baseline.job
    inputs = {"units": "m", "input": 1}
    assert cache.Cache(task, "layer", inputs).key == baseline.key
    task.state["quality"] = "high"
    high = cache.Cache(task, "layer", inputs)
    task.state["quality"] = "standard"
    task.device_identity = "test-gpu"
    gpu = cache.Cache(task, "layer", inputs)
    assert len({baseline.key, high.key, gpu.key}) == 3


@pytest.mark.parametrize("outcome", ["cancelled", "failed", "pending"])
def test_partial_and_unsuccessful_sources_are_ignored(tmp_path, outcome):
    entry = staged(tmp_path)
    if outcome == "cancelled":
        entry.job.cancel()
    if outcome == "failed":
        entry.job.fail(RuntimeError("Interrupted"))
    if outcome == "pending":
        entry.job.finish({"fixture": True}, managed=True)
    assert layer().load() is None


def test_configuration_controls_are_not_scientific_inputs():
    for invalid in [1, "true", None]:
        with pytest.raises(ValueError, match="forceRecompute"):
            catalog.submission({"module": "weather", "forceRecompute": invalid})
    normal = catalog.normalize({"module": "weather"})
    assert catalog.submission({**normal, "forceRecompute": True}) == (normal, True)
    with pytest.raises(ValueError):
        cache.Cache(None, "../unsafe", {})
