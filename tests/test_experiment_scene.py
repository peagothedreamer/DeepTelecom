from pathlib import Path

import numpy as np
import pytest

from deeptelecom.experiments import Project, Workspace, execute
from deeptelecom.experiments.storage import read_array

EXAMPLE = Path(__file__).parents[1] / "examples/mobile.json"


def test_mobile_blocker_sensor_and_terminal(tmp_path):
    project = Project.load(EXAMPLE.read_bytes())
    ws = Workspace(tmp_path)
    result = execute(ws.prepare(project, "main"), tmp_path)
    folder = tmp_path / "runs" / result["runId"]

    def array(node, port):
        return read_array(folder, result["outputs"][node][port])

    h = array("link", "cfr")
    assert h.shape == (321, 2, 2, 129)
    paths = result["outputs"]["link"]["paths"]
    attrs = paths["attrs"]
    assert dict(zip(attrs["stations"], attrs["station_power_dbm"], strict=True)) == {
        "base": 20.0,
        "other": 14.0,
    }
    assert "before transmitter power" in paths["normalization"]
    # Recover each co-channel SINR using the per-station RMS convention independently.
    mw = (10.0 ** (np.array(attrs["station_power_dbm"]) / 10)) * np.mean(abs(h) ** 2, axis=-1)
    nf = result["outputs"]["link"]["sinr"]["attrs"]["noise_figure_db"]
    noise_mw = 1000 * 1.380649e-23 * 290 * attrs["bandwidth_hz"] * 10 ** (nf / 10)
    np.testing.assert_allclose(
        array("link", "sinr"), 10 * np.log10(mw / (noise_mw + mw[..., ::-1])), atol=1e-11
    )
    np.testing.assert_allclose(
        abs(h[160, 0, 0, 64]) / abs(h[0, 0, 0, 64]), 10 ** (-18 / 20), rtol=1e-12
    )
    np.testing.assert_allclose(h[160], h[161], atol=0)
    np.testing.assert_allclose(
        array("radar", "truth")[:, :, :3], array("link", "trajectory")[:, 1:2]
    )
    ranges = array("radar", "observations")[:, 0]
    assert ranges.shape == (65, 2) and np.all(ranges[:, 0])
    np.testing.assert_allclose(
        ranges[:, 1], np.linalg.norm(array("link", "trajectory")[::5, 1] - [-20, 0, 1.8], axis=-1)
    )
    np.testing.assert_allclose(array("snapshot", "cir").sum(), h[160, 0, 0, 64])
    assert np.all(array("link", "paths")[:, 1, 0, 0, 5] == 1)


def test_legacy_numerical_migration(tmp_path):
    from studio.backend.solver import solve

    scene = dict(
        name="legacy",
        serving="T",
        receiver="R",
        stations=[dict(id="T", powerDbm=36, position=[-30, 0, 15])],
        receivers=[dict(id="R", position=[30, -25, 1.5], kind="ue", waypoints=[[30, 25, 1.5]])],
        buildings=[dict(id="Office", position=[0, 0, 0], size=[10, 10, 20])],
        panels=[],
        simulation=dict(
            frequencyGHz=3.5,
            bandwidthMHz=100,
            noiseFigureDb=7,
            duration=10,
            frames=101,
            gridSize=192,
            backend="analytic",
            rainRate=0,
            reflectionOrder=1,
        ),
    )
    ws = Workspace(tmp_path)
    for chunk in (1, 64):
        p = Project.load(scene)
        p.experiment().node("link").params["chunk"] = chunk
        r = execute(ws.prepare(p, "main"), tmp_path)
        actual = read_array(tmp_path / "runs" / r["runId"], r["outputs"]["link"]["sinr"])[:, 0, 0]
        expected = solve(scene, include_coverage=False)
        assert actual.argmin() == 27 and abs(actual.min() - 25.719280111331887) < 1e-8
        np.testing.assert_allclose(actual, expected["sinrDb"], rtol=0, atol=1e-10)
    scene["simulation"]["backend"] = "sionna"
    with pytest.raises(ValueError, match="analytic CPU"):
        ws.prepare(Project.load(scene), "main")


def test_bounds_precede_allocation(tmp_path):
    p = Project.load(EXAMPLE.read_bytes())
    e = p.experiment()
    e.node("link").params["tones"] = 1048576
    with pytest.raises(ValueError, match="budget"):
        Workspace(tmp_path).prepare(p, "main")
    e.node("link").params["tones"] = 64
    e.clocks.channel = 0.02
    with pytest.raises(ValueError, match="channel clock"):
        Workspace(tmp_path).prepare(p, "main")


def test_array_steering_and_transmitter_self_shadow(tmp_path):
    p = Project.load(EXAMPLE.read_bytes())
    e = p.experiment()
    e.clocks.channel = 1.6
    e.node("link").params.update(frames=3, tones=1)
    obj = p.scenes[0].data["objects"]
    obj[0]["geometry"] = {"size": [1.0, 1.0, 2.0], "offset": [0.0, 0.0, -1.8]}
    obj[1]["transform"]["position"] = [-50.0, 0.0, 1.8]
    ws = Workspace(tmp_path)

    def field():
        r = execute(ws.prepare(p, "main", targets=["link"]), tmp_path)
        return read_array(tmp_path / "runs" / r["runId"], r["outputs"]["link"]["cfr"])[0, 0, :, 0]

    original = field()
    expected = 299792458 / (4 * np.pi * 3.5e9 * np.asarray([40.0, 70.0]))
    # TX1's body is invisible to its own antenna but blocks TX2 for this receiver.
    np.testing.assert_allclose(abs(original), expected * [1, 10 ** (-18 / 20)], rtol=1e-12)
    obj[0]["antenna"] = {"array": {"rows": 2, "columns": 2}}
    obj[2]["antenna"] = {"array": {"columns": 2}, "steering": {"azimuth_deg": 180.0}}
    np.testing.assert_allclose(field() / original, np.sqrt([8.0, 2.0]), atol=1e-11)
    obj[0]["antenna"]["steering"] = {"azimuth_deg": 90.0}
    assert abs(field()[0]) < 1e-16
    obj[2]["antenna"]["array"]["polarization"] = "H"
    with pytest.raises(ValueError, match="polarimetric"):
        ws.prepare(p, "main", targets=["link"])


def test_ris_as_component_uses_same_aperture(tmp_path):
    p = Project.load(EXAMPLE.read_bytes())
    data = p.scenes[0].data
    e = p.experiment()
    e.clocks.channel = 1.6
    e.node("link").params.update(frames=3, tones=3, path_slots=2)
    panel = dict(yaw=0.0, rows=4, columns=3, bits=2, enabled=True)
    position = [-25.0, -10.0, 2.0]
    data["panels"] = [dict(id="surface", position=position, **panel)]
    ws = Workspace(tmp_path)

    def links():
        return execute(ws.prepare(p, "main", targets=["link"]), tmp_path, force=True)

    baseline = links()
    data["panels"] = []
    data["objects"].append(dict(id="surface", transform=dict(position=position), ris=panel))
    actual = links()
    assert actual["outputs"] == baseline["outputs"]
    paths = read_array(tmp_path / "runs" / actual["runId"], actual["outputs"]["link"]["paths"])
    assert np.any(paths[..., 5] == 4)


def test_sensor_uses_geometry_even_between_channel_updates(tmp_path):
    p = Project.load(EXAMPLE.read_bytes())
    e = p.experiment()
    e.clocks.geometry = 0.002
    e.clocks.sensor = 0.003
    ws = Workspace(tmp_path)
    r = execute(ws.prepare(p, "main", targets=["radar"]), tmp_path)
    obs = read_array(tmp_path / "runs" / r["runId"], r["outputs"]["radar"]["observations"])
    # Geometry at t=2 ms is already visible to the 3 ms sensor, but not the 4 ms state.
    assert obs[1, 0, 1] == pytest.approx(np.hypot(20.0, 16 - 0.002 * 10), abs=1e-12)
    assert len(obs) == 1067
    e.clocks.geometry = 0.0045
    with pytest.raises(ValueError, match="geometry clock"):
        ws.prepare(p, "main", targets=["radar"])
