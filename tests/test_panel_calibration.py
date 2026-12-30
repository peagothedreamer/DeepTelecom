from itertools import product
from pathlib import Path

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.ris_calibration import read_observations
from deeptelecom.ris_optimize import optimal_states, state_values

ROOT = Path(__file__).resolve().parents[1]


def config(name="ris_calibration"):
    return dt.load_config(ROOT / f"configs/{name}.yaml")


@pytest.mark.parametrize("k", [2, 3, 4, 7])
@pytest.mark.parametrize("direct", [0j, 1.5 + 0.7j])
def test_optimizer_against_enumeration(k, direct):
    rng = np.random.default_rng(21)
    for table in (
        np.exp(2j * np.pi * np.arange(k) / k),
        np.linspace(-0.95, 0.8, k),
        rng.uniform(0, 1, k) * np.exp(1j * rng.uniform(-2, 2, k)),
    ):
        links = rng.normal(size=4) + 1j * rng.normal(size=4)
        powers = [abs(direct + links @ np.array(cmd)) ** 2 for cmd in product(table, repeat=4)]
        idx = optimal_states(direct, links, table)
        assert abs(direct + links @ table[idx]) ** 2 == pytest.approx(max(powers), rel=1e-11)


@pytest.mark.parametrize("bits", [0, 1, 3])
def test_offsets_and_command_recovery(bits):
    c = config()
    c.ris.rows = 2
    c.ris.columns = 3
    c.ris.bits = bits
    rng = np.random.default_rng(123)
    amp = rng.uniform(0.45, 0.8, (2, 3))
    phi = rng.uniform(-np.pi, np.pi, (2, 3))
    channels = dt.generate(c).data
    z = channels["h_br"][0] * channels["h_ru"][0] * c.ris.amplitude
    plan = dt.ris_probe(c)
    q = state_values(c) if bits else np.array([1, -1])
    field = z * amp.ravel() * np.exp(1j * phi.ravel())
    capture = np.array(
        [0.001j + field @ q[dt.pilot_states(plan, i).ravel()] for i in range(plan["order"])]
    )
    model = dt.fit_panel(c, capture, source="synthetic_test")
    np.testing.assert_allclose(model.phase_error_rad, phi, atol=1e-10)
    np.testing.assert_allclose(model.amplitude_scale, amp, atol=1e-10)
    measured = dt.generate(model.apply(c)).data
    assert (
        abs(measured["cfr"][0])
        >= abs(dt.generate(model.apply(c, compensate=False)).data["cfr"][0]) - 1e-14
    )
    if bits == 0:
        assert abs(measured["cfr"][0]) == pytest.approx(abs(field).sum())
    c.ris.device_id = "different"
    with pytest.raises(ValueError, match="wrong panel"):
        model.apply(c)


def test_probe_shape_and_phase_states(tmp_path):
    c = config()
    with pytest.raises(ValueError):
        dt.fit_panel(c, np.ones(128), source="complex_measurement")
    with pytest.raises(ValueError):
        dt.fit_panel(c, np.ones(64, complex), source="complex_measurement")
    with pytest.raises(ValueError):
        dt.fit_panel(c, np.full(128, np.nan + 0j), source="complex_measurement")
    bad = tmp_path / "unsorted.csv"
    bad.write_text("k,real,imag\n2,1,1\n")
    with pytest.raises(ValueError):
        read_observations(bad, c)
    c.ris.response_table = dt.ResponseTable(
        source="no contrast", frequencies_hz=[3.5e9], amplitude=[[0.9, 0.9]], phase_rad=[[1, 1]]
    )
    with pytest.raises(ValueError, match="contrast"):
        dt.ris_probe(c)


def test_opaque_screen_and_cut():
    c = config("ris_blocked")
    d = dt.generate(c).data
    assert not d["visible_direct"].any()
    assert d["visible_br"].all() and d["visible_ru"].all()
    assert abs(d["cfr"][4]) > 0
    c.scene.surfaces[0].corners_m[1][1] = 3.3
    with pytest.raises(ValueError, match="aperture"):
        dt.validate(c)


def test_partial_shadow_and_grazing():
    from deeptelecom.ris_visibility import visible

    c = config("ris_blocked")
    assert not visible(c.scene, np.array([5.0, -2.0, 1.0]), np.array([5.0, 2.0, 1.0]))
    c.scene.surfaces[0].corners_m = [[2.5, 0.0, 0.0], [2.5, 1.5, 4.0]]
    d = dt.generate(c).data
    count = d["visible_br"].sum()
    assert 0 < count < c.ris.rows * c.ris.columns
    assert np.all(d["all_h_br"][0, 0, :, ~d["visible_br"][0, 0]] == 0)
    with pytest.raises(ValueError, match="unobservable"):
        dt.fit_panel(c, np.ones(dt.ris_probe(c)["order"], complex), source="synthetic_test")


def test_track_matches_static_port_response_and_no_implicit_direct():
    c = config("ris_flight")
    rng = np.random.default_rng(110)
    track = dt.PanelTrack(
        np.arange(3) / 50,
        np.array([[0.0, 0.0, 2.0], [0.0, 0.1, 2.0], [0.2, 0.1, 2.1]]),
        rng.normal(0, 0.05, (3, 3)),
        rng.integers(0, 2, (3, 12, 10)),
    )
    result = dt.flight_channel(c, track)
    expected = [dt.generate(track.snapshot(c, i)).data["cfr"][0] for i in range(3)]
    np.testing.assert_allclose(result, expected, atol=1e-14)
    c.propagation.los = True
    with pytest.raises(ValueError, match="gated"):
        dt.flight_channel(c, track)
