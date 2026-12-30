from base64 import b64decode

import numpy as np
import pytest

from deeptelecom.experiments import Project, Workspace
from deeptelecom.experiments.disclosure import agent_request
from deeptelecom.experiments.gallery import directory, examples
from deeptelecom.experiments.storage import read_array


def test_gallery_only_returns_bundled_projects():
    catalog = examples()["examples"]
    assert {item["id"] for item in catalog} == {f.stem for f in directory().glob("*.json")}
    for item in catalog:
        project = Project.load(examples(item["id"])["project"])
        assert item["nodes"] == sum(len(e.nodes) for e in project.experiments) > 0
        if item["id"] == "radio_lte_sionna":
            assert set(item["requirements"]) == {"MATLAB", "LTE Toolbox", "Sionna RT"}
    with pytest.raises(ValueError, match="unknown example"):
        examples("../examples/ofdm")


@pytest.mark.parametrize("action", ["frame", "raster"])
def test_local_previews_do_not_reach_agent_or_web(tmp_path, action):
    with pytest.raises(ValueError, match="local desktop"):
        agent_request(lambda *a, **kw: pytest.fail("disclosed local data"), action, {})
    with pytest.raises(ValueError, match="unauthorized"):
        Workspace(tmp_path, web=True).dispatch(dict(action=action))


def test_map_checks_mask_lineage_and_physical_coordinates(tmp_path):
    ws = Workspace(tmp_path)
    p = Project.load(examples("radio_radar")["project"])
    e = p.experiment()
    e.add("other", "radar.range_doppler", window="boxcar")
    e.connect("fft.grid", "other.observed").connect("grid.grid", "other.transmitted")
    run = ws.dispatch(dict(action="run", revision=ws.save(p, 0)))
    folder = ws.directory(p.id) / "runs" / run["runId"]
    msg = dict(action="raster", runId=run["runId"], output="rd.cube", mask="search.mask")
    view = ws.dispatch(msg, mode="ask")
    item = run["outputs"]["rd"]["cube"]
    a = item["attrs"]
    data = read_array(folder, item)
    assert data.shape == (128, 128)
    np.testing.assert_allclose(view["powerDb"], 20 * np.log10(np.maximum(1e-15, np.abs(data))))
    np.testing.assert_allclose(view["rangeM"], np.arange(128) * a["range_bin_m"])
    np.testing.assert_allclose(view["dopplerHz"], np.arange(-64, 64) * a["doppler_bin_hz"])
    mask = read_array(folder, run["outputs"]["search"]["mask"])
    assert view["totalDetections"] == mask.sum() > 0
    strongest = np.unravel_index(np.argmax(np.where(mask, np.abs(data), 0)), mask.shape)
    hit = view["detections"][0]
    assert hit["rangeM"] == strongest[1] * a["range_bin_m"]
    assert hit["velocityMps"] == (strongest[0] - 64) * a["velocity_per_bin_m_s"]
    with pytest.raises(ValueError, match="directly"):
        ws.dispatch(msg | {"output": "other.cube"})


@pytest.mark.parametrize("width", [91, 513])
def test_one_exposure_includes_timestamp_from_its_own_camera(tmp_path, width):
    p = Project.load(examples("optical_world")["project"])
    p.experiment().node("camera").params["width"] = width
    ws = Workspace(tmp_path)
    run = ws.dispatch(dict(action="run", revision=ws.save(p, 0), targets=["camera"]))
    folder = ws.directory(p.id) / "runs" / run["runId"]
    msg = dict(action="frame", runId=run["runId"], output="camera.pixels", frame=5)
    view = ws.dispatch(msg, mode="ask")
    arrays = run["outputs"]["camera"]
    reference = read_array(folder, arrays["pixels"])
    stride = (width + 511) // 512
    assert view["stride"] == stride
    assert reference.shape == (view["frames"], view["sourceHeight"], view["sourceWidth"])
    assert view["timestampS"] == read_array(folder, arrays["time"])[5] == pytest.approx(0.525)
    image = np.frombuffer(b64decode(view["pixelsBase64"]), dtype=np.uint8)
    np.testing.assert_array_equal(
        image.reshape(view["height"], view["width"]), reference[5, ::stride, ::stride]
    )
    for bad in [True, -1, view["frames"], "10"]:
        with pytest.raises(ValueError, match="frame index"):
            ws.dispatch(msg | {"frame": bad})
    with pytest.raises(ValueError, match="camera"):
        ws.dispatch(msg | {"output": "camera.time"})
