"""Coherent detector inputs are waveforms only. Analytic labels go to a separate evaluator."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from test_radio_graph import RADIO, node, transmit

from deeptelecom.experiments import Project, Workspace, execute, verify
from deeptelecom.experiments.radio.contracts import IQ, spec
from deeptelecom.experiments.storage import read_array


def _project():
    return Project.load((Path(__file__).parents[1] / "examples/radio_ambiguity.json").read_bytes())


def _execute(tmp, p):
    plan = Workspace(tmp).prepare(p, "main")
    result = execute(plan, tmp, force=True)
    folder = tmp / "runs" / result["runId"]
    receipt = verify(folder, result["sha256"])
    assert receipt["integrity"] == "PASS" and receipt["physicalValidation"] == "unvalidated"
    out = result["outputs"]
    return out, lambda n, k: read_array(folder, out[n][k])


def test_one_point_and_zero_points_share_detector_contracts(tmp_path):
    project = _project()
    info, arr = _execute(tmp_path / "one", project)
    blank = _project()
    del blank.scenes[0].data["objects"][2]["radar"]
    empty, control = _execute(tmp_path / "zero", blank)
    c = 299792458.0
    fs = 20e6
    fc = 30e9
    mono = 20 * c / fs
    baseline = 8 * c / fs
    v = 6 * fs / 16384 * c / (2 * fc)
    np.testing.assert_allclose(
        control("direct", "waveform"), arr("direct", "waveform"), rtol=0, atol=0
    )
    assert np.linalg.norm(arr("direct", "waveform")) > 0
    assert not control("mono", "paths").size
    for kind, reference in (("mono", [mono, v]), ("bi", [2 * (mono - baseline), 2 * v])):
        labels = arr(kind + "_labels", "targets")
        assert info[kind + "_labels"]["targets"]["role"] == "ground_truth"
        np.testing.assert_allclose(labels[0], reference, atol=3e-10, rtol=0)
        detected = arr(kind + "_peaks", "detections")
        np.testing.assert_allclose(detected[0, 1:3], reference, rtol=1e-12)
        np.testing.assert_array_equal(arr(kind + "_match", "metrics")[:3], [1, 0, 0])
        np.testing.assert_array_equal(control(kind + "_match", "metrics"), np.zeros(5))
        assert control(kind + "_labels", "targets").shape == (0, 2)
        assert not control(kind + "_cfar", "mask").any()
        assert not control(kind + "_peaks", "detections").any()
        for key, port in [
            (kind, "observed"),
            (kind + "_rx", "waveform"),
            (kind + "_caf", "cube"),
            (kind + "_cfar", "mask"),
            (kind + "_peaks", "detections"),
        ]:
            a, b = info[key][port], empty[key][port]
            assert a["role"] in {"observation", "prediction"}
            assert a["attrs"] == b["attrs"] and a["shape"] == b["shape"]
            assert not {"target_ids", "positions", "velocities", "rcs", "targets"}.intersection(
                a["attrs"]
            )


@pytest.mark.parametrize("nfft,window", [(91, "boxcar"), (128, "hann")])
def test_cross_ambiguity_against_direct_complex_dot_products(nfft, window):
    rng = np.random.default_rng(909)
    fs = 1e6
    array = rng.standard_normal((2, 102)) + 1j * rng.standard_normal((2, 102))
    inp = {
        k: SimpleNamespace(spec=spec(IQ, (102,), fs=fs, fc=3.5e9), data=x)
        for k, x in zip(("reference", "surveillance"), array, strict=True)
    }
    out = node("radar.ambiguity", inp, nfft=nfft, window=window, max_lag=11, side_bins=12).cube
    w = np.hanning(91) if window == "hann" else np.ones(91)
    frequencies = np.arange(-12, 13) * fs / nfft
    # Explicit finite sums. No FFT, circular lag or variable overlap.
    rot = np.exp(-2j * np.pi * frequencies[:, None] * np.arange(91) / fs)
    template = array[0, :91]
    expected = np.column_stack(
        [rot @ (w * template.conj() * array[1, lag : lag + 91]) for lag in range(12)]
    )
    expected /= sum(w * abs(template) ** 2)
    np.testing.assert_allclose(out.data, expected, atol=3e-15, rtol=0)
    assert out.spec.attrs["geometry"] == "bistatic"
    inp["reference"].data[:] = 0
    with pytest.raises(ValueError, match="reference channel"):
        node("radar.ambiguity", inp, nfft=nfft, max_lag=11, side_bins=12)


def test_distance_conventions_and_grid_validation_reject_mixing():
    _, _, grid, wave = transmit()
    w = wave.spec
    surv = replace(w, attrs=w.attrs | dict(radar_channel="surveillance", radar_geometry="bistatic"))
    ref = replace(w, attrs=w.attrs | dict(radar_channel="reference", radar_geometry="bistatic"))
    d = RADIO["radar.ambiguity"]
    for a, b, reason in (
        (w, surv, "direct reference"),
        (surv, ref, "surveillance"),
        (replace(ref, fs=1e6), surv, "fs"),
        (replace(ref, t0=1), surv, "time origin"),
    ):
        with pytest.raises(ValueError, match=reason):
            d.infer(d.parameters(), {"reference": a, "surveillance": b})
    with pytest.raises(ValueError, match="geometry"):
        d.infer(d.parameters(mode="monostatic"), {"reference": ref, "surveillance": surv})
    for name, value, reason in (("spacing_hz", 1.0, "spacing"), ("symbol_time_s", 3.0, "period")):
        d = RADIO["ofdm.demodulate"]
        with pytest.raises(ValueError, match=reason):
            d.infer(d.parameters(), {"waveform": replace(w, attrs=w.attrs | {name: value})})
    observed = RADIO["ofdm.demodulate"].infer(
        RADIO["ofdm.demodulate"].parameters(), {"waveform": surv}
    )["grid"]
    d = RADIO["radar.range_doppler"]
    with pytest.raises(ValueError, match="Bistatic"):
        d.infer(d.parameters(), {"transmitted": grid.spec, "observed": observed})
    d = RADIO["radar.match"]
    t = node("radar.targets").targets.spec
    with pytest.raises(ValueError, match="cannot be matched"):
        d.infer(
            d.parameters(), {"targets": t, "detections": replace(t, attrs={"geometry": "bistatic"})}
        )
