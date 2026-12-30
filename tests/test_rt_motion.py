"""World-frame directions and Doppler for stationary scatterers and moving endpoints."""

from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import c as LIGHT_SPEED

import deeptelecom as dt
from deeptelecom.geometry_check import validate_geometry
from deeptelecom.reports import physics

CONFIGS = Path(__file__).resolve().parents[1] / "configs"
requires_rt = pytest.mark.skipif(find_spec("sionna") is None, reason="install [rt]")


def _two_rays():
    """Analytic direct ray and two reflections off opposite y walls, all at z=1.5."""
    cfg = dt.load_config(CONFIGS / "indoor.yaml")
    cfg.propagation.specular = True
    cfg.solver.max_depth = 2
    cfg.transmitters[0].velocity_m_s = [3, 4, 0.5]
    cfg.receivers[0].velocity_m_s = [-1, 2, 0.25]
    alpha = np.arctan(2.0)
    fc = cfg.radio.frequency_hz
    shape = (1, 1, 2)
    length = 2.5 * np.sqrt(5)
    data = {
        "tx_m": np.array([[0.0, 0.0, 1.5]]),
        "rx_m": np.array([[10.0, 0.0, 1.5]]),
        "frequency_hz": np.array(fc),
        "time_s": np.zeros(1),
        "valid": np.ones(shape, bool),
        "interactions": np.array([[0, 1], [0, 1]], dtype=np.uint32).reshape(2, *shape),
        "vertices": np.zeros((2, *shape, 3), dtype=np.float32),
        "lengths_m": np.array([[10.0, 0.0, 0.0], [length, 2 * length, length]]).reshape(*shape, 3),
        "elevations_deg": np.zeros((*shape, 3)),
        "theta_t": np.full(shape, np.pi / 2, dtype=np.float32),
        "theta_r": np.full(shape, np.pi / 2, dtype=np.float32),
        "phi_t": np.array([0.0, alpha], dtype=np.float32).reshape(shape),
        "phi_r": np.array([-np.pi, alpha - np.pi], dtype=np.float32).reshape(shape),
        "doppler": (np.array([4.0, 8 / np.sqrt(5)]) * fc / LIGHT_SPEED)
        .astype(np.float32)
        .reshape(shape),
    }
    data["vertices"][:, 0, 0, 1] = [[2.5, 5.0, 1.5], [7.5, -5.0, 1.5]]
    return cfg, data


@pytest.mark.parametrize("key", ["theta_t", "theta_r", "phi_t", "phi_r", "doppler"])
def test_motion_contract_rejects_corruption(key):
    cfg, d = _two_rays()
    validate_geometry(cfg, d)
    altered = d[key].copy()
    altered[0, 0, 1] += 0.1
    for x in (altered, d[key].reshape(-1), d[key].astype(int), d[key] * np.nan):
        with pytest.raises(ValueError, match=key):
            validate_geometry(cfg, d | {key: x})
    with pytest.raises(ValueError, match=key):
        validate_geometry(cfg, {k: v for k, v in d.items() if k != key})


def test_rounding_branch_cut_and_velocity_cancellation():
    cfg, d = _two_rays()
    # +pi and -pi describe the same arrival direction. A few float32 ulps may differ by device.
    d["phi_r"][0, 0, 0] = np.pi
    for key in ("theta_t", "theta_r", "phi_t", "phi_r", "doppler"):
        d[key][0, 0, 1] += 4 * np.spacing(d[key][0, 0, 1])
    validate_geometry(cfg, d)
    cfg.transmitters[0].velocity_m_s = cfg.receivers[0].velocity_m_s = [25.0, 10.0, 0.0]
    with pytest.raises(ValueError, match="doppler"):
        validate_geometry(cfg, d)
    d["doppler"].fill(2e-5)
    validate_geometry(cfg, d)
    d["doppler"].fill(1.0)
    with pytest.raises(ValueError, match="doppler"):
        validate_geometry(cfg, d)
    d["doppler"].fill(0.0)
    d["phi_t"][0, 0, 1] += 2 * np.pi
    with pytest.raises(ValueError, match="phi_t"):
        validate_geometry(cfg, d)


@pytest.mark.rt
@requires_rt
@pytest.mark.parametrize("name", ["indoor", "blocked", "rt_layout", "reflector", "city"])
def test_real_moving_endpoints(name):
    cfg = dt.load_config(CONFIGS / f"{name}.yaml")
    cfg.solver.device = "cpu"
    for i, node in enumerate([*cfg.transmitters, *cfg.receivers]):
        node.velocity_m_s = [0.8 + i, 17.4 - i * 3, 0.2 - 2 * i]
        node.orientation_rad = [i * 0.4, -0.1, 0.2]
    d = dt.generate(cfg).data
    mask = d["valid"]
    if name == "blocked":
        assert mask.shape == (1, 1, 0)
        with pytest.raises(ValueError, match="doppler"):
            physics(cfg, d | {"doppler": np.empty((0,))})
        return
    assert mask.any()
    if name == "rt_layout":
        assert mask.shape[:2] == (2, 2) and not mask.all()
    if name in ("reflector", "city"):
        assert np.any(d["interactions"][:, mask])
    if name == "indoor":
        # Both positions lie on +X. Transverse velocity does not affect this ray.
        np.testing.assert_allclose(
            d["doppler"][mask], -cfg.radio.frequency_hz / LIGHT_SPEED, rtol=2e-6
        )
    # Compare Doppler with an independent central difference of total geometric path length.
    r, t, p = np.nonzero(mask)
    for ri, ti, pi in zip(r, t, p, strict=True):
        tx, rx = cfg.transmitters[ti], cfg.receivers[ri]
        hits = d["interactions"][:, ri, ti, pi] != 0
        bounces = d["vertices"][hits, ri, ti, pi]

        def distance(time, tx=tx, rx=rx, bounces=bounces):
            a = np.array(tx.position_m) + time * np.array(tx.velocity_m_s)
            b = np.array(rx.position_m) + time * np.array(rx.velocity_m_s)
            points = np.vstack([a, bounces, b])
            return np.linalg.norm(np.diff(points, axis=0), axis=1).sum()

        h = 1e-5
        fd = (distance(-h) - distance(h)) / (2 * h) * cfg.radio.frequency_hz / LIGHT_SPEED
        assert d["doppler"][ri, ti, pi] == pytest.approx(fd, abs=0.01, rel=1e-5)
    corrupted = d["doppler"].copy()
    corrupted[mask] += 1
    with pytest.raises(ValueError, match="doppler"):
        physics(cfg, d | {"doppler": corrupted})


@pytest.mark.rt
@requires_rt
def test_near_vertical_arrival():
    cfg = dt.load_config(CONFIGS / "indoor.yaml")
    cfg.solver.device = "cpu"
    cfg.scene.id = "outdoor"
    cfg.receivers[0].position_m = [0, 0, 2.5]
    cfg.receivers.append(dt.Receiver(name="above", position_m=[1e-7, 1e-7, 5]))
    cfg.receivers.append(dt.Receiver(name="below", position_m=[0, 0, 0.2]))
    cfg.transmitters[0].velocity_m_s = [0, 0, 2]
    d = dt.generate(cfg).data
    assert d["valid"].sum() == 3
    np.testing.assert_allclose(
        d["doppler"].ravel(),
        np.array([2.0, 2.0, -2.0]) * cfg.radio.frequency_hz / LIGHT_SPEED,
        rtol=2e-6,
    )
    bad = d["phi_r"].copy()
    bad[0, 0, 0] = 1
    with pytest.raises(ValueError, match="phi_r"):
        physics(cfg, d | {"phi_r": bad})
