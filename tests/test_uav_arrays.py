import numpy as np
import pytest
from scipy.constants import c
from scipy.spatial.transform import Rotation

import deeptelecom as dt
from deeptelecom.uav import simulate, verify_echo
from deeptelecom.uav.point import scatterers
from deeptelecom.weather import path_attenuation_db


def _fleet():
    return dt.load_config("configs/uav_fleet.yaml")


def _simple():
    cfg = dt.load_config("configs/uav.yaml")
    cfg.transmitters = [dt.Transmitter(name="base", position_m=[0, 0, 2])]
    cfg.uav = dt.UAV(
        samples=64, blade_weight=0, trajectory=dt.Trajectory(kind="hover", points_m=[[5, 3, 4]])
    )
    return cfg


def test_three_axis_rotation_and_independent_spins():
    cfg = _fleet()
    u = cfg.uav
    u.trajectory = dt.Trajectory(kind="hover", points_m=[[2, 3, 4]])
    x, _ = simulate(cfg)
    w = np.pi / 30 * np.array([1540, -1480, 1460, -1520])
    np.testing.assert_allclose(x["rotor_omega_rad_s"], w)
    np.testing.assert_allclose(
        np.diff(x["rotor_phase_rad"], axis=0) * 20000, np.broadcast_to(w, (511, 4)), rtol=1e-12
    )
    idx = np.array([3, 9, 15, 21])
    offset = np.array([[1, 1, 0], [-1, 1, 0], [-1, -1, 0], [1, -1, 0]]) * u.arm_m
    angle = x["rotor_phase_rad"][100]
    tips = offset + u.blade_radius_m * np.column_stack([np.cos(angle), np.sin(angle), np.zeros(4)])
    orientation = Rotation.from_euler("ZYX", [10.15, -7.94, 2.925], degrees=True)
    np.testing.assert_allclose(
        x["scatterer_m"][100, idx], orientation.apply(tips) + [2, 3, 4], atol=1e-14
    )
    v = (x["scatterer_m"][2:] - x["scatterer_m"][:-2]) * 10000
    np.testing.assert_allclose(v, x["scatterer_velocity_m_s"][1:-1], atol=4e-5)
    np.testing.assert_allclose(x["scatterer_velocity_m_s"][:, 0], 0)
    assert np.linalg.norm(x["scatterer_velocity_m_s"][0, 3]) > 0


def test_smooth_waypoints_use_continuous_velocity_and_bound():
    path = dt.Trajectory(
        kind="waypoint",
        interpolation="smooth",
        points_m=[[0, 0, 10], [1, 0, 10], [1, 1, 10]],
        times_s=[0, 1, 2],
    )
    t, x, v, speed = dt.sample_trajectory(path, 20000, 10000)
    assert speed == 1.5
    np.testing.assert_allclose(x[10000], [1, 0, 10])
    np.testing.assert_allclose(v[10000], [0, 0, 0])
    np.testing.assert_allclose(v[5000], [1.5, 0, 0])
    np.testing.assert_allclose(v[15000], [0, 1.5, 0])
    assert np.max(abs(v[9999:10002])) <= 6e-4
    assert t[-1] == 1.9999
    path.max_speed_m_s = 1.49
    with pytest.raises(ValueError, match="bound"):
        dt.sample_trajectory(path, 200, 100)


@pytest.mark.parametrize(
    "synthetic_tx,synthetic_rx", [(True, True), (False, False), (True, False), (False, True)]
)
def test_two_leg_carrier_and_rain_against_independent_solution(synthetic_tx, synthetic_rx):
    cfg = _simple()
    cfg.transmitters[0].orientation_rad = [np.pi / 2, 0, 0]
    cfg.antenna = dt.AntennaArray(columns=2, pattern="tr38901", synthetic_array=synthetic_tx)
    cfg.rx_antenna = dt.AntennaArray(rows=3, pattern="dipole", synthetic_array=synthetic_rx)
    d, _ = simulate(cfg)
    frequency = cfg.radio.frequency_hz
    wl = c / frequency
    origin = np.array([0, 0, 2])
    tx = wl * np.array([[0.25, 0, 0], [-0.25, 0, 0]])
    rx = wl * np.array([[0, 0, 0.5], [0, 0, 0], [0, 0, -0.5]])
    np.testing.assert_allclose(d["tx_ports_m"][0], origin + tx, atol=1e-15)
    np.testing.assert_allclose(d["rx_ports_m"][0], origin + rx)

    def leg(offset, synthetic, is_tx):
        delta = np.array([5, 3, 2]) - (0 if synthetic else offset)
        r = np.linalg.norm(delta)
        length = r - offset.dot(delta) / r if synthetic else r
        x, y, z = delta
        el = np.rad2deg(np.arcsin(z / r))
        if is_tx:
            az = np.rad2deg(np.arctan2(-x, y))
            gain = 10 ** ((8 - min(30, 12 * (el**2 + az**2) / 65**2)) / 20)
        else:
            gain = np.sqrt(1.5 * (1 - z**2 / r**2))
        raw = gain * wl / (4 * np.pi * r) * np.exp(-2j * np.pi * length / wl)
        loss = path_attenuation_db(frequency, r, cfg.weather, elevation_deg=el).total
        return raw, raw * 10 ** (-loss / 20)

    tx_legs = np.array([leg(p, synthetic_tx, True) for p in tx])
    rx_legs = np.array([leg(p, synthetic_rx, False) for p in rx])
    for i, key in enumerate(["echo_ports_raw", "echo_ports"]):
        answer = np.outer(rx_legs[:, i], tx_legs[:, i])
        assert d[key].shape == (1, 3, 2, 64)
        np.testing.assert_allclose(d[key][0, :, :, 0], answer, rtol=5e-12, atol=0)
        np.testing.assert_allclose(
            d[key.replace("_ports", "")], answer.sum() / np.sqrt(6), rtol=5e-11, atol=0
        )
    expected_power = 1000 * abs(tx_legs[:, 1].sum()) ** 2 / 2
    np.testing.assert_allclose(d["incident_body_power_mw"], expected_power, rtol=1e-11)


def test_site_power_and_endfire_gain():
    cfg = _simple()
    cfg.weather = dt.WeatherConfig()
    cfg.uav.trajectory.points_m = [[20, 0, 2]]
    cfg.antenna = dt.AntennaArray(columns=2, pattern="tr38901", polarization="H")
    cfg.rx_antenna = dt.AntennaArray(rows=3, pattern="hw_dipole", polarization="H")
    cfg.transmitters.append(dt.Transmitter(name="other", position_m=[0, 0, 2], power_dbm=20))
    d, _ = simulate(cfg)
    verify_echo(cfg, d)
    np.testing.assert_array_equal(d["site_power_dbm"], [30, 20])
    np.testing.assert_allclose(d["echo"][0], d["echo"][1], atol=0)
    np.testing.assert_allclose(
        d["incident_body_power_mw"][0], 10 * d["incident_body_power_mw"][1], atol=0
    )
    np.testing.assert_allclose(d["echo_power_mw"][0], 10 * d["echo_power_mw"][1], atol=0)
    wl = c / cfg.radio.frequency_hz
    h = wl / (4 * np.pi * 20) * np.exp(-2j * np.pi * 20 / wl)
    answer = np.sqrt(6) * h**2 * 10 ** (8 / 20) * np.sqrt(1.643)
    np.testing.assert_allclose(d["echo"], answer, rtol=2e-12, atol=0)
    cfg.transmitters[0].orientation_rad = [np.pi, 0, 0]
    back, _ = simulate(cfg)
    np.testing.assert_allclose(abs(back["echo"][0] / d["echo"][0]), 10 ** (-30 / 20))


def test_fleet_is_a_complex_sum_and_replays(tmp_path):
    cfg = _fleet()
    cfg.companions[0].points_per_blade = 3
    dataset = dt.generate(cfg)
    d = dataset.data
    verify_echo(cfg, d)
    assert d["fleet_echo_ports"].shape == (2, 2, 3, 2, 512)
    assert d["stft"].shape == (2, 512, 39)
    single = cfg.model_copy(deep=True)
    single.companions = []
    combined, metadata = dt.simulate_fleet(single, cfg.companions)
    assert metadata["targets"] == ["leader", "wing"] and not single.companions
    np.testing.assert_array_equal(combined["echo"], d["echo"])
    separate = []
    for i, uav in enumerate([cfg.uav, *cfg.companions]):
        single.uav = uav
        one, _ = simulate(single)
        for key in (
            "echo",
            "echo_ports",
            "trajectory_m",
            "rotor_phase_rad",
            "incident_body_power_mw",
        ):
            np.testing.assert_allclose(d["fleet_" + key][i], one[key], atol=0)
        separate.append(one)
    for key in ("echo_raw", "echo", "echo_ports", "stft"):
        np.testing.assert_allclose(
            d[key], separate[0][key] + separate[1][key], atol=1e-23, rtol=1e-9
        )
    dataset.export(tmp_path / "fleet")
    assert dt.verify(tmp_path / "fleet")["integrity"] == "PASS"
    assert dt.replay(tmp_path / "fleet", tmp_path / "replayed")["tensor_bytes_equal"]


def test_verifier_rejects_malformed_and_modified_signals():
    cfg = _fleet()
    d, _ = simulate(cfg)
    for key in (
        "tx_ports_m",
        "yaw_rad",
        "rotor_phase_rad",
        "fleet_attitude_rad",
        "fleet_echo_ports",
        "echo_ports_raw",
        "echo_power_mw",
        "stft",
        "stft_available_s",
        "echo",
    ):
        edited = d[key].copy()
        edited.flat[-1] += 1e-3
        with pytest.raises(ValueError, match=key):
            verify_echo(cfg, d | {key: edited})
    for value in (d["echo_ports"].real, d["echo_ports"][0]):
        with pytest.raises(ValueError, match="echo_ports"):
            verify_echo(cfg, d | {"echo_ports": value})


@pytest.mark.parametrize(
    "problem,error",
    [
        ("names", "unique"),
        ("clock", "share"),
        ("separation", "separation"),
        ("power", "power_dbm"),
        ("polarization", "polarization"),
        ("moving", "stationary"),
        ("near", "too close"),
        ("ports", "budget"),
        ("rpm", "rotor speed"),
        ("rate", "Nyquist"),
        ("spin", "direction"),
        ("weight", "weight"),
        ("ground", "clearance"),
    ],
)
def test_reject_unsupported_flights(problem, error):
    cfg = _fleet()
    match problem:
        case "names":
            cfg.companions[0].name = cfg.uav.name
        case "clock":
            cfg.companions[0].window = 64
        case "separation":
            cfg.companions[0].trajectory = cfg.uav.trajectory
        case "power":
            cfg.transmitters[0].power_dbm = 71
        case "polarization":
            cfg.rx_antenna.polarization = "H"
        case "moving":
            cfg.transmitters[0].velocity_m_s = [1, 0, 0]
        case "near":
            cfg.transmitters[0].position_m = [80, 0, 50]
        case "ports":
            cfg.rx_antenna = dt.AntennaArray(rows=16, columns=16)
        case "rpm":
            cfg.uav.rotor_rpm_offsets[0] = -1500
        case "rate":
            cfg.uav.rotor_rpm_offsets[0] = 28000
        case "spin":
            cfg.uav.rotor_directions[0] = 0
        case "weight":
            cfg.uav.body_weight = cfg.uav.blade_weight = 0
        case "ground":
            cfg.companions[0].trajectory = dt.Trajectory(kind="hover", points_m=[[0, 0, 0.1]])
    with pytest.raises(ValueError, match=error):
        dt.validate(cfg)


def test_legacy_field_inventory_still_verifies():
    cfg = dt.load_config("configs/uav.yaml")
    d, _ = simulate(cfg)
    old_keys = set(scatterers(cfg.uav, cfg.radio.sample_rate_hz, 0)) | {
        "station_m",
        "range_m",
        "one_way_raw",
        "one_way",
        "weather_loss_db",
        "echo_raw",
        "echo",
        "doppler_hz",
        "round_trip_delay_s",
        "incident_body_power_mw",
        "stft",
        "stft_db",
        "stft_frequency_hz",
        "stft_time_s",
        "stft_available_s",
    }
    assert len(old_keys) == 24
    verify_echo(cfg, {k: d[k] for k in old_keys})


def test_near_field_requires_spherical_paths():
    cfg = _simple()
    cfg.radio.frequency_hz = 2e9
    cfg.antenna = dt.AntennaArray(columns=13)
    with pytest.raises(ValueError, match="far field"):
        dt.validate(cfg)
    cfg.antenna.synthetic_array = False
    values, _ = simulate(cfg)
    verify_echo(cfg, values)
    assert values["echo_ports"].shape == (1, 13, 13, 64)


def test_continuous_envelope_rejects_a_between_sample_collision():
    cfg = _simple()
    cfg.radio.frequency_hz = 1e9
    cfg.radio.sample_rate_hz = 100
    cfg.uav.rotor_rpm = 60
    cfg.uav.arm_m = 0.001
    cfg.uav.blade_radius_m = 0.0005
    cfg.uav.trajectory = dt.Trajectory(kind="linear", points_m=[[4.975, 3, 4], [8.175, 3, 4]])
    other = cfg.uav.model_copy(deep=True)
    other.name = "hover"
    other.trajectory = dt.Trajectory(kind="hover", points_m=[[5, 3, 4]])
    cfg.companions = [other]
    with pytest.raises(ValueError, match="separation"):
        dt.validate(cfg)
