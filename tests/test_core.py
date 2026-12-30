import importlib.util
import json
import os
from pathlib import Path

import jsonschema
import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.cli import main
from deeptelecom.config import parse
from deeptelecom.ris import combine, quantize
from deeptelecom.scenes import inspect_xml, write_room

ROOT = Path(__file__).resolve().parents[1]


def cfg(name):
    return dt.load_config(ROOT / "configs" / (name + ".yaml"))


rt = pytest.mark.skipif(importlib.util.find_spec("sionna") is None, reason="install [rt]")


@pytest.mark.parametrize(
    "name", ["indoor", "blocked", "reflector", "ris", "uav", "outdoor", "city"]
)
def test_shared_schema(name):
    c = cfg(name)
    web = json.loads((ROOT / "schemas/generate.json").read_text(encoding="utf8"))
    d = web["presets"]["munich" if name == "city" else name]
    assert d == c.model_dump()
    assert dt.SimulationConfig.model_json_schema().items() <= web["schema"].items()
    jsonschema.Draft202012Validator(web["schema"]).validate(d)
    assert dt.validate(c) == dt.validate(parse(json.dumps(d).encode(), "json"))


@pytest.mark.parametrize(
    "raw,fmt",
    [
        (b"radio: {frequency_hz: 2, frequency_hz: 3}", "yaml"),
        (b'{"radio":1,"radio":2}', "json"),
        (b"param: &a [*a]", "yaml"),
    ],
)
def test_duplicate(raw, fmt):
    with pytest.raises(ValueError, match="duplicate|alias"):
        parse(raw, fmt)


@pytest.mark.parametrize(
    "section,field,value",
    [
        ("radio", "frequency_hz", float("inf")),
        ("radio", "power_dbm", float("nan")),
        ("radio", "frequency_hz", "3.5 GHz"),
        ("solver", "samples", True),
        ("radio", "power_dbm", 71),
        ("antenna", "rows", 0),
        ("antenna", "synthetic_array", False),
        ("scene", "unit", "ft"),
        ("scene", "version", "2"),
        ("propagation", "diffraction", True),
        ("scene", "id", "local"),
        ("scene", "path", "in.xml"),
        ("weather", "enabled", True),
        ("radio", "offsets_hz", [100]),
        ("solver", "max_depth", 18),
        ("radio", "frequency", 3500),
        ("radio", "subcarriers", 0),
        ("scene", "material", {"min_hz": 5e9}),
    ],
)
def test_invalid(section, field, value):
    obj = cfg("indoor").model_dump()
    obj[section][field] = value
    with pytest.raises(ValueError):
        dt.validate(dt.SimulationConfig.model_validate(obj))


def test_bad_geometry_and_budget():
    c = cfg("indoor")
    c.receivers[0].name = "BS"
    with pytest.raises(ValueError):
        dt.validate(c)
    c = cfg("indoor")
    c.antenna.columns = c.antenna.rows = 16
    with pytest.raises(ValueError, match="budget"):
        dt.validate(c)


@rt
@pytest.mark.rt
def test_real_rt():
    from tools.rt_check import run

    assert run()["runs"]["blocked"]["count"] == 0


@pytest.mark.gpu
@pytest.mark.skipif(os.environ.get("DEEPTELECOM_GPU") != "1", reason="dedicated GPU process")
def test_real_gpu():
    from tools.rt_check import run

    assert run("gpu")["runs"]["reflector"]["count"] == 2


@rt
@pytest.mark.rt
def test_cli_and_replay(tmp_path):
    path = tmp_path / "run"
    assert main(["generate", str(ROOT / "configs/indoor.yaml"), "--out", str(path)]) == 0
    assert main(["inspect", str(path)]) == main(["verify", str(path)]) == 0
    bundle = dt.load(path)
    c = cfg("indoor")
    r = dt.generate(c)
    np.testing.assert_array_equal(bundle.data["cir"], r.data["cir"])
    assert dt.replay(path, tmp_path / "copy")["within_tolerance"]
    assert (path / "config.yaml").read_bytes() == (ROOT / "configs/indoor.yaml").read_bytes()
    with pytest.raises(FileExistsError):
        r.export(path)
    assert dt.verify(path)["integrity"] == "PASS"


@rt
@pytest.mark.rt
def test_many_links(tmp_path):
    c = cfg("indoor")
    c.transmitters.append(dt.Transmitter(name="B", position_m=[0, 1, 1.5], power_dbm=45))
    c.receivers.append(dt.Receiver(name="Y", position_m=[9, 2, 1.5], associated_tx="B"))
    c.antenna.columns = 2
    c.propagation.specular = True
    c.solver.samples = 50000
    d = dt.generate(c).data
    assert d["cir"].shape[:4] == (2, 2, 2, 2)
    for idx in np.ndindex(2, 2):
        i, j = idx
        z = d["cir"][i, :, j]
        tau = d["tau_s"][i, j]
        h = np.sum(z * np.exp(-2j * np.pi * d["offsets_hz"][7] * tau), -1)
        np.testing.assert_allclose(d["cfr"][i, :, j, :, 7], h, atol=1e-14)
        assert d["power_dbm"][idx] == pytest.approx(
            [30, 45][j] + 10 * np.log10((abs(z) ** 2).sum() / 4)
        )
    assert d["best_power_tx"][0] == 1


@rt
@pytest.mark.rt
def test_weather_pair(tmp_path):
    c = cfg("outdoor")
    base = dt.generate(c)
    path = base.export(tmp_path / "clear")
    c.weather.rain_rate_mm_h = 25
    rain = dt.generate(c, parent=path)
    assert rain.manifest["cache"]["run_id"] == base.manifest["run_id"]
    np.testing.assert_array_equal(rain.data["a_raw"], base.data["a_raw"])
    assert rain.data["power_dbm"][0, 0] < base.data["power_dbm"][0, 0]
    c.radio.frequency_hz = 60e9
    assert dt.generate(c, parent=path).manifest["cache"] is None
    c = cfg("indoor")
    first = dt.generate(c)
    c.scene.material = dt.MaterialSpec(conductivity_s_m=0.02)
    assert dt.generate(c, parent=first.export(tmp_path / "room")).manifest["cache"] is None


@rt
@pytest.mark.rt
def test_local_scene(tmp_path):
    c = cfg("indoor")
    xml = write_room(c.scene, tmp_path)
    asset = inspect_xml(xml)
    c.scene = dt.SceneSpec(id="local", asset_sha256=asset.digest)
    with pytest.raises(ValueError):
        dt.generate(c)
    d = dt.generate(c, local_scene=asset)
    assert d.data["valid"].sum() == 1
    with (tmp_path / "room.ply").open("ab") as f:
        f.write(b"\n")
    with pytest.raises(ValueError):
        dt.generate(c, local_scene=asset)
    xml.write_text('<scene><include filename="test.xml"/></scene>')
    with pytest.raises(ValueError):
        inspect_xml(xml)


def test_ris_algebra():
    ones = np.ones(2)
    assert combine(0, ones, ones, np.zeros(2), 1) == 2
    assert abs(combine(0, ones, ones, np.array([0, np.pi]), 1)) < 2e-16
    assert combine(0.5j, ones, ones, np.ones(2), 0) == 0.5j
    assert len(np.unique(quantize(np.arange(50.0), 2))) == 4


@pytest.mark.parametrize("size,pos", [(1, 1.5), (8, 2.0), (16, 3.0), (23, 4.0)])
def test_scaled_ris(size, pos):
    c = cfg("ris")
    c.ris.rows = c.ris.columns = size
    c.ris.position_m[1] = pos
    d = dt.generate(c).data
    fc = c.radio.frequency_hz
    # Independent sum of projected effective apertures and Friis LOS.
    field = 299792458 / (4 * np.pi * fc * np.hypot(10, 0.5))
    for i, j in np.ndindex(size, size):
        x = 5 - (j - (size - 1) / 2) * 0.04
        z = 2.5 + (i - (size - 1) / 2) * 0.04
        a = np.linalg.norm([x, pos, z - 2])
        b = np.linalg.norm([x - 10, pos, z - 1.5])
        field += 0.9 * 0.04**2 * pos / (4 * np.pi * (a * b) ** 1.5)
    assert abs(d["cfr"][4]) == pytest.approx(field, rel=1e-12)
    assert d["coverage_dbm"][1, 10] == pytest.approx(d["power_dbm"][4])
    c.ris.mode = "off"
    off = dt.generate(c).data
    np.testing.assert_array_equal(off["direct"], off["cfr"])
    c.propagation.los = False
    assert np.all(dt.generate(c).data["cfr"] == 0)


def test_ris_modes():
    c = cfg("ris")
    c.ris.rows = c.ris.columns = 2
    c.ris.mode = "codebook"
    c.ris.codebook = [[[0, 0], [0, 0]], [[0, 1], [2, 3]]]
    c.ris.code_index = 1
    d = dt.generate(c).data
    c.ris.mode = "gradient"
    c.ris.gradient_rad = [2, 1]
    c.ris.code_index = c.ris.codebook = None
    np.testing.assert_allclose(d["cfr"], dt.generate(c).data["cfr"])
    c.ris.mode = "fixed"
    with pytest.raises(ValueError):
        dt.validate(c)


@pytest.mark.parametrize("which", ["ris", "uav"])
def test_integrity(tmp_path, which):
    p = dt.generate(cfg(which)).export(tmp_path / "bundle")
    assert dt.verify(p)["internal_consistency"] == "PASS"
    (p / "report.md").write_text("changed")
    with pytest.raises(ValueError, match="checksum"):
        dt.load(p)
