"""Field calibration only corrects the measurement plane, never the channel."""

import json
from pathlib import Path

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.cli import main

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "configs/ris_flight.yaml"


def sample():
    c = dt.load_config(FILE)
    t = np.linspace(0, 1, 30)
    xyz = np.column_stack([t / 5, t / 7, 2 + t / 3])
    track = dt.PanelTrack(
        t,
        xyz,
        np.zeros((30, 3)),
        np.random.default_rng(12).integers(2, size=(30, c.ris.rows, c.ris.columns)),
    )
    h, angle = dt.link_observables(c, track, [0, 0, 2])
    return c, track, h, angle


@pytest.mark.parametrize("update", [("amplitude", 2.0), ("fill_factor", 1.2), ("bits", 10)])
def test_solver_rejects_passivity_and_state_overrides(update):
    c = dt.load_config(FILE)
    setattr(c.ris, *update)
    with pytest.raises(ValueError):
        dt.RISBackend().solve(c)
    c = dt.load_config(FILE)
    c.solver.device = "gpu"
    with pytest.raises(ValueError, match="ray solver options"):
        dt.RISBackend().solve(c)


def test_silent_sweep():
    c = dt.load_config(ROOT / "configs/ris_calibration.yaml")
    with pytest.raises(ValueError, match="contrast"):
        dt.fit_panel(c, np.full(dt.ris_probe(c)["order"], 1 + 1j), source="synthetic_test")


@pytest.mark.parametrize("mode", ["bias", "pointing", "background", "affine"])
def test_recover_profiles(mode):
    c, tr, h, a = sample()
    x = 20 * np.log10(abs(h)) + 23
    y = x - 7
    kwargs = {}
    if mode == "pointing":
        y -= 0.032 * a
        kwargs["pointing"] = True
    if mode == "background":
        y = 10 * np.log10(10 ** (y / 10) + 10 ** (np.median(y) / 10))
        kwargs["background"] = True
    if mode == "affine":
        y = 0.58 * x - 24
        kwargs.update(affine=True, site_aim_m=[0, 0, 2], command_family="programmed")
    model = dt.fit_link(
        c, h, a, y, ["first"] * len(y), nominal_gain_db=23, source_id="synthetic", **kwargs
    )
    signals = model.predict(c, tr, [0, 0, 2])
    np.testing.assert_allclose(signals["s21_db"], y, atol=1e-6, rtol=1e-9)
    np.testing.assert_array_equal(signals["channel"], h)
    if mode == "affine":
        with pytest.raises(ValueError, match="site"):
            model.predict(c, tr, [1, 0, 2])
        tr.states *= 0
        model.predict(c, tr, [0, 0, 2], command_family="programmed")
        with pytest.raises(ValueError, match="command family"):
            model.predict(c, tr, [0, 0, 2], command_family="passive_zero")
        raw = model.model_dump()
        del raw["site_sha256"]
        with pytest.raises(ValueError, match="site"):
            dt.LinkCalibration.model_validate(raw)
    c.radio.frequency_hz *= 0.99
    with pytest.raises(ValueError, match="mismatch"):
        model.predict(c, tr, [0, 0, 2])


def test_flight_cli(tmp_path):
    c, tr, h, _ = sample()
    data = tmp_path / "track.npz"
    np.savez(data, **vars(tr))
    observed = tmp_path / "capture.csv"
    y = 20 * np.log10(abs(h)) + 10

    def save(t):
        np.savetxt(
            observed, np.column_stack([t, y]), delimiter=",", header="time_s,s21_db", comments=""
        )

    fit = tmp_path / "fit"
    args = [str(FILE), "--track", str(data), "--aim-m", "0", "0", "2"]
    a = [
        "ris",
        "fit-link",
        *args,
        "--source-id",
        "test",
        "--group",
        "flight1",
        "--nominal-gain-db",
        "20",
        "--observations",
        str(observed),
        "--model",
        "bias",
        "--out",
        str(fit),
    ]
    save(tr.time_s[::-1])
    assert main(a) == 2
    assert not fit.exists()
    save(tr.time_s)
    assert main(a) == 0
    assert json.loads((fit / "profile.json").read_text())["bias_db"] == pytest.approx(-10)
    assert (
        main(
            [
                "ris",
                "flight",
                *args,
                "--profile",
                str(fit / "profile.json"),
                "--out",
                str(tmp_path / "run"),
            ]
        )
        == 0
    )
    with np.load(tmp_path / "run/channel.npz") as n:
        np.testing.assert_allclose(n["s21_db"], y, atol=1e-10)
        np.testing.assert_array_equal(n["time_s"], tr.time_s)
    assert main(a) == 2
