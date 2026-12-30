"""Evaluate third-party arithmetic via the same signed ports used in Studio projects."""

import json

import numpy as np
import pytest

from deeptelecom.experiments import Experiment, Project, Schedule, Workspace, attach_tensor
from deeptelecom.experiments.algorithms import inspect_source, review
from deeptelecom.experiments.storage import read_array

SYMS = dict(kind="Symbols", unit="1", axes=["symbol"], shape=[8], dtype="complex128")
POWER = dict(kind="Metrics", unit="1", axes=[], shape=[])
FUNCTION = """def rotate(x, angles, scale=1.0):
    corrected = scale*x*np.exp(-1j*angles)
    spectrum = np.abs(np.fft.fft(corrected))
    return {"z":corrected,"peak":np.max(spectrum),"p":np.mean(np.abs(corrected)**2)}
"""
PHASE = dict(kind="Observation", unit="rad", axes=["symbol"], shape=[8])
CONTRACT = dict(
    inputs=dict(x=SYMS, angles=PHASE),
    outputs=dict(z=SYMS, peak=POWER, p=POWER),
    parameters=dict(scale=dict(unit="1", minimum=0, maximum=2)),
)


def approve(ws, pid, rev, source, contract):
    req = dict(
        action="propose_algorithm",
        projectId=pid,
        revision=rev,
        source=source,
        interface="tensor",
        contract=contract,
    )
    submitted = ws.dispatch(req)
    return review(ws, pid, rev, submitted["sha256"], approve=True)["revision"]


def test_multi_input_program_immutable_rerun_and_replacement(tmp_path):
    ws = Workspace(tmp_path)
    e = Experiment()
    p = Project(id="rx", experiments=[e])
    root = ws.directory(p.id)
    angle = np.linspace(-0.5, 0.5, 8)
    x = np.exp(1j * angle)
    asset = attach_tensor(p, root, "symbols", x, SYMS, origin="simulation", version="2.2")
    attach_tensor(p, root, "phase", angle, PHASE, origin="instrument fixture")
    e.add("x", "asset.symbols").add("ph", "asset.phase").add(
        "equalize", "project.rotate", scale=1.25
    )
    e.connect("x.value", "equalize.x").connect("ph.value", "equalize.angles")
    rev = approve(ws, p.id, ws.save(p, 0), FUNCTION, CONTRACT)
    r = ws.dispatch(dict(action="run", projectId=p.id, revision=rev))
    folder = root / "runs" / r["runId"]
    actual = {k: read_array(folder, v) for k, v in r["outputs"]["equalize"].items()}
    np.testing.assert_allclose(actual["z"], 1.25)
    np.testing.assert_allclose(actual["p"], 1.25**2)
    np.testing.assert_allclose(actual["peak"], 10)
    assert Workspace(tmp_path).dispatch(dict(action="replay", projectId=p.id, runId=r["runId"]))[
        "identical"
    ]
    new = FUNCTION.replace("scale*x", "scale*x*0.5")
    rev = approve(ws, p.id, rev, new, CONTRACT)
    second = ws.dispatch(dict(action="run", projectId=p.id, revision=rev))
    assert set(second["cached"]) == {"x", "ph"}
    assert second["outputs"]["equalize"]["p"]["stats"]["mean"] == pytest.approx(0.625**2)
    assert ws.dispatch(dict(action="replay", projectId=p.id, runId=r["runId"]))["identical"]
    file = root / "tensors" / (asset.sha256 + ".json")
    meta = json.loads(file.read_bytes())
    meta["contract"]["unit"] = "dB"
    file.write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="checksum"):
        ws.dispatch(dict(action="validate", projectId=p.id))


def test_event_replay_and_state_feedback(tmp_path):
    ws = Workspace(tmp_path)
    e = Experiment(schedule=Schedule(steps=4, interval_s=0.2, mode="stream"))
    p = Project(id="steps", experiments=[e])
    root = ws.directory(p.id)
    item = dict(kind="Observation", unit="dB", axes=[], shape=[])
    state = dict(kind="Action", unit="dB", role="prediction", axes=[], shape=[])
    descriptor = item | dict(axes=["slot"], shape=[4], fs=5)
    attach_tensor(
        p, root, "levels", np.array([1.0, 3.0, 7.0, 15.0]), descriptor, origin="measurement fixture"
    )
    e.add("measure", "replay.levels").add("policy", "project.control")
    e.connect("measure.value", "policy.sample")
    e.connect("policy.action", "policy.previous", delay=1)
    rev = approve(
        ws,
        p.id,
        ws.save(p, 0),
        "def control(sample, previous): return 0.5*(sample+previous)",
        dict(
            causal=True,
            purpose="controller",
            inputs=dict(sample=item, previous=state),
            outputs=dict(action=state),
            feedback=["previous"],
        ),
    )
    r = ws.dispatch(dict(action="run", projectId=p.id, revision=rev))
    np.testing.assert_allclose(
        read_array(root / "runs" / r["runId"], r["outputs"]["policy"]["action"]),
        [0.5, 1.75, 4.375, 9.6875],
    )
    p, rev = ws.load(p.id)
    p.experiment().schedule.interval_s = 0.21
    with pytest.raises(ValueError, match="clock"):
        ws.prepare(p, "main")


def test_linear_algebra_and_random_replay(tmp_path):
    ws = Workspace(tmp_path)
    e = Experiment()
    p = Project(id="fit", experiments=[e])
    e.add("solve", "project.fit")
    code = """def fit():
    a = np.stack([np.ones(16),np.arange(16)],axis=1)
    y = a @ np.array([1.5,-2.0]) + normal(16)*0.01
    fit, residuals, rank, singular = np.linalg.lstsq(a, y, rcond=None)
    strengths = np.zeros(2)
    for j in range(2):
        if rank == 2:
            strengths[j] = singular[j]
    return {"weights": fit, "min_sv": np.min(strengths), "median": np.percentile(y, 50)}
"""
    rev = approve(
        ws,
        p.id,
        ws.save(p, 0),
        code,
        dict(
            purpose="source",
            outputs=dict(
                weights=dict(kind="Model", unit="1", axes=["coefficient"], shape=[2]),
                min_sv=POWER,
                median=POWER,
            ),
        ),
    )
    r = ws.dispatch(dict(action="run", projectId=p.id, revision=rev))
    x = read_array(ws.directory(p.id) / "runs" / r["runId"], r["outputs"]["solve"]["weights"])
    np.testing.assert_allclose(x, [1.5, -2], atol=0.02)
    assert ws.dispatch(dict(action="replay", projectId=p.id, runId=r["runId"]))["identical"]


def test_fail_closed(tmp_path):
    valid = "def rx(x): return x"
    c = dict(inputs=dict(x=SYMS), outputs=dict(y=SYMS))
    key = inspect_source(valid, "tensor", c)["sha256"]
    assert inspect_source(valid, "tensor", c | {"assumptions": ["other"]})["sha256"] != key
    for bad in [
        "import os\n" + valid,
        "def rx(x): return x.__class__",
        "def rx(x): return np.load(x)",
        "def rx(x): return getattr(np, x)",
        "def rx(x): return open(x)",
        "def rx(x): return np.lib.stride_tricks.as_strided(x)",
        "def rx(x): return list(range(999))",
        "def rx(x): return np.fromfile(x)",
        "def rx(x): return (lambda y:y)(x)",
    ]:
        with pytest.raises(ValueError):
            inspect_source(bad, "tensor", c)
    for role in ("test_label", "train_label", "ground_truth", "future_state", "evaluation_label"):
        with pytest.raises(ValueError, match="protected"):
            inspect_source(valid, "tensor", c | dict(inputs=dict(x=SYMS | dict(role=role))))
    with pytest.raises(ValueError, match="causal"):
        inspect_source(valid, "tensor", c | dict(purpose="controller"))
    ws = Workspace(tmp_path)
    a = approve(ws, "main", 0, "def test(): return np.zeros(4)", dict(outputs=dict(bad=POWER)))
    ws.dispatch(
        dict(action="edit", revision=a, edits=[dict(op="add", id="bad", kind="project.test")])
    )
    with pytest.raises(ValueError, match="line"):
        ws.dispatch(dict(action="run", revision=a + 1, targets=["bad"]))


def test_numeric_evaluation_preserves_short_circuit_values_and_checks_element_budget(tmp_path):
    from deeptelecom.experiments.numerical import Program

    out = POWER | dict(axes=["measurement"], shape=[3])
    with pytest.raises(ValueError, match="elements"):
        Program.model_validate(
            dict(outputs={"x": out | dict(shape=[1024, 1025], axes=["x", "y"], dtype="uint8")})
        )
    ws = Workspace(tmp_path)
    p = Project(id="logic", experiments=[Experiment().add("values", "project.booleans")])
    source = "def booleans(): return np.array([3 and 4, 2 or 7, 0 and 1/0])"
    rev = approve(ws, p.id, ws.save(p, 0), source, dict(purpose="source", outputs={"summary": out}))
    r = ws.dispatch(dict(action="run", projectId=p.id, revision=rev))
    record = r["outputs"]["values"]["summary"]
    np.testing.assert_array_equal(
        read_array(ws.directory(p.id) / "runs" / r["runId"], record), [4, 2, 0]
    )
