"""Analytical path controls and deterministic MAT fixtures, never a MATLAB acceptance run."""

import json

import numpy as np
import pytest
from scipy.io import savemat

from deeptelecom.antennas import C

from . import job, linked_radio, solver
from .solver_arrays import pack_rays
from .solver_geometry import Ray
from .test_lte_symbols import _frame
from .test_solver import scene
from .workflows import signal

SIGNAL = {"samples": 1024, "pilot": 128, "kernel": "sinc", "seed": 42}
ARRAY = {"rows": 1, "columns": 2, "pattern": "iso", "spacing": 0.5, "azimuth": 0}


@pytest.fixture
def shared(tmp_path, monkeypatch):
    """Two base stations, one reflected departure, independent frame phases."""
    monkeypatch.setattr(job, "RUNS", tmp_path)
    data = scene(reflectionOrder=1)
    data["stations"].append({"id": "b2", "position": [0, 10, 2], "powerDbm": 24})
    cfg = solver.validate_scene(data)
    task = job.Job(job.new_job({"name": "Path fixture", "module": "scene", "params": cfg}))
    rows = [
        [
            [
                Ray("los", [], 10 / C, 0.001 * np.exp(1j * i), 0),
                Ray("reflection", [[0, 5, 2]], (5 + np.hypot(5, 10)) / C, 0.0002j, 0),
            ],
            [Ray("los", [], np.hypot(10, 10) / C, -0.0007j, 0)],
        ]
        for i in range(3)
    ]
    arrays = pack_rays(rows)
    offset = np.linspace(-10e6, 10e6, 65)
    cfr = np.sum(
        arrays["cir"][..., None] * np.exp(-2j * np.pi * arrays["tau_s"][..., None] * offset),
        axis=-2,
    )
    powers = np.array([30.0, 24.0])
    arrays.update(
        frequencies_mhz=3500 + offset * 1e-6,
        cfr=cfr,
        serving=np.int64(0),
        tx_dbm=powers,
        tx_m=np.array([[0.0, 0.0, 2.0], [0.0, 10.0, 2.0]]),
        rx_m=np.array([[10.0, 0.0, 2.0]] * 3),
        time_s=np.arange(3, dtype=float),
        rx_mw=10 ** (powers / 10) * np.mean(abs(cfr) ** 2, axis=-1),
        noise_dbm=np.float64(-93.98),
    )
    np.savez(task.path / "scene-channel.npz", **arrays)
    return task, cfg, arrays


def test_array_uses_reflection_departure_and_actual_tx_power(shared):
    task, cfg, raw = shared
    result = linked_radio.antenna(task, cfg, ARRAY, raw)
    json.dumps(result, allow_nan=False)
    with np.load(task.path / "linked-array.npz", allow_pickle=False) as d:
        assert np.allclose(d["departure_unit"][:, 0], [1, 0, 0])
        assert np.allclose(d["departure_unit"][:, 1], [0, 1, 0])
        assert np.allclose(d["array_response"][:, 0], np.sqrt(2))
        assert np.max(abs(d["array_response"][:, 1])) < 1e-12
        assert np.allclose(d["beam_mw"], 2 * 1e-6 * 1e3)
        assert np.array_equal(d["isotropic_mw"], raw["rx_mw"][:, 0])
    assert all(c["passed"] for c in task.checks)


def test_one_isotropic_port_recovers_shared_complex_response(shared):
    task, cfg, raw = shared
    linked_radio.antenna(task, cfg, {**ARRAY, "columns": 1, "azimuth": 72}, raw)
    with np.load(task.path / "linked-array.npz", allow_pickle=False) as d:
        assert np.allclose(d["beam_cfr"], raw["cfr"][:, 0], atol=1e-15)
        assert np.allclose(d["beam_mw"], raw["rx_mw"][:, 0])


def test_array_bearing_and_3gpp_element(shared):
    task, cfg, raw = shared
    linked_radio.antenna(task, cfg, {**ARRAY, "rows": 4, "azimuth": 90, "pattern": "tr38901"}, raw)
    with np.load(task.path / "linked-array.npz", allow_pickle=False) as d:
        assert np.allclose(abs(d["array_response"][:, 1]) ** 2, 8 * 10**0.8)
        assert np.max(abs(d["array_response"][:, 0])) < 1e-12


def _fixture_iq(task, seed):
    folder = task.path / "lte"
    folder.mkdir()
    paths = []
    for i in range(2):
        path = folder / f"test_{i}.mat"
        savemat(path, _frame(seed + i))
        paths.append(path)
    return paths


@pytest.mark.parametrize("kernel", ["sinc", "linear"])
def test_coded_recovery_on_known_scene_links(shared, monkeypatch, kernel):
    monkeypatch.setattr(signal, "_lte", _fixture_iq)
    task, cfg, raw = shared
    result = linked_radio.signal(task, cfg, {**SIGNAL, "kernel": kernel}, raw)
    json.dumps(result, allow_nan=False)
    with np.load(task.path / "linked-signal.npz", allow_pickle=False) as d:
        assert np.array_equal(d["cir"], raw["cir"][0])
        assert np.array_equal(d["tau_s"], raw["tau_s"][0])
        assert np.allclose(abs(d["tx_sqrt_mw"] ** 2).mean(axis=1), 10 ** (raw["tx_dbm"] / 10))
        assert np.allclose(d["taps"].sum(-1), raw["cir"][0].sum(-1))
        assert d["recovered"].shape == (1, 2, 1024)
        assert (d["evm_rms"] < 0.01).all() and (d["evm_rms"] > 0).all()
        assert np.allclose(d["evm_rms"] ** 2, d["nmse"])
        assert np.allclose(d["payload"], d["recovered"][0], atol=0.01)
        if kernel == "linear":
            fraction = raw["tau_s"][0, 1, 0] * 1.92e6
            assert np.allclose(
                d["taps"][1], raw["cir"][0, 1, 0] * np.array([1 - fraction, fraction])
            )
    evidence = job.read_json(task.path / "linked-signal.json")
    assert evidence["source"]["sha256"] == job.digest(task.path / "scene-channel.npz")
    assert [b["station"] for b in evidence["bindings"]] == ["a", "b2"]
    assert evidence["noiseMw"] == pytest.approx(10 ** (-93.98 / 10) * 1.92 / 20, rel=1e-7, abs=0)
    assert result["signal"]["symbols"] == 432
    view = job.read_json(task.path / "signal-view.json")
    assert [r["method"] for r in view["outputs"]] == ["spread", "spread", "single", "single"]
    assert all(r["symbolEvm"] < 0.01 for r in view["outputs"] if r["method"] == "spread")
    assert all(c["passed"] for c in task.checks)


@pytest.mark.parametrize("fault", ["station", "path", "power", "budget", "bandwidth"])
def test_invalid_link_is_rejected_before_matlab(shared, monkeypatch, fault):
    monkeypatch.setattr(signal, "_lte", lambda *_: pytest.fail("MATLAB started before validation"))
    task, cfg, raw = shared
    controls = SIGNAL.copy()
    if fault == "station":
        cfg["stations"].pop()
    elif fault == "path":
        raw["valid"][0, 1] = False
    elif fault == "power":
        raw["tx_dbm"][0] += 1
    elif fault == "budget":
        controls.update(samples=8192, pilot=512)
    else:
        cfg["simulation"]["bandwidthMHz"] = 1
    with pytest.raises(ValueError):
        linked_radio.signal(task, cfg, controls, raw)
    assert not (task.path / "linked-signal.npz").exists()
