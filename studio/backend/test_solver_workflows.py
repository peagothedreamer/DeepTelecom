import json
import os
from pathlib import Path

import numpy as np
import pytest

from .catalog import normalize, workflow
from .job import ROOT, Job, put_json, read_json
from .solver import capabilities
from .workflows import calibration


def _run(folder, module, **params):
    request = normalize({"module": module, "params": params})
    put_json(folder / "state.json", {"status": "queued", "stage": "Queued"})
    job = Job(folder)
    result = workflow(module).run(job, request["params"])
    assert job.checks and all(check["passed"] for check in job.checks)
    assert all(len(s["x"]) == len(s["y"]) <= 1000 for s in result["series"])
    for matrix in result.get("maps", []):
        assert 1 <= len(matrix["x"]) <= 256
        assert 1 <= len(matrix["y"]) <= 128
        assert np.shape(matrix["values"]) == (len(matrix["y"]), len(matrix["x"]))
    json.dumps(result, allow_nan=False)
    return result


def test_quantized_codebook_and_disjoint_csi(tmp_path):
    from deeptelecom import CSISweep

    _run(tmp_path, "ris", side=5, bits=1, control="codebook", screen=False)
    train = CSISweep.load(tmp_path / "csi/train.npz")
    test = CSISweep.load(tmp_path / "csi/holdout.npz")
    assert len({s.tobytes() for s in [*train.states, *test.states]}) == 64
    report = read_json(tmp_path / "codebook/scores.json")
    worst = np.min(report["candidate_by_link_dbm"], axis=1)
    assert worst[report["selected"]] == pytest.approx(worst.max())
    assert len((tmp_path / "commands.csv").read_text().splitlines()) == 26


def test_coverage_maps_retain_mask_and_threshold(tmp_path):
    result = _run(tmp_path, "ris")
    levels, off, change, delta, phase = result["maps"]
    with np.load(tmp_path / "coverage/map.npz", allow_pickle=False) as data:
        valid = data["valid"]
        both = valid & np.isfinite(data["off_dbm"]) & np.isfinite(data["selected_dbm"])
        assert np.allclose(levels["values"], data["selected_dbm"])
        assert np.isnan(np.asarray(off["values"], float)).any()
        diff = np.asarray(delta["values"], float)
        assert np.array_equal(np.isfinite(diff), both)
        assert np.allclose(diff[both], data["selected_dbm"][both] - data["off_dbm"][both])
        assert (np.array(change["values"]) == 1).sum() == result["metrics"][1]["value"]
        assert np.shape(phase["values"]) == (16, 16)


def test_uav_smooth_waypoint_and_channel(tmp_path):
    import deeptelecom as dt

    result = _run(tmp_path, "uav", trajectory="waypoint", rpm=5000, speed=20)
    path = result["series"][0]
    assert np.all(np.diff(path["x"]) > 0)
    assert max(path["y"]) > 0
    assert len(result["series"][3]["y"]) == 512
    data = dt.load_data(tmp_path / "echo")
    assert len(result["maps"]) == 2
    for index, matrix in enumerate(result["maps"]):
        peak = data["stft_db"][index].reshape(128, 4, -1).max(axis=1)
        assert np.array_equal(matrix["values"], peak)
        assert np.allclose(matrix["x"], data["stft_time_s"] * 1000)
        assert np.allclose(matrix["y"], data["stft_frequency_hz"].reshape(-1, 4).mean(axis=1))


def test_analytic_joint_without_rt_override(tmp_path):
    result = _run(tmp_path, "isac", profile="joint_isac", radarPanel=False, scatter=False)
    with np.load(tmp_path / "joint/data.npz", allow_pickle=False) as arrays:
        assert arrays["multistatic_echo"].shape == (1, 2, 2, 2048)
        assert not arrays["specular_count"].any()
        assert not arrays["scatter_cfr"].any()
        assert "echo_without_ris" not in arrays
        gain, radar = result["maps"]
        h = arrays["cfr"][0, :, 0, 0, 0, 0].T
        assert np.allclose(gain["values"], 20 * np.log10(abs(h)))
        assert np.allclose(radar["values"], arrays["stft_db"][0, 0].reshape(128, 4, -1).max(1))


@pytest.mark.rt
@pytest.mark.skipif(not capabilities()["sionna"], reason="Requires the CPU ray tracer")
def test_persistent_multimodal_clock(tmp_path):
    _run(tmp_path, "isac")
    with np.load(tmp_path / "joint/data.npz", allow_pickle=False) as arrays:
        assert arrays["cfr"].shape == (1, 8, 3, 1, 2, 1, 9)
        assert arrays["specular_count"].sum() > 0
        assert np.array_equal(arrays["frame_sample"], np.arange(8) * 256)


def test_missing_measurements_do_not_trigger_download(tmp_path, monkeypatch):
    monkeypatch.setattr(calibration, "local_settings", lambda: {"calibration": str(tmp_path)})
    with pytest.raises(ValueError, match="Missing comms_1.csv"):
        _run(tmp_path, "calibration")


@pytest.mark.parametrize(
    ("protocol", "tested", "supported"),
    [("spatial", 489, 396), ("west", 565, 456), ("building_transfer", 2288, 0)],
)
def test_measured_holdout_protocols(tmp_path, monkeypatch, protocol, tested, supported):
    from tools.indoor_data import PL

    folder = Path(os.environ.get("DEEPTELECOM_T9EDP_DIR", ROOT / "outputs/indoor-35"))
    if not all(Path(folder, f"{name}.csv").is_file() for name in PL):
        pytest.skip("Requires the six local OSF T9EDP tables")
    monkeypatch.setattr(calibration, "local_settings", lambda: {"calibration": str(folder)})
    _run(tmp_path, "calibration", protocol=protocol)
    report = read_json(tmp_path / "comparison.json")
    assert all(m["rows"] == tested for m in report["pooled"].values())
    assert report["supportedRows"] == supported
    assert report["physicalValidation"] == "unvalidated"
    if protocol == "west":
        assert report["pooledSupported"]["power"]["rmse_db"] == pytest.approx(5.736104, rel=1e-6)
        assert report["pooledSupported"]["walls"]["rmse_db"] == pytest.approx(5.969871, rel=1e-6)
    if protocol == "building_transfer":
        assert report["pooledSupported"] is None
