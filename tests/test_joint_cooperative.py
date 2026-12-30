"""Expand independent link and aperture equations without calling propagation helpers."""

import itertools

import numpy as np
import pytest

import deeptelecom as dt

C = 299792458.0


def two_sites():
    c = dt.joint_preset()
    c.link.transmitters.append(
        dt.Transmitter(name="BS2", position_m=[70.0, -20.0, 4.0], power_dbm=24.0)
    )
    c.uav.blade_weight = 0.0
    c.uav.body_weight = 1.0
    c.point_rcs_m2 = {"quad": 0.03}
    c.link.ris.rows = c.link.ris.columns = 2
    c.link.ris.spacing_m = 0.04
    c.multistatic = True
    c.symbols_per_frame = 8
    c.pilots = 2
    return c


def through(x, y, p, hz, phi, side=0.04):
    a, b = x - p, y - p
    d, e = np.linalg.norm(a, axis=-1), np.linalg.norm(b, axis=-1)
    area = side**2 * np.sqrt(a[..., 1] * b[..., 1] / (d * e))
    via = area / (4 * np.pi * d * e) * np.exp(-2j * np.pi * hz * (d + e) / C)
    distance = np.linalg.norm(x - y)
    return (via * phi).sum() + C / (4 * np.pi * hz * distance) * np.exp(
        -2j * np.pi * hz * distance / C
    )


@pytest.mark.parametrize("panel", [False, True])
def test_two_site_full_path_expansion(tmp_path, panel):
    c = two_sites()
    c.radar_panel = panel
    dst = tmp_path / "two"
    dt.generate_joint(c, dst)
    d = dt.load_joint_data(dst)
    y = d["multistatic_echo"][0]
    np.testing.assert_allclose(y[0, 1], y[1, 0], rtol=1e-12, atol=1e-22)
    np.testing.assert_allclose(y[[0, 1], [0, 1]], d["echo"][0], rtol=1e-12, atol=1e-22)
    assert np.allclose(
        d["bistatic_body_tau_s"][0, 0, 0, 0],
        d["body_round_trip_s"][0, 0, 0],
        rtol=1e-12,
        atol=1e-20,
    )
    fc = c.link.radio.frequency_hz
    sigma = c.point_rcs_m2["quad"]
    bs = np.asarray([n.position_m for n in c.link.transmitters])
    for sample in (0, 72, 256, 2047):
        k = sample // 256
        p = d["element_m"][0, k]
        phi = d["carrier_response"][0, k] * (1.0 if panel else 0.0)
        target = d["uav_m"][0, sample]
        direct = np.linalg.norm(bs - target, axis=1)
        amp = np.sqrt(sigma / (4 * np.pi) ** 3) * (C / fc) / np.prod(direct)
        assert d["bistatic_body_tau_s"][0, 0, 0, 1, sample] == pytest.approx(
            direct.sum() / C, rel=1e-12, abs=1e-19
        )
        if not panel:
            assert abs(y[0, 1, sample]) == pytest.approx(amp, rel=1e-10, abs=0)
        legs = np.array([through(site, target, p, fc, phi) for site in bs])
        w = np.sqrt(4 * np.pi * sigma) * fc / C
        np.testing.assert_allclose(y[:, :, sample], np.outer(legs, legs) * w, rtol=3e-10, atol=0)
        if sample % 256 == 0:
            for tone in (0, 4, 8):
                f = fc + d["offsets_hz"][tone]
                first = through(bs[1], target, p, f, phi)
                second = through(np.asarray(c.link.receivers[0].position_m), target, p, f, phi)
                value = d["scatter_cfr"][0, k, 0, 0, 0, 1, 0, tone]
                np.testing.assert_allclose(value, first * second * w * f / fc, rtol=3e-10, atol=0)
    if panel:
        assert np.max(abs(d["echo_without_ris"] - d["echo"])) > 1e-13
    pilots = d["tx_grid_sqrt_mw"][0, 0, :, 0, :2, 0]
    np.testing.assert_allclose(
        pilots @ pilots.T.conj(),
        np.diag(2 / 9 * 10 ** (d["power_dbm"] / 10)),
        rtol=1e-10,
        atol=1e-12,
    )


def test_aperture_optimum_includes_fixed_scattering(tmp_path):
    c = two_sites()
    c.multistatic = False
    c.motion.control = "optimal"
    c.link.ris.bits = 1
    c.aperture_factor = 3
    c.link.propagation.los = False
    c.point_rcs_m2 = {"quad": 75.0}
    dst = tmp_path / "opt"
    dt.generate_joint(c, dst)
    d = dt.load_joint_data(dst)
    for k in range(c.motion.frames):
        j = 4
        z = d["h_br"][0, k, 0, 0, j] * d["h_ru"][0, k, 0, 0, j]
        cells = z.reshape(2, 3, 2, 3).sum((1, 3)).ravel() * c.link.ris.amplitude
        h = d["scatter_cfr"][0, k, 0, 0, 0, 0, 0, j]
        candidates = np.asarray(list(itertools.product([1, -1], repeat=4)))
        truth = np.max(abs(h + candidates @ cells))
        amp = abs(d["cfr"][0, k, 0, 0, 0, 0, j])
        assert amp == pytest.approx(truth, rel=1e-12, abs=0.0)
    assert d["state_index"].shape[-2:] == (2, 2)
    assert d["element_response"].shape[-1] == 36


def test_no_pilot_or_nonlinear_optimizer_mismatch():
    c = two_sites()
    for n in (1, 3, 8, 16):
        c.pilots = n
        with pytest.raises(ValueError, match="pilots"):
            dt.validate_joint(c)
    c.pilots = 2
    c.radar_panel = True
    c.motion.control = "optimal"
    with pytest.raises(ValueError, match="control"):
        dt.validate_joint(c)


def test_weather_covered_once_on_two_hops(tmp_path):
    c = two_sites()
    c.link.weather = dt.WeatherConfig(enabled=True, rain_rate_mm_h=50.0, elevation_mode="fixed")
    c.motion.carriers_hz = [3.5e9, 28e9]
    c.link.ris.spacing_m = 0.004
    dst = tmp_path / "rain"
    dt.generate_joint(c, dst)
    d = dt.load_joint_data(dst)
    from deeptelecom.weather import loss_db

    for i, fc in enumerate(c.motion.carriers_hz):
        ranges = d["bistatic_body_tau_s"][i, 0] * C
        loss = loss_db(c.link.weather, fc, ranges, np.zeros_like(ranges))
        np.testing.assert_allclose(
            20 * np.log10(abs(d["multistatic_raw"][i] / d["multistatic_echo"][i])),
            loss,
            rtol=2e-9,
            atol=1e-12,
        )
    assert not np.array_equal(d["cfr"], d["cfr_raw"])
    assert np.max(abs(d["echo_raw"] - d["echo"])) > 0


def test_swept_aperture_cannot_cross_wall_between_frames():
    c = dt.joint_preset()
    c.radar_panel = True
    c.link.scene.surfaces = [
        dt.Surface(name="wall", corners_m=[[20.03, 9.0, 5.0], [20.03, 11.0, 7.0]])
    ]
    c.motion.panel = dt.Motion(
        trajectory=dt.Trajectory(kind="linear", points_m=[[20.0, 10.0, 6.0], [20.48, 10.0, 6.0]])
    )
    with pytest.raises(ValueError, match="panel.*screen"):
        dt.validate_joint(c)


def test_swept_aperture_cannot_dip_below_ground_after_last_frame():
    c = dt.joint_preset()
    c.radar_panel = True
    c.link.ris.position_m = [20.0, 10.0, 0.4]
    c.motion.panel = dt.Motion(
        trajectory=dt.Trajectory(kind="linear", points_m=[[20.0, 10.0, 0.4], [20.0, 10.0, 0.005]])
    )
    with pytest.raises(ValueError, match="panel.*ground"):
        dt.validate_joint(c)


def test_sweep_near_parallel_wall_remains_legal():
    c = dt.joint_preset()
    c.radar_panel = True
    c.link.scene.surfaces = [
        dt.Surface(name="mount", corners_m=[[18.0, 10.002, 5.0], [22.0, 10.002, 7.0]])
    ]
    c.motion.panel = dt.Motion(
        trajectory=dt.Trajectory(kind="linear", points_m=[[20.0, 10.0, 6.0], [20.48, 10.0, 6.0]])
    )
    assert dt.validate_joint(c)["frames"] == 8
