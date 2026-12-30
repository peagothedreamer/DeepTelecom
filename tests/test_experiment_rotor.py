import json
from dataclasses import replace

import numpy as np
import pytest

from deeptelecom.experiments import Context, Project, builtin_registry
from scripts.verify_rotor import SOURCE, rain_reference, single_tip_rate


def nodes():
    r = builtin_registry()
    return r.resolve("uav.sionna"), r.resolve("uav.echo")


def settings():
    return Project.load(SOURCE.read_bytes()).experiment().node("flight").params


def test_project_contract_and_windows_probe_budget():
    source, echo = nodes()
    assert source.kind not in builtin_registry(web=True).nodes
    assert not source.cacheable and source.preflight is not None
    outputs = source.infer(source.parameters(**settings()), {})
    assert outputs["xyz"].shape == (512, 25, 3)
    assert outputs["one_way"].attrs["batches"] == 256
    assert all(s.role == "ground_truth" for s in outputs.values())
    spec = echo.infer(echo.parameters(), outputs)
    assert spec["iq"].shape == (512,) and spec["iq"].fs == 5120
    assert spec["stft"].shape == (512, 39)
    assert spec["stft"].attrs["first_available_s"] == 47 / 5120
    assert spec["stft"].attrs["first_frequency_hz"] == -2560
    assert "rotor_rpm" not in json.dumps(spec["iq"].metadata())
    with pytest.raises(ValueError, match="point index"):
        echo.infer(echo.parameters(point_index=25), outputs)
    changed = replace(outputs["weight"], attrs={"layout": "other"})
    with pytest.raises(ValueError, match="layout"):
        echo.infer(echo.parameters(), outputs | {"weight": changed})


@pytest.mark.parametrize(
    "update,reason",
    [
        ({"sample_rate_hz": 4000}, "Nyquist"),
        ({"group_frames": 1}, "budget"),
        ({"station_m": [500, 90, 50]}, "clearance"),
        ({"rotor_rpm": 30000}, "Nyquist"),
    ],
)
def test_impossible_requests_are_blocked_before_rt(update, reason):
    source, _ = nodes()
    with pytest.raises(ValueError, match=reason):
        source.infer(source.parameters(**(settings() | update)), {})


def test_reciprocal_field_uses_complex_square_and_periodic_hann():
    source, echo = nodes()
    inputs = source.infer(source.parameters(**settings()), {})
    # A unit field rotating by one FFT bin per 512 samples should return at bin two.
    field = np.zeros((512, 25), complex)
    field[:, 0] = np.exp(2j * np.pi * np.arange(512) / 512)
    field[:, 3] = 1j
    weights = np.ones(25)
    weights[3] = 0.2
    values = dict(one_way=field, weight=weights)
    for point in (None, 0, 3):
        p = echo.parameters(point_index=point)
        ctx = Context(1, np.random.default_rng(1), inputs, echo.infer(p, inputs), lambda: None)
        result = echo.compute(p, values, ctx)
        rotating = np.exp(4j * np.pi * np.arange(512) / 512)
        expected = {None: rotating - 0.2, 0: rotating, 3: np.full(512, -0.2)}[point]
        np.testing.assert_allclose(result["iq"], expected, atol=1e-14)
        if point == 0:
            np.testing.assert_allclose(result["stft"][258], rotating[::12][:39], atol=1e-14)


def test_tip_estimator_rejects_constant_signal_and_uses_only_the_return():
    t = np.arange(512) / 5120
    x = np.exp(1j * (16 * np.cos(2 * np.pi * 23 * t) + 137 * t))
    assert single_tip_rate(x, 5120)["hz"] == pytest.approx(23, abs=0.1)
    with pytest.raises(ValueError, match="unambiguous"):
        single_tip_rate(np.zeros_like(x), 5120)


def test_weather_consumes_only_unattenuated_rays_and_preserves_phase():
    source, _ = nodes()
    raw = source.infer(source.parameters(**settings()), {})["paths"]
    weather = builtin_registry().resolve("uav.weather")
    args = dict(elevation_mode="auto", rain_rate_mm_h=25, gas_enabled=False, fog_enabled=False)
    p = weather.parameters(**args)
    for key, value in (("weather_applied", True), ("path", "reflected")):
        with pytest.raises(ValueError, match="raw direct"):
            weather.infer(p, {"paths": replace(raw, attrs=raw.attrs | {key: value})})
    with pytest.raises(ValueError, match="vertical"):
        weather.infer(weather.parameters(**args, polarization_tilt_deg=0), {"paths": raw})
    rays = np.zeros(raw.shape)
    rays[:] = [0.4, -0.7, 500, 30]
    spec = weather.infer(p, {"paths": raw})
    ctx = Context(1, np.random.default_rng(1), {"paths": raw}, spec, lambda: None)
    r = weather.compute(p, {"paths": rays}, ctx)
    np.testing.assert_allclose(r["loss"], rain_reference(500, 250, 25), atol=0.002)
    np.testing.assert_allclose(
        (r["one_way"] / (0.4 - 0.7j)) ** 2, 10 ** (-r["loss"] / 10), atol=1e-14
    )
    assert spec["one_way"].attrs["weather_applied"]
