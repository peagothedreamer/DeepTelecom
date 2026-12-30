"""Compare inverse-ray camera pixels with analytic projection of the eight box corners."""

from itertools import product
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial import ConvexHull

from deeptelecom.experiments import Project, Workspace, execute, verify
from deeptelecom.experiments.storage import read_array


def scene():
    return Project.load((Path(__file__).parents[1] / "examples/optical_world.json").read_bytes())


def capture(tmp_path, project, targets=None):
    ws = Workspace(tmp_path)
    r = execute(ws.prepare(project, "main", targets=targets), tmp_path, force=True)
    folder = tmp_path / "runs" / r["runId"]
    check = verify(folder, r["sha256"])
    assert check["physicalValidation"] == "unvalidated" and check["integrity"] == "PASS"
    values = {
        name: {k: read_array(folder, item) for k, item in items.items()}
        for name, items in r["outputs"].items()
    }
    return r, values


def silhouette(centre, size, *, width=91, height=61):
    xyz = np.array(centre) + np.array(size) * np.array(list(product((-0.5, 0.5), repeat=3)))
    # Forward perspective projection with horizontal FOV = 90 degrees.
    xy = -0.5 * width * xyz[:, 1:] / xyz[:, 0, None]
    hull = ConvexHull(xy)
    y, x = np.indices((height, width))
    point = np.stack([x - (width - 1) / 2, y - (height - 1) / 2], axis=2)
    return np.all(point @ hull.equations[:, :2].T + hull.equations[:, 2] < 1e-10, axis=2)


def expected_image(y):
    image = np.zeros((61, 91), np.uint8)
    image[silhouette([10, y, 0], [2, 2, 2])] = 204
    image[silhouette([5, 0, 0], [1, 1.5, 3])] = 51
    image[silhouette([5, 3, 0], [0.6, 0.6, 2])] = 128
    return image


def test_vehicle_projection_occlusion_and_shared_rf_and_sensor_timeline(tmp_path):
    r, x = capture(tmp_path, scene())
    frames = x["camera"]["pixels"]
    assert frames.shape == (10, 61, 91)
    np.testing.assert_allclose(x["camera"]["time"], 0.025 + np.arange(10) / 10, atol=1e-15)
    trajectory = x["channel"]["trajectory"]
    np.testing.assert_allclose(x["range"]["truth"][:, 0, :3], trajectory[:, 0])
    np.testing.assert_allclose(
        x["range"]["observations"][:, 0, 1], np.hypot(10, np.linspace(-4, 4, 11))
    )
    for j, image in enumerate(frames):
        y = -4 + 0.8 * j
        # offset=25 ms. Geometry holds for 50 ms, so the camera has the channel state at index 4*j+1.
        np.testing.assert_allclose(trajectory[4 * j + 1, 0], [10, y, 1.5], atol=2e-15)
        np.testing.assert_array_equal(image, expected_image(y))
        reference = 299792458 / (4 * np.pi * 3.5e9 * np.hypot(10, y))
        attenuation = 18 if 0.45 * abs(y) < 0.75 else 0
        gain = abs(x["channel"]["cfr"][4 * j + 1, 0, 0, 16])
        assert -20 * np.log10(gain / reference) == pytest.approx(attenuation, abs=1e-11)
        valid, mass, u, v = x["moments"]["features"][j]
        rows, cols = np.where(image == 204)
        if len(rows):
            assert valid == 1 and mass == pytest.approx(0.8 * len(rows) / image.size)
            assert u == pytest.approx((cols.mean() + 0.5) / 91)
            assert v == pytest.approx((rows.mean() + 0.5) / 61)
        else:
            assert not any((valid, mass, u, v))
    assert not (frames[5] == 204).any() and (frames[0] == 204).any() and (frames[9] == 204).any()
    meta = r["outputs"]["camera"]["pixels"]
    assert meta["fs"] == 10 and meta["t0"] == 0.025 and meta["role"] == "observation"
    assert meta["attrs"]["focal_length_px"] == pytest.approx(45.5)
    assert set(meta["attrs"]) == {
        "period_s",
        "focal_length_px",
        "principal_point_px",
        "pixel_axes",
        "projection",
        "read_noise_dn",
    }
    assert r["outputs"]["moments"]["features"]["role"] == "observation"


def test_visual_only_moving_blocker_and_moving_mount(tmp_path):
    p = scene()
    objects = p.scenes[0].data["objects"]
    car = objects[1]
    car["transform"]["position"] = [10, 0, 1.5]
    del car["motion"]
    wall = objects[2]
    wall["geometry"]["rf"] = False
    wall["transform"]["position"] = [5, -4, 0]
    wall["motion"] = dict(waypoints=[[5, 4, 0]])
    _, x = capture(tmp_path, p)
    np.testing.assert_allclose(x["channel"]["cfr"], np.repeat(x["channel"]["cfr"][:1], 41, axis=0))
    pix = x["camera"]["pixels"]
    assert (pix[0, 30, 45], pix[5, 30, 45], pix[9, 30, 45]) == (204, 51, 204)
    objects.append(
        dict(
            id="platform",
            visual="robot",
            transform=dict(position=[0, 0, 1.5]),
            motion=dict(waypoints=[[0, 1, 1.5]]),
        )
    )
    p.experiment().node("camera").params["mount"] = "platform"
    _, moved = capture(tmp_path, p, ["camera"])
    np.testing.assert_array_equal(moved["camera"]["pixels"][0], pix[0])
    assert not np.array_equal(moved["camera"]["pixels"][-1], pix[-1])


def test_camera_orientation_depth_and_sensor_offset(tmp_path):
    p = scene()
    e = p.experiment()
    c = e.node("camera").params
    c.update(width=61, height=61, offset_s=0.0)

    def images(**changes):
        c.update(changes)
        return capture(tmp_path, p, ["camera"])[1]["camera"]["pixels"]

    a = images()
    np.testing.assert_array_equal(images(roll_deg=90), np.rot90(a, axes=(1, 2)))
    assert not images(roll_deg=0, azimuth_deg=180).any()
    assert not images(azimuth_deg=0, elevation_deg=90).any()
    assert not images(elevation_deg=0, far_m=4).any()
    assert images(far_m=20, near_m=6)[5, 30, 30] == 0
    e.clocks.sensor = 0.013
    b = images(near_m=0.05, offset_s=0.03)
    assert len(b) == 75
    np.testing.assert_array_equal(b[0], b[1])
    assert not np.array_equal(b[1], b[2])
    # Last exposure crosses the internal batch boundary and samples the same held geometry.
    np.testing.assert_array_equal(b[64], b[65])


def test_seeded_camera_noise_and_budget_failures(tmp_path):
    p = scene()
    e = p.experiment()
    c = e.node("camera").params
    c.update(noise_dn=2.0, width=149, height=103)

    def images():
        return capture(tmp_path, p, ["camera"])[1]["camera"]["pixels"]

    a = images()
    np.testing.assert_array_equal(a, images())
    e.seed += 1
    assert not np.array_equal(a, images())
    values = a[:, 40:60, 68:80].ravel()
    assert abs(values.mean() - 51) < 0.2
    assert values.std() == pytest.approx(2.0, abs=0.18)
    ws = Workspace(tmp_path)
    for key, value in (
        ("width", 16384),
        ("mount", "missing"),
        ("offset_s", 1.1),
        ("radiance", {"missing": 0.5}),
        ("near_m", 1234),
    ):
        bad = p.model_copy(deep=True)
        bad.experiment().node("camera").params[key] = value
        if key == "width":
            bad.experiment().node("camera").params["height"] = 16384
        with pytest.raises(ValueError):
            ws.prepare(bad, "main", targets=["camera"])
    e.budget.memory_bytes = 1024
    with pytest.raises(ValueError, match="budget"):
        ws.prepare(p, "main", targets=["camera"])
    e.budget.memory_bytes = 128 << 20
    c["offset_m"] = [5, 0, 0]
    with pytest.raises(ValueError, match="inside an optical"):
        images()
