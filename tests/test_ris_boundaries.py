from pathlib import Path

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.layout import intersections
from deeptelecom.mobility import _compare

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    return dt.load_config(ROOT / f"configs/{name}.yaml")


@pytest.mark.parametrize("bits,phase", [(1, 8.5 * np.pi), (3, -np.pi / 8)])
def test_quantized_half_state(bits, phase):
    c = load("ris")
    c.ris.rows, c.ris.columns = 1, 2
    c.ris.mode = "fixed"
    c.ris.bits = bits
    c.ris.phase_rad = [[0.0, float(phase)]]
    c.ris.phase_error_rad = [[0.03, -0.2]]
    c.propagation.los = False
    direct = dt.RISBackend().solve(c)
    frozen = dt.RISBackend().solve(dt.freeze_ris(c))
    np.testing.assert_array_equal(direct["state_index"], frozen["state_index"])
    np.testing.assert_allclose(direct["cfr"], frozen["cfr"], rtol=1e-12, atol=0)
    fine = dt.RISBackend().solve(dt.refine_ris(c))
    np.testing.assert_array_equal(fine["state_index"][::2, ::2], direct["state_index"])


def test_fixed_table():
    c = load("ris_table")
    c.ris.mode = "fixed"
    c.ris.state_index = None
    c.ris.phase_rad = [[0.0, 1.0, 2.0], [3.0, 4.0, 5.0]]
    frames, _ = dt.snapshots(c, dt.MobilityPlan(frames=2, rate_hz=2.0))
    assert frames[0].ris.phase_rad is None
    assert frames[0].ris.mode == "states"
    np.testing.assert_allclose(dt.generate(frames[0]).data["cfr"], dt.generate(c).data["cfr"])


def test_calibration_independent():
    c = load("ris_calibration")
    n = dt.ris_probe(c)["order"]
    rng = np.random.default_rng(8)
    profile = dt.fit_panel(
        c, 1e-8 * (rng.normal(size=n) + 1j * rng.normal(size=n)), source="synthetic_test"
    )
    before = profile.model_dump()
    q = profile.apply(c, compensate=False)
    q.ris.amplitude_scale[0][0] = 0.456
    q.ris.phase_error_rad[0][0] = 0.22
    assert profile.model_dump() == before


def test_time_and_dtype(tmp_path):
    c = load("ris_flight")
    track = dt.PanelTrack(
        np.array([3, 2, 1], np.uint64),
        np.array([[0, 0, 2]] * 3),
        np.zeros((3, 3)),
        np.ones((3, 12, 10)),
    )
    with pytest.raises(ValueError, match="timestamps"):
        track.check(c)
    track.time_s = np.array(2.0)
    with pytest.raises(ValueError):
        track.check(c)
    a = tmp_path / "a.npz"
    np.savez(a, t=np.array([1.0, 2.0]))
    with pytest.raises(ValueError):
        _compare(a, {"t": np.array([1, 2])})


def test_coplanar_ray():
    c = load("indoor")
    c.scene.surfaces = [dt.Surface(name="plane", corners_m=[[0, 0, 0], [0, 2, 3]])]
    a, b = [0, -1, 1], [0, 3, 1]
    c.transmitters[0].position_m = a
    c.receivers[0].position_m = b
    assert intersections(c.scene, a, b) == {"plane": "slab"}
    assert not intersections(c.scene, a, [0, -0.5, 1])
    with pytest.raises(ValueError, match="coplanar"):
        dt.validate(c)


def test_outdoor_float32():
    c = load("outdoor")
    c.transmitters[0].position_m = [90000.0, 0.0, 1.5]
    c.receivers[0].position_m = [90000.002, 0.0, 1.5]
    with pytest.raises(ValueError, match="float32"):
        dt.validate(c)


def test_null_with_background_and_unsupported_training():
    c = load("ris_flight")
    args = (np.array([1e-4, 1e-5, 1e-6]), np.arange(3), [-80.0, -90.0, -92.0], ["a"] * 3)
    options = dict(nominal_gain_db=0.0, source_id="simulation", background=True)
    fitted = dt.fit_link(c, *args, **options)
    assert fitted.correct(np.zeros(1, complex), [0]).item() == pytest.approx(fitted.background_db)
    c.propagation.los = True
    with pytest.raises(ValueError, match="time-gated"):
        dt.fit_link(c, *args, **options)
    with pytest.raises(ValueError, match="time-gated"):
        dt.fit_link(load("indoor"), *args, **options)
