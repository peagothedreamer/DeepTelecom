from pathlib import Path

import pytest

import deeptelecom as dt
from deeptelecom.catalog import MOTION, PRESETS
from deeptelecom.cli import main


@pytest.mark.parametrize("name", PRESETS + MOTION)
def test_builtins(name, tmp_path):
    out = tmp_path / "trial.yaml"
    assert main(["preset", name, "--out", str(out)]) == 0
    assert (
        out.read_bytes()
        == (Path(__file__).resolve().parents[1] / f"configs/{name}.yaml").read_bytes()
    )
    assert main(["preset", name, "--out", str(out)]) == 2
    if name in MOTION:
        assert dt.motion_preset(name) == dt.load_plan(out)
    else:
        config = dt.preset(name)
        assert dt.validate(config)["physical_validation"] == "unvalidated"
        config.radio.power_dbm = 62.0
        assert dt.preset(name).radio.power_dbm != 62.0


def test_unknown_file(tmp_path):
    assert main(["preset"]) == 0
    assert main(["preset", "../config", "--out", str(tmp_path / "x.yaml")]) == 2
    assert main(["preset", "ris", "--out", str(tmp_path / "x.json")]) == 2
    assert main(["preset", "ris"]) == 2
    with pytest.raises(ValueError):
        dt.preset("../over")
