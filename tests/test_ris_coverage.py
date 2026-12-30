from pathlib import Path

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.bundle import read, write
from deeptelecom.cli import main
from deeptelecom.ris_coverage import summarize

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "configs/ris_blocked.yaml"


def test_map_fixed_program_and_reference():
    c = dt.load_config(CFG)
    g = dt.CoverageGrid(x_m=[8, 11], y_m=[-3, 1], z_m=1.5, columns=4, rows=5, threshold_dbm=-65)
    d = dt.coverage(c, g)
    r = dt.generate(c)
    assert d["selected_cfr"][3, 2] == pytest.approx(r.data["coverage_cfr"][1, 10], abs=1e-14)
    assert d["off_cfr"][3, 2] == 0
    # Every grid point must match a single-probe simulation with the original controls.
    fixed = dt.freeze_ris(c)
    fixed.ris.cut_half_span_m = 0.0
    for i, j in ((0, 0), (0, 3), (2, 2), (4, 1)):
        fixed.receivers[0].position_m = [d["x_m"][j].item(), d["y_m"][i].item(), g.z_m]
        p = dt.RISBackend().solve(fixed)
        np.testing.assert_allclose(d["selected_cfr"][i, j], p["coverage_cfr"][1, 10], atol=1e-14)
        np.testing.assert_allclose(d["off_cfr"][i, j], p["coverage_cfr"][0, 10], atol=1e-14)
    assert summarize(g, d)["new_service"] > 0
    c.ris.mode = "off"
    off = dt.coverage(c, g)
    np.testing.assert_array_equal(off["off_cfr"], off["selected_cfr"])


def test_outside_mask_budget():
    c = dt.load_config(CFG)
    g = dt.CoverageGrid(x_m=[4, 6], y_m=[0, 4], z_m=1.5, columns=3, rows=5)
    d = dt.coverage(c, g)
    assert not d["valid"][0, 1]
    assert not d["valid"][-2:].any()
    assert summarize(g, d)["valid_probes"] == 7
    with pytest.raises(ValueError, match="budget"):
        dt.coverage(c, g.model_copy(update={"rows": 1024, "columns": 1024}))
    with pytest.raises(ValueError, match="valid probes"):
        dt.coverage(c, g.model_copy(update={"y_m": [4, 6]}))


def test_map_archive(tmp_path):
    folder = tmp_path / "map"
    assert (
        main(
            [
                "ris",
                "map",
                str(CFG),
                "--out",
                str(folder),
                "--x-m",
                "6",
                "11",
                "--y-m",
                "-3",
                "2",
                "--z-m",
                "1.5",
                "--columns",
                "5",
                "--rows",
                "4",
            ]
        )
        == 0
    )
    assert dt.verify_map(folder)["valid_probes"] == 20
    m = read(folder / "map.json")
    m["summary"]["valid_probes"] = 7
    write(folder / "map.json", m)
    assert main(["ris", "verify-map", str(folder)]) == 2
