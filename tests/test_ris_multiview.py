"""Calibration in complementary shadows, with a separate validation view."""

import json

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.cli import main
from deeptelecom.ris_calibration import export_probe


def view(z):
    c = dt.preset("ris_calibration")
    c.transmitters[0].position_m[2] = z
    c.scene.surfaces = [dt.Surface(name="slat", corners_m=[[1, 1.5, 2.22], [4, 1.5, 2.28]])]
    return c


def sweep(c, background):
    d = dt.RISBackend().solve(c)
    z = d["h_br"][0] * d["h_ru"][0] * c.ris.amplitude
    # Independent code matrix with a common field bias and an arbitrary panel.
    n = len(z)
    order = 1 << n.bit_length()
    codes = np.array(
        [[(-1) ** ((i & j).bit_count()) for j in range(1, n + 1)] for i in range(order)]
    )
    g = 0.8 * np.exp(1j * np.linspace(-1.8, 1.8, n))
    return background + codes @ (z * g)


def data():
    return [(c, sweep(c, (i + 1) * 0.001j)) for i, c in enumerate(map(view, (1.91, 2.09, 2.6)))]


def test_complementary_views():
    a, b, held = data()
    for pair in [a, b]:
        with pytest.raises(ValueError, match="unobservable"):
            dt.fit_panel(*pair, source="synthetic_test")
    model, report = dt.calibrate_panel([a, b], holdout=[held], source="synthetic_test")
    np.testing.assert_allclose(model.amplitude_scale, 0.8, atol=1e-11)
    np.testing.assert_allclose(
        np.ravel(model.phase_error_rad), np.linspace(-1.8, 1.8, 64), atol=1e-11
    )
    assert model.samples == 256
    assert [row["illuminated_cells"] for row in report["training"]] == [40, 40]
    assert report["holdout"][0]["corrected_nrmse"] < 1e-10
    assert report["holdout"][0]["nominal_nrmse"] > 0.5
    # A changed evaluation batch must never change estimated coefficients.
    other = (held[0], held[1].conj())
    alt, more = dt.calibrate_panel([a, b], holdout=[other], source="synthetic_test")
    assert model == alt
    assert more["holdout"][0]["corrected_nrmse"] > 0.5
    assert report["physical_validation"] == "unvalidated"


def test_multi_excludes_reuse():
    a, b, held = data()
    with pytest.raises(ValueError, match="duplicate"):
        dt.calibrate_panel([a, b], holdout=[(held[0], a[1].copy())], source="synthetic_test")
    with pytest.raises(ValueError, match="unobservable"):
        dt.calibrate_panel([a], holdout=[held], source="synthetic_test")
    with pytest.raises(ValueError, match="duplicate"):
        dt.calibrate_panel([a, b, a], source="synthetic_test")
    with pytest.raises(ValueError, match="contrast"):
        dt.calibrate_panel([a, b], holdout=[(held[0], np.full(128, 1j))], source="synthetic_test")
    b[0].ris.device_id = "other"
    with pytest.raises(ValueError, match="panel"):
        dt.calibrate_panel([a, b], source="synthetic_test")


def test_more_and_holdout_cli(tmp_path):
    rows = []
    for i, (c, y) in enumerate(data()):
        path = tmp_path / str(i)
        export_probe(c, path)
        cfg = path / "input.json"
        cfg.write_text(c.model_dump_json())
        obs = path / "input.csv"
        obs.write_text(
            "k,real,imag\n" + "".join(f"{j},{v.real},{v.imag}\n" for j, v in enumerate(y))
        )
        rows.append(list(map(str, (cfg, path / "plan.json", obs))))
    a, b, h = rows
    args = [
        "ris",
        "fit",
        a[0],
        "--plan",
        a[1],
        "--observations",
        a[2],
        "--source",
        "synthetic_test",
        "--out",
        str(tmp_path / "fit"),
    ]
    assert main(args + ["--also", *b, "--holdout", *a]) == 2
    assert not (tmp_path / "fit").exists()
    assert main(args + ["--also", b[0], a[1], b[2]]) == 2
    assert main(args + ["--also", *b, "--holdout", *h]) == 0
    report = json.loads((tmp_path / "fit" / "fit.json").read_bytes())
    assert report["holdout"][0]["corrected_nrmse"] < 1e-10
    assert report["samples"] == 256
