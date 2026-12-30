from dataclasses import replace

import numpy as np
import pytest

from deeptelecom.propagation_calibration import Calibration, fit, free_space_db, predict
from tools.indoor_calibration import Point, compare, parse_table, split
from tools.indoor_data import load_table

F = 3.5e9
HEADER = "Coord.,Distance (m),Num_brick_wall,Num_wood_wall,Num_glass_wall,Num_drywall,Num_column,PL (dB),Comments\n"


def test_isotropic_inverse_power_and_signed_offset():
    d = np.array([1.0, 5.0, 30.0])
    attenuation = (299792458 / (4 * np.pi * F * d)) ** 2
    y = -10 * np.log10(attenuation)
    np.testing.assert_allclose(free_space_db(d, F), y, atol=2e-13, rtol=0)
    model = fit(d, y - 4, frequency_hz=F)
    assert model.bias_db == pytest.approx(-4)
    np.testing.assert_allclose(predict(model, d), y - 4)


def test_recovers_separate_nonnegative_losses_and_serializes():
    d = np.array([1, 2, 4, 6, 9, 10])
    x = {"brick": np.array([0, 0, 1, 1, 2, 0]), "wood": np.array([0, 1, 0, 1, 1, 2])}
    y = free_space_db(d, F) - 1.75 + 3 * x["brick"] + 4 * x["wood"]
    m = fit(d, y, x, frequency_hz=F)
    assert m.bias_db == pytest.approx(-1.75)
    assert m.loss_per_crossing_db == pytest.approx({"wood": 4, "brick": 3})
    restored = Calibration.model_validate_json(m.model_dump_json())
    np.testing.assert_allclose(predict(restored, d, dict(reversed(list(x.items())))), y)
    with pytest.raises(ValueError, match="Names"):
        predict(m, d, {"wood": x["wood"]})
    restored.loss_per_crossing_db["brick"] = -1
    with pytest.raises(ValueError):
        predict(restored, d, x)


def test_nnls_refits_intercept_and_marks_unobserved_features():
    d = [1, 2, 3]
    x = {"stone": [0, 1, 2], "glass": [0, 0, 0]}
    m = fit(d, free_space_db(d, F) + [8, 5, 2], x, frequency_hz=F)
    assert m.loss_per_crossing_db == {"stone": 0, "glass": 0}
    assert m.bias_db == pytest.approx(5)
    assert m.absent_in_training == ("glass",)
    with pytest.raises(ValueError, match="Unseen"):
        predict(m, [2], {"stone": [1], "glass": [1]})
    np.testing.assert_allclose(
        predict(m, [2], {"stone": [1], "glass": [1]}, allow_unsupported=True),
        free_space_db([2], F) + 5,
    )
    with pytest.raises(ValueError, match="identifiable"):
        fit(d, [30, 40, 50], {"brick": [1, 1, 1]}, frequency_hz=F)
    with pytest.raises(ValueError, match="identifiable"):
        fit(d, [30, 40, 50], {"brick": [0, 1, 2], "glass": [0, 2, 4]}, frequency_hz=F)


@pytest.mark.parametrize(
    ("d", "y", "f", "counts"),
    [
        ([0], [50], F, None),
        ([1], [np.nan], F, None),
        ([1], [0], F, None),
        ([], [], F, None),
        ([True], [50], F, None),
        ([1], [50], np.inf, None),
        ([1], [50], 0, None),
        ([1], [50], True, None),
        ([1, 2], [50], F, None),
        ([1], [50], F, {"wood": [-1]}),
        ([1, 2], [50, 60], F, {"wood": [0, 0.5]}),
        ([1], [50], F, {"wood": [0, 1]}),
        ([[1]], [50], F, None),
        ([1 + 1j], [50], F, None),
        ([1], [50], F, {"glass": [np.inf]}),
    ],
)
def test_fit_rejects_invalid_observations(d, y, f, counts):
    with pytest.raises(ValueError):
        fit(d, y, counts, frequency_hz=f)


def test_pinned_tables_and_quality_audit(tmp_path):
    (tmp_path / "sse_1.csv").write_text(HEADER, encoding="utf8")
    with pytest.raises(ValueError, match="unexpected source"):
        load_table(tmp_path, "sse_1")
    raw = HEADER + (
        "M-10,1,0,0,0,0,0,52,Receiver reference at  -30 dBm\n"
        ",,,,,,,,\n"
        "N-9,1,0,0,0,0,0,-60,\n"
        "N-8,2,0,0,,0,0,70,\n"
        "N-7,81,0,0,0,0,0,70,\n"
        "N-6,4,0,0,nan,0,0,70,\n"
        "N-5,5,0,0,1.5,0,0,70,\n"
        "N-4,6,0,0,0,0,0,inf,\n"
    )
    points, review = parse_table("sse_1", raw)
    assert len(points) == 1 and review["input_rows"] == 8
    assert [e["reason"] for e in review["excluded"]] == [
        "empty",
        "nonpositive path loss",
        "invalid Num_glass_wall",
        "inconsistent grid distance",
        "invalid Num_glass_wall",
        "invalid Num_glass_wall",
        "invalid path loss",
    ]
    assert review["comments_retained"] == {"Receiver reference at -30 dBm": 1}
    assert points[0].counts == (0, 0, 0, 0, 0, 0)
    with pytest.raises(ValueError, match="Duplicate"):
        parse_table("sse_1", raw + "M-10,1,0,0,0,0,0,72,\n")
    with pytest.raises(ValueError, match="header"):
        parse_table("sse_1", raw.replace("PL (dB)", "Prx (dBm)"))
    with pytest.raises(ValueError, match="width"):
        parse_table("sse_1", raw + "N-3,7,0,0,0,0,0,44,reference,extra\n")


def test_shared_sites_guard_row_and_no_target_leakage():
    rows = [
        Point("sse", h, f"A-{y}", float(y), (y % 2, 0, 0, 0, 0, 0), 60 + y + h)
        for h in (1, 2)
        for y in range(1, 11)
    ]
    train, test, gap = split(rows, "sse", transfer=False)
    assert (len(train), len(test), len(gap)) == (12, 6, 2)
    assert {p.coord for p in gap} == {"A-7"}
    assert {p.coord for p in test} == {"A-8", "A-9", "A-10"}
    report, _ = compare(train, test, gap)
    changed, _ = compare(train, [replace(p, loss_db=p.loss_db + 50) for p in test], gap)
    assert report["offset"] == changed["offset"] and report["walls"] == changed["walls"]
    assert report["metrics"] != changed["metrics"]
    with pytest.raises(ValueError, match="overlap"):
        compare(train, [replace(train[0], height=2)], gap)
    extras = [replace(p, building="library") for p in rows]
    a, b, g = split(rows + extras, "sse", transfer=True)
    assert a == extras and b == rows and g == []
