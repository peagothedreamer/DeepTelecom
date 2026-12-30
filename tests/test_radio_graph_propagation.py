"""Scalar analytic controls, independent distribution tests and optional CPU RT checks."""

from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import nakagami, rayleigh, rice
from test_radio_graph import RADIO, node

from deeptelecom.experiments import Experiment, Project, compile_graph, query, run, verify
from deeptelecom.experiments.radio import fading, rt


def test_weather_baseline_per_mechanism_and_total_field(tmp_path):
    data = Path(__file__).parents[1] / "examples" / "radio_weather.json"
    result = run(Project.load(data.read_bytes()).experiment(), tmp_path, force=True)
    folder = tmp_path / "runs" / result["runId"]
    verify(folder, result["sha256"])
    losses = query(folder, "weather", "loss")["values"]
    # Pre-refactor SDK baseline at 28 GHz, one km, vertical polarisation.
    np.testing.assert_allclose(
        losses, [0.10084599092045805, 3.89107568178562, 0.09190603689515561], rtol=1.0e-12
    )
    dry, wet = [query(folder, k, "metrics")["values"][0] for k in ("dry", "wet")]
    assert 10 * np.log10(dry / wet) == pytest.approx(sum(losses), abs=1.0e-12)
    assert dry == pytest.approx((299792458.0 / (4 * np.pi * 28e9 * 1000)) ** 2, rel=1.0e-12, abs=0)


def test_two_ray_complex_ground_and_atmospheric_phase():
    c = 299792458.0
    fc = 14e9
    d, tx, rx = 26.0, 8.0, 2.0
    p = dict(fc=fc, distance_m=d, tx_height_m=tx, rx_height_m=rx, kernel="sinc", half_width=8)
    r = np.hypot(d, [tx - rx, tx + rx])
    a = c / (4 * np.pi * fc * r) * np.exp(-2j * np.pi * fc * r / c)
    simple = node("channel.two_ray", **p, gamma_real=-0.2, gamma_imag=0.4).cir
    np.testing.assert_allclose(simple.data.sum(axis=1), a * [1.0, -0.2 + 0.4j], rtol=1.0e-10)
    material = dict(
        id="ground",
        name="Synthetic ground",
        source="Assumption",
        assumption="Test only",
        thicknessM=0.2,
        points=[dict(frequencyGHz=14.0, epsilonR=4.0, conductivitySm=0.01, roughnessMm=2.0)],
    )
    result = node("channel.two_ray", **p, surface=material).cir
    q = (tx + rx) / r[1]
    eps = 4.0 - 1j * 0.01 / (2 * np.pi * fc * 8.8541878128e-12)
    b = np.sqrt(eps - 1 + q * q)
    gamma = (q - b) / (q + b) * np.exp(-8 * (np.pi * 0.002 * q * fc / c) ** 2)
    np.testing.assert_allclose(result.data.sum(axis=1), a * [1.0, gamma], rtol=1.0e-10)
    wet = node(
        "channel.weather", {"cir": result}, rain_rate_mm_h=25.0, liquid_water_density_g_m3=0.3
    )
    factor = 10 ** (-wet.loss.data.sum(axis=1) / 20)
    np.testing.assert_allclose(wet.cir.data.sum(axis=1), a * [1.0, gamma] * factor, rtol=1.0e-10)
    np.testing.assert_allclose(
        wet.loss.data[:, 0] / r, np.full(2, wet.loss.data[0, 0] / r[0]), rtol=1.0e-12
    )
    with pytest.raises(ValueError, match="already"):
        node("channel.weather", {"cir": wet.cir})
    with pytest.raises(ValueError, match="segments"):
        node("channel.weather", {"cir": node("channel.taps").cir})
    with pytest.raises(ValueError, match="passive"):
        node("channel.two_ray", **p, gamma_real=1.0, gamma_imag=0.1)
    with pytest.raises(ValueError, match="combine"):
        node("channel.two_ray", **p, surface=material, gamma_real=1.0)
    with pytest.raises(ValueError, match="horizontal"):
        node("channel.weather", {"cir": result}, polarization_tilt_deg=90.0, rain_rate_mm_h=1.0)


@pytest.mark.parametrize(
    "law,model",
    [
        ("rayleigh", rayleigh(scale=1 / np.sqrt(2))),
        ("rician", rice(np.sqrt(2 * 10**0.6), scale=1 / np.sqrt(2 * (1 + 10**0.6)))),
        ("nakagami", nakagami(2.0)),
    ],
)
def test_fading_against_distribution_quantiles(law, model):
    values = fading.factors(fading.Fading(law=law), np.random.default_rng(738102), 131072)
    assert np.mean(abs(values) ** 2) == pytest.approx(1.0, abs=0.01)
    for q in (0.01, 0.1, 0.5, 0.9, 0.99):
        assert np.mean(abs(values) < model.ppf(q)) == pytest.approx(q, abs=0.004)
    src = node("channel.friis").cir
    output = node("channel.fading", {"cir": src}, law=law)
    np.testing.assert_array_equal(output.cir.data, src.data * output.factors.data)
    with pytest.raises(ValueError, match="already"):
        node("channel.fading", {"cir": output.cir}, law=law)


@pytest.mark.parametrize(
    "scenario,base,los,nlos,siglos,signlos",
    [
        ("UMi", 10.0, 32.4 + 21 * 2, 35.3 * 2 + 22.4, 4.0, 7.82),
        ("UMa", 25.0, 28.0 + 22 * 2, 13.54 + 39.08 * 2, 4.0, 6.0),
        ("InH", 3.0, 32.4 + 17.3 * 2, 17.30 + 38.3 * 2, 3.0, 8.03),
    ],
)
def test_standard_pathloss_at_100_metres(scenario, base, los, nlos, siglos, signlos):
    f = 2.0
    d = np.sqrt(100**2 - (base - 1.5) ** 2)
    for is_los in (False, True):
        ref = (
            los + 20 * np.log10(f)
            if is_los
            else nlos + {"UMi": 21.3, "UMa": 20.0, "InH": 24.9}[scenario] * np.log10(f)
        )
        out = node("channel.3gpp", scenario=scenario, fc=f * 1e9, distance_m=d, los=is_los)
        np.testing.assert_allclose(
            out.loss.data, [ref, siglos if is_los else signlos, 0.0, ref], atol=1.0e-12
        )
        assert -20 * np.log10(abs(out.cir.data.sum())) == pytest.approx(ref, abs=1.0e-11)
        shadow = node(
            "channel.3gpp", scenario=scenario, fc=f * 1e9, distance_m=d, los=is_los, shadow=True
        )
        assert shadow.loss.data[3] == pytest.approx(ref + shadow.loss.data[2])


def test_rural_and_far_side_breakpoints_and_domain():
    for scenario, base, offset, correction in (("UMi", 10.0, 32.4, 9.5), ("UMa", 25.0, 28.0, 9.0)):
        bp = 4 * (base - 1.0) * 0.5 / 0.3
        d = np.hypot(1000.0, base - 1.5)
        ref = offset + 40 * np.log10(d) - correction * np.log10(bp**2 + (base - 1.5) ** 2)
        assert node("channel.3gpp", scenario=scenario, fc=1.0e9, distance_m=1000.0).loss.data[
            0
        ] == pytest.approx(ref)
    b, u, h, w = 35.0, 1.5, 5.0, 20.0
    bp = 2 * np.pi * b * u / 0.3
    d = np.hypot(4000.0, b - u)
    direct = (
        20 * np.log10(40 * np.pi * bp / 3)
        + 0.03 * h**1.72 * np.log10(bp)
        - 0.044 * h**1.72
        + 0.002 * bp * np.log10(h)
        + 40 * np.log10(d / bp)
    )
    indirect = (
        161.04
        - 7.1 * np.log10(w)
        + 7.5 * np.log10(h)
        - (24.37 - 3.7 * (h / b) ** 2) * np.log10(b)
        + (43.42 - 3.1 * np.log10(b)) * np.log10(d / 1000)
        + 4.97
        - 3.2 * np.log10(11.75 * u) ** 2
    )
    for is_los in (False, True):
        out = node("channel.3gpp", scenario="RMa", fc=1e9, distance_m=4000.0, los=is_los)
        assert out.loss.data[0] == pytest.approx(direct if is_los else indirect)
        assert out.loss.data[1] == (6.0 if is_los else 8.0)
    for kwargs in (
        dict(scenario="InH", distance_m=150.0),
        dict(scenario="UMa", ut_height_m=14.0),
        dict(scenario="RMa", fc=30e9),
        dict(scenario="RMa", distance_m=5001.0, los=False),
        dict(fc=500e6),
        dict(distance_m=9.0),
    ):
        with pytest.raises(ValueError):
            node("channel.3gpp", **kwargs)


def test_array_field_orientation_unit_power_and_workspace():
    data = node("array.response", columns=8, az_start_deg=-90.0, az_stop_deg=90.0, az_count=181)
    steered = node("array.steer", {"pattern": data.pattern}, azimuth_deg=30.0)
    assert np.argmax(abs(steered.beam.data)) == 120
    assert abs(steered.beam.data[0, 120]) ** 2 == pytest.approx(8.0)
    assert abs(steered.beam.data[0, 90]) < 1.0e-14
    assert np.linalg.norm(steered.weights.data) == pytest.approx(1.0)
    # At half-wave spacing the phase step at 30 degrees equals a quarter cycle.
    np.testing.assert_allclose(
        np.diff(np.unwrap(np.angle(steered.weights.data))), -np.pi / 2, atol=1.0e-12
    )
    rotated = node(
        "array.response",
        rows=2,
        columns=2,
        pattern="tr38901",
        orientation_rad=[np.pi / 2, 0.0, 0.0],
    )
    field = np.abs(rotated.pattern.data[0, :, 0])
    assert np.argmax(field) == 270 and 20 * np.log10(field.max()) == pytest.approx(8.0)
    e = Experiment().add("sweep", "array.response", rows=16, columns=16, az_count=1000000)
    with pytest.raises(ValueError, match="budget"):
        compile_graph(e)


@pytest.mark.rt
def test_sionna_beam_pair_matches_closed_form_array_gain():
    if find_spec("sionna") is None or find_spec("drjit") is None:
        pytest.skip("CPU RT dependencies unavailable")
    p = rt.RT()
    p.config.antenna.columns = 4
    p.config.antenna.rows = 2
    p.config.receivers[0].position_m = [8.0, 2.0, 3.0]
    RADIO["channel.sionna"].preflight(p)
    h = node("channel.sionna", **p.model_dump()).matrix
    ref = node("channel.link", {"matrix": h}).cir
    pattern = node("array.response", columns=4, rows=2).pattern
    aim = np.rad2deg(np.arctan2(4, 8))
    el = np.rad2deg(np.arctan2(1, np.hypot(8, 4)))
    tx = node("array.steer", {"pattern": pattern}, azimuth_deg=aim, elevation_deg=el).weights
    rx = node("array.steer", {"pattern": pattern}, azimuth_deg=aim - 180, elevation_deg=-el).weights
    gain = node("channel.beamform", {"matrix": h, "rx": rx, "tx": tx}).cir
    assert abs(gain.data.sum() / ref.data.sum()) ** 2 == pytest.approx(64.0, rel=1.0e-5)
    wrong = node("array.response", columns=8).pattern
    weights = node("array.steer", {"pattern": wrong}).weights
    with pytest.raises(ValueError, match="orientation"):
        node("channel.beamform", {"matrix": h, "rx": rx, "tx": weights})


@pytest.mark.parametrize(
    "scenario,d,expected",
    [
        ("UMi", 18.0, {"outdoor": 1.0}),
        ("UMi", 36.0, {"outdoor": 0.5 * (1 + np.exp(-1))}),
        ("UMa", 63.0, {"outdoor": (2 + 5 * np.exp(-1)) / 7}),
        ("RMa", 1010.0, {"outdoor": np.exp(-1)}),
        ("InH", 1.2, {"mixed": 1.0, "open": 1.0}),
        ("InH", 5.0, {"mixed": np.exp(-3.8 / 4.7), "open": 1.0}),
        ("InH", 6.5, {"mixed": 0.32, "open": np.exp(-1.5 / 70.8)}),
        ("InH", 49.0, {"mixed": 0.32 * np.exp(-42.5 / 32.6), "open": np.exp(-44 / 70.8)}),
        ("InH", 80.0, {"mixed": 0.32 * np.exp(-73.5 / 32.6), "open": 0.54 * np.exp(-31 / 211.7)}),
    ],
)
def test_tr38901_los_prior_keeps_explicit_condition(scenario, d, expected):
    for los in (True, False):
        loss = node("channel.3gpp", scenario=scenario, distance_m=d, los=los).loss
        assert loss.spec.attrs["los_probability"] == pytest.approx(expected, abs=1e-12)
        assert loss.spec.attrs["los"] is los


def test_elevated_uma_effective_height_breakpoint_and_shadow_stream():
    from deeptelecom.experiments.radio.pathloss import PathLoss, _effective_height

    p = dict(scenario="UMa", ut_height_m=22.5, distance_m=450.0, fc=1e9)
    c = (9.5 / 10) ** 1.5 * 1.25 * 4.5**3 * np.exp(-3.0)
    prob_low = 1 / (1 + c)
    beta = (18 / 450 + (1 - 18 / 450) * np.exp(-450 / 63)) * (1 + c)
    heights = np.array(
        [_effective_height(PathLoss(**p, uma_environment_seed=i)) for i in range(4096)]
    )
    values, counts = np.unique(heights, return_counts=True)
    np.testing.assert_array_equal(values, [1, 12, 15, 18, 21])
    np.testing.assert_allclose(
        counts / len(heights), [prob_low] + [(1 - prob_low) / 4] * 4, rtol=0, atol=0.022
    )
    shadow = []
    for he in values:
        seed = int(np.flatnonzero(heights == he)[0])
        out = node("channel.3gpp", **p, uma_environment_seed=seed, shadow=True)
        assert out.loss.spec.attrs["effective_height_m"] == he
        assert out.loss.spec.attrs["los_probability"]["outdoor"] == pytest.approx(beta)
        d = np.hypot(450, 2.5)
        bp = 4 * (25 - he) * (22.5 - he) / 0.3
        expected = (
            28 + 22 * np.log10(d)
            if 450 <= bp
            else 28 + 40 * np.log10(d) - 9 * np.log10(bp * bp + 2.5**2)
        )
        assert out.loss.data[0] == pytest.approx(expected)
        shadow.append(out.loss.data[2])
    assert len(set(shadow)) == 1
    for bad in (
        dict(scenario="RMa", uma_environment_seed=4),
        dict(scenario="UMa", ut_height_m=13.2, uma_environment_seed=4),
        dict(scenario="UMa", ut_height_m=16.5),
    ):
        with pytest.raises(ValueError):
            node("channel.3gpp", **bad)
