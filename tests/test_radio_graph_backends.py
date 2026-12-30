"""Preflight is part of the physics contract. All tests use CPU or fail before launch."""

import os
import subprocess
from dataclasses import replace
from importlib.util import find_spec

import numpy as np
import pytest
from test_radio_graph import RADIO, node, transmit

from deeptelecom import config
from deeptelecom.experiments.radio import matlab, rt


@pytest.mark.parametrize(
    "key,value,reason",
    [
        ("solver.device", "gpu", "CPU"),
        ("solver.backend", "point", "CPU"),
        ("receivers.0.velocity_m_s", [0.0, -0.1, 0.0], "motion"),
        ("transmitters.0.velocity_m_s", [10.0, 0, 0], "motion"),
        ("antenna.synthetic_array", False, "mechanism or array"),
        ("propagation.diffraction", True, "mechanism or array"),
        ("radio.sample_rate_hz", 960000.0, "sample_rate"),
        ("radio.offsets_hz", [0.0] * 17, "offsets"),
        ("radio.offsets_hz", [float(j) for j in range(16)] + [961000.0], "offsets"),
        ("outputs", ["cir", "paths"], "only"),
    ],
)
def test_inference_and_preflight_reject_the_same_invalid_backend(monkeypatch, key, value, reason):
    p = rt.RT()
    d = RADIO["channel.sionna"]
    obj = p.config
    parts = key.split(".")
    for name in parts[:-1]:
        obj = obj[int(name)] if name.isnumeric() else getattr(obj, name)
    setattr(obj, parts[-1], value)
    monkeypatch.setattr(
        rt.channels, "rt_runtime", lambda *_: pytest.fail("no runtime on invalid request")
    )
    with pytest.raises(ValueError, match=reason):
        d.infer(p, {})
    with pytest.raises(ValueError, match=reason):
        d.preflight(p)


def test_candidate_paths_and_per_link_output_budget_are_independent(monkeypatch):
    d = RADIO["channel.sionna"]
    p = rt.RT()
    p.config.solver.max_paths = 1_000_000
    # At zero depth the SDK accepts two million candidates but never
    # materialises a million output paths for each receiver.
    outputs = d.infer(p, {})
    assert outputs["paths"].shape[2] == 4096
    assert d.workspace_bytes(p, {}, outputs) >= 2 * 1_000_000 * 256
    p.config.solver.max_depth = 3
    monkeypatch.setattr(
        rt.channels, "rt_runtime", lambda *_: pytest.fail("no runtime on excess work")
    )
    with pytest.raises(ValueError, match="budget"):
        d.infer(p, {})
    with pytest.raises(ValueError, match="budget"):
        d.preflight(p)


def test_missing_or_broken_rt_fails_before_solve(monkeypatch):
    d = RADIO["channel.sionna"]
    monkeypatch.setattr(rt, "version", lambda *_: "0.1")
    with pytest.raises(RuntimeError, match="2.2.1"):
        d.probe()
    monkeypatch.setattr(config, "capabilities", lambda: {"sionna_rt": "0.1"})
    with pytest.raises(ValueError, match="2.2.1"):
        d.preflight(rt.RT())
    monkeypatch.setattr(config, "capabilities", lambda: {"sionna_rt": "2.2.1"})

    def broken(device):
        assert device == "cpu"
        raise RuntimeError("LLVM unavailable")

    monkeypatch.setattr(rt.channels, "rt_runtime", broken)
    with pytest.raises(RuntimeError, match="LLVM unavailable"):
        d.preflight(rt.RT())


def test_lte_requires_toolbox_and_a_fresh_complete_pair(monkeypatch, tmp_path):
    if os.name == "nt":
        monkeypatch.delenv("DEEPTELECOM_MATLAB", raising=False)
        monkeypatch.setenv("DEEPTELECOM_MATLAB_COM", "Matlab.Application")
        with pytest.raises(ValueError, match="dedicated"):
            matlab._probe()
    exe = tmp_path / "bin" / "matlab"
    (tmp_path / "toolbox").mkdir()
    script = tmp_path / "lte_pair.ps1"
    monkeypatch.setattr(matlab, "_program", lambda: (script, str(exe)))
    with pytest.raises(RuntimeError, match="Toolbox"):
        matlab._probe()
    for bad in (-1, 2**31 - 2, True):
        with pytest.raises(ValueError, match="seed"):
            matlab.generate_pair(tmp_path, bad)
    with pytest.raises(ValueError, match="fresh"):
        matlab.generate_pair(tmp_path, 1)
    target = tmp_path / "fresh"

    def incomplete(argv, *, cwd, timeout):
        assert argv[0] == str(exe) and argv[1] == "-batch"
        assert timeout == 240 and cwd == tmp_path
        target.mkdir()
        (target / "uplink1.mat").touch()

    with pytest.raises(ValueError, match="two nonempty"):
        matlab.generate_pair(target, 3, command=incomplete)

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("matlab", timeout=240)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(TimeoutError, match="timed out"):
        matlab._command(["matlab"], cwd=tmp_path, timeout=240)


def test_lag_grid_carrier_time_and_occupied_bandwidth_are_enforced():
    w = transmit()[-1].spec
    h = node("channel.taps").cir.spec
    for attrs, msg in (
        ({"lag_time_s": 1e-9}, "lag grid"),
        ({"carrier_phase": "excluded"}, "carrier phase"),
        ({"bandwidth_hz": 1e7}, "bandwidth"),
    ):
        bad = replace(h, attrs=h.attrs | attrs)
        for kind, data in (
            ("channel.apply", {"waveform": w, "cir": bad}),
            ("channel.cfr", {"cir": bad}),
            ("channel.sounding", {"cir": bad}),
        ):
            d = RADIO[kind]
            with pytest.raises(ValueError, match=msg):
                d.infer(d.parameters(), data)
    narrow = replace(h, attrs=h.attrs | {"bandwidth_hz": w.fs / 2})
    apply = RADIO["channel.apply"]
    with pytest.raises(ValueError, match="bandwidth"):
        apply.infer(apply.parameters(), {"waveform": w, "cir": narrow})
    with pytest.raises(ValueError, match="time origin"):
        apply.infer(
            apply.parameters(), {"waveform": replace(w, time_reference="trigger"), "cir": h}
        )
    waveform = replace(w, attrs=w.attrs | {"bandwidth_hz": w.fs / 2})
    assert (
        apply.infer(apply.parameters(), {"waveform": waveform, "cir": narrow})["waveform"].shape
        == w.shape
    )


@pytest.mark.rt
def test_real_sionna_irregular_cfr_and_sampled_fir_have_distinct_grid_responses():
    if find_spec("sionna") is None or find_spec("drjit") is None:
        pytest.skip("Optional CPU Sionna RT unavailable")
    p = rt.RT()
    fs = 200e6
    offsets = np.array([2.2e6, 0.0, -81.1e6, -100e6, 95.3e6])
    radio = p.config.radio
    radio.bandwidth_hz = radio.sample_rate_hz = fs
    radio.subcarriers = len(offsets)
    radio.offsets_hz = offsets.tolist()
    d = RADIO["channel.sionna"]
    d.preflight(p)
    y = node(d.kind, **p.model_dump())
    assert y.cfr.spec.attrs["offsets_hz"] == offsets.tolist()
    assert y.cfr.spec.attrs["bandwidth_hz"] == fs
    assert y.matrix.spec.attrs["lag_time_s"] == 1 / fs
    for rx, tx in np.ndindex(2, 2):
        raw = y.cfr.data[rx, 0, tx, 0]
        tau = y.paths.data[rx, tx, 0, 1]
        assert tau == pytest.approx(
            np.hypot(np.hypot(8, 0.5), 4 * (rx - tx)) / 299792458.0, abs=1e-14
        )
        h = raw[1]
        np.testing.assert_allclose(raw / h, np.exp(-2j * np.pi * offsets * tau), atol=5e-14, rtol=0)
        cir = node("channel.link", {"matrix": y.matrix}, rx=rx, tx=tx).cir
        i = int(np.floor(tau * fs))
        frac = tau * fs - i
        direct = np.zeros(cir.data.shape[1], complex)
        direct[i : i + 2] = h * np.array([1.0 - frac, frac])
        np.testing.assert_allclose(cir.data[0], direct, atol=2e-18, rtol=0)
        for n in (5, 8, 63, 64):
            f = (np.arange(n) - n // 2) / n
            rot = np.exp(-2j * np.pi * f)
            expected = rot**i * (1 - frac + frac * rot)
            discrete = node("channel.cfr", {"cir": cir}, nfft=n).cfr
            np.testing.assert_allclose(discrete.data / h, expected, atol=5e-14, rtol=0)
            assert discrete.spec.attrs["spacing_hz"] == fs / n
    p.delay_limit = 1
    with pytest.raises(ValueError, match="no paths were truncated"):
        node(d.kind, **p.model_dump())
