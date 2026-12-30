"""Transport CRC checked against polynomial division and independent public check values."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from test_radio_graph import node

from deeptelecom.experiments import Project, run, verify
from deeptelecom.experiments.radio.contracts import BITS, spec
from deeptelecom.experiments.storage import read_array

# 3GPP TS 38.212 V18.4.0 §5.1. Independent, descending polynomial representation.
_POWERS = {
    "CRC24A": [24, 23, 18, 17, 14, 11, 10, 7, 6, 5, 4, 3, 1, 0],
    "CRC24B": [24, 23, 6, 5, 1, 0],
    "CRC24C": [24, 23, 21, 20, 17, 15, 13, 12, 8, 4, 2, 1, 0],
    "CRC16": [16, 12, 5, 0],
    "CRC11": [11, 10, 9, 5, 0],
    "CRC6": [6, 5, 0],
}


def _bits(data):
    b = np.asarray(data, dtype=np.uint8)
    return SimpleNamespace(data=b, spec=spec(BITS, b.shape, "uint8"))


def _long_division(data, powers):
    bits = int("".join(map(str, data)), 2) << powers[0]
    divisor = sum(1 << n for n in powers)
    while bits.bit_length() >= divisor.bit_length():
        bits ^= divisor << (bits.bit_length() - divisor.bit_length())
    return np.array(list(format(bits, f"0{powers[0]}b")), np.uint8)


@pytest.mark.parametrize("name", _POWERS)
def test_polynomial_division_nonbyte_blocks_and_corruption(name):
    rng = np.random.default_rng(702)
    for size in [1, 7, 8, 9, 139, 1024]:
        data = rng.integers(2, size=(5, size), dtype=np.uint8)
        params = dict(polynomial=name, payload_bits=size)
        tx = node("crc.attach", {"bits": _bits(data.ravel())}, **params).bits
        coded = tx.data.reshape(len(data), -1)
        parity = np.stack([_long_division(row, _POWERS[name]) for row in data])
        np.testing.assert_array_equal(coded, np.hstack([data, parity]))
        valid = node("crc.check", {"bits": tx}, **params)
        assert valid.valid.data.all()
        np.testing.assert_array_equal(valid.bits.data, data.ravel())
        coded[1, 0] ^= 1
        coded[3, -1] ^= 1
        checked = node("crc.check", {"bits": tx}, **params)
        np.testing.assert_array_equal(checked.bits.data, coded[:, :size].ravel())
        np.testing.assert_array_equal(checked.valid.data, [True, False, True, False, True])
        np.testing.assert_array_equal(checked.metrics.data, [0.4, 2, 5])


@pytest.mark.parametrize(
    "name,remainder", [("CRC24A", 0xCDE703), ("CRC24B", 0x23EF52), ("CRC16", 0x31C3)]
)
def test_public_check_values(name, remainder):
    # https://reveng.sourceforge.io/crc-catalogue/all.htm (LTE-A, LTE-B and XMODEM)
    payload = np.unpackbits(np.frombuffer(b"123456789", np.uint8))
    tx = node("crc.attach", {"bits": _bits(payload)}, polynomial=name).bits
    assert int.from_bytes(np.packbits(tx.data[len(payload) :]), "big") == remainder
    assert node("crc.check", {"bits": tx}, polynomial=name).valid.data[0]


def test_invalid_crc_framing_and_block_boundaries():
    with pytest.raises(ValueError, match="binary"):
        node("crc.attach", {"bits": _bits([1, 2, 0])})
    with pytest.raises(ValueError, match="complete blocks"):
        node("crc.check", {"bits": _bits([1])})
    with pytest.raises(ValueError, match="complete blocks"):
        node("crc.attach", {"bits": _bits([0, 1, 0])}, payload_bits=2)
    tx = node("crc.attach", {"bits": _bits([0, 1, 0])}).bits
    with pytest.raises(ValueError, match="configuration"):
        node("crc.check", {"bits": tx}, polynomial="CRC24B")


def test_graph_crc_detects_errors_without_dropping_failed_blocks(tmp_path):
    p = Project.load((Path(__file__).parents[1] / "examples/radio_crc.json").read_bytes())
    s = run(p.experiment(), tmp_path, force=True)
    path = tmp_path / "runs" / s["runId"]
    assert verify(path, s["sha256"])["integrity"] == "PASS"

    def get(n, k):
        return read_array(path, s["outputs"][n][k])

    sent = get("raw", "bits")
    received = get("check", "bits")
    assert sent.shape == received.shape
    differences = np.count_nonzero(sent != received)
    np.testing.assert_array_equal(
        get("ber", "metrics"), [differences / len(sent), differences, len(sent)]
    )
    words = get("attach", "bits").reshape(-1, 128)
    detected = get("decision", "bits").reshape(-1, 128)
    flags = get("check", "valid")
    assert 0 < flags.sum() < len(flags)
    np.testing.assert_array_equal(flags, (words == detected).all(axis=1))
