"""Whole-constellation soft estimates and independent binary matrix controls."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from test_radio_graph import node

from deeptelecom.experiments import Project, run, verify
from deeptelecom.experiments.radio.baseband import LLR
from deeptelecom.experiments.radio.contracts import BITS, spec
from deeptelecom.experiments.radio.ldpc import _check_update
from deeptelecom.experiments.storage import read_array


def _bits(data):
    b = np.asarray(data, dtype=np.uint8).ravel()
    return SimpleNamespace(data=b, spec=spec(BITS, b.shape, "uint8"))


def _soft(data):
    y = np.asarray(data, float).ravel()
    return SimpleNamespace(
        data=y, spec=spec(LLR, y.shape, "float64", attrs={"sign": "positive_zero"})
    )


@pytest.mark.parametrize("order", [4, 16, 64, 256])
@pytest.mark.parametrize("mode", ["exact", "maxlog"])
def test_soft_metrics_match_full_complex_constellation(order, mode):
    width = order.bit_length() - 1
    labels = (np.arange(order)[:, None] >> np.arange(width - 1, -1, -1)) & 1
    symbols = node("mod.qam", {"bits": _bits(labels)}, order=order).symbols
    points = symbols.data.copy()
    noise = np.random.default_rng(91).normal(size=(order, 2))
    samples = points + 0.22 * (noise[:, 0] + 1j * noise[:, 1])
    symbols.data = samples
    variance = 0.1
    result = node("mod.llr", {"symbols": symbols}, order=order, method=mode, variance=variance).llr
    exponent = -(abs(samples[:, None] - points) ** 2) / variance
    reduce = np.logaddexp.reduce if mode == "exact" else np.maximum.reduce
    oracle = np.column_stack(
        [
            reduce(exponent[:, b == 0], axis=1) - reduce(exponent[:, b == 1], axis=1)
            for b in labels.T
        ]
    )
    np.testing.assert_allclose(result.data, oracle.ravel(), rtol=1e-12, atol=1e-13)
    assert result.spec.attrs["sign"] == "positive_zero"
    if mode == "maxlog":
        hard = node("mod.decision", {"symbols": symbols}, order=order).bits
        np.testing.assert_array_equal(result.data < 0, hard.data)


def test_hamming_as_custom_systematic_ldpc_weak_single_errors():
    code = node(
        "ldpc.design", information_bits=4, checks=[[0, 1, 2, 4], [0, 1, 3, 5], [0, 2, 3, 6]]
    ).code
    payload = (np.arange(16)[:, None] >> np.arange(3, -1, -1)) & 1
    words = node("ldpc.encode", {"bits": _bits(payload), "code": code}).bits.data.reshape(-1, 7)
    matrix = np.array([[1, 1, 1, 0, 1, 0, 0], [1, 1, 0, 1, 0, 1, 0], [1, 0, 1, 1, 0, 0, 1]])
    np.testing.assert_array_equal(words[:, :4], payload)
    assert not ((words @ matrix.T) % 2).any()
    assert min(words[1:].sum(axis=1)) == 3
    soft = np.repeat((1 - 2 * words.astype(float)) * 8, 8, axis=0)
    for j in range(7):
        soft[1 + j :: 8, j] *= -0.125
    decoded = node("ldpc.decode", {"code": code, "llr": _soft(soft)}, iterations=5)
    np.testing.assert_array_equal(decoded.bits.data.reshape(-1, 4), np.repeat(payload, 8, axis=0))
    np.testing.assert_array_equal(decoded.status.data[:, 0], np.tile([0, 1, 1, 1, 1, 1, 1, 1], 16))
    assert decoded.metrics.data[1] == 0


def test_extrinsic_check_values_include_ties_and_zero_messages():
    q = np.array([[1, -1, -3, 0, 0, -4, -7, 1, -2], [2, 8, -7, 0, 1, 4, 6, -2, -2]], float)
    ptr = np.array([0, 3, 7, 9])
    rows = np.repeat(np.arange(3), np.diff(ptr))
    out = _check_update(q, rows, ptr, 0.75)
    for j, k in enumerate(rows):
        others = q[:, (rows == k) & (np.arange(len(rows)) != j)]
        expected = 0.75 * np.prod(np.sign(others), axis=1) * np.min(abs(others), axis=1)
        np.testing.assert_array_equal(out[:, j], expected)


def test_explicit_triangular_code_and_bad_framing():
    with pytest.raises(ValueError, match="ending"):
        node("ldpc.design", information_bits=2, checks=[[0, 0, 2], [1, 3]])
    with pytest.raises(ValueError, match="Every"):
        node("ldpc.design", information_bits=2, checks=[[0, 2], [0, 3]])
    code = node("ldpc.design", information_bits=2, checks=[[0, 2], [1, 2, 3]]).code
    with pytest.raises(ValueError, match="complete"):
        node("ldpc.encode", {"code": code, "bits": _bits([0])})
    with pytest.raises(ValueError, match="complete"):
        node("ldpc.decode", {"code": code, "llr": _soft([0.0])})
    bad = _soft([1.0] * 4)
    bad.spec.attrs["sign"] = "positive_one"
    with pytest.raises(ValueError, match="favoring zero"):
        node("ldpc.decode", {"code": code, "llr": bad})
    with pytest.raises(ValueError, match="binary"):
        node("ldpc.encode", {"code": code, "bits": _bits([0, 2])})
    code.data[0, 1] = 19
    with pytest.raises(ValueError, match="indices"):
        node("ldpc.encode", {"code": code, "bits": _bits([0, 1])})


def test_ldpc_graph_exact_syndrome_crc_and_all_samples(tmp_path):
    p = Project.load((Path(__file__).parents[1] / "examples/radio_ldpc.json").read_bytes())
    s = run(p.experiment(), tmp_path, force=True)
    path = tmp_path / "runs" / s["runId"]
    assert verify(path, s["sha256"])["integrity"] == "PASS"

    def get(n, k):
        return read_array(path, s["outputs"][n][k])

    h = np.zeros((128, 256), np.uint8)
    row, col = get("code", "code").T
    h[row, col] = 1
    np.testing.assert_array_equal(h[:, :128].sum(axis=0), 3)
    np.testing.assert_array_equal(h[:, 128:], np.eye(128) + np.eye(128, k=-1))
    words = get("encode", "bits").reshape(-1, 256)
    np.testing.assert_array_equal(words[:, :128], get("attach", "bits").reshape(-1, 128))
    assert not ((words @ h.T) % 2).any()
    errors = np.count_nonzero(get("hard", "bits") != words.ravel())
    misses = np.count_nonzero(get("check", "bits") != get("raw", "bits"))
    assert get("raw_ber", "metrics")[1] == errors
    assert get("ber", "metrics")[1] == misses
    assert 0 < misses < errors
    status = get("decode", "status")
    assert len(status) == 128
    np.testing.assert_array_equal(status[:, 1] == 0, get("check", "valid"))
    assert get("decode", "metrics")[1] == np.count_nonzero(status[:, 1])
    assert get("decode", "metrics")[3] == status[:, 0].mean()
    assert np.all(status[status[:, 1] > 0, 0] == 24)
