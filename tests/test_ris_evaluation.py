"""An unseen sweep may be scored but cannot alter a fitted link profile."""

import csv
import json

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.cli import main


def fixture():
    c = dt.preset("ris_flight")
    rng = np.random.default_rng(45)
    t = np.arange(64) / 50
    pos = np.column_stack([t / 5, 0.1 * t, 2 + t / 10])
    tr = dt.PanelTrack(t, pos, np.zeros_like(pos), rng.integers(2, size=(len(t), 12, 10)))
    h, a = dt.link_observables(c, tr, [0, 0, 2])
    y = 20 * np.log10(abs(h)) + 23
    profile = dt.fit_link(
        c, h, a, y, ["lab"] * 32 + ["floor"] * 32, nominal_gain_db=31.0, source_id="synthetic"
    )
    return c, tr, y, profile


def test_evaluate_predicts_without_using_labels():
    c, tr, y, model = fixture()
    first, score = model.evaluate(c, tr, [0, 0, 2], y + 1, group="fresh")
    second, other = model.evaluate(c, tr, [0, 0, 2], y - 3, group="other")
    for k in first:
        np.testing.assert_array_equal(first[k], second[k])
    assert score["corrected"]["mae_db"] == pytest.approx(1)
    assert score["corrected"]["signed_mean_db"] == pytest.approx(-1)
    assert score["nominal"]["mae_db"] == pytest.approx(7)
    assert other["corrected"]["mae_db"] == pytest.approx(3)
    assert score["training_median"]["mae_db"] == pytest.approx(np.mean(abs(y + 1 - np.median(y))))
    assert score["physical_validation"] == "unvalidated"
    for group, obs in [
        (" floor ", y + 1),
        ("new", y),
        ("new", y[:32]),
        ("new", y + 0j),
        ("new", y * np.nan),
    ]:
        with pytest.raises(ValueError):
            model.evaluate(c, tr, [0, 0, 2], obs, group=group)
    smaller = dt.PanelTrack(**{k: v[:32] for k, v in vars(tr).items()})
    with pytest.raises(ValueError, match="reused"):
        model.evaluate(c, smaller, [0, 0, 2], y[:32], group="alias")


def test_legacy_profile_can_predict_but_not_claim_holdout():
    c, tr, y, p = fixture()
    raw = p.model_dump(exclude={"training_median_db", "observation_sha256"})
    model = dt.LinkCalibration.model_validate(raw)
    assert len(model.predict(c, tr, [0, 0, 2])["s21_db"]) == 64
    with pytest.raises(ValueError, match="refit"):
        model.evaluate(c, tr, [0, 0, 2], y, group="test")
    with pytest.raises(ValueError, match="index"):
        tr.snapshot(c, True)


def test_observed_flight_cli(tmp_path):
    c, tr, y, profile = fixture()
    config, model, track, obs = (
        tmp_path / n for n in ("config.json", "profile.json", "track.npz", "data.csv")
    )
    config.write_text(c.model_dump_json())
    model.write_text(profile.model_dump_json())
    np.savez(track, **vars(tr))
    result = tmp_path / "result"
    command = [
        "ris",
        "flight",
        str(config),
        "--track",
        str(track),
        "--profile",
        str(model),
        "--aim-m",
        "0",
        "0",
        "2",
        "--out",
        str(result),
    ]

    def write_obs(t, values):
        with obs.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["time_s", "s21_db"])
            w.writerows(zip(t, values, strict=True))

    write_obs(tr.time_s + 0.01, y + 2)
    assert main(command + ["--observations", str(obs)]) == 2
    score = command + ["--observations", str(obs), "--group", "test"]
    assert main(score) == 2
    write_obs(tr.time_s, y)
    assert main(score) == 2 and not result.exists()
    write_obs(tr.time_s, y + 2)
    assert main(score) == 0
    report = json.loads((result / "flight.json").read_bytes())["evaluation"]
    assert report["corrected"]["mae_db"] == pytest.approx(2.0)
    assert report["physical_validation"] == "unvalidated"
    with np.load(result / "channel.npz") as a:
        assert "observed_db" not in a
        np.testing.assert_allclose(a["s21_db"], y, atol=1e-10)
