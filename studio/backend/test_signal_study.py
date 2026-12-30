import io
import json
from zipfile import ZipFile

import numpy as np
import pytest

from studio import browser

from . import catalog, job, server, worker
from .test_solver import scene


def signal_request():
    setup = scene(frames=4, noiseFigureDb=14)
    setup["stations"] = [
        dict(id="BS-01", position=[-28, 12, 22], powerDbm=18),
        dict(id="BS-02", position=[-16, -25, 18], powerDbm=18),
        dict(id="BS-03", position=[21, 19, 16], powerDbm=18),
        dict(id="BS-04", position=[32, -14, 20], powerDbm=18),
    ]
    setup["serving"] = "BS-01"
    return dict(
        module="signal",
        scene=setup,
        params=dict(waveform="SDK QPSK", rxA="id:BS-03", rxB="id:BS-04", samples=1024, pilot=128),
    )


def test_real_signal_workflow_and_archive(monkeypatch, tmp_path):
    for mod in (job, server, catalog):
        monkeypatch.setattr(mod, "RUNS", tmp_path / "runs", raising=False)
    request = catalog.normalize(signal_request())
    path = job.new_job(request)
    assert worker.execute(path) == 0, job.read_json(path / "state.json").get("error")
    verified, manifest = server.verified_run(path, verify_all=True)
    assert verified == request == worker.replay_request(path.name)
    info = job.read_json(path / "result.json")["signal"]
    view = job.read_json(path / info["view"])
    assert view["tx"] == ["BS-01", "BS-02"] and view["rx"] == ["BS-03", "BS-04"]
    assert len(view["outputs"]) == 12 and info["rankDeficient"] == 0
    assert manifest["physicalValidation"] == "unvalidated"
    with (
        np.load(path / "linked-signal.npz", allow_pickle=False) as raw,
        np.load(path / "signal-processing.npz", allow_pickle=False) as spatial,
    ):
        assert raw["recovered"].shape == (2, 2, 1024)
        assert np.array_equal(raw["rx_m"], [[21, 19, 16], [32, -14, 20]])
        assert np.allclose(
            raw["contribution_sqrt_mw"].sum(1) + raw["noise_sqrt_mw"], raw["rx_sqrt_mw"]
        )
        assert np.array_equal(spatial["reference_symbols"], raw["payload"])
        for output in view["outputs"]:
            mode = output["method"]
            i = output["tx"]
            index = (output["rx"], i) if output["rx"] is not None else (i,)
            z = np.asarray(output["points"]) @ np.array([1, 1j])
            np.testing.assert_array_equal(z, spatial[mode + "_symbols"][index])
            assert np.linalg.norm(z - raw["payload"][i]) / np.linalg.norm(
                raw["payload"][i].astype(complex)
            ) == pytest.approx(output["symbolEvm"])
            if mode == "lmmse":
                assert output["iqEvm"] < min(spatial["single_iq_evm"][:, i])
        assert np.max(spatial["spread_symbol_evm"]) < 0.01
    archive = io.BytesIO()
    server.write_archive(path, archive)
    with ZipFile(archive) as entries:
        assert entries.testzip() is None
        assert {info["view"], "signal-processing.npz", "signal-processing.json"} <= set(
            entries.namelist()
        )
    (path / info["view"]).write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="integrity"):
        server.artifact(path, info["view"])


def test_wasm_spectrum_matches_full_welch():
    from scipy.signal import welch

    from studio.backend.signal_study import _trace

    rng = np.random.default_rng(51)
    # The virtual stride view exceeds wasm32's limit. Leave a partial last hop.
    iq = rng.normal(size=270103) + 1j * rng.normal(size=270103)
    _, density = welch(iq, nperseg=512, noverlap=256, detrend=False, return_onesided=False)
    expected = 10 * np.log10(np.fft.fftshift(density) / density.max())
    np.testing.assert_allclose(_trace(iq)["spectrumDb"], expected, rtol=0, atol=1e-11)


def test_static_signal_requires_explicit_qpsk():
    options = next(w for w in json.loads(browser.status())["sceneWorkflows"] if w["id"] == "signal")
    assert next(f for f in options["fields"] if f["key"] == "waveform")["options"] == ["SDK QPSK"]
    request = signal_request()
    assert json.loads(browser.prepare(json.dumps(request), validate=True)) == catalog.normalize(
        request
    )
    request["params"].pop("waveform")
    with pytest.raises(ValueError, match="MATLAB LTE"):
        browser.prepare(json.dumps(request), validate=True)
    request["params"].update(waveform="SDK QPSK", samples=4096)
    with pytest.raises(ValueError, match="2048"):
        browser.prepare(json.dumps(request), validate=True)
