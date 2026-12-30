"""Gray square QAM, circular complex noise and independent comparison nodes."""

from dataclasses import replace
from math import isqrt
from typing import Literal

import numpy as np
from pydantic import Field

from ...receiver import CONSTELLATION, hard_decision
from ..contracts import Definition, Params, Port
from .contracts import BITS, IQ, METRICS, SYMBOLS, compare_axes, metrics, reference, spec

LLR = Port("Observation", "1", ("bit",))


class Source(Params):
    count: int = Field(1024, ge=1, le=2**28, description="Number of independent equiprobable bits")


class QAM(Params):
    order: Literal[4, 16, 64, 256] = Field(4, description="Square Gray QAM constellation size")

    @property
    def width(self):
        return self.order.bit_length() - 1


class Noise(Params):
    snr_db: float = Field(
        24.0, ge=-200, le=250, description="Sample SNR, including any prefix or guard"
    )


class SoftDecision(QAM):
    variance: float = Field(
        0.1, gt=0, le=1e9, description="Circular noise variance E|n|² at the detected symbol"
    )
    method: Literal["exact", "maxlog"] = "exact"


def _source(p, _):
    return {"bits": spec(BITS, (p.count,), "uint8")}


def _bits(p, _, ctx):
    return {"bits": ctx.rng.integers(0, 2, p.count, dtype=np.uint8)}


def _modulation(p, x):
    src = x["bits"]
    n, tail = divmod(src.shape[0], p.width)
    if tail:
        raise ValueError(f"Bit count must be divisible by {p.width} for {p.order}-QAM.")
    return {
        "symbols": spec(
            SYMBOLS,
            (n,),
            source=src,
            normalization="unit mean constellation energy",
            attrs={"order": p.order, "mapping": "gray-iq-msb"},
        )
    }


def _axis(order):
    m = isqrt(order)
    rank = np.arange(m)
    return rank ^ (rank >> 1), (m - 1 - 2 * rank) / np.sqrt(2 * (order - 1) / 3)


def _qam(p, x, ctx):
    bits = x["bits"]
    if not np.all((bits == 0) | (bits == 1)):
        raise ValueError("Invalid bit value, expected zero or one")
    pairs = bits.reshape(-1, p.width)
    if p.order == 4:
        # Convert the SDK's phase-index labels to bit signs on I and Q.
        index = (pairs[:, 0] << 1) | pairs[:, 1]
        return {"symbols": CONSTELLATION[[0, 3, 1, 2]][index]}
    gray, levels = _axis(p.order)
    levels = levels[np.argsort(gray)]
    digits = pairs.reshape(-1, 2, p.width // 2) @ (1 << np.arange(p.width // 2 - 1, -1, -1))
    return {"symbols": levels[digits[:, 0]] + 1j * levels[digits[:, 1]]}


def _decision(p, x):
    src = x["symbols"]
    if (
        src.attrs.get("order", p.order) != p.order
        or src.attrs.get("mapping", "gray-iq-msb") != "gray-iq-msb"
    ):
        raise ValueError("QAM decision must use the same order and Gray labelling as the modulator")
    return {"bits": spec(BITS, (src.shape[0] * p.width,), "uint8", source=src)}


def _decode(p, x, ctx):
    y = x["symbols"]
    bits = np.empty((y.size, p.width), dtype=np.uint8)
    if p.order == 4:
        label = hard_decision(y)
        bits[:, 0] = (label == 1) | (label == 2)
        bits[:, 1] = label >= 2
    else:
        m = isqrt(p.order)
        scale = np.sqrt(2 * (p.order - 1) / 3)
        for j, component in enumerate([y.real, y.imag]):
            idx = np.rint((m - 1 - component * scale) / 2).clip(0, m - 1).astype(np.uint8)
            gray = idx ^ (idx >> 1)
            for k in range(p.width // 2):
                bits[:, (j + 1) * (p.width // 2) - 1 - k] = (gray >> k) & 1
    return {"bits": bits.ravel()}


def _llr_spec(p, x):
    src = _decision(p, x)["bits"]
    return {
        "llr": spec(
            LLR,
            src.shape,
            "float64",
            source=src,
            attrs={
                "order": p.order,
                "mapping": "gray-iq-msb",
                "sign": "positive_zero",
                "method": p.method,
            },
            normalization="ln P(bit=0)/P(bit=1)",
        )
    }


def _llr(p, x, ctx):
    labels, alphabet = _axis(p.order)
    width = p.width // 2
    values = x["symbols"]
    result = np.empty((len(values), 2, width))
    reduce = np.logaddexp.reduce if p.method == "exact" else np.maximum.reduce
    for start in range(0, len(values), 8192):
        ctx.check()
        sl = slice(start, start + 8192)
        for axis, y in enumerate((values[sl].real, values[sl].imag)):
            exponent = -((y[:, None] - alphabet) ** 2) / p.variance
            for j in range(width):
                zeros = (labels & (1 << (width - 1 - j))) == 0
                result[sl, axis, j] = reduce(exponent[:, zeros], axis=1) - reduce(
                    exponent[:, ~zeros], axis=1
                )
    return {"llr": result.ravel()}


def _noise_spec(p, x):
    src = x["waveform"]
    if not src.fs:
        raise ValueError("AWGN requires a waveform sampling rate")
    return {"waveform": replace(src, dtype="complex128", role="observation")}


def add_noise(x, power, ctx):
    """Circular AWGN with E|N|²=power. Keep draw order identical across block sizes."""
    result = x.astype(np.complex128, copy=True)
    flat = result.reshape(-1)
    std = np.sqrt(power / 2)
    for start in range(0, flat.size, 65536):
        ctx.check()
        out = flat[start : start + 65536]
        z = ctx.rng.standard_normal((out.size, 2))
        out += std * (z[:, 0] + 1j * z[:, 1])
    return result


def _noise(p, x, ctx):
    y = x["waveform"]
    power = np.vdot(y, y).real / y.size
    if not np.isfinite(power) or power <= 0:
        raise ValueError("Sample SNR requires nonzero finite waveform power")
    return {"waveform": add_noise(y, power * 10 ** (-p.snr_db / 10), ctx)}


def _score(x, *columns):
    left, right = x["reference"], x["estimate"]
    compare_axes(left, right)
    return {"metrics": metrics(*columns)}


def _ber(p, x, ctx):
    errors = np.count_nonzero(x["reference"] != x["estimate"])
    count = x["reference"].size
    return {"metrics": np.array([errors / count, errors, count])}


def _ratio(x):
    ref = x["reference"]
    err = x["estimate"] - ref
    power = np.vdot(ref, ref).real
    if power <= 0:
        raise ValueError("Reference energy must be positive for normalized errors")
    return np.vdot(err, err).real / power


def _evm(p, x, ctx):
    nmse = _ratio(x)
    return {"metrics": np.array([np.sqrt(nmse), nmse])}


def _metric(kind, label, port, cols, compute):
    return Definition(
        kind,
        label,
        "Metrics",
        Params,
        {"reference": reference(port), "estimate": port},
        {"metrics": METRICS},
        lambda p, x: _score(x, *cols),
        compute,
        purpose="evaluator",
        assumptions=("Exact index alignment. No gain, delay or phase fit.",),
    )


def definitions():
    return [
        Definition(
            "bits.source",
            "Bit source",
            "Transmitter",
            Source,
            {},
            {"bits": BITS},
            _source,
            _bits,
            purpose="source",
            assumptions=("Independent Bernoulli(0.5) symbols.",),
        ),
        Definition(
            "mod.qam",
            "QPSK / QAM",
            "Transmitter",
            QAM,
            {"bits": BITS},
            {"symbols": SYMBOLS},
            _modulation,
            _qam,
            assumptions=(
                "Gray-labelled square QAM, I first, most significant bit first per axis.",
            ),
        ),
        Definition(
            "mod.decision",
            "QAM hard decision",
            "Receiver",
            QAM,
            {"symbols": SYMBOLS},
            {"bits": BITS},
            _decision,
            _decode,
            purpose="detector",
            assumptions=("Independent nearest-neighbour decisions without channel compensation.",),
        ),
        Definition(
            "mod.llr",
            "Soft QAM demapping",
            "Receiver",
            SoftDecision,
            {"symbols": SYMBOLS},
            {"llr": LLR},
            _llr_spec,
            _llr,
            purpose="detector",
            workspace_bytes=lambda p, x, y: min(8192, x["symbols"].shape[0]) * isqrt(p.order) * 48,
            assumptions=(
                "Independent equiprobable bits in square Gray QAM with circular Gaussian noise. Positive LLR favours zero. Exact marginalization or max-log per axis. Supply the post-equalization variance explicitly.",
            ),
        ),
        Definition(
            "noise.awgn",
            "AWGN at sample SNR",
            "Channel",
            Noise,
            {"waveform": IQ},
            {"waveform": IQ},
            _noise_spec,
            _noise,
            purpose="simulator",
            assumptions=(
                "Circular Gaussian, measured mean input power over the whole record. Offline SNR control, no physical noise floor.",
            ),
        ),
        _metric(
            "metrics.ber",
            "Bit error rate",
            BITS,
            (("ber", "1"), ("bit_errors", "bit"), ("bits", "bit")),
            _ber,
        ),
        _metric("metrics.evm", "RMS EVM", SYMBOLS, (("evm_rms", "1"), ("nmse", "1")), _evm),
        _metric(
            "metrics.nmse",
            "Waveform NMSE",
            IQ,
            (("nmse", "1"),),
            lambda p, x, c: {"metrics": np.array([_ratio(x)])},
        ),
    ]
