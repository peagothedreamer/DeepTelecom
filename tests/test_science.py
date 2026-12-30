import json

import numpy as np
import pytest

import deeptelecom as dt
from scripts import verify_science as science
from scripts.verify_paper_plot import _read_curve


def test_plot_readback_distinguishes_vertex_from_interpolated_quantile():
    points = [(1, 4.5), (3, 3), (7, 2), (11, 0)]
    report = _read_curve(points, [0, 10, 20, 30, 40], [5, 4, 3, 2, 1, 0], 10)
    assert report["median_m"]["linear_interpolation"] == 5
    assert report["median_m"]["first_vertex_at_or_above"] == 7
    assert report["p90_m"]["bracketing_ranks"] == [6, 10]
    with pytest.raises(ValueError, match="CDF incompatible"):
        _read_curve(points, [0, 10, 20, 30, 40], [5, 4, 3, 2, 1, 0], 11)


def test_resolved_sidebands_depend_only_on_observations():
    fs = 8192
    t = np.arange(fs) / fs
    for spacing in (37.5, 72.8):
        signal = sum(np.exp(2j * np.pi * (351 + n * spacing) * t) for n in (-4, -3, -2, 0, 1, 2, 3))
        assert science.comb_spacing(signal, fs) == pytest.approx(spacing, abs=0.02)
    with pytest.raises(ValueError, match="Insufficient"):
        science.comb_spacing(np.exp(2j * np.pi * 351 * t), fs)


def test_rotor_controls_are_distinct_and_keep_pitch_separate_from_speed():
    rows = list(science._cases(("rotor",)))
    assert {cfg.uav.rotor_rpm for _, cfg, _ in rows} == {1350, 1500, 1650}
    for _, cfg, _ in rows:
        control = cfg.uav.trajectory.points_m
        speed = (
            np.linalg.norm(np.subtract(control[-1], control[0]))
            * cfg.radio.sample_rate_hz
            / cfg.uav.samples
        )
        assert speed == pytest.approx(10)
        assert cfg.radio.frequency_hz == 28e9 and cfg.uav.blades == 2
        assert cfg.uav.points_per_blade == 3 and cfg.uav.blade_radius_m == 0.02
        assert cfg.weather.enabled is False


def test_recompute_catches_an_extra_ris_phase():
    cfg = dt.preset("ris")
    x = dt.RISBackend().solve(cfg)
    assert all(v["pass"] for v in science._ris(cfg, x)["checks"].values())
    x["cfr"] *= np.exp(0.1j)
    assert not science._ris(cfg, x)["checks"]["coherent_cfr"]["pass"]


def test_missing_rt_never_switches_solver(tmp_path, monkeypatch):
    original = dt.preflight

    def reject_rt(cfg, **kwargs):
        assert kwargs == {"execution": True, "device": "cpu"}
        if cfg.solver.backend == "sionna":
            raise ValueError("missing physical backend")
        return original(cfg, **kwargs)

    monkeypatch.setattr(dt, "preflight", reject_rt)
    root = tmp_path / "report"
    assert science.main(["--out", str(root), "--cases", "indoor", "ris"]) == 1
    report = json.loads((root / "science.json").read_bytes())
    assert report["selected_checks"] == "FAIL"
    assert "missing physical backend" in report["runs"]["indoor"]["error"]
    assert not (root / "indoor").exists()
    ris = report["runs"]["ris"]
    assert ris["status"] == "PASS" and report["physical_validation"] == "unvalidated"
    assert (
        dt.verify_run(root / "ris", expected_sha256=ris["manifest_sha256"])["run_id"]
        == ris["run_id"]
    )
    with pytest.raises(FileExistsError):
        science.main(["--out", str(root), "--cases", "ris"])


def test_fresh_runs_require_same_input_and_every_raw_tensor(tmp_path):
    before, after = tmp_path / "before", tmp_path / "after"
    assert science.main(["--out", str(before), "--cases", "ris"]) == 0
    assert science.main(["--out", str(after), "--cases", "ris", "--baseline", str(before)]) == 0
    report = json.loads((after / "science.json").read_bytes())["runs"]["ris"]["baseline"]
    assert report["pass"] and report["arrays"] > 0 and not report["changed"]
    cfg = dt.preset("ris")
    cfg.radio.power_dbm -= 1.0
    science._run(tmp_path / "control", cfg, science._ris)
    changed = science.compare_runs(before / "ris", tmp_path / "control")
    assert not changed["pass"] and not changed["same_configuration"]
    assert "power_dbm" in changed["changed"]
