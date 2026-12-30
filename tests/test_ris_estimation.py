import json
from dataclasses import replace

import numpy as np
import pytest

from deeptelecom.cli import main
from deeptelecom.ris_csi import CSISweep, fit_csi
from deeptelecom.ris_estimation import (
    PENALTIES,
    CSIEstimator,
    compare_estimators,
    fit_estimator,
    verify_estimator,
)


def example(noise=0.0):
    rng = np.random.default_rng(709)
    order = rng.permutation(256).astype(np.uint8)
    bits = np.unpackbits(order[:, None], axis=1)
    x = np.column_stack([np.ones(len(bits)), 2.0 * bits - 1.0])
    w = rng.normal(size=(9, 4)) + 1j * rng.normal(size=(9, 4))
    w[0] += 8.0 - 5j
    y = x @ w + noise * (rng.normal(size=(256, 4)) + 1j * rng.normal(size=(256, 4)))

    def data(i):
        return CSISweep("desk", 5.53e9, np.arange(4), bits[i].reshape(-1, 2, 4), y[i])

    tr = data(slice(64))
    h = data(slice(64, 96))
    return tr, h, CSISweep(**h.axes())


def test_noiseless_recovery_and_constant_baselines():
    tr, h, book = example()
    model = fit_estimator(tr)
    assert model.penalty == 0.0
    np.testing.assert_allclose(model.predict(book), h.csi, atol=1e-11)
    scores = compare_estimators(model, tr, h, book_size=16)
    assert scores["model"]["complex_nmse"] < 1e-25
    assert scores["model"]["selection"]["regret_db"] == [0.0, 0.0]
    tdb = 10 * np.log10((abs(tr.csi) ** 2).mean(axis=1))
    hdb = 10 * np.log10((abs(h.csi) ** 2).mean(axis=1))
    constant = scores["constant"]
    assert constant["band_power_mae_db"] == pytest.approx(np.mean(abs(hdb - np.median(tdb))))
    assert constant["selection"]["regret_db"] == pytest.approx(
        hdb.reshape(-1, 16).max(axis=1) - hdb[::16]
    )
    assert constant["complex_nmse"] == pytest.approx(
        np.linalg.norm(tr.csi.mean(axis=0) - h.csi) ** 2 / np.linalg.norm(h.csi) ** 2
    )
    assert scores["physical_validation"] == "unvalidated"


def test_independent_augmented_solve_and_blocked_folds():
    tr, h, book = example(3.0)
    model = fit_estimator(tr)
    assert model.penalty > 0
    x = np.column_stack((np.ones(64), 2.0 * tr.states.reshape(64, -1) - 1))
    y = tr.csi

    def direct(rows, alpha):
        reg = np.sqrt(len(rows) * alpha) * np.eye(9)[1:]
        return np.linalg.lstsq(
            np.vstack((x[rows], reg)), np.vstack((y[rows], np.zeros((8, 4)))), rcond=None
        )[0]

    errors = []
    for chunk in np.array_split(np.arange(64), 4):
        keep = np.setdiff1d(np.arange(64), chunk)
        errors.append(
            [np.linalg.norm(x[chunk] @ direct(keep, a) - y[chunk]) ** 2 for a in PENALTIES]
        )
    np.testing.assert_allclose(np.sum(errors, axis=0) / np.linalg.norm(y) ** 2, model.cv_nmse)
    np.testing.assert_allclose(direct(np.arange(64), model.penalty), model.profile.weights)
    paired = compare_estimators(model, tr, h, book_size=16)
    original = fit_csi(tr).evaluate(h)["model"]
    assert paired["ols"]["complex_nmse"] == pytest.approx(original["complex_nrmse"] ** 2)
    prediction = model.predict(book)
    power = 10 * np.log10((abs(prediction) ** 2).mean(axis=1))
    target = 10 * np.log10((abs(h.csi) ** 2).mean(axis=1))
    assert paired["model"]["band_power_rmse_db"] == pytest.approx(
        np.mean((power - target) ** 2) ** 0.5
    )
    assert paired["model"]["selection"]["whole_book_regret_db"] == pytest.approx(
        target.max() - target[power.argmax()]
    )


def test_offset_is_not_regularized():
    tr, h, book = example(2.0)
    offset = 15 + 20j
    a = fit_estimator(tr)
    b = fit_estimator(replace(tr, csi=tr.csi + offset))
    assert a.penalty == b.penalty
    np.testing.assert_allclose(a.predict(book) + offset, b.predict(book), atol=1e-11)
    with pytest.raises(ValueError, match="mismatch"):
        verify_estimator(a, replace(tr, csi=tr.csi + offset))


@pytest.mark.parametrize(
    "change", [{"center_hz": 5e9}, {"link_id": "different"}, {"tone_id": np.arange(4)[::-1]}]
)
def test_different_link_unsupported(change):
    tr, h, book = example()
    model = fit_estimator(tr)
    with pytest.raises(ValueError):
        model.predict(replace(book, **change))
    with pytest.raises(ValueError):
        model.evaluate(replace(h, **change))


def test_refusals():
    tr, h, book = example()
    model = fit_estimator(tr)
    with pytest.raises(ValueError, match="unlabelled"):
        model.predict(h)
    with pytest.raises(ValueError, match="required"):
        model.evaluate(book)
    with pytest.raises(ValueError, match="reused"):
        model.evaluate(tr)
    with pytest.raises(ValueError, match="commands"):
        model.evaluate(replace(h, states=tr.states[:32]))
    with pytest.raises(ValueError, match="contrast"):
        fit_estimator(replace(tr, csi=np.ones_like(tr.csi)))
    with pytest.raises(ValueError, match="repeated"):
        replace(tr, states=np.repeat(tr.states[:1], 64, axis=0))
    for k in [15, 0, -1, True]:
        with pytest.raises(ValueError, match="book size"):
            model.evaluate(h, book_size=k)
    with pytest.raises(ValueError, match="power"):
        model.evaluate(replace(h, csi=np.zeros_like(h.csi)))
    with pytest.raises(ValueError, match="too few"):
        fit_estimator(replace(tr, states=tr.states[:10], csi=tr.csi[:10]))
    masked = np.arange(64, dtype=np.uint8)
    low_rank = np.unpackbits(masked[:, None], axis=1).reshape(64, 2, 4)
    with pytest.raises(ValueError, match="rank"):
        fit_estimator(replace(tr, states=low_rank))


def test_archive_and_refit_detect_drift(tmp_path):
    tr, _, _ = example(1.0)
    m = fit_estimator(tr)
    path = tmp_path / "fit.npz"
    m.save(path)
    restored = CSIEstimator.load(path)
    assert restored.summary() == m.summary()
    assert verify_estimator(restored, tr)["internal_consistency"] == "PASS"
    with pytest.raises(FileExistsError):
        m.save(path)
    moved = replace(m, profile=replace(m.profile, weights=m.profile.weights + 1))
    with pytest.raises(ValueError, match="refit"):
        verify_estimator(moved, tr)
    with np.load(path, allow_pickle=False) as f:
        data = dict(f)
    data["weights"][2, 0] += 1.0j
    np.savez(tmp_path / "changed.npz", **data)
    with pytest.raises(ValueError, match="checksum"):
        CSIEstimator.load(tmp_path / "changed.npz")


def test_cli_round_trip(tmp_path, capsys):
    tr, h, b = example(2.0)
    train, held, commands, fit, pred = (tmp_path / f"{n}.npz" for n in ("t", "h", "b", "m", "p"))
    report = tmp_path / "summary.json"
    tr.save(train)
    h.save(held)
    b.save(commands)

    def cli(*args):
        assert main(["estimation", *map(str, args)]) == 0
        return json.loads(capsys.readouterr().out)

    assert cli("fit", train, "--out", fit)["commands"] == 64
    assert cli("verify", fit, "--train", train)["internal_consistency"] == "PASS"
    prediction = cli("predict", fit, commands, "--out", pred)
    cli("evaluate", fit, held, "--train", train, "--book-size", 16, "--out", report)
    result = json.loads(report.read_bytes())
    assert prediction["selected_index"] == result["model"]["selection"]["whole_book_selected_index"]
    with np.load(pred, allow_pickle=False) as f:
        assert "csi" not in f.files
        np.testing.assert_array_equal(f["selected_states"], b.states[prediction["selected_index"]])
        np.testing.assert_allclose(f["predicted_csi"], fit_estimator(tr).predict(b))
    assert (
        main(["estimation", "predict", str(fit), str(held), "--out", str(tmp_path / "leak")]) != 0
    )
    assert not (tmp_path / "leak").exists()


@pytest.mark.parametrize("copy_mode", ["one", "repeated", "permutation", "signed_zero"])
def test_train_label_reuse_rejected_after_reload(tmp_path, copy_mode):
    tr, h, _ = example(1.0)
    if copy_mode == "signed_zero":
        y = tr.csi.copy()
        y[3, 0] = complex(-0.0, 1.0)
        tr = replace(tr, csi=y)
    model = fit_estimator(tr)
    path = tmp_path / "estimator.npz"
    model.save(path)
    saved = CSIEstimator.load(path)
    y = h.csi.copy()
    if copy_mode == "repeated":
        y[:] = tr.csi[3]
    elif copy_mode == "permutation":
        y[:] = tr.csi[: len(y)][::-1]
    else:
        y[13] = tr.csi[3]
        if copy_mode == "signed_zero":
            y[13, 0] = complex(0.0, 1.0)
    with pytest.raises(ValueError, match="observations reused"):
        saved.evaluate(replace(h, csi=y), book_size=16)
    with np.load(path, allow_pickle=False) as f:
        archive = dict(f)
    archive["training_row_sha256"][3] = "a" * 64
    np.savez(tmp_path / "modified.npz", **archive)
    with pytest.raises(ValueError, match="checksum"):
        CSIEstimator.load(tmp_path / "modified.npz")


def test_independent_zero_rows_are_not_treated_as_label_reuse(tmp_path):
    tr, h, _ = example(1.0)
    yt, yh = tr.csi.copy(), h.csi.copy()
    yt[0] = 0.0
    yh[:16] = 0.0
    tr, h = replace(tr, csi=yt), replace(h, csi=yh)
    m = fit_estimator(tr)
    path = tmp_path / "estimator.npz"
    m.save(path)
    saved = CSIEstimator.load(path)
    result = compare_estimators(saved, tr, h, book_size=16)
    for role in ("model", "ols", "constant"):
        score = result[role]
        assert score["valid_power_rows"] == 16
        assert np.isfinite(score["complex_nmse"])
        assert score["selection"]["regret_db"][0] is None
        assert score["selection"]["mean_regret_db"] is None
    json.dumps(result, allow_nan=False)
