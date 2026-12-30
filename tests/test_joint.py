import json
from pathlib import Path

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.bundle import hash_file, read, write
from deeptelecom.cli import main
from deeptelecom.joint import JOINT_PRESETS

C = 299792458.0


def point():
    c = dt.joint_preset()
    c.uav.blade_weight = 0.0
    c.uav.body_weight = 1.0
    c.point_rcs_m2 = {c.uav.name: 0.035}
    return c


def test_radar_range_equations_and_power(tmp_path):
    c = point()
    path = tmp_path / "run"
    m = dt.generate_joint(c, path)
    data = dt.load_joint_data(path, expected_sha256=hash_file(path / "joint.json"))
    assert m == dt.verify_joint(path)
    assert m["physical_validation"] == "unvalidated"
    assert m["cfr_shape"] == [1, 8, 1, 1, 1, 1, 9]
    assert m["echo_shape"] == [1, 1, 2048]
    t = data["echo_time_s"]
    assert np.array_equal(t[data["frame_sample"]], data["time_s"])
    tx = np.sqrt((80 + 10 * t) ** 2 + 40**2)
    rx = np.sqrt((40 + 10 * t) ** 2 + 48.5**2)
    fc = 3.5e9
    # Two independent Friis/radar power laws. Per-tone wavelength must change.
    k = 0.035 / (4 * np.pi) ** 3
    expected = k * (C / fc) ** 2 / tx**4
    np.testing.assert_allclose(abs(data["echo"][0, 0]) ** 2, expected, rtol=1e-11, atol=0)
    np.testing.assert_allclose(data["echo_power_mw"][0, 0], expected * 1e3, rtol=1e-11, atol=0)
    np.testing.assert_allclose(data["body_round_trip_s"][0, 0, 0], 2 * tx / C, rtol=1e-14)
    doppler = -2 * fc * 10 * (80 + 10 * t) / (C * tx)
    np.testing.assert_allclose(data["body_doppler_hz"][0, 0, 0], doppler, rtol=1e-12)
    phase_speed = (
        np.angle(data["echo"][0, 0, 1:] * data["echo"][0, 0, :-1].conj()) * 20000 / (2 * np.pi)
    )
    np.testing.assert_allclose(phase_speed, (doppler[1:] + doppler[:-1]) / 2, atol=2e-6, rtol=0)
    slow = data["frame_sample"]
    frequencies = (fc + data["offsets_hz"])[None, :]
    hop = (tx * rx)[slow, None]
    h = data["scatter_cfr"][0, :, 0, 0, 0, 0, 0, :]
    np.testing.assert_allclose(abs(h) ** 2, k * (C / frequencies / hop) ** 2, rtol=2e-12, atol=0)
    np.testing.assert_allclose(
        h / abs(h),
        np.exp(-2j * np.pi * (tx + rx)[slow, None] * frequencies / C),
        atol=1e-10,
        rtol=0,
    )
    r = np.hypot(40, 8.5)
    direct = C / (4 * np.pi * frequencies * r) * np.exp(-2j * np.pi * frequencies * r / C)
    np.testing.assert_allclose(data["direct_cfr"][0, :1, 0, 0, 0, 0], direct, rtol=2e-10, atol=0)
    assert np.all(data["specular_count"] == 0)
    assert dt.generate_joint(c, path, resume=True) == m


def test_joint_air_and_grid(tmp_path):
    c = dt.joint_preset("joint_air")
    original = c.model_dump()
    path = tmp_path / "run"
    m = dt.generate_joint(c, path)
    d = dt.load_joint_data(path)
    assert c.model_dump() == original
    assert m["cfr_shape"] == [2, 8, 2, 1, 1, 2, 9]
    np.testing.assert_allclose(d["rx_m"][:, 1], d["uav_m"][0, d["frame_sample"]])
    assert np.any(d["scatter_cfr"][:, :, :, 0])
    assert not d["scatter_cfr"][:, :, :, 1].any()
    assert np.array_equal(d["control_from_frame"], np.tile([0, 0, 1, 1, 3, 3, 5, 5], (2, 1)))
    panel = (
        d["h_ru"][:, :, :, :, None, None, :, :]
        * d["element_response"][:, :, None, None, None, None, :, :]
        * d["h_br"][:, :, None, None, :, :, :, :]
    ).sum(-1)
    np.testing.assert_allclose(d["ris_cfr"], panel, rtol=1e-9, atol=1e-17)
    np.testing.assert_allclose(
        d["cfr"], panel + d["direct_cfr"] + d["scatter_cfr"].sum(2), rtol=1e-10, atol=1e-17
    )
    np.testing.assert_array_equal(d["cfr_raw"], d["cfr"])
    x = d["tx_grid_sqrt_mw"]
    np.testing.assert_allclose((abs(x) ** 2).sum((3, 5)), 1000.0, rtol=1e-12)
    assert np.allclose(x / abs(x), np.exp(1j * np.pi * (0.25 + d["qpsk_indices"] / 2)))
    for tone in (0, 4, 8):
        for i in range(2):
            for f in (0, 7):
                h = d["cfr"][i, f, ..., tone].reshape(2, 2)
                y = h @ x[i, f, 0, :, :, tone] + d["noise_sqrt_mw"][i, f, :, 0, :, tone]
                np.testing.assert_allclose(
                    y, d["rx_grid_sqrt_mw"][i, f, :, 0, :, tone], atol=1e-16, rtol=1e-12
                )
    replay = tmp_path / "replay"
    dt.replay_joint(path, replay)
    assert hash_file(path / "data.npz") == hash_file(replay / "data.npz")
    assert not np.allclose(d["tx_m"][0], d["tx_m"][-1])


def test_block_all_and_no_detected_tx(tmp_path):
    c = dt.joint_preset()
    c.link.ris.mode = "off"
    c.scatter = False
    c.link.scene.surfaces = [dt.Surface(name="wall", corners_m=[[10, -5, 0], [10, 5, 12]])]
    c.noise_dbm = None
    dst = tmp_path / "no"
    dt.generate_joint(c, dst)
    d = dt.load_joint_data(dst)
    assert not d["cfr"].any() and not d["rx_grid_sqrt_mw"].any()
    assert np.all(np.isneginf(d["coherent_power_dbm"]))
    assert (d["best_gain_tx"] == -1).all() and (d["best_power_tx"] == -1).all()
    assert d["echo"].any()


def test_reject_changed_joint_content(tmp_path):
    path = tmp_path / "run"
    c = dt.joint_preset()
    dt.generate_joint(c, path)
    c.link.seed += 1
    with pytest.raises(ValueError, match="same joint"):
        dt.generate_joint(c, path, resume=True)
    pin = hash_file(path / "joint.json")
    data = dt.load_joint_data(path)
    data["echo"][0, 0, 1] *= -1
    np.savez_compressed(path / "data.npz", **data)
    report = read(path / "joint.json")
    report["data_sha256"] = hash_file(path / "data.npz")
    write(path / "joint.json", report)
    with pytest.raises(ValueError, match="digest"):
        dt.load_joint_data(path, expected_sha256=pin)
    with pytest.raises(ValueError):
        dt.verify_joint(path)


@pytest.mark.parametrize("name", JOINT_PRESETS)
def test_joint_preset_cli(tmp_path, name, capsys):
    out = tmp_path / "trial.yaml"
    assert main(["preset", name, "--out", str(out)]) == 0
    assert out.read_bytes() == Path("configs", name + ".yaml").read_bytes()
    capsys.readouterr()
    c = dt.load_joint(out)
    assert dt.validate_joint(c)["frames"] == c.motion.frames
    if c.rt or c.radar_panel:
        return
    assert main(["joint", "validate", str(out)]) == 0
    assert json.loads(capsys.readouterr().out) == dt.validate_joint(c)
    run = tmp_path / "raw"
    assert main(["generate", str(out), "--out", str(run)]) == 0
    assert json.loads(capsys.readouterr().out) == dt.verify_joint(run)
    assert main(["verify", str(run)]) == 0
    assert main(["joint", "inspect", str(run)]) == 0
    assert main(["joint", "generate", str(out), "--out", str(run), "--resume"]) == 0
    assert main(["validate", str(out), "--device", "gpu"]) == 2
    assert main(["joint", "verify", str(run), "--expect-sha256", "a" * 64]) == 2


@pytest.mark.parametrize(
    "edit",
    [
        lambda c: setattr(c.motion, "rate_hz", 100.0),
        lambda c: setattr(c, "radar_rate_hz", 40000.0),
        lambda c: setattr(c.motion, "frames", 3),
        lambda c: setattr(c.motion, "carriers_hz", [3.5e9, 3.5e9]),
        lambda c: setattr(c.motion, "carriers_hz", [28e9]),
        lambda c: setattr(c.uav, "name", "BS"),
        lambda c: setattr(c, "air_receivers", {"BS": "quad"}),
        lambda c: setattr(c, "air_receivers", {"UE": "quad"}),
        lambda c: setattr(c, "point_rcs_m2", {"quad": 1.0}),
        lambda c: setattr(c, "point_rcs_m2", {"unknown": 0.1}),
        lambda c: setattr(c.link.antenna, "columns", 1000),
        lambda c: setattr(c.link, "outputs", ["cfr"]),
        lambda c: setattr(c.uav.trajectory, "points_m", [[0.0, 0.0, 10.0], [0.1, 0.0, 10.0]]),
        lambda c: setattr(c.uav.trajectory, "points_m", [[70.0, 0.0, 0.05], [71.0, 0.0, 0.05]]),
        lambda c: setattr(c.uav, "rotor_rpm", 200000.0),
        lambda c: setattr(c.link.scene, "id", "local"),
        lambda c: setattr(c.link.solver, "backend", "point"),
    ],
)
def test_joint_preflight_rejects_before_output(edit, tmp_path):
    c = dt.joint_preset()
    edit(c)
    dst = tmp_path / "rejected"
    with pytest.raises(ValueError):
        dt.generate_joint(c, dst)
    assert not dst.exists()


@pytest.mark.rt
def test_joint_rt_image_path_and_receipts(tmp_path):
    if dt.capabilities()["sionna_rt"] is None:
        pytest.skip("requires deeptelecom[rt]")
    c = dt.joint_preset("joint_rt")
    path = tmp_path / "rt"
    m = dt.generate_joint(c, path)
    d = dt.load_joint_data(path)
    assert np.all(d["specular_count"] == 1)
    assert np.all(d["environment_shard"] == 0) and len(m["environment"]) == 1
    rays = dt.load(path / "environment" / "00000")
    image_length = np.hypot(40, 11.5)
    np.testing.assert_allclose(
        rays.data["tau_s"][rays.data["valid"]] * C, image_length, atol=0.0001, rtol=0
    )
    assert np.allclose(d["specular_cfr"][0, 0], rays.data["cfr"])
    np.testing.assert_allclose(d["cfr"], d["cfr_raw"], rtol=1e-6, atol=1e-13)
    marker = path / "environment" / "00000.receipt.json"
    write(marker, {})
    with pytest.raises(ValueError, match="receipt"):
        dt.verify_joint(path)
