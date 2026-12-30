"""Point radar equation, continuous IQ, direct reference, shadowing and access boundaries."""

from pathlib import Path

import numpy as np
import pytest

from deeptelecom.experiments import Project, Workspace, execute, verify
from deeptelecom.experiments.contracts import Context
from deeptelecom.experiments.echoes import echo
from deeptelecom.experiments.storage import read_array

_C = 299792458.0
_FC = 3.5e9


def _project():
    return Project.load((Path(__file__).parents[1] / "examples/radio_echoes.json").read_bytes())


def _solve(p, seed=4, **kwargs):
    d = echo(p.scenes[0], p.experiment().clocks)
    args = d.parameters(**({"frames": 81} | kwargs))
    specs = d.infer(args, {})
    context = Context(seed, np.random.default_rng(seed), {}, specs, lambda: None)
    return d.compute(args, {}, context)


def _geometry(t, bistatic):
    # The 1 cm screen moves through y=0 at 50 m/s, across only the outward bistatic leg.
    g = np.floor(t / 1e-4 + 1e-10) * 1e-4
    x = 16.0 + 10.0 * g
    rt = x
    rr = np.hypot(x, 20.0) if bistatic else x
    rate = 10.0 * (1 + x / rr)
    crossed = (g >= 0.001) & (g <= 0.003)
    lost = (18.0 if bistatic else 36.0) * crossed
    amp = np.sqrt(3.0 * (_C / _FC) ** 2 / ((4 * np.pi) ** 3 * rt**2 * rr**2))
    tau = (rt + rr + rate * (t - g)) / _C
    gain = amp * 10 ** (-lost / 20) * np.exp(-2j * np.pi * _FC * tau)
    return tau, gain, crossed, rate


def _delay(z, lag):
    # Direct sum of the two adjacent samples, with zero extension.
    j = np.arange(len(lag)) - lag
    k = np.floor(j).astype(int)
    frac = j - k
    extended = np.pad(z, 32)
    return extended[32 + k] * (1.0 - frac) + extended[33 + k] * frac


def test_dual_receivers_power_phase_screen_delay_and_continuous_iq(tmp_path):
    p = _project()
    plan = Workspace(tmp_path).prepare(p, "main")
    result = execute(plan, tmp_path, force=True)
    path = tmp_path / "runs" / result["runId"]
    receipt = verify(path, result["sha256"])
    assert receipt["integrity"] == "PASS" and receipt["physicalValidation"] == "unvalidated"
    outputs = result["outputs"]

    def arr(node, port):
        return read_array(path, outputs[node][port])

    z = arr("prefix", "waveform")
    fs = 960000.0
    t = np.arange(81) / 20000
    for mode, node, bistatic in (("mono", "active", False), ("bi", "passive", True)):
        truth = arr(mode, "truth")[:, 0]
        observed = arr(mode, "observed")
        rays = arr(mode, "paths")[:, 0, 0, 0]
        assert outputs[mode]["paths"]["role"] == outputs[mode]["truth"]["role"] == "ground_truth"
        assert outputs[mode]["observed"]["role"] == "observation"
        assert "target_ids" not in outputs[mode]["observed"]["attrs"]
        assert "target_ids" not in outputs[node]["waveform"]["attrs"]
        _, gain, crossed, rate = _geometry(t, bistatic)
        np.testing.assert_allclose(observed[:, 0], np.sqrt(0.1) * gain, rtol=3e-12, atol=0)
        np.testing.assert_allclose(rays[:, 3], -rate * _FC / _C, atol=3e-12)
        np.testing.assert_allclose(rays[:, 2] * _C, truth[:, 0] + truth[:, 1], rtol=5e-16)
        np.testing.assert_array_equal(truth[:, 4], crossed)
        np.testing.assert_array_equal(truth[:, 5], crossed & (not bistatic))
        np.testing.assert_array_equal(truth[:, 6] + truth[:, 7], crossed * (18 if bistatic else 36))
        np.testing.assert_array_equal(truth[:, 8], ~crossed)
        received = arr(node, "waveform")
        delay, iq_gain, *_ = _geometry(np.arange(len(received)) / fs, bistatic)
        expected = iq_gain * _delay(z, delay * fs)
        np.testing.assert_allclose(received, expected, atol=max(abs(expected)) * 2e-12, rtol=0)
    h = _C / (_FC * 4 * np.pi * 20) * np.exp(-2j * np.pi * _FC * 20 / _C)
    ref = arr("direct", "waveform")
    expected = h * _delay(z, np.full(len(ref), 20 * fs / _C))
    np.testing.assert_allclose(ref, expected, rtol=1e-12)
    np.testing.assert_allclose(arr("bi", "observed")[:, 1], np.sqrt(0.1) * h, rtol=1e-12)
    assert not arr("bi", "paths")[:, 1, 0, 0].any()
    assert not arr("bi", "paths")[:, 0, 0, 1].any()


def test_opaque_per_box_two_points_and_direct_mixture():
    p = _project()
    a = _solve(p, opaque=True)
    assert not a["observed"][20:62].any() and a["observed"][19] and a["observed"][62]
    assert not a["paths"][20:62, ..., 4].any()
    base = _solve(p, mode="bistatic", direct="mixed_reference", wall_loss_db=8.0)
    separate = _solve(p, mode="bistatic", direct="reference", wall_loss_db=8.0)
    np.testing.assert_allclose(base["observed"][:, 0], np.sum(separate["observed"], axis=1))
    np.testing.assert_allclose(base["observed"][:, 1], separate["observed"][:, 1])
    np.testing.assert_allclose(base["truth"][20:62, 0, 6], 8.0)
    objects = p.scenes[0].data["objects"]
    objects.append(
        {"id": "second", "transform": {"position": [0, -12, 2]}, "radar": {"rcs_m2": 1.0}}
    )
    both = _solve(p, mode="bistatic", direct="reference", wall_loss_db=8.0)
    del objects[2]["radar"]
    second = _solve(p, mode="bistatic", direct="reference", wall_loss_db=8.0)
    np.testing.assert_allclose(
        both["observed"][:, 0], second["observed"][:, 0] + separate["observed"][:, 0]
    )
    assert both["truth"].shape[1] == 3


def test_moving_endpoints_and_single_frequency_beams():
    p = _project()
    base, listener, target, *_ = p.scenes[0].data["objects"]
    base["motion"] = {"waypoints": [[0.008, 0, 2]]}
    listener["motion"] = {"waypoints": [[0, 20.012, 2]]}
    a = _solve(p, mode="bistatic", direct="reference")
    assert a["truth"][0, 0, 2] == pytest.approx(-8 * _FC / _C)
    assert a["truth"][0, 0, 3] == pytest.approx(-(10 * 16 + 3 * 20) * _FC / (_C * np.hypot(16, 20)))
    assert a["paths"][0, 1, 0, 1, 3] == pytest.approx(-3 * _FC / _C)
    plain = _solve(p)["observed"]
    base["antenna"] = {"array": {"rows": 2, "columns": 2}}
    phased = _solve(p)["observed"]
    np.testing.assert_allclose(phased, 4 * plain)
    np.testing.assert_allclose(
        _solve(p, mode="bistatic")["observed"][:, 0], 2 * a["observed"][:, 0]
    )
    target["transform"]["position"] = [0.20, 0, 2]
    del target["motion"]
    base["antenna"]["array"] = {"rows": 4, "columns": 4}
    with pytest.raises(ValueError, match="far-field"):
        _solve(p)


def test_thermal_noise_and_segment_weather():
    p = _project()
    w = p.scenes[0].data
    w["frequencyGHz"] = 28.0
    dry = _solve(p, mode="bistatic", direct="reference")["observed"]
    w["weather"] = dict(
        enabled=True, polarization_tilt_deg=90.0, rain_rate_mm_h=25.0, liquid_water_density_g_m3=0.2
    )
    wet = _solve(p, mode="bistatic", direct="reference")["observed"]
    db_per_km = 4.08382770960  # Independent pre-refactor horizontal weather regression, 28 GHz
    assert -20 * np.log10(abs(wet[0, 0] / dry[0, 0])) == pytest.approx(
        db_per_km * (16 + np.hypot(16, 20)) / 1000, abs=1.0e-10
    )
    assert -20 * np.log10(abs(wet[0, 1] / dry[0, 1])) == pytest.approx(
        db_per_km * 20 / 1000, abs=1.0e-10
    )
    del w["weather"]
    a = _solve(p, mode="bistatic", direct="reference", noise_bandwidth_hz=10000.0)
    b = _solve(p, mode="bistatic", direct="reference", noise_bandwidth_hz=10000.0)
    np.testing.assert_array_equal(a["observed"], b["observed"])
    z = a["observed"] - dry
    # Statistical calibration without inspecting solver seeds or generated samples.
    variance = 1.380649e-23 * 290 * 10000 * 10**0.7
    assert 0.72 < np.mean(abs(z) ** 2) / variance < 1.28


def test_no_silent_fallback_for_invalid_geometry_clock_or_rf():
    p = _project()
    for params, msg in [
        ({"transmitter": "visual"}, "active radio"),
        ({"mode": "bistatic", "receiver": "rover"}, "active radio"),
        ({"direct": "reference"}, "isolation"),
        ({"noise_bandwidth_hz": 1e6}, "bandwidth"),
        ({"wall_loss_db": 2.0, "opaque": True}, "through loss"),
        ({"frames": 41}, "channel clock"),
    ]:
        with pytest.raises(ValueError, match=msg):
            _solve(p, **params)
    p.experiment().clocks.channel = 0.004
    with pytest.raises(ValueError, match="aliases"):
        _solve(p, frames=2)
    assert _solve(p, frames=2, sampling="snapshots")["observed"].shape == (2, 1)
    p.experiment().clocks.channel = None
    p.scenes[0].data["objects"][0]["antenna"] = {"array": {"rows": 16, "columns": 16}}
    with pytest.raises(ValueError, match="work budget"):
        _solve(p, frames=1_000_001)
