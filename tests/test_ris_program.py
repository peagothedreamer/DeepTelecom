"""Verify the physical command file independently of the bundle and its hash."""

import csv
from pathlib import Path

import pytest

import deeptelecom as dt
from deeptelecom.bundle import hash_file, read, write
from deeptelecom.cli import main


@pytest.mark.parametrize("case", ["ris", "ris_table", "ris_blocked"])
def test_exported_program(tmp_path, case):
    c = dt.preset(case)
    if case == "ris_table":
        c.ris.response_table.voltage_v = [0.3, 1.8]
    inp = tmp_path / "input.json"
    write(inp, c.model_dump())
    target = tmp_path / "program"
    assert main(["ris", "optimize", str(inp), "--out", str(target)]) == 0
    assert main(["ris", "verify-program", str(target)]) == 0
    status = dt.verify_program(target)
    assert status["cells"] == c.ris.rows * c.ris.columns
    assert status["physical_validation"] == "unvalidated"
    path = target / "commands.csv"
    saved = path.read_bytes()
    record = target / "comparison.json"
    original = read(record)
    with path.open(newline="", encoding="utf8") as stream:
        commands = list(csv.reader(stream))
    for col in range(5):
        changed = [r.copy() for r in commands]
        changed[1][col] = "789"
        with path.open("w", newline="", encoding="utf8") as stream:
            csv.writer(stream).writerows(changed)
        write(record, original | {"commands_sha256": hash_file(path)})
        with pytest.raises(ValueError, match="command"):
            dt.verify_program(target)
    path.write_bytes(saved)
    write(record, original | {"optimized_carrier_dbm": 0})
    with pytest.raises(ValueError, match="power"):
        dt.verify_program(target)
    write(record, original)
    q = read(target / "optimized.json")
    q["ris"]["amplitude"] = 0.01
    write(target / "optimized.json", q)
    write(record, original | {"optimized_sha256": hash_file(target / "optimized.json")})
    with pytest.raises(ValueError, match="config"):
        dt.verify_program(target)


def test_original_yaml_and_profile(tmp_path):
    import numpy as np

    source = Path(__file__).resolve().parents[1] / "configs" / "ris_calibration.yaml"
    c = dt.load_config(source)
    d = dt.RISBackend().solve(c)
    z = d["h_br"][0] * d["h_ru"][0] * c.ris.amplitude
    plan = dt.ris_probe(c)
    y = np.array(
        [z @ np.exp(0.5j * np.pi * dt.pilot_states(plan, k).ravel()) for k in range(plan["order"])]
    )
    model = dt.fit_panel(c, y, source="synthetic_test")
    profile = tmp_path / "first.json"
    write(profile, model.model_dump())
    out = tmp_path / "product"
    assert main(["ris", "optimize", str(source), "--profile", str(profile), "--out", str(out)]) == 0
    assert dt.verify_program(out)["cells"] == 64
    write(out / "profile.json", model.model_dump() | {"amplitude_scale": np.zeros((8, 8)).tolist()})
    with pytest.raises(ValueError, match="profile"):
        dt.verify_program(out)
