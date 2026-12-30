"""The effective field is fit in link units, independently of propagation priors."""

import itertools
import json
from dataclasses import replace

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.cli import main
from deeptelecom.ris_csi import csi_metrics


def examples():
    rng = np.random.default_rng(12)
    states = np.array(list(itertools.product([0, 1], repeat=4)), np.uint8).reshape(-1, 2, 2)
    rng.shuffle(states)
    # Direct substitution without building a design matrix, including the intercept.
    y = np.array([[1 + 2j, 3 - 4j, 0j]] * 16)
    for i, j in itertools.product(range(2), repeat=2):
        a = rng.normal(size=3) + 1j * rng.normal(size=3)
        y += np.where(states[:, i, j, None], a, -a)
    return [
        dt.CSISweep("link-5G", 5e9, [-13, 0, 22], states[s], y[s])
        for s in (slice(8), slice(8, None))
    ]


def test_binary_estimation_and_exact_single_tone():
    train, test = examples()
    model = dt.fit_csi(train)
    assert model.training.csi is None
    np.testing.assert_allclose(model.predict(test), test.csi, atol=3e-14)
    score = model.evaluate(test)
    assert score["physical_validation"] == "unvalidated"
    assert score["model"]["complex_nrmse"] < 1e-14
    assert score["model"]["band_power_mae_db"] < 1e-12
    assert score["training_mean"]["complex_nrmse"] > 0.1
    assert score["shifted_commands"]["complex_nrmse"] > 0.1
    np.testing.assert_array_equal(
        model.predict(test), model.predict(replace(test, csi=test.csi * 100))
    )
    for k, tone in enumerate(train.tone_id):
        bits = model.optimize(tone)
        answer = replace(test, csi=None, states=bits[None])
        peak = max(np.max(abs(row.csi[:, k])) for row in (train, test))
        assert abs(model.predict(answer)[0, k]) == pytest.approx(peak)
    with pytest.raises(ValueError, match="tone"):
        model.optimize(1)


def test_heldout_aliases_and_context():
    train, test = examples()
    model = dt.fit_csi(train)
    for bad in (
        train,
        replace(test, csi=train.csi),
        replace(test, states=np.concatenate([train.states[:1], test.states[1:]])),
    ):
        with pytest.raises(ValueError, match="reused"):
            model.evaluate(bad)
    for bad in (
        replace(test, link_id="moved"),
        replace(test, center_hz=5.5e9),
        replace(test, tone_id=[22, 0, -13]),
        replace(test, states=test.states.reshape(8, 1, 4)),
    ):
        with pytest.raises(ValueError, match="mismatch"):
            model.predict(bad)
    assert (
        model.evaluate(replace(test, states=test.states[:1], csi=test.csi[:1]))["shifted_commands"]
        is None
    )


def test_reject_false_contrast_and_malformed_inputs():
    train, _ = examples()
    x = np.tile(train.states[0], (8, 1, 1))
    for bad in (
        dict(center_hz=np.inf),
        dict(link_id="../path"),
        dict(states=x),
        dict(states=train.states.astype(float)),
        dict(states=train.states + 1),
        dict(states=train.states[0]),
        dict(csi=train.csi.real),
        dict(csi=train.csi * np.nan),
        dict(csi=train.csi.T),
        dict(tone_id=[0, 0, 1]),
        dict(tone_id=[0, 1, 2.0]),
    ):
        with pytest.raises(ValueError):
            replace(train, **bad)
    dep = np.array(list(itertools.product([0, 1], repeat=3)))
    dep = np.column_stack([dep, dep[:, 0]]).reshape(8, 2, 2)
    with pytest.raises(ValueError, match="rank"):
        dt.fit_csi(replace(train, states=dep))
    for bad in (
        replace(train, csi=None),
        replace(train, csi=np.ones_like(train.csi)),
        replace(train, states=train.states[:4], csi=train.csi[:4]),
    ):
        with pytest.raises(ValueError):
            dt.fit_csi(bad)


def test_power_is_band_mean_before_log():
    x = np.array([[1, 3j], [0, 0], [1, 1]], complex)
    y = np.array([[1, 1], [1, 2], [0, 0]], complex)
    r = csi_metrics(x, y)
    assert r["valid_power_rows"] == 1
    assert r["band_power_mae_db"] == pytest.approx(10 * np.log10(5))
    assert r["complex_nrmse"] == pytest.approx(np.linalg.norm(x - y) / np.linalg.norm(x))
    assert csi_metrics(x, y * 0)["band_power_mae_db"] is None
    with pytest.raises(ValueError):
        csi_metrics(x * 0, y)


def test_file_adapter_and_atomic_cli(tmp_path):
    train, test = examples()
    train.save(tmp_path / "tr.npz")
    test.save(tmp_path / "ev.npz")
    replace(test, csi=None).save(tmp_path / "q.npz")

    def cli(*args):
        return main(["ris", *map(str, args)])

    fit = tmp_path / "fit"
    wrong = tmp_path / "wrong"
    assert (
        cli("fit-csi", tmp_path / "tr.npz", "--holdout", tmp_path / "tr.npz", "--out", wrong) == 2
    )
    assert not wrong.exists()
    assert cli("fit-csi", tmp_path / "tr.npz", "--holdout", tmp_path / "ev.npz", "--out", fit) == 0
    assert cli("fit-csi", tmp_path / "tr.npz", "--out", fit) == 2
    path = fit / "profile.npz"
    model = dt.CSIProfile.load(path)
    np.testing.assert_allclose(model.predict(test), test.csi, atol=3e-14)
    assert cli("predict-csi", path, "--commands", tmp_path / "ev.npz", "--out", wrong) == 2
    for flag, value in (("--commands", tmp_path / "q.npz"), ("--tone", "-13")):
        dest = tmp_path / flag[2:]
        assert cli("predict-csi", path, flag, value, "--out", dest) == 0
        r = json.loads((dest / "csi.json").read_text(encoding="utf8"))
        selected = np.loadtxt(dest / "selected.csv", delimiter=",")
        with np.load(dest / "prediction.npz", allow_pickle=False) as out:
            assert "csi" not in out
            np.testing.assert_array_equal(out["states"][r["selected_index"]], selected)
            if flag == "--commands":
                np.testing.assert_allclose(out["predicted_csi"], test.csi, atol=3e-14)
                assert r["selected_index"] == np.mean(abs(test.csi) ** 2, axis=1).argmax()
            else:
                np.testing.assert_array_equal(selected, model.optimize(-13))
        with pytest.raises(ValueError):
            dt.CSISweep.load(dest / "prediction.npz")


def test_corrupt_archive(tmp_path):
    f = tmp_path / "wrong.npz"
    f.write_bytes(b"unrelated")
    with pytest.raises(ValueError, match="archive"):
        dt.CSIProfile.load(f)
    np.savez(f, states=np.arange(6), extra=1)
    with pytest.raises(ValueError, match="exactly"):
        dt.CSISweep.load(f)
