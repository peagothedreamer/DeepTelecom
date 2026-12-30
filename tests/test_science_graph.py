"""Acceptance against the published, scene-free OFDM project and stored tensors."""

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from deeptelecom.experiments import (
    Definition,
    Experiment,
    Params,
    Port,
    Project,
    Registry,
    Spec,
    Workspace,
    query,
    run,
    validate,
    verify,
)
from deeptelecom.experiments.algorithms import inspect_algorithm, register_algorithm

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples" / "radio_ofdm.json"


def load():
    return Project.load(PROJECT.read_bytes()).experiment()


def tensor(folder, record, node, port):
    item = record["outputs"][node][port]
    path = folder / (item["ref"].removeprefix("sha256:") + ".npy")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == item["ref"][7:]
    return np.load(path, allow_pickle=False)


def test_ofdm_entry_points_and_independent_metrics(tmp_path):
    experiment = load()
    assert experiment.scene is None
    sdk = run(experiment, tmp_path / "sdk")
    folder = tmp_path / "sdk" / "runs" / sdk["runId"]
    cli = subprocess.run(
        [
            sys.executable,
            "-m",
            "deeptelecom",
            "experiment",
            "run",
            str(PROJECT),
            "--out",
            str(tmp_path / "cli"),
        ],
        cwd=ROOT,
        capture_output=True,
        check=True,
        timeout=60,
    )
    other = json.loads(cli.stdout)
    assert other["outputs"] == json.loads(json.dumps(sdk["outputs"]))
    for path, result in ((folder, sdk), (Path(other["folder"]), other)):
        checks = verify(path, result["sha256"])
        assert checks["integrity"] == "PASS"
        assert checks["physicalValidation"] == "unvalidated"
    m = json.loads((folder / "run.json").read_bytes())
    assert m["config"] == experiment.model_dump(mode="json")
    assert m["nodes"]["paths"]["params"]["fs"] == m["nodes"]["grid"]["params"]["fs"]
    assert {(a["source"], a["node"] + "." + a["input"]) for a in m["access"]} == {
        (e.source, e.target) for e in experiment.edges
    }
    assert {a["source"] for a in m["access"] if a["node"] == "ls"} == {"fft.grid", "train.pilots"}
    assert {a["purpose"] for a in m["access"] if a["role"] == "ground_truth"} == {"simulator"}
    tx = tensor(folder, m, "bits", "bits")
    rx = tensor(folder, m, "detect", "bits")
    errors = np.count_nonzero(tx != rx)
    assert query(folder, "ber", "metrics")["values"] == [errors / tx.size, errors, tx.size]
    ideal = tensor(folder, m, "map", "symbols")
    actual = tensor(folder, m, "data", "symbols")
    evm = np.linalg.norm(ideal - actual) / np.linalg.norm(ideal)
    assert 0 < evm < 0.2
    assert query(folder, "evm", "metrics")["values"] == pytest.approx([evm, evm**2])
    preview = query(folder, "data", "symbols", offset=5, limit=13)
    assert preview["total"] == actual.size
    assert np.array_equal(np.array(preview["values"]) @ [1, 1j], actual[5:18])


def test_selective_reuse_and_corrupt_cached_source(tmp_path):
    e = load()
    initial = run(e, tmp_path)
    warm = run(e, tmp_path, targets=["ls"])
    assert set(warm["cached"]) == set(warm["outputs"])
    assert not {"eq", "ber", "evm", "detect"}.intersection(warm["outputs"])
    e.node("noise").params["snr_db"] = 14.0
    changed = run(e, tmp_path, targets=["ls"])
    assert {"grid", "paths", "propagate", "shift"} <= set(changed["cached"])
    for node, port in (("noise", "waveform"), ("fft", "grid"), ("ls", "cfr")):
        assert node not in changed["cached"]
        assert changed["outputs"][node][port]["ref"] != initial["outputs"][node][port]["ref"]
    data = initial["outputs"]["bits"]["bits"]["ref"][7:]
    original = tmp_path / "runs" / initial["runId"]
    npy = original / (data + ".npy")
    raw = npy.read_bytes()
    npy.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    with pytest.raises(ValueError, match="checksum"):
        verify(original, initial["sha256"])
    with pytest.raises(ValueError, match="checksum"):
        run(e, tmp_path, targets=["bits"])
    forced = run(e, tmp_path, force=True, targets=["bits"])
    assert forced["cached"] == []
    assert forced["outputs"]["bits"] == initial["outputs"]["bits"]
    assert query(original.parent / warm["runId"], "bits", "bits", limit=1)["total"] > 1


def test_preview_and_execution_reject_same_invalid_physics(tmp_path):
    e = load()
    e.clocks.sample = 2 / e.node("grid").params["fs"]
    with pytest.raises(ValueError, match="sample clock") as preview:
        validate(e)
    with pytest.raises(ValueError) as execution:
        run(e, tmp_path)
    assert str(preview.value) == str(execution.value)
    assert not (tmp_path / "runs").exists()


def source(value=1.0, role="observation"):
    return Definition(
        "fixture.source",
        "Source",
        "Test",
        Params,
        {},
        {"out": Port("Waveform", "1", ("sample",), role)},
        lambda p, x: {
            "out": Spec("Waveform", "1", ("sample",), (2,), "complex128", role, fs=1e3, fc=5e9)
        },
        lambda p, x, c: {"out": np.full((2,), value, dtype=np.complex128)},
        purpose="source",
    )


def test_unidentified_python_code_is_not_reused(tmp_path):
    e = Experiment().add("a", "fixture.source")
    for value in (1.0, 2.0):
        kernel = source(value)
        result = run(e, tmp_path, registry=Registry([kernel]))
        assert not kernel.describe()["cacheable"] and result["cached"] == []
        folder = tmp_path / "runs" / result["runId"]
        assert query(folder, "a", "out")["values"] == [[value, 0.0]] * 2


@pytest.mark.parametrize(
    "key,value",
    [
        ("fs", 2e3),
        ("fc", None),
        ("frame", "map"),
        ("time_reference", "UTC"),
        ("t0", 0.1),
    ],
)
def test_transform_cannot_silently_change_physical_reference(key, value):
    a = source()
    transform = replace(
        a,
        kind="fixture.transform",
        purpose="transform",
        inputs=a.outputs,
        infer=lambda p, x: {"out": replace(x["out"], **{key: value})},
    )
    e = Experiment().add("a", a.kind).add("b", transform.kind).connect("a.out", "b.out")
    with pytest.raises(ValueError, match=key):
        validate(e, Registry([a, transform]))


def test_registered_expression_cannot_read_restricted_waveforms(tmp_path):
    ws = Workspace(tmp_path)
    path = ROOT / "examples" / "iq_limiter.py"
    info = inspect_algorithm(path)
    kind = register_algorithm(ws, "main", 0, path, authorize_sha256=info["sha256"])["kind"]
    project, _ = ws.load("main")
    e = Experiment().add("a", "fixture.source").add("b", kind).connect("a.out", "b.waveform")
    definition = ws.registry_for(project, e).resolve(kind)
    for role in ("ground_truth", "train_label", "test_label", "evaluation_label", "future_state"):
        with pytest.raises(ValueError, match="access denied"):
            validate(e, Registry([source(role=role), definition]))
    bad = (
        Experiment()
        .add("a", "fixture.source")
        .add("b", kind, gain=2e12)
        .connect("a.out", "b.waveform")
    )
    with pytest.raises(ValueError, match="gain"):
        validate(bad, Registry([source(), definition]))
    project.algorithms[0].role = "test_label"
    with pytest.raises(ValueError, match="authorized"):
        ws.registry_for(project, e)
    project.algorithms[0].role = "observation"
    stored = ws.directory("main") / "algorithms" / (info["sha256"] + ".json")
    metadata = json.loads(stored.read_bytes())
    metadata["parameters"]["gain"] = 0.123
    stored.write_text(json.dumps(metadata), encoding="utf8")
    with pytest.raises(ValueError, match="checksum"):
        ws.registry_for(project, e)
