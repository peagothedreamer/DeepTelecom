import json

import numpy as np
import pytest

from deeptelecom.channels import C

from . import solver


def scene(**options):
    return {
        "name": "Ten metres",
        "stations": [{"id": "a", "position": [0, 0, 2], "powerDbm": 30}],
        "receivers": [{"id": "b", "kind": "ue", "position": [10, 0, 2], "waypoints": []}],
        "serving": "a",
        "receiver": "b",
        "buildings": [],
        "panels": [],
        "simulation": {
            "frequencyGHz": 3.5,
            "bandwidthMHz": 20,
            "noiseFigureDb": 7,
            "rainRate": 0,
            "frames": 3,
            "duration": 2,
            "backend": "analytic",
            "reflectionOrder": 0,
            "gridSize": 8,
            **options,
        },
    }


def test_friis_thermal_and_interference():
    history = []
    request = scene()
    result = solver.solve(request, lambda f, m: history.append(f))
    assert history == sorted(history) and history[0] == 0 and history[-1] == 1
    frame = result["frames"][0]
    path = frame["paths"][0]
    assert path["kind"] == "los"
    assert path["delayNs"] == pytest.approx(33.35640952)
    assert path["gainDb"] == pytest.approx(-63.32914)
    assert result["frequenciesMHz"][32] == pytest.approx(3500)
    assert np.allclose(frame["cfrDb"], path["gainDb"])
    assert frame["powerDbm"] == pytest.approx(-33.32914)
    noise = 10 * np.log10(1.380649e-23 * 290 * 20e6 * 1e3) + 7
    assert result["sinrDb"][0] == pytest.approx(frame["powerDbm"] - noise)
    request["stations"].append({"id": "other", "position": [20, 0, 2], "powerDbm": 30})
    assert solver.solve(request)["sinrDb"][0] == pytest.approx(0, abs=1e-4)
    del request["stations"][1]
    request["simulation"]["noiseFigureDb"] += 4
    assert solver.solve(request)["sinrDb"][0] == pytest.approx(result["sinrDb"][0] - 4)
    json.dumps(result, allow_nan=False)


def test_grid_cell_centres_and_full_precision_extrema():
    request = scene()
    station = request["stations"][0]
    station["position"] = [170, -210, 1.5]
    grid = solver.solve(request)["coverage"]
    # South-eastern cell centre is (+210, -210) in an 8 × 8 grid.
    expected = 30 + 20 * np.log10(C / (4 * np.pi * 3.5e9 * 40))
    assert grid["values"][7] == pytest.approx(expected, abs=1e-10)
    assert grid["max"] == max(grid["values"]) and grid["min"] == min(grid["values"])
    request["buildings"] = [{"id": "campus", "position": [0, 0, 0], "size": [500, 500, 6]}]
    with pytest.raises(ValueError, match="No outdoor samples"):
        solver.solve(request)


def test_grid_mode_compatibility_and_limits():
    old = scene()
    direct = scene(coverageMode="direct")
    assert solver.validate_scene(old) == solver.validate_scene(direct) == old
    assert solver.solve(old)["coverage"]["mode"] == "direct"
    for size in (16, 48):
        rt = scene(backend="sionna", coverageMode="sionna", gridSize=size)
        assert solver.validate_scene(rt) == rt
    for invalid in (
        scene(coverageMode="other"),
        scene(coverageMode="sionna", gridSize=16),
        scene(backend="sionna", coverageMode="sionna", gridSize=15),
        scene(backend="sionna", coverageMode="sionna", gridSize=49),
    ):
        with pytest.raises(ValueError):
            solver.validate_scene(invalid)


def test_study_geometry_and_product_reuse():
    from .dependencies import product_keys

    def keys(request):
        return product_keys(solver._parse(request), include_coverage=True)

    original = scene()
    measured = {**original, "study": {"points": [[0, 0, 0], [3, 4, 0]]}}
    assert keys(measured) == keys(original)
    region = {"center": [20, -10], "extent": 4}
    edited = {**original, "study": {**measured["study"], "coverage": region}}
    assert solver.validate_scene(edited) == edited
    old, new = keys(original), keys(edited)
    assert {key for key in old if old[key] != new[key]} == {"coverage"}
    grid = solver.solve(edited)["coverage"]
    assert region.items() <= grid.items()
    distance = np.linalg.norm([16.5, -13.5, -0.5])
    expected = 30 + 20 * np.log10(C / (4 * np.pi * 3.5e9 * distance))
    assert grid["values"][0] == pytest.approx(expected, abs=1e-10)
    for bad in (
        {"points": [[0, 0, 0]] * 3},
        {"points": [], "coverage": {"center": [999, 0], "extent": 2}},
        {"points": [], "coverage": {"center": [0, 0], "extent": 0}},
    ):
        with pytest.raises(ValueError):
            solver.validate_scene({**original, "study": bad})


def test_fixed_rt_clearance_prevents_short_last_legs_without_changing_direct_maps():
    # In the original 171-block scene, this 16² cell was 5 cm from a wall.
    # A two-bounce path had an 0.088 m final leg. Its phi_r residual was
    # 4.243e-5 rad, above the SDK's unchanged 3.052e-5 rad cap.
    bounds = (np.array([[125, 15.05, 0]]), np.array([[145, 35, 10]]))
    grid, outside = solver.geom.coverage_grid(bounds, 16)
    cell = 8 * 16 + 12
    assert grid[cell].tolist() == [135, 15, 1.5] and outside[cell]
    assert not solver.geom.clear_of_surfaces(grid, bounds)[cell]
    points = np.array([[124, 20, 1.5], [125, 20, 10.5], [124.2, 35.8, 1.5]])
    assert solver.geom.clear_of_surfaces(points, bounds).tolist() == [True, False, True]


def test_rt_grid_batches_preflight_and_never_substitute_a_direct_map(monkeypatch):
    request = scene(backend="sionna", coverageMode="sionna", gridSize=48, reflectionOrder=4)
    calls = []

    def reject_grid(config, *, execution, local_scene=None):
        if execution:
            calls.append((config.scene.asset_sha256, len(config.receivers)))
            assert config.scene.asset_sha256 == local_scene.digest
            raise RuntimeError("Grid execution rejected")

    def skip_frames(c, bounds, order, rays, notify, grid=False):
        if c.receivers[0].name.startswith("probe"):
            assert grid
            return original(c, bounds, order, rays, notify, grid=False)
        return {"maxDepth": 4, "sceneSha256": "mock", "samplesPerSource": 20_000}

    original = solver.solver_rt.trace
    monkeypatch.setattr(solver, "capabilities", lambda: {"sionna": True})
    monkeypatch.setattr(solver.solver_rt, "trace", skip_frames)
    monkeypatch.setattr(solver.dt, "preflight", reject_grid)
    monkeypatch.setattr(solver.dt, "generate", lambda *a, **kw: pytest.fail("tracer launched"))
    monkeypatch.setattr(solver.geom, "coverage", lambda *a: pytest.fail("direct map substituted"))
    with pytest.raises(RuntimeError, match="Grid execution rejected"):
        solver.solve(request)
    assert len(calls) == 1 and calls[0][1] == solver.solver_rt._batch_size(1, 4)


def test_sionna_grid_checks_mesh_and_requires_a_detected_signal(monkeypatch):
    request = scene(backend="sionna", coverageMode="sionna", gridSize=16)
    monkeypatch.setattr(solver, "capabilities", lambda: {"sionna": True})
    info = {"maxDepth": 0, "sceneSha256": "scene", "samplesPerSource": 20_000}
    monkeypatch.setattr(solver.solver_rt, "trace", lambda *args: info)
    with pytest.raises(ValueError, match="no serving signal"):
        solver.solve(request)
    returns = iter([info, dict(info, sceneSha256="different")])
    monkeypatch.setattr(solver.solver_rt, "trace", lambda *args: next(returns))
    with pytest.raises(ValueError, match="geometry differs"):
        solver.solve(request)


def test_blockage_and_outdoor_mask():
    request = scene()
    request["buildings"] = [
        {"id": "block", "position": [4, 0, 0], "size": [2, 4, 5]},
        {"id": "far", "position": [-210, 150, 0], "size": [10, 10, 15]},
    ]
    result = solver.solve(request)
    assert result["coverage"]["values"][6 * 8] is None
    assert result["coverage"]["values"].count(None) == 1
    tap = result["frames"][0]["paths"][0]
    assert tap["kind"] == "penetration"
    assert tap["gainDb"] == pytest.approx(-81.32914)
    request["buildings"][0]["size"][2] = 1.5
    assert solver.solve(request)["frames"][0]["paths"][0]["kind"] == "los"


def test_doppler_motion_and_rain():
    request = scene(frames=5, frequencyGHz=28)
    request["receivers"][0].update(kind="uav", waypoints=[[10, 0, 2], [20, 0, 2], [10, 0, 2]])
    clear = solver.solve(request)
    assert [f["position"][0] for f in clear["frames"]] == [10, 15, 20, 15, 10]
    assert clear["dopplerHz"][0] == pytest.approx(-28e9 * 10 / C)
    assert clear["dopplerHz"][-1] == pytest.approx(+28e9 * 10 / C)
    request["simulation"]["rainRate"] = 50
    wet = solver.solve(request)
    assert 0 < clear["sinrDb"][0] - wet["sinrDb"][0] < 1
    assert wet["coverage"]["max"] < clear["coverage"]["max"]


def test_reflection_geometry_ris_and_cfr_from_taps():
    request = scene(reflectionOrder=1)
    request["buildings"] = [{"id": "wall", "position": [5, -5, 0], "size": [8, 2, 10]}]
    request["panels"] = [
        {
            "id": "p",
            "position": [5, 5, 2],
            "yaw": -90,
            "rows": 16,
            "columns": 16,
            "bits": 2,
            "enabled": True,
        }
    ]
    result = solver.solve(request)
    frame = result["frames"][0]
    paths = frame["paths"]
    assert len(paths) == 4
    assert [5, -4, 2] in [p["points"][1] for p in paths]
    assert [5, 0, 0] in [p["points"][1] for p in paths]
    assert paths[-1]["kind"] == "ris"
    offsets = (np.array(result["frequenciesMHz"]) - 3500) * 1e6
    h = sum(
        10 ** (p["gainDb"] / 20)
        * np.exp(1j * p["phaseRad"] - 2j * np.pi * offsets * p["delayNs"] * 1e-9)
        for p in paths
    )
    assert np.allclose(frame["cfrDb"], 20 * np.log10(abs(h)))
    request["panels"][0]["yaw"] = 90
    assert len(solver.solve(request)["frames"][0]["paths"]) == 3
    request["panels"][0]["enabled"] = False
    assert len(solver.solve(request)["frames"][0]["paths"]) == 3


def test_ris_carrier_matches_native_sdk_with_rain():
    import deeptelecom as dt

    request = scene(frequencyGHz=28, rainRate=50)
    request["panels"] = [
        dict(id="p", position=[5, 5, 2], yaw=-90, rows=12, columns=16, bits=2, enabled=True)
    ]
    direct = dt.SimulationConfig(
        scene=dt.SceneSpec(id="outdoor"),
        solver=dt.SolverConfig(backend="ris", device="cpu"),
        radio=dt.RadioConfig(frequency_hz=28e9),
        transmitters=[dt.Transmitter(name="TX", position_m=[0, 0, 2])],
        receivers=[dt.Receiver(name="RX", position_m=[10, 0, 2])],
        ris=dt.RISPanel(
            position_m=[5, 5, 2],
            normal=[0, -1, 0],
            rows=12,
            columns=16,
            bits=2,
            spacing_m=C / (2 * (28e9 + 10e6)),
        ),
        weather=dt.WeatherConfig(
            enabled=True,
            gas_enabled=False,
            fog_enabled=False,
            rain_rate_mm_h=50,
            elevation_mode="auto",
            polarization_tilt_deg=90,
        ),
        outputs=["ris"],
    )
    dt.preflight(direct, execution=True)
    expected = dt.RISBackend().solve(direct)["cfr"][0]
    result = solver.solve(request)
    paths = result["frames"][0]["paths"]
    h = sum(10 ** (p["gainDb"] / 20) * np.exp(1j * p["phaseRad"]) for p in paths)
    assert h == pytest.approx(expected, rel=1e-10, abs=1e-15)


@pytest.mark.parametrize(
    "changes", [{"backend": "gpu"}, {"reflectionOrder": 2}, {"frames": 257}, {"rainRate": np.nan}]
)
def test_invalid_scene(changes):
    with pytest.raises(ValueError):
        solver.validate_scene(scene(**changes))


@pytest.mark.parametrize(
    "changes",
    [
        {"gridSize": 257},
        {"frames": 1},
        {"reflectionOrder": 5, "backend": "sionna"},
        {"duration": 0},
        {"bandwidthMHz": 300, "frequencyGHz": 1},
        {"frequencyGHz": float("inf")},
    ],
)
def test_invalid_radio_limits(changes):
    with pytest.raises(ValueError):
        solver.validate_scene(scene(**changes))


def test_bad_identifiers_timing_and_near_field():
    request = scene()
    request["serving"] = "missing"
    with pytest.raises(ValueError, match="serving station"):
        solver.validate_scene(request)
    request = scene()
    request["receivers"][0]["waypoints"] = [[-10, 0, 2]]
    with pytest.raises(ValueError, match="wavelength"):
        solver.validate_scene(request)
    request["simulation"]["duration"] = 0.01
    with pytest.raises(ValueError, match="500 m/s"):
        solver.validate_scene(request)
    request = scene()
    request["buildings"] = [{"id": "a", "position": [0, 0, 0], "size": [4, 3, 8]}]
    with pytest.raises(ValueError, match="unique"):
        solver.validate_scene(request)


def test_disabled_reflections_and_candidate_limits():
    from . import solver_rt

    for tx in range(1, 9):
        for depth in range(5):
            count = solver_rt._batch_size(tx, depth)
            assert 1 <= count <= 256
            assert count * tx * solver_rt._SAMPLES * depth <= solver_rt._MAX_LANES
            assert count * tx * 4096 <= 2_000_000
    request = scene(frames=256)
    request["buildings"] = [
        {"id": f"b{i}", "position": [i + 20, 0, 0], "size": [0.5, 10, 20]} for i in range(257)
    ]
    with pytest.raises(ValueError):
        solver.validate_scene(request)


def test_no_fallback(monkeypatch):
    monkeypatch.setattr(
        solver, "capabilities", lambda: {"sionna": False, "sionnaReason": "RT unavailable"}
    )
    with pytest.raises(RuntimeError, match="RT unavailable"):
        solver.solve(scene(backend="sionna"))


def test_runtime_preflight_failure_aborts_before_trace(monkeypatch):
    calls = []

    def check(config, *, execution, local_scene=None):
        calls.append((execution, config.scene.id))
        if execution:
            assert local_scene is not None and local_scene.digest == config.scene.asset_sha256
            raise RuntimeError("RT execution rejected")

    monkeypatch.setattr(solver, "capabilities", lambda: {"sionna": True})
    monkeypatch.setattr(solver.dt, "preflight", check)
    monkeypatch.setattr(solver.dt, "generate", lambda *a, **kw: pytest.fail("tracer launched"))
    with pytest.raises(RuntimeError, match="RT execution rejected"):
        solver.solve(scene(backend="sionna"))
    assert calls == [(False, "outdoor"), (True, "local")]


@pytest.mark.rt
@pytest.mark.skipif(not solver.capabilities()["sionna"], reason="Sionna RT requires CPU LLVM")
def test_sdk_sionna_cpu_and_blocked_link():
    request = scene(backend="sionna", reflectionOrder=1)
    request["receivers"][0]["waypoints"] = [[12, 0, 2]]
    result = solver.solve(request)
    assert result["backend"] == "sionna"
    assert result["trace"]["device"] == "cpu"
    direct, ground = result["frames"][0]["paths"]
    assert direct["gainDb"] == pytest.approx(-63.32914)
    assert direct["dopplerHz"] == pytest.approx(-3.5e9 / C, rel=1e-5)
    assert ground["kind"] == "reflection"
    assert ground["points"][1] == pytest.approx([5, 0, 0], abs=1e-4)
    assert ground["gainDb"] < direct["gainDb"]
    offsets = (np.array(result["frequenciesMHz"]) - 3500) * 1e6
    for frame in result["frames"]:
        assert frame["detected"]
        h = np.zeros_like(offsets, complex)
        for ray in frame["paths"]:
            length = np.linalg.norm(np.diff(ray["points"], axis=0), axis=1).sum()
            assert ray["delayNs"] * C * 1e-9 == pytest.approx(length, abs=1e-4)
            h += 10 ** (ray["gainDb"] / 20) * np.exp(
                1j * ray["phaseRad"] - 2j * np.pi * offsets * ray["delayNs"] * 1e-9
            )
        power = 30 + 10 * np.log10(np.mean(abs(h) ** 2))
        assert frame["powerDbm"] == pytest.approx(power, abs=1e-9)
    assert result["coverage"] == solver.solve(scene())["coverage"]
    request["simulation"]["reflectionOrder"] = 0
    request["buildings"] = [{"id": "opaque", "position": [5, 0, 0], "size": [1, 4, 6]}]
    blocked = solver.solve(request)
    assert blocked["frames"][0]["paths"] == []
    assert not any(frame["detected"] for frame in blocked["frames"])
    assert blocked["sinrDb"] == [-300.0] * 3
    json.dumps(blocked, allow_nan=False)


@pytest.mark.rt
@pytest.mark.skipif(not solver.capabilities()["sionna"], reason="Sionna RT requires CPU LLVM")
def test_sionna_grid_matches_wideband_reflected_link():
    request = scene(backend="sionna", coverageMode="sionna", gridSize=16, reflectionOrder=1)
    request["stations"][0].update(position=[-15, -15, 10], powerDbm=18)
    request["receivers"][0]["position"] = [15, -15, 1.5]
    progress = []
    result = solver.solve(request, lambda fraction, message: progress.append(fraction))
    assert progress == sorted(progress) and progress[-1] == 1
    grid = result["coverage"]
    assert grid["mode"] == "sionna" and grid["heightM"] == 1.5 and grid["unit"] == "dBm"
    assert grid["sceneSha256"] == result["trace"]["sceneSha256"]
    assert grid["maxDepth"] == 1 and grid["powerDbm"] == 18
    assert grid["sampledCells"] == 256 and grid["detectedCells"] == 256
    assert grid["min"] == min(grid["values"]) and grid["max"] == max(grid["values"])
    frame = result["frames"][0]
    assert any(p["kind"] == "reflection" for p in frame["paths"])
    assert grid["values"][7 * 16 + 8] == pytest.approx(frame["powerDbm"], abs=1e-5)
    assert abs(grid["values"][7 * 16 + 8] - (18 + frame["paths"][0]["gainDb"])) > 0.1
    json.dumps(result, allow_nan=False)


@pytest.mark.rt
@pytest.mark.skipif(not solver.capabilities()["sionna"], reason="Sionna RT requires CPU LLVM")
def test_sionna_grid_selected_station_rain_and_blockage():
    request = scene(
        backend="sionna", coverageMode="sionna", gridSize=16, frequencyGHz=28, rainRate=50
    )
    request["stations"].append({"id": "serving", "position": [-225, -225, 1.5], "powerDbm": 21})
    request["serving"] = "serving"
    request["receivers"][0]["position"] = [-195, -225, 1.5]
    request["buildings"] = [{"id": "wall", "position": [-165, -225, 0], "size": [6, 6, 8]}]
    result = solver.solve(request)
    grid = result["coverage"]
    assert grid["sampledCells"] == 254 and 0 < grid["detectedCells"] < 254
    assert grid["clearanceM"] == 1 and grid["excludedNearSurfaceCells"] == 0
    assert grid["excludedIndoorCells"] == grid["excludedNearStationCells"] == 1
    values = grid["values"]
    # The first row contains the transmitter, a clear probe, the wall and a blocked probe.
    assert values[0] is values[2] is values[3] is None
    assert values[1] == pytest.approx(result["frames"][0]["powerDbm"], abs=1e-5)
    free_space = 21 + 20 * np.log10(C / (4 * np.pi * 28e9 * 30))
    assert 0 < free_space - values[1] < 1
    detected = [value for value in values if value is not None]
    assert len(detected) == grid["detectedCells"]
    assert (grid["min"], grid["max"]) == (min(detected), max(detected))
    json.dumps(result, allow_nan=False)
