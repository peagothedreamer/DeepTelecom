"""Fixed-link power diagnostics must bind frequency, source, location and split."""

import argparse
import json

import numpy as np
import pytest

from deeptelecom.calibration import (
    Campaign,
    PowerCalibration,
    PowerRow,
    Survey,
    fit_power,
    register,
    run,
    verify_power,
)


def row(j, regime, error=0.0):
    walls = j % 3
    baseline = -40.0 - j % 8
    return PowerRow(
        sample_id=f"P{j}.{regime}",
        environment="A",
        site_id=f"P{j}",
        regime=regime,
        distance_m=1.0 + j % 8,
        counts={"wood": walls, "glass": 0},
        nominal_dbm=baseline,
        measured_dbm=baseline - (3 if regime == "same" else 7) - 2 * walls + error,
    )


def datasets():
    campaign = Campaign(name="room", source="synthetic", frequency_hz=3.5e9)

    def make(rows):
        return Survey(campaign=campaign, rows=rows)

    train = make([row(i, r) for i in range(16) for r in ("same", "raised")])
    interval = make(
        [
            row(i, r, float(i - 15) if r == "raised" else 1.0)
            for i in range(16, 25)
            for r in ("same", "raised")
        ]
    )
    held = make([row(25, "same"), row(25, "raised", 10.0), row(26, "same", -4.0)])
    return train, interval, held


def test_physical_sign_and_grouped_interval():
    train, interval, test = datasets()
    model = fit_power(train, interval)
    assert model.loss_per_crossing_db == pytest.approx({"wood": 2.0, "glass": 0.0})
    assert model.bias_db == pytest.approx({"same": 3.0, "raised": 7.0})
    assert model.interval_sites == 9
    assert model.interval_radius_db == pytest.approx(9.0)
    assert model.physical_validation == "unvalidated"
    report = model.evaluate(test)
    assert report["metrics"]["rmse_db"] == pytest.approx(np.sqrt(116 / 3))
    assert report["interval"]["site_coverage"] == 0.5
    assert report["interval"]["covered_rows"] == 2
    assert report["supported_rows"] == 3
    assert model.predict(test.without_labels())["predictions"] == report["predictions"]
    assert "measured_dbm" not in str(report["predictions"])
    with pytest.raises(ValueError, match="labels"):
        model.predict(test)
    restored = PowerCalibration.model_validate_json(model.model_dump_json())
    assert verify_power(restored, train, interval)["internal_consistency"] == "PASS"


def test_no_interval_without_reserved_observations():
    train, interval, test = datasets()
    result = fit_power(train).evaluate(test)
    assert result["interval"] is None
    with pytest.raises(ValueError, match="interval sites"):
        fit_power(train, interval.model_copy(update={"rows": interval.rows[:-2]}))
    with pytest.raises(ValueError, match="coverage"):
        fit_power(train, interval, coverage=1.0)
    with pytest.raises(ValueError, match="rank"):
        fit_power(train.model_copy(update={"rows": [train.rows[0], train.rows[1]]}))
    with pytest.raises(ValueError, match="measured"):
        fit_power(train.without_labels())


def test_binding_and_reuse_refusals():
    train, interval, test = datasets()
    model = fit_power(train, interval)
    for key, value in (("frequency_hz", 5.8e9), ("source", "measured"), ("name", "other")):
        alt = test.model_copy(update={"campaign": test.campaign.model_copy(update={key: value})})
        with pytest.raises(ValueError, match="campaign"):
            model.evaluate(alt, diagnostic=True)
    for split in (train, interval):
        alternate = split.rows[0].model_copy(update={"sample_id": "renamed"})
        with pytest.raises(ValueError, match="overlap"):
            model.evaluate(test.model_copy(update={"rows": [alternate]}))
    with pytest.raises(ValueError, match="overlap"):
        fit_power(train, train)
    with pytest.raises(ValueError):
        model.evaluate(test.model_copy(update={"rows": [test.rows[0], test.rows[0]]}))
    changed = model.model_copy(update={"bias_db": {"same": 4.0, "raised": 7.0}})
    with pytest.raises(ValueError, match="refit"):
        verify_power(changed, train, interval)
    with pytest.raises(ValueError):
        PowerCalibration.model_validate({**model.model_dump(), "physical_validation": "calibrated"})


@pytest.mark.parametrize(
    "change",
    [
        {"distance_m": 40.0},
        {"environment": "elsewhere"},
        {"nominal_dbm": -100.0},
        {"counts": {"wood": 4, "glass": 0}},
        {"counts": {"wood": 0, "glass": 2}},
    ],
)
def test_unseen_domain_fails_closed(change):
    train, interval, test = datasets()
    model = fit_power(train, interval)
    altered = test.model_copy(
        update={"rows": [test.rows[0].model_copy(update=change), *test.rows[1:]]}
    )
    with pytest.raises(ValueError, match="support"):
        model.predict(altered.without_labels())
    with pytest.raises(ValueError, match="support"):
        model.evaluate(altered)
    result = model.evaluate(altered, diagnostic=True)
    assert result["supported_rows"] == 2
    assert result["interval"]["sites"] == (2 if "environment" in change else 1)
    assert result["predictions"][0]["outside"]
    assert result["predictions"][0]["lower_dbm"] is None
    assert result["metrics"]["rows"] == 3


def test_calibration_cli(tmp_path):
    p = argparse.ArgumentParser()
    register(p.add_subparsers(dest="op"))

    def cli(*args):
        return run(p.parse_args(["calibration", *map(str, args)]))

    train, interval, test = datasets()
    a, b, c, d, m, pred, report = [tmp_path / f"{s}.json" for s in "abcdmpr"]
    for x, y in zip((a, b, c, d), (train, interval, test, test.without_labels()), strict=True):
        x.write_text(y.model_dump_json())
    cli("fit", a, "--interval", b, "--out", m)
    assert cli("verify", m, "--train", a, "--interval", b)["internal_consistency"] == "PASS"
    cli("evaluate", m, c, "--out", report)
    cli("predict", m, d, "--out", pred)
    result = json.loads(report.read_text())
    assert result["predictions"] == json.loads(pred.read_text())["predictions"]
    with pytest.raises(FileExistsError):
        cli("fit", a, "--interval", b, "--out", m)
    with pytest.raises(ValueError):
        cli("evaluate", m, b, "--out", tmp_path / "bad.json")
    assert not (tmp_path / "bad.json").exists()


def test_interval_calibration_is_grouped_without_training_leakage():
    train, interval, test = datasets()
    normal = fit_power(train, interval)
    changed = interval.model_copy(
        update={
            "rows": [
                r.model_copy(update={"measured_dbm": r.measured_dbm + 35}) for r in interval.rows
            ]
        }
    )
    second = fit_power(train, changed)
    assert second.bias_db == normal.bias_db
    assert second.loss_per_crossing_db == normal.loss_per_crossing_db
    assert second.interval_radius_db > normal.interval_radius_db
    without = fit_power(train)
    assert without.evaluate(test)["metrics"] == normal.evaluate(test)["metrics"]
    missed = interval.rows[0].model_copy(update={"distance_m": 93.0})
    invalid = interval.model_copy(update={"rows": [missed, *interval.rows[1:]]})
    with pytest.raises(ValueError, match="supported interval sites"):
        fit_power(train, invalid)
    partial = fit_power(train, invalid, coverage=0.8)
    assert partial.interval_sites == 8 and partial.excluded_interval_sites == 1


def test_invalid_shapes_and_shared_obstacles():
    train, interval, test = datasets()
    model = fit_power(train, interval)
    for bad in (
        {"regime": "unknown"},
        {"counts": {"brick": 1, "wood": 1}},
        {"counts": {"wood": -1, "glass": 0}},
        {"nominal_dbm": np.nan},
    ):
        with pytest.raises(ValueError):
            model.evaluate(
                test.model_copy(update={"rows": [test.rows[0].model_copy(update=bad)]}),
                diagnostic=True,
            )
    other = train.rows[1].model_copy(update={"measured_dbm": None})
    with pytest.raises(ValueError, match="partially missing"):
        Survey(campaign=train.campaign, rows=[train.rows[0], other])
    dependent = [
        r.model_copy(update={"counts": {"a": r.counts["wood"], "b": 2 * r.counts["wood"]}})
        for r in train.rows
    ]
    with pytest.raises(ValueError, match="rank"):
        fit_power(train.model_copy(update={"rows": dependent}))


def test_nonnegative_walls_refit_the_regime_bias():
    train, _, _ = datasets()
    # Negative synthetic attenuation must not create a passive-wall gain.
    rows = [
        r.model_copy(update={"measured_dbm": r.nominal_dbm + 2 * r.counts["wood"]})
        for r in train.rows
    ]
    model = fit_power(train.model_copy(update={"rows": rows}))
    assert model.loss_per_crossing_db["wood"] == 0
    for regime, value in model.bias_db.items():
        assert value == pytest.approx(
            np.mean([r.nominal_dbm - r.measured_dbm for r in rows if r.regime == regime])
        )


def test_joint_alignment_and_source_verification(tmp_path, monkeypatch):
    import deeptelecom.joint as joint
    from deeptelecom.calibration import joint_survey

    t = np.arange(8) / 10
    xyz = np.zeros((8, 2, 3))
    xyz[:, 1, 0] = [1, 2, 3, 4, 5, 6, 7, 1]
    p = np.ones((2, 8, 2, 2, 2, 2, 3))
    p[1, :, 1, 0, 0, 1, 2] = -60 - np.array([1, 2, 3, 4, 5, 6, 7, 1])
    data = dict(
        carrier_hz=np.array([3.5e9, 5e9]),
        offsets_hz=np.array([-1e6, 0, 1e6]),
        rx_m=xyz,
        tx_m=0 * xyz,
        time_s=t,
        coherent_power_dbm=p,
    )
    report = {"request_sha256": "a" * 64, "data_sha256": "b" * 64}
    monkeypatch.setattr(joint, "load_joint_data", lambda path: data, raising=False)
    monkeypatch.setattr(joint, "verify_joint", lambda path: report, raising=False)
    (tmp_path / "joint.json").write_text(json.dumps(report))
    options = dict(
        campaign="example", carrier_hz=5e9, offset_hz=1e6, tx_port=1, rx=1, source="synthetic"
    )
    book = joint_survey(tmp_path, **options)
    assert book.campaign.frequency_hz == 5.001e9
    assert book.rows[0].nominal_dbm == -61 and book.rows[0].site == book.rows[-1].site
    assert book.rows[6].distance_m == 7.0 and book.rows[3].time_s == 0.3

    f = tmp_path / "power.csv"
    head = "frame,time_s,measured_dbm\n"
    for invalid in ["0,0,-50\n0,0,-52\n", "1,0.2,-52\n", "2,0.2,NaN\n", "0,0\n", "-1,0.7,4\n", ""]:
        f.write_text(head + invalid)
        with pytest.raises(ValueError):
            joint_survey(tmp_path, **options, readings=f)
    for changed in ({"carrier_hz": 5.1e9}, {"offset_hz": 70}, {"rx_port": -1}, {"tx": 2}):
        with pytest.raises(ValueError):
            joint_survey(tmp_path, **(options | changed))

    def capture(indices):
        f.write_text(
            head + "".join(f"{i},{t[i]},{book.rows[i].nominal_dbm - 3}\n" for i in indices)
        )
        return joint_survey(tmp_path, **options, readings=f)

    train = capture([6, 0, 1])
    test = capture([3, 4])
    assert train.rows[0].sample_id == "frame0"
    with pytest.raises(ValueError, match="joint"):
        fit_power(train)
    fitted = fit_power(train, joint=tmp_path)
    assert fitted.bias_db["default"] == pytest.approx(3.0)
    assert verify_power(fitted, train, joint=tmp_path)["physical_validation"] == "unvalidated"
    assert fitted.evaluate(test, joint=tmp_path)["metrics"]["rmse_db"] < 1e-12
    with pytest.raises(ValueError, match="overlap"):
        fitted.evaluate(capture([7]), joint=tmp_path)
    with pytest.raises(ValueError, match="joint"):
        verify_power(fitted, train)
    p[1, 3, 1, 0, 0, 1, 2] -= 0.4
    with pytest.raises(ValueError, match="nominal"):
        fitted.evaluate(test, joint=tmp_path)
    report["request_sha256"] = "c" * 64
    (tmp_path / "joint.json").write_text(json.dumps(report))
    with pytest.raises(ValueError, match="joint"):
        verify_power(fitted, train, joint=tmp_path)


def test_requested_decimal_quantile_at_exact_integer_rank():
    train, interval, _ = datasets()
    reserve = interval.model_copy(
        update={"rows": [row(j, "same", float(j - 15)) for j in range(16, 40)]}
    )
    # Exactly 14 out of 25 ranks. Float multiplication alone rounds upwards.
    fit = fit_power(train, reserve, coverage=0.56)
    assert fit.interval_sites == 24
    assert fit.interval_radius_db == pytest.approx(14.0)
    assert fit_power(train, reserve, coverage=0.560001).interval_radius_db == pytest.approx(15.0)


def test_partial_sites_have_no_interval_rows():
    train, interval, held = datasets()
    model = fit_power(train, interval)
    bad = held.rows[0].model_copy(update={"distance_m": 90.0})
    good = held.rows[1].model_copy(update={"measured_dbm": held.rows[1].measured_dbm - 10.0})
    for rows in ([bad, good], [good, bad]):
        part = Survey(campaign=held.campaign, rows=rows)
        summary = model.evaluate(part, diagnostic=True)
        assert summary["supported_rows"] == 1
        assert summary["interval"]["supported_rows"] == summary["interval"]["covered_rows"] == 0
        assert summary["interval"]["sites"] == 0
        assert summary["interval"]["site_coverage"] is None
        assert all(p["lower_dbm"] is p["upper_dbm"] is None for p in summary["predictions"])


def test_verified_joint_power_reference_matches_transmitted_symbol(tmp_path):
    from deeptelecom import generate_joint, joint_preset, load_joint_data
    from deeptelecom.calibration import joint_survey

    c = joint_preset("joint_air")
    dst = tmp_path / "run"
    generate_joint(c, dst)
    d = load_joint_data(dst)
    fc = float(d["carrier_hz"][0])
    j = 2
    settings = dict(
        campaign="power",
        source="synthetic",
        carrier_hz=fc,
        offset_hz=float(d["offsets_hz"][j]),
        tx_port=1,
        rx=0,
    )
    default = joint_survey(dst, **settings)
    full = joint_survey(dst, **settings, power_basis="full_power")
    assert default == full
    stream = joint_survey(dst, **settings, power_basis="per_stream")
    assert stream.campaign.joint.power_basis == "per_stream"
    assert full.campaign != stream.campaign
    ratio = 10 * np.log10(18)
    assert ratio == pytest.approx(12.552725051033061)
    h = d["cfr"][0, :, 0, 0, 0, 1, j]
    symbols = d["tx_grid_sqrt_mw"][0, :, 0, 1, 0, j]
    # Different absolute references, using both the actual complex waveform
    # and the independently specified 30 dBm station power.
    expected = 20 * np.log10(abs(h * symbols))

    def power(sweep):
        return np.array([r.nominal_dbm for r in sweep.rows])

    np.testing.assert_allclose(power(full), 30.0 + 20 * np.log10(abs(h)), atol=1e-11, rtol=0.0)
    np.testing.assert_allclose(power(stream), expected, atol=1e-11, rtol=0.0)
    np.testing.assert_allclose(power(full) - power(stream), ratio, atol=1e-11, rtol=0.0)
    train = Survey(
        campaign=full.campaign,
        rows=[r.model_copy(update={"measured_dbm": r.nominal_dbm - 2.0}) for r in full.rows],
    )
    profile = fit_power(train, joint=dst)
    with pytest.raises(ValueError):
        profile.predict(stream, joint=dst)
    legacy = train.model_dump()
    legacy["campaign"]["joint"].pop("power_basis")
    from deeptelecom.bundle import canonical, digest

    assert profile.training_sha256 == digest(canonical(legacy))
    assert (
        verify_power(profile, Survey.model_validate(legacy), joint=dst)["internal_consistency"]
        == "PASS"
    )
    p = argparse.ArgumentParser()
    register(p.add_subparsers(dest="op"))
    output = tmp_path / "stream.json"
    run(
        p.parse_args(
            [
                "calibration",
                "joint",
                str(dst),
                "--campaign",
                "power",
                "--source",
                "synthetic",
                "--carrier-hz",
                str(fc),
                "--offset-hz",
                str(settings["offset_hz"]),
                "--tx-port",
                "1",
                "--power-basis",
                "per_stream",
                "--out",
                str(output),
            ]
        )
    )
    assert Survey.model_validate_json(output.read_bytes()) == stream
