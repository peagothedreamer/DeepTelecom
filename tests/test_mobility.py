from pathlib import Path

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.bundle import read, write
from deeptelecom.cli import main

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "configs/ris_mimo.yaml"
PLAN = ROOT / "configs/motion/ris_fleet.yaml"


def test_common_clock_and_latency():
    c = dt.load_config(DEFAULT)
    c.ris.bits = 2
    plan = dt.load_plan(PLAN)
    frames, source = dt.snapshots(c, plan)
    assert source == [0, 0, 0, 2, 2, 2, 5, 5, 5, 8] * 2
    assert len(frames) == 20
    assert c.ris.mode == "focus"
    np.testing.assert_allclose(frames[5].receivers[1].position_m, [9, -0.4, 1.6])
    assert frames[0].ris.position_m != frames[-1].ris.position_m
    assert frames[10].ris.position_m == frames[0].ris.position_m
    assert frames[9].radio.frequency_hz != frames[10].radio.frequency_hz
    assert frames[-1].transmitters[1].orientation_rad[0] == pytest.approx(np.pi / 2 + 0.09)
    eager, fast = dt.snapshots(c, plan.model_copy(update={"update_every": 1, "latency_frames": 0}))
    assert fast == list(range(10)) * 2
    for i, f in enumerate(frames):
        assert f.ris.phase_rad == eager[i // 10 * 10 + source[i]].ris.phase_rad
        d = dt.RISBackend().solve(f)
        opt = dt.RISBackend().solve(eager[i])
        assert abs(d["cfr"][2]) <= abs(opt["cfr"][2]) + 1e-12
    frames[0].ris.phase_rad[0][0] += 1.5
    assert frames[0].ris.phase_rad != frames[1].ris.phase_rad


def test_sequence_replay_tamper_resume(tmp_path):
    c = dt.load_config(DEFAULT)
    plan = dt.load_plan(PLAN).model_copy(
        update={"frames": 2, "rate_hz": 2.0, "carriers_hz": None, "latency_frames": 0}
    )
    dest = tmp_path / "seq"
    r = dt.generate_sequence(c, plan, dest)
    assert r["cfr_shape"] == [1, 2, 2, 3, 2, 2, 5]
    assert r == dt.verify_sequence(dest) == dt.generate_sequence(c, plan, dest, resume=True)
    with np.load(dest / "series.npz", allow_pickle=False) as data:
        expected = data["cfr"][0, 1]
        np.testing.assert_array_equal(expected, dt.load(dest / "frames/00001").data["mimo_cfr"])
        np.testing.assert_allclose(
            data["coherent_power_dbm"][0, 1], dt.load(dest / "frames/00001").data["mimo_power_dbm"]
        )
    plan.rate_hz = 3.0
    with pytest.raises(ValueError, match="inputs changed"):
        dt.generate_sequence(c, plan, dest, resume=True)
    target = dest / "frames/00001.receipt.json"
    old = read(target)
    write(target, {**old, "run_id": "altered"})
    with pytest.raises(ValueError, match="receipt"):
        dt.verify_sequence(dest)
    write(target, old)
    with (dest / "series.npz").open("ab") as f:
        f.write(b"extra")
    assert main(["verify-sequence", str(dest)]) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"nodes": {"ghost": {"rpy_rad": [0, 1, 2]}}},
        {"carriers_hz": [3e9, 3e9]},
        {"carriers_hz": [3.5e9, 50e9]},
        {"latency_frames": 10},
        {"frames": 200},
        {"panel": {"trajectory": {"kind": "linear", "points_m": [[5, 3, 2.5], [5, -3, 2.5]]}}},
    ],
)
def test_all_inputs_checked_before_export(tmp_path, changes):
    c = dt.load_config(DEFAULT)
    plan = dt.MobilityPlan.model_validate(dt.load_plan(PLAN).model_dump() | changes)
    out = tmp_path / "invalid"
    with pytest.raises(ValueError):
        dt.generate_sequence(c, plan, out)
    assert not out.exists()


def test_rt_snapshots():
    c = dt.load_config(ROOT / "configs/indoor.yaml")
    frames, ref = dt.snapshots(c, dt.load_plan(ROOT / "configs/motion/indoor.yaml"))
    assert ref == [-1] * 4
    for i, f in enumerate(frames):
        assert f.receivers[0].velocity_m_s == [-2.0, 0.0, 0.0]
        assert f.receivers[0].position_m == [10 - i / 2, 0, 1.5]
    with pytest.raises(ValueError, match="requires the RIS"):
        dt.snapshots(c, dt.load_plan(PLAN))
