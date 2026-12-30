"""Raw CRC attachment and checking, TS 38.212 V18.4.0 §5.1.

These are communication error-detection polynomials, not authentication codes.
https://www.etsi.org/deliver/etsi_ts/138200_138299/138212/18.04.00_60/ts_138212v180400p.pdf
"""

from functools import lru_cache
from typing import Literal

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params, Port
from .contracts import BITS, METRICS, metrics, spec

# Degree and coefficients below the implicit leading term.
_POLY = {
    "CRC24A": (24, 0x864CFB),
    "CRC24B": (24, 0x800063),
    "CRC24C": (24, 0xB2B117),
    "CRC16": (16, 0x1021),
    "CRC11": (11, 0x621),
    "CRC6": (6, 0x21),
}
_VALID = Port("Metrics", "1", ("block",), "prediction")


class CRC(Params):
    polynomial: Literal["CRC24A", "CRC24B", "CRC24C", "CRC16", "CRC11", "CRC6"] = "CRC24A"
    payload_bits: int = Field(
        0, ge=0, description="Bits before parity per block. Zero selects one complete block"
    )


def _layout(p, n, check):
    width = _POLY[p.polynomial][0]
    extra = width if check else 0
    payload = p.payload_bits or n - extra
    if payload <= 0 or n <= 0 or n % (payload + extra):
        raise ValueError("CRC requires complete blocks with a nonempty payload")
    return n // (payload + extra), payload, width


def _infer(p, x, check):
    src = x["bits"]
    count, payload, width = _layout(p, src.shape[0], check)
    framing = {"polynomial": p.polynomial, "payload_bits": payload}
    if check:
        if src.attrs.get("crc", framing) != framing:
            raise ValueError("CRC configuration differs from declared framing")
        return {
            "bits": spec(BITS, (count * payload,), "uint8", source=src),
            "valid": spec(_VALID, (count,), "bool", attrs={"meaning": "zero remainder"}),
            "metrics": metrics(("failure_rate", "1"), ("failed", "block"), ("checked", "block")),
        }
    return {
        "bits": spec(
            BITS, (count * (payload + width),), "uint8", source=src, attrs={"crc": framing}
        )
    }


@lru_cache(maxsize=6)
def _byte_table(name):
    width, poly = _POLY[name]
    n = max(8, width)
    aligned = poly << (n - width)
    mask = (1 << n) - 1
    table = np.arange(256, dtype=np.uint32) << (n - 8)
    for _ in range(8):
        table = ((table << 1) & mask) ^ ((table >> (n - 1)) * aligned)
    return n, aligned, mask, table


def _remainder(p, rows, check):
    """MSB first. Align short registers to eight bits. Never pad the final partial octet."""
    n, poly, mask, table = _byte_table(p.polynomial)
    width = _POLY[p.polynomial][0]
    start = rows.shape[1] // 8 * 8
    r = np.zeros(len(rows), dtype=np.uint32)
    if rows.dtype.kind not in "bu" or (rows > 1).any():
        raise ValueError("CRC input must be binary")
    packed = np.packbits(rows[:, :start], axis=1)
    if len(rows) == 1:
        # Avoid allocating a length-one vector for each byte of long messages.
        value = 0
        for k, b in enumerate(packed[0]):
            if k % 16384 == 0:
                check()
            value = ((value << 8) & mask) ^ int(table[(value >> (n - 8)) ^ int(b)])
        r[0] = value
    else:
        for k, b in enumerate(packed.T):
            if k % 1024 == 0:
                check()
            r = ((r << 8) & mask) ^ table[(r >> (n - 8)) ^ b]
    for bit in rows[:, start:].T:
        r = ((r << 1) & mask) ^ (((r >> (n - 1)) ^ bit) * poly)
    return r >> (n - width)


def _run(p, x, ctx, check):
    bits = x["bits"]
    count, payload, width = _layout(p, len(bits), check)
    data = bits.reshape(count, -1)
    out = np.empty((count, payload if check else payload + width), np.uint8)
    valid = np.empty(count, bool) if check else None
    for start in range(0, count, 4096):
        ctx.check()
        sl = slice(start, min(count, start + 4096))
        remainder = _remainder(p, data[sl], ctx.check)
        out[sl, :payload] = data[sl, :payload]
        if check:
            valid[sl] = remainder == 0
        else:
            out[sl, payload:] = (remainder[:, None] >> np.arange(width - 1, -1, -1)) & 1
    if not check:
        return {"bits": out.ravel()}
    failed = count - np.count_nonzero(valid)
    return {
        "bits": out.ravel(),
        "valid": valid,
        "metrics": np.array([failed / count, failed, count]),
    }


def definitions():
    common = (
        "3GPP TS 38.212 V18.4.0 §5.1. Systematic CRC, initial register zero, MSB first, no final mask or channel-specific scrambling.",
    )
    return [
        Definition(
            "crc.attach",
            "Attach CRC",
            "Transmitter",
            CRC,
            {"bits": BITS},
            {"bits": BITS},
            lambda p, x: _infer(p, x, False),
            lambda p, x, ctx: _run(p, x, ctx, False),
            assumptions=common,
        ),
        Definition(
            "crc.check",
            "Check CRC",
            "Receiver",
            CRC,
            {"bits": BITS},
            {"bits": BITS, "valid": _VALID, "metrics": METRICS},
            lambda p, x: _infer(p, x, True),
            lambda p, x, ctx: _run(p, x, ctx, True),
            purpose="detector",
            assumptions=common
            + (
                "Return every payload, including failed blocks. A zero remainder cannot prove that all payload bits are correct.",
            ),
        ),
    ]
