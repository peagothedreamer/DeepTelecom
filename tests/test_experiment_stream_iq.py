from pathlib import Path

import numpy as np
import pytest

from deeptelecom.experiments import Project, run, validate
from deeptelecom.experiments.project import Schedule
from deeptelecom.experiments.storage import read_array, verify


def iq():
    return Project.load(
        (Path(__file__).parents[1] / "examples/stream_iq.json").read_bytes()
    ).experiment()


def test_stream_matches_independent_linear_convolution_and_single_capture(tmp_path):
    e = iq()
    result = run(e, tmp_path)
    folder = tmp_path / "runs" / result["runId"]
    assert verify(folder)["integrity"] == "PASS"

    def data(node, port="waveform"):
        return read_array(folder, result["outputs"][node][port]).ravel()

    tx = data("prefix")
    rx = data("prop")
    # The echo arrives more than one full symbol late. Splitting at symbol boundaries loses ISI.
    h = np.zeros(82, complex)
    h[80:] = np.asarray([0.75, 0.25]) * (0.34 + 0.12j)
    phase = np.exp(2j * np.pi * 540 * np.arange(tx.size) / 1e6)
    expected = tx + phase * np.convolve(tx, h)[: tx.size]
    np.testing.assert_allclose(rx, expected, atol=2e-13)
    assert np.max(abs(rx[80:144] - tx[80:144])) > 0.1
    # Interference need not cross a QPSK decision boundary. Check physical impairment and
    # independently count bit errors instead of requiring nonzero BER.
    bits, decisions = data("bits", "bits"), data("decide", "bits")
    errors = (bits != decisions).reshape(-1, 128).sum(axis=1)
    np.testing.assert_array_equal(data("ber", "metrics").reshape(-1, 3)[:, 1], errors)
    assert np.linalg.norm(rx - tx) / np.linalg.norm(tx) > 0.1
    e.node("bits").params["count"] *= e.schedule.steps
    e.schedule = Schedule()
    batch = run(e, tmp_path)
    directory = tmp_path / "runs" / batch["runId"]
    for node in ["prefix", "prop", "noise"]:
        np.testing.assert_allclose(
            data(node), read_array(directory, batch["outputs"][node]["waveform"]), atol=1e-13
        )


@pytest.mark.parametrize("key", ["rate", "symbol", "tail", "interval", "clock"])
def test_rejects_discontinuous_or_ambiguous_blocks(key):
    e = iq()
    match key:
        case "rate":
            e.clocks.sample *= 0.5
        case "symbol":
            e.clocks.symbol *= 2
        case "tail":
            e.node("prop").params["tail_samples"] = 10
        case "interval":
            e.schedule.interval_s *= 2
        case "clock":
            e.node("prop").clock = "symbol"
    with pytest.raises(ValueError, match="block|tail|clock"):
        validate(e)
