from pathlib import Path

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.cli import main

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "configs/ris_mimo.yaml"


@pytest.mark.parametrize("objective", ["sum", "worst", "reference"])
def test_scan_uses_geometry_once_per_association(objective):
    c = dt.load_config(CFG)
    c.receivers[0].associated_tx = "west"
    c.ris.bits = 2
    q, r = dt.scan_codebook(c, objective)
    assert c.ris.mode == "focus"
    assert q.ris.mode == "fixed"
    rows = []
    for j, n in enumerate(c.receivers):
        a = c.model_copy(deep=True)
        a.ris.target_rx = n.name
        a.ris.target_tx = c.transmitters[j].name
        data = dt.RISBackend().solve(a)
        levels = [10 ** (data["mimo_power_dbm"][k, 2, k, 1] / 10) for k in (0, 1)]
        rows.append(np.mean(levels, axis=1))
    expected = np.array(rows)
    np.testing.assert_allclose(r["candidate_by_link_dbm"], 10 * np.log10(expected), atol=1e-10)
    metric = {"sum": expected.sum(1), "worst": expected.min(1), "reference": expected[:, 1]}[
        objective
    ]
    assert r["selected"] == metric.argmax()
    result = dt.generate(q).data
    selected = [np.mean(10 ** (result["mimo_power_dbm"][k, 2, k, 1] / 10)) for k in (0, 1)]
    np.testing.assert_allclose(selected, expected[r["selected"]], atol=0, rtol=1e-11)


def test_scan_with_hardware_table(tmp_path):
    c = dt.load_config(ROOT / "configs/ris_table.yaml")
    c.ris.mode = "codebook"
    c.ris.state_index = None
    c.ris.code_index = 1
    c.ris.codebook = [np.zeros((2, 3)).tolist(), np.full((2, 3), 3.1).tolist()] * 2
    q, r = dt.scan_codebook(c)
    assert q.ris.code_index == r["selected"] < 2
    for k in range(4):
        c.ris.code_index = k
        power = dt.RISBackend().solve(c)["power_dbm"]
        assert r["candidate_by_link_dbm"][k][0] == pytest.approx(
            10 * np.log10(np.mean(10 ** (power / 10))), abs=1e-10
        )
    assert main(["ris", "scan", str(CFG), "--out", str(tmp_path / "result")]) == 0
    dt.verify(tmp_path / "result/result")
    c.ris.code_index = 90
    with pytest.raises(ValueError):
        dt.scan_codebook(c)
