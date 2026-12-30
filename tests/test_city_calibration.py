"""Small hand-constructed path tables. The offline city tool also uses verified RT data."""

import csv
import json
from types import SimpleNamespace

import numpy as np
import pytest

from deeptelecom import city_calibration as city
from deeptelecom.bundle import hash_file, write
from deeptelecom.calibration import PowerCalibration, Survey, fit_power, verify_power
from deeptelecom.cli import main


@pytest.fixture
def trace(tmp_path, monkeypatch):
    path = tmp_path / "city"
    path.mkdir()
    wet = tmp_path / "weather"
    wet.mkdir()
    write(path / "metadata.json", {"files_sha256": {"channels.npz": "1" * 64}})
    key = hash_file(path / "metadata.json")
    write(
        wet / "channel.json",
        {"parent_sha256": key, "scenarios": ["raw", "rain"], "data_sha256": "2" * 64},
    )
    config = SimpleNamespace(
        scene=SimpleNamespace(name="city"),
        radio=SimpleNamespace(frequency_ghz=28.0),
        receiver=SimpleNamespace(mode="route", sample_every_s=0.5),
        base_stations=[
            SimpleNamespace(name="A", power_dbm=40.0, position_m=[0.0, 0.0, 1.0]),
            SimpleNamespace(name="B", power_dbm=25.0, position_m=[0.0, 4.0, 1.0]),
        ],
    )
    # Receiver 7 revisits receiver 1. Receiver 8 has no link to B.
    p = np.array([[x, 0.0, 1.0] for x in (2, 3, 4, 5, 6, 7, 2, 9)])
    a = np.ones((8, 2, 2, 2, 2), complex) * 1e-4 / p[:, None, None, None, :1]
    a[:, 1] *= 2.0
    a[:, :, :, 1] *= 3.0
    a[..., 1] *= 0.5
    a[7, :, 1] = 0.0
    dbm = np.array([40.0, 25.0])
    gain = np.mean(np.sum(abs(a) ** 2, axis=-1), axis=(1, 3))
    original = dict(
        a=a, position_m=p, linked=gain > 0, received_power_dbm=dbm + 10 * np.log10(gain + 1e-30)
    )
    # At +1 MHz, the second ray has an additional phase pi.
    cir = np.stack((a, a * np.array([1.0, 0.5])))
    h = np.stack((cir.sum(-1), cir[..., 0] - cir[..., 1]), axis=-1)
    with np.errstate(divide="ignore"):
        analysis = dict(
            rx_m=p,
            a_raw=a,
            tx_power_dbm=dbm,
            cir=cir,
            offsets_hz=np.array([0.0, 1e6]),
            detected=np.stack((gain > 0, gain > 0)),
            coherent_power_dbm=dbm[None, None, None, :, None] + 20 * np.log10(abs(h)),
            power_dbm=dbm + 10 * np.log10(np.mean(np.sum(abs(cir) ** 2, axis=-1), axis=(2, 4))),
        )

    def raw(src, *, expected_sha256):
        assert expected_sha256 == key and src == path
        return {"channels.npz": original}

    def weather(src, dst, *, expected_sha256):
        assert src == path and dst == wet and expected_sha256 == key
        return analysis

    monkeypatch.setattr(city, "load_official", lambda root: config)
    monkeypatch.setattr(city, "load_official_data", raw)
    monkeypatch.setattr(city, "load_city_channel", weather)
    return SimpleNamespace(path=path, weather=wet, city=config, dry=original, wet=analysis)


def collect(trace, **options):
    cfg = dict(campaign="route", source="synthetic", station="B", power_basis="incoherent_mean")
    return city.city_survey(trace.path, **(cfg | options))


def test_named_station_port_mean_and_coherent_phase(trace):
    dry = collect(trace, receivers=[1, 2])
    r = dry.rows[0]
    voltage = 1e-4 / 2.0
    # all four antenna pairs have gains 1, 4, 9, 36
    expected = 25.0 + 10 * np.log10(voltage**2 * 1.25 * (1 + 4 + 9 + 36) / 4)
    assert r.nominal_dbm == pytest.approx(expected)
    assert r.distance_m == pytest.approx(np.sqrt(20.0))
    assert dry.rows[1].receiver_m == [3.0, 0.0, 1.0]
    assert dry.rows[1].time_s == 0.5
    alternate = collect(trace, station="A", receivers=[1])
    assert alternate.rows[0].nominal_dbm - r.nominal_dbm == pytest.approx(15.0)
    link = dict(receivers=[1], power_basis="coherent_full_power", tx_port=1, rx_port=1)
    phase = collect(trace, **link)
    assert phase.rows[0].nominal_dbm == pytest.approx(25.0 + 20 * np.log10(voltage * 6 * 1.5))
    wetter = dict(weather=trace.weather, scenario="rain")
    wet = collect(trace, **link, **wetter, offset_hz=1e6)
    assert wet.rows[0].nominal_dbm == pytest.approx(25.0 + 20 * np.log10(voltage * 6 * 0.75))
    assert wet.campaign.frequency_hz == 28e9 + 1e6
    mean = collect(trace, receivers=[1], **wetter)
    assert mean.rows[0].nominal_dbm == pytest.approx(expected + 10 * np.log10(1.0625 / 1.25))
    assert mean.campaign.city.weather_sha256 == hash_file(trace.weather / "channel.json")


@pytest.mark.parametrize(
    "opts",
    [
        {"station": "unknown"},
        {"receivers": [0]},
        {"receivers": [True]},
        {"receivers": [1, 1]},
        {"receivers": [8]},
        {"receivers": [9]},
        {"tx_port": 0},
        {"offset_hz": 1.0},
        {"power_basis": "coherent_full_power"},
        {"power_basis": "coherent_full_power", "tx_port": 5, "rx_port": 0},
        {"power_basis": "coherent_full_power", "tx_port": 1, "rx_port": 0, "offset_hz": 1e6},
        {"scenario": "rain"},
        {"expected_sha256": "3" * 64},
        {"expected_weather_sha256": "4" * 64},
    ],
)
def test_no_default_link_or_implicit_condition(trace, opts):
    with pytest.raises(ValueError):
        collect(trace, **({"receivers": [1]} | opts))


def _label(sweep):
    return Survey(
        campaign=sweep.campaign,
        rows=[r.model_copy(update={"measured_dbm": r.nominal_dbm - 3.0}) for r in sweep.rows],
    )


def test_city_requires_verified_artifact_and_disjoint_sites(trace):
    root = trace.path
    tr = _label(collect(trace, receivers=[1, 3, 6]))
    h = _label(collect(trace, receivers=[2, 4, 5]))
    model = fit_power(tr, city=root)
    saved = PowerCalibration.model_validate_json(model.model_dump_json())
    assert verify_power(saved, tr, city=root)["internal_consistency"] == "PASS"
    assert saved.evaluate(h, city=root)["metrics"]["rmse_db"] < 1e-12
    with pytest.raises(ValueError, match="overlap"):
        saved.evaluate(_label(collect(trace, receivers=[7])), city=root)
    for wrong in ({}, {"joint": root}, {"city": root, "weather": trace.weather}):
        with pytest.raises(ValueError):
            fit_power(tr, **wrong)
    for change in (
        {"site_id": "renamed"},
        {"time_s": 2.0},
        {"receiver_m": [3.0, 0.0, 2.0]},
        {"nominal_dbm": -70.0},
        {"distance_m": 6.0},
    ):
        with pytest.raises(ValueError, match="modified"):
            saved.evaluate(
                h.model_copy(update={"rows": [h.rows[0].model_copy(update=change)]}),
                city=root,
                diagnostic=True,
            )
    with pytest.raises(ValueError):
        saved.predict(collect(trace, station="A", receivers=[2]), city=root)
    with pytest.raises(ValueError):
        saved.predict(
            collect(trace, receivers=[2], power_basis="coherent_full_power", tx_port=0, rx_port=0),
            city=root,
        )
    write(root / "metadata.json", {"changed": True})
    with pytest.raises(ValueError, match="digest"):
        saved.evaluate(h, city=root)


def test_no_analyzed_link_on_subthreshold_or_cancelled_rays(trace):
    trace.wet["a_raw"][1, :, 1] *= 1e-14
    with pytest.raises(ValueError, match="no usable link"):
        collect(trace, receivers=[2], weather=trace.weather, scenario="rain")
    trace.dry["a"][0, 0, 1, 0] = [1e-4, -1e-4]
    with pytest.raises(ValueError, match="no usable link"):
        collect(trace, receivers=[1], power_basis="coherent_full_power", tx_port=0, rx_port=0)


def test_weather_receipt_and_power_binding(trace):
    opts = dict(weather=trace.weather, scenario="rain")
    tr = _label(collect(trace, receivers=[1, 3, 6], **opts))
    model = fit_power(tr, city=trace.path, weather=trace.weather)
    with pytest.raises(ValueError):
        verify_power(model, tr, city=trace.path)
    for change in (
        {"scenario": "other"},
        {"scenario": None},
        {"expected_weather_sha256": "3" * 64},
    ):
        with pytest.raises(ValueError):
            collect(trace, receivers=[1], **(opts | change))
    with pytest.raises(ValueError):
        model.predict(
            collect(trace, receivers=[2], weather=trace.weather, scenario="raw"),
            city=trace.path,
            weather=trace.weather,
        )
    trace.wet["tx_power_dbm"][1] += 1.0
    with pytest.raises(ValueError, match="power"):
        verify_power(model, tr, city=trace.path, weather=trace.weather)
    write(trace.weather / "channel.json", {"changed": True})
    with pytest.raises(ValueError, match="digest"):
        verify_power(model, tr, city=trace.path, weather=trace.weather)


@pytest.mark.parametrize("mode", ["points", "route"])
def test_measurement_template_refuses_wrong_alignment(trace, tmp_path, mode):
    trace.city.receiver.mode = mode
    source = collect(trace, receivers=[1, 3, 6])
    path = tmp_path / "observations.csv"
    city.write_template(source, path)
    with path.open() as f:
        source_lines = list(csv.reader(f))
    for row in source_lines[1:]:
        row[-1] = "-60.5"

    def parse(lines):
        with path.open("w", newline="") as f:
            csv.writer(f).writerows(lines)
        return collect(trace, readings=path)

    tr = parse(source_lines)
    assert tr.rows[0].measured_dbm == -60.5
    assert (tr.rows[0].time_s is None) == (mode == "points")
    for j, value in ((1, "A"), (2, "2000"), (4, "1200"), (5, "42."), (6, "mismatch"), (7, "NaN")):
        lines = [list(v) for v in source_lines]
        lines[1][j] = value
        with pytest.raises(ValueError):
            parse(lines)
    with pytest.raises(ValueError):
        parse(source_lines + [source_lines[-1]])


def test_cli_city_pipeline(trace, tmp_path, capsys):
    def cli(*args):
        assert main(["calibration", *map(str, args)]) == 0
        return json.loads(capsys.readouterr().out)

    base = [
        "city",
        trace.path,
        "--campaign",
        "route",
        "--station",
        "B",
        "--source",
        "synthetic",
        "--power-basis",
        "incoherent_mean",
        "--weather",
        trace.weather,
        "--scenario",
        "rain",
    ]
    dest = tmp_path / "fit.json"
    source = ["--city", trace.path, "--weather", trace.weather]
    for tag, idx in (("train", [1, 3, 6]), ("hold", [2, 4, 5])):
        csv_path = tmp_path / (tag + ".csv")
        blank = tmp_path / (tag + "-blank.json")
        cli(*base, "--receivers", *idx, "--template", csv_path, "--out", blank)
        rows = json.loads(blank.read_bytes())["rows"]
        with csv_path.open() as f:
            lines = list(csv.reader(f))
        for line, row in zip(lines[1:], rows, strict=True):
            line[-1] = str(row["nominal_dbm"] - 2.5)
        with csv_path.open("w", newline="") as f:
            csv.writer(f).writerows(lines)
        cli(*base, "--readings", csv_path, "--out", tmp_path / (tag + ".json"))
    tr = tmp_path / "train.json"
    result = cli("fit", tr, *source, "--out", dest)
    assert result["bias_db"]["default"] == pytest.approx(2.5)
    assert cli("verify", dest, "--train", tr, *source)["internal_consistency"] == "PASS"
    report = cli("evaluate", dest, tmp_path / "hold.json", *source, "--out", tmp_path / "test.json")
    assert report["metrics"]["rmse_db"] < 1e-12
    cli(
        "predict",
        dest,
        tmp_path / "hold-blank.json",
        *source,
        "--out",
        tmp_path / "prediction.json",
    )
    assert (
        json.loads((tmp_path / "prediction.json").read_bytes())["predictions"]
        == json.loads((tmp_path / "test.json").read_bytes())["predictions"]
    )
