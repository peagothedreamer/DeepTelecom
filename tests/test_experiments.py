"""Portable graph acceptance. No desktop service, static site or optional RT package required."""

import json
import threading
import time
from dataclasses import replace

import numpy as np
import pytest

from deeptelecom.experiments import (
    Budget,
    Definition,
    Experiment,
    Params,
    Port,
    Project,
    Registry,
    Spec,
    Workspace,
    builtin_registry,
    diff,
    example,
    query,
    run,
    validate,
    verify,
)
from deeptelecom.experiments.service import JOBS, LOCK
from deeptelecom.experiments.storage import array_path, manifest_at


def test_stage_one_branches_and_tensor_store(tmp_path):
    p = example()
    assert Project.load(p.model_dump_json()) == p and not p.scenes
    e = p.experiment()
    baseline = run(e, tmp_path)
    folder = tmp_path / "runs" / baseline["runId"]
    assert verify(folder, baseline["sha256"])["arrays"] == 11
    assert query(folder, "ber", "metrics")["values"][-1] == 1024
    assert len(query(folder, "prefix", "waveform", limit=1)["values"][0]) == 2
    for limit in (False, 0, 257):
        with pytest.raises(ValueError):
            query(folder, "prefix", "waveform", limit=limit)
    e.node("noise").params["snr_db"] = 4.0
    branch = run(e, tmp_path, targets=["ber"])
    assert set(branch["cached"]) == {"bits", "mapper", "grid", "ifft", "prefix"}
    assert "evm" not in branch["outputs"]
    forced = run(e, tmp_path, targets=["ber"], force=True)
    assert not forced["cached"]

    def ref(r):
        return r["outputs"]["noise"]["waveform"]["ref"]

    assert ref(branch) == ref(forced) != ref(baseline)
    array_path(folder, ref(baseline)).write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        verify(folder)


def test_group_replace_and_bind():
    e = example().experiment()
    e.node("bits").group = e.node("mapper").group = "TX"
    subset = e.subgraph("TX")
    assert validate(subset)["order"] == ["bits", "mapper"]
    e.replace("mapper", "mod.qam", order=16)
    with pytest.raises(ValueError, match="order"):
        validate(e)
    e.bindings["decide.order"] = "mapper.order"
    assert validate(e)["outputs"]["decide"]["bits"]["shape"] == (1024,)
    e.bindings["mapper.order"] = "decide.order"
    with pytest.raises(ValueError, match="cyclic"):
        validate(e)


def test_budget_device_cycle_and_unit_contract():
    e = example().experiment()
    e.budget = Budget(memory_bytes=500)
    with pytest.raises(ValueError, match="budget"):
        validate(e)
    e.budget = Budget(device="gpu")
    with pytest.raises(ValueError, match="requires cpu"):
        validate(e)
    e.budget = Budget()
    e.clocks.sample = 1e-6
    with pytest.raises(ValueError, match="clock"):
        validate(e)
    e.clocks.sample = None
    e.edges[0].source = "decide.bits"
    with pytest.raises(ValueError, match="cycle"):
        validate(e)
    e.edges[0].source = "bits.bits"
    e.edges[1].source = "bits.bits"
    with pytest.raises(ValueError, match="axes"):
        validate(e)


def test_protected_roles_and_outputs(tmp_path):
    e = (
        Experiment()
        .add("source", "test.source")
        .add("consumer", "test.consumer")
        .connect("source.y", "consumer.x")
    )
    for role, purpose in [
        ("ground_truth", "detector"),
        ("ground_truth", "estimator"),
        ("test_label", "trainer"),
        ("future_state", "controller"),
        ("evaluation_label", "transform"),
    ]:
        port = Port("Metrics", "1", ("sample",), role)
        spec = Spec("Metrics", "1", ("sample",), (3,), "float64", role)
        source = Definition(
            "test.source",
            "source",
            "Test",
            Params,
            {},
            {"y": port},
            lambda p, x, s=spec: {"y": s},
            lambda p, x, ctx: {"y": np.zeros(3)},
            purpose="source",
        )
        consumer = replace(source, kind="test.consumer", purpose=purpose, inputs={"x": port})
        with pytest.raises(ValueError, match="access denied"):
            run(e, tmp_path, registry=Registry([source, consumer]))
    assert not (tmp_path / "runs").exists()


def test_edits_revisions_and_permissions(tmp_path):
    ws = Workspace(tmp_path)
    doc = example().model_dump(mode="json")
    assert ws.dispatch(dict(action="get"), mode="ask")["revision"] == 0
    save = dict(action="save", project=doc, revision=0)
    with pytest.raises(ValueError, match="unauthorized"):
        ws.dispatch(save, mode="ask")
    assert ws.dispatch(save, mode="edit")["revision"] == 1
    with pytest.raises(ValueError, match="stale"):
        ws.dispatch(save)
    with pytest.raises(ValueError, match="unauthorized"):
        ws.dispatch(dict(action="run", revision=1), mode="edit")
    with pytest.raises(ValueError, match="unexpected"):
        ws.dispatch(dict(action="run", revision=1, path="any"))
    with pytest.raises(ValueError):
        ws.dispatch(
            dict(
                action="edit",
                revision=1,
                edits=[dict(op="remove", id="noise"), dict(op="remove", id="no")],
            )
        )
    assert ws.load("main")[0] == example()
    ws.dispatch(
        dict(
            action="edit",
            revision=1,
            edits=[dict(op="configure", id="noise", params={"snr_db": 5})],
        )
    )
    assert len(diff(doc, ws.load("main")[0].model_dump(mode="json"))) == 1
    a = ws.dispatch(dict(action="run", revision=2))
    assert ws.dispatch(dict(action="verify", runId=a["runId"]))["integrity"] == "PASS"
    assert ws.dispatch(dict(action="replay", runId=a["runId"]))["identical"]
    assert ws.dispatch(dict(action="export", runId=a["runId"]))["bytes"] > 0
    for invalid in ["../", "C:\\", "\\\\host", "a.b"]:
        with pytest.raises(ValueError):
            ws.dispatch(dict(action="get", projectId=invalid))


def test_static_restrictions(tmp_path):
    ws = Workspace(tmp_path, web=True)
    doc = example()
    doc.experiment().node("noise").kind = "channel.taps"
    with pytest.raises(ValueError, match="unavailable"):
        ws.save(doc, 0)
    with pytest.raises(ValueError, match="unauthorized"):
        ws.dispatch(dict(action="submit", revision=0))
    assert ws.dispatch(dict(action="run", revision=0))["status"] == "completed"


@pytest.mark.parametrize("cancel", [True, False])
def test_pause_and_reconnect(tmp_path, cancel):
    started = threading.Event()
    wake = threading.Event()
    ws = Workspace(tmp_path)
    original = ws.registry.resolve("bits.source")

    def hold(p, x, ctx):
        started.set()
        assert wake.wait(10)
        ctx.check()
        return original.compute(p, x, ctx)

    ws.registry.nodes[original.kind] = replace(original, compute=hold, cacheable=False)
    job = ws.dispatch(dict(action="submit", targets=["bits"], revision=0))
    key = job["runId"]

    def send(action):
        return ws.dispatch(dict(action=action, runId=key))["status"]

    def wait(expected):
        deadline = time.time() + 15
        while time.time() < deadline:
            if send("status") == expected:
                return
            time.sleep(0.02)
        pytest.fail(send("status"))

    try:
        assert started.wait(10)
        send("pause")
        wake.set()
        wait("paused")
        state = Workspace(tmp_path).dispatch(dict(action="get"))
        assert state["activeJobs"][0]["runId"] == key
        send("cancel" if cancel else "resume")
        wait("cancelled" if cancel else "completed")
        m = manifest_at(ws.directory("main") / "runs" / key)
        assert m["status"] == send("status")
        assert not ws.dispatch(dict(action="get"))["activeJobs"]
    finally:
        wake.set()
        with LOCK:
            job = JOBS[key]
        if job.state in {"paused", "running", "queued", "pausing"}:
            job.action("cancel")


def test_registered_contract_is_json():
    catalog = builtin_registry().catalog()
    assert json.loads(json.dumps(catalog, allow_nan=False))["version"] == 1
