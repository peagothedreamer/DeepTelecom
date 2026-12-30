import numpy as np
import pytest
from scipy.constants import c

from deeptelecom.config import load_config, validate
from deeptelecom.uav import UAV, Trajectory, simulate
from deeptelecom.uav.point import motion, scatterers, spectrum
from deeptelecom.weather import WeatherConfig, loss_db, path_attenuation_db


def config():
    return load_config("configs/uav.yaml")


def test_published_timing_and_phase():
    cfg = config()
    validate(cfg)
    x, meta = simulate(cfg)
    t = x["time_s"]
    assert len(t) == 2048 and meta["duration_s"] == 0.1024 and t[-1] == 2047 / 20000
    np.testing.assert_allclose(np.diff(t), 1 / 20000, rtol=1e-12)
    assert x["trajectory_m"].shape == (2048, 3)
    np.testing.assert_allclose(x["trajectory_m"][:, 0], 80 + 10 * t, rtol=1e-13)
    assert x["echo"].shape == (2, 2048)
    assert x["one_way"].shape == (2, 2048, 25)
    assert x["stft"].shape == (2, 512, 167)
    np.testing.assert_allclose(x["stft_db"].max(axis=(1, 2)), 0, atol=1e-12)
    np.testing.assert_allclose(np.diff(x["stft_time_s"]), 12 / 20000)
    np.testing.assert_allclose(np.diff(x["stft_frequency_hz"]), 20000 / 512)
    np.testing.assert_allclose(x["stft_available_s"][0], 47 / 20000)
    assert meta["stft_inverse_window_hz"] == 20000 / 48
    one_way, raw = x["one_way"], x["one_way_raw"]
    for i, station in enumerate(cfg.transmitters):
        ranges = np.linalg.norm(x["trajectory_m"] - station.position_m, axis=-1)
        np.testing.assert_allclose(x["range_m"][i, :, 0], ranges)
        np.testing.assert_allclose(x["round_trip_delay_s"][i, :, 0], ranges * 2 / c)
        np.testing.assert_allclose(abs(raw[i, :, 0]), c / (4 * np.pi * 28e9 * ranges))
        np.testing.assert_allclose(
            x["incident_body_power_mw"][i], 1000 * abs(one_way[i, :, 0]) ** 2
        )
    np.testing.assert_allclose(-20 * np.log10(abs(one_way / raw)), x["weather_loss_db"], atol=1e-12)
    # Per-scatterer round-trip attenuation is twice the one-way dB value.
    np.testing.assert_allclose(
        -10 * np.log10(abs(one_way**2 / raw**2) ** 2), 2 * x["weather_loss_db"], atol=1e-12
    )
    np.testing.assert_allclose(
        x["echo"], np.einsum("bts,s->bt", one_way**2, x["scatterer_weight"]), atol=1e-22
    )
    cfg.weather = WeatherConfig()
    off, _ = simulate(cfg)
    np.testing.assert_array_equal(off["echo"], x["echo_raw"])
    np.testing.assert_array_equal(off["one_way"], raw)


def test_body_doppler_sign_and_size():
    cfg = config()
    cfg.transmitters = cfg.transmitters[:1]
    cfg.uav.trajectory = Trajectory(kind="linear", points_m=[[80, 0, 10], [81.024, 0, 10]])
    x, _ = simulate(cfg)
    hz = -20 * 28e9 / c
    np.testing.assert_allclose(x["doppler_hz"][0, :, 0], hz, rtol=1e-12)
    phase = np.unwrap(np.angle(x["one_way"][0, :, 0] ** 2))
    np.testing.assert_allclose(np.diff(phase) * 20000 / (2 * np.pi), hz, rtol=1e-9)
    assert np.ptp(x["doppler_hz"][0, :, -1]) > 800


def test_rotors_and_pitch_velocity():
    u = UAV(trajectory=Trajectory(kind="hover", points_m=[[0, 0, 2]]), pitch_deg=0)
    x = scatterers(u, 20000, 0)
    xyz = x["scatterer_m"][:, 3]
    dx, dy = xyz[:, 0] - u.arm_m, xyz[:, 1] - u.arm_m
    np.testing.assert_allclose(np.hypot(dx, dy), u.blade_radius_m, rtol=1e-13)
    angle = np.unwrap(np.arctan2(dy, dx))
    np.testing.assert_allclose(np.diff(angle) * 20000, 2 * np.pi * u.rotor_rpm / 60, rtol=1e-12)
    np.testing.assert_allclose(
        x["scatterer_velocity_m_s"][0, 3, 1], u.blade_radius_m * 2 * np.pi * 25
    )
    u.pitch_rate_deg_s = 80
    y = scatterers(u, 20000, 0)
    v = (y["scatterer_m"][2:] - y["scatterer_m"][:-2]) * 10000
    np.testing.assert_allclose(v, y["scatterer_velocity_m_s"][1:-1], atol=4e-5)


def test_stft_matches_complex_tone():
    u = config().uav
    t = np.arange(2048) / 20000
    tone = np.exp(-2j * np.pi * 625 * t)
    s = spectrum(tone[None], u, 20000)
    peak = s["stft_frequency_hz"][np.argmax(abs(s["stft"][0]), axis=0)]
    np.testing.assert_array_equal(peak, -625)
    np.testing.assert_allclose(np.max(abs(s["stft"])), 1, atol=1e-12)


def test_bezier_and_waypoints(tmp_path):
    cfg = config()
    cfg.uav.trajectory = Trajectory(
        kind="bezier", points_m=[[0, 0, 50], [0.5, 0.5, 50], [1, 0, 50]]
    )
    t, pos, vel, _ = motion(cfg.uav, 20000)
    u = t / 0.1024
    np.testing.assert_allclose(pos[:, 1], u * (1 - u), atol=1e-14)
    np.testing.assert_allclose(vel[:, 1], (1 - 2 * u) / 0.1024, atol=1e-14)
    p = tmp_path / "track.csv"
    p.write_text("time_s,x_m,y_m,z_m\n0,1,1,20\n0.05,1.5,1,20\n0.1024,1.5,1.524,20\n")
    cfg.uav.trajectory = Trajectory.from_csv(p)
    validate(cfg)
    data, _ = simulate(cfg)
    np.testing.assert_allclose(data["trajectory_m"][1000], [1.5, 1, 20])
    np.testing.assert_allclose(data["velocity_m_s"][1000], [0, 10, 0])
    assert "track.csv" not in cfg.model_dump_json()
    cfg.uav.trajectory.times_s[-1] = 0.06
    with pytest.raises(ValueError, match="cover"):
        validate(cfg)


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": "waypoint", "times_s": [0, 0]},
        {"kind": "waypoint", "times_s": [0.1, 0]},
        {"kind": "bezier"},
        {"kind": "hover"},
    ],
)
def test_reject_bad_path(changes):
    with pytest.raises(ValueError):
        Trajectory(points_m=[[0, 0, 10], [0, 0, 11]], **changes)


def test_reject_budget_nyquist_and_geometry():
    cfg = config()
    cfg.uav.trajectory.max_speed_m_s = 9
    with pytest.raises(ValueError, match="speed"):
        validate(cfg)
    cfg = config()
    cfg.uav.nfft = 4096
    cfg.uav.overlap = 47
    with pytest.raises(ValueError, match="budget"):
        validate(cfg)
    cfg = config()
    cfg.uav.rotor_rpm = 30000
    with pytest.raises(ValueError, match="Nyquist"):
        validate(cfg)
    cfg = config()
    cfg.uav.blade_radius_m = cfg.uav.arm_m
    with pytest.raises(ValueError, match="overlap"):
        validate(cfg)


def test_fraction_and_auto_weather():
    cfg = WeatherConfig(
        enabled=True, rain_rate_mm_h=25, elevation_mode="auto", exposure_fraction=0.2
    )
    with pytest.raises(ValueError, match="geometry"):
        loss_db(cfg, 28e9, 1000)
    actual = loss_db(cfg, 28e9, 1000, 30)
    np.testing.assert_allclose(actual, path_attenuation_db(28e9, 1000, cfg, elevation_deg=30).total)
    with pytest.raises(ValueError, match="either"):
        path_attenuation_db(28e9, 1000, cfg, exposure=(1, 1, 1))
    full = cfg.model_copy(update={"exposure_fraction": 1.0})
    np.testing.assert_allclose(actual, loss_db(full, 28e9, 200, 30))


def test_field_reconstruction_rejects_inconsistent_results():
    from deeptelecom.uav.point import verify_field

    cfg = config()
    original, _ = simulate(cfg)
    verify_field(cfg, original)
    for key in ("weather_loss_db", "one_way_raw", "incident_body_power_mw", "echo_raw"):
        corrupt = original | {key: original[key] * 1.1}
        with pytest.raises(ValueError, match=key):
            verify_field(cfg, corrupt)
