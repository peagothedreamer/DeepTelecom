"""Unitary OFDM on a centred grid. The channel receives one continuous sample stream."""

from math import isclose

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params
from .contracts import BLOCKS, GRID, IQ, SYMBOLS, spec


class Grid(Params):
    nfft: int = Field(64, ge=2, le=262144, description="Number of subcarriers including nulls")
    fs: float = Field(960000.0, gt=0, le=2e9, description="Complex sample clock (Hz)")
    fc: float = Field(3500000000.0, gt=0, le=1e12, description="Passband carrier (Hz)")
    guard: int = Field(0, ge=0, description="Unused subcarriers on each edge")
    null_dc: bool = Field(False, description="Reserve a null at zero frequency")


class Prefix(Params):
    cp: int = Field(16, ge=0, description="Cyclic prefix samples per OFDM symbol")


class Window(Params):
    start: int = Field(0, ge=0, description="First prefix sample index in the observed stream")


def _grid(p, x):
    src = x["symbols"]
    count = src.shape[0]
    n = p.nfft - 2 * p.guard - int(p.null_dc)
    if n <= 0 or not count:
        raise ValueError("Grid needs at least one active subcarrier and one data symbol")
    if p.fs > p.fc * 2:
        raise ValueError("Complex baseband must fit above zero passband frequency")
    if src.fs is not None and src.fs != p.fs or src.fc is not None and src.fc != p.fc:
        raise ValueError("Grid clock or carrier differs from symbol metadata")
    blocks = (count + n - 1) // n
    attrs = {k: src.attrs[k] for k in ("order", "mapping") if k in src.attrs}
    attrs.update(
        nfft=p.nfft,
        guard=p.guard,
        null_dc=p.null_dc,
        data_symbols=count,
        data_blocks=blocks,
        pilots=0,
        zero_padding=blocks * n - count,
        spacing_hz=p.fs / p.nfft,
        order_of_bins="fftshift",
    )
    return {
        "grid": spec(
            GRID,
            (blocks, p.nfft),
            source=src,
            fs=p.fs,
            fc=p.fc,
            attrs=attrs,
            normalization=src.normalization,
        )
    }


def active_bins(attrs):
    n = attrs["nfft"]
    guard = attrs["guard"]
    k = np.arange(guard, n - guard)
    return k[k != n // 2] if attrs["null_dc"] else k


def data_rows(a):
    """Return OFDM data indices, excluding preamble and optional in-frame training."""
    step = a.get("pilot_interval", 0)
    if not step:
        return slice(a["pilots"], None)
    row = np.arange(a["data_blocks"])
    return a["preamble"] + row + row // step


def pilot_rows(a):
    leading = a.get("preamble", a["pilots"])
    step = a.get("pilot_interval", 0)
    return np.r_[np.arange(leading), leading + step + np.arange(a["pilots"] - leading) * (1 + step)]


def _map(p, x, ctx):
    out = ctx.outputs["grid"]
    grid = np.zeros(out.shape, complex)
    bins = active_bins(out.attrs)
    values = np.pad(x["symbols"], (0, out.attrs["zero_padding"]))
    grid[:, bins] = values.reshape(len(grid), len(bins))
    return {"grid": grid}


def check_spacing(src, n):
    if not src.fs or not isclose(src.attrs.get("spacing_hz", 0), src.fs / n, rel_tol=1e-12):
        raise ValueError("Subcarrier spacing must equal sample rate divided by FFT length")


def _layout(src):
    a = src.attrs
    fields = ("nfft", "guard", "null_dc", "data_symbols", "data_blocks", "pilots")
    if not src.fs or not all(k in a for k in fields) or a.get("order_of_bins") != "fftshift":
        raise ValueError("Requires a centred OFDM layout with an explicit sample clock")
    n = a["nfft"]
    active = n - 2 * a["guard"] - int(a["null_dc"])
    if n < 2 or a["guard"] < 0 or active <= 0 or a["data_blocks"] < 1 or a["pilots"] < 0:
        raise ValueError("Invalid OFDM allocation")
    check_spacing(src, n)
    if "cp" in a and (
        not 0 <= a["cp"] <= n
        or not isclose(a.get("symbol_time_s", 0), (n + a["cp"]) / src.fs, rel_tol=1e-12)
    ):
        raise ValueError("Symbol period must include the declared prefix at this clock")
    if not (a["data_blocks"] - 1) * active < a["data_symbols"] <= a["data_blocks"] * active:
        raise ValueError("Invalid OFDM payload extent")
    step = a.get("pilot_interval", 0)
    if step and (
        step < 1
        or a.get("preamble", 0) < 1
        or a["pilots"] != a["preamble"] + (a["data_blocks"] - 1) // step
    ):
        raise ValueError("Invalid interleaved pilot layout")
    return a["data_blocks"] + a["pilots"], n


def _blocks(p, x):
    src = x["grid"]
    if src.shape != _layout(src):
        raise ValueError("Grid dimensions do not match the OFDM resource allocation")
    return {
        "blocks": spec(
            BLOCKS, src.shape, source=src, attrs=src.attrs, normalization="unitary inverse FFT"
        )
    }


def _ifft(p, x, ctx):
    return {"blocks": np.fft.ifft(np.fft.ifftshift(x["grid"], axes=1), axis=1, norm="ortho")}


def _stream(p, x):
    src = x["blocks"]
    blocks, n = _layout(src)
    if src.shape != (blocks, n) or p.cp > n:
        raise ValueError("Cyclic prefix must fit in one OFDM symbol")
    attrs = src.attrs | {"cp": p.cp, "symbol_time_s": (n + p.cp) / src.fs}
    return {
        "waveform": spec(
            IQ,
            (blocks * (n + p.cp),),
            source=src,
            attrs=attrs,
            normalization="unitary inverse FFT; cyclic prefix copied",
        )
    }


def _serialize(p, x, ctx):
    z = x["blocks"]
    if p.cp:
        z = np.concatenate((z[:, -p.cp :], z), axis=1)
    return {"waveform": z.ravel().copy() if not p.cp else z.ravel()}


def _demod_layout(p, x):
    src = x["waveform"]
    b, n = _layout(src)
    cp = src.attrs.get("cp")
    if cp is None or not 0 <= cp <= n:
        raise ValueError("Expected a known prefix length")
    remaining = src.shape[0] - p.start - b * (n + cp)
    if remaining < 0:
        raise ValueError("FFT windows exceed the observed stream")
    attrs = src.attrs | {"start": p.start, "discarded_tail": remaining}
    return {"grid": spec(GRID, (b, n), source=src, attrs=attrs, normalization="unitary FFT")}


def _fft(p, x, ctx):
    out = ctx.outputs["grid"]
    blocks, n = out.shape
    cp = out.attrs["cp"]
    end = p.start + blocks * (n + cp)
    y = x["waveform"][p.start : end].reshape(blocks, n + cp)[:, cp:]
    return {"grid": np.fft.fftshift(np.fft.fft(y, axis=1, norm="ortho"), axes=1)}


def _data(p, x):
    src = x["grid"]
    if src.shape != _layout(src):
        raise ValueError("Unexpected grid size")
    attrs = {k: src.attrs[k] for k in ("order", "mapping") if k in src.attrs}
    return {
        "symbols": spec(
            SYMBOLS,
            (src.attrs["data_symbols"],),
            source=src,
            attrs=attrs,
            normalization=src.normalization,
        )
    }


def _extract(p, x, ctx):
    a = ctx.inputs["grid"].attrs
    rows = data_rows(a)
    z = (
        x["grid"][rows, active_bins(a)]
        if isinstance(rows, slice)
        else x["grid"][np.ix_(rows, active_bins(a))]
    )
    return {"symbols": z.ravel()[: a["data_symbols"]].copy()}


def definitions():
    return [
        Definition(
            "ofdm.grid",
            "Resource grid",
            "OFDM",
            Grid,
            {"symbols": SYMBOLS},
            {"grid": GRID},
            _grid,
            _map,
            assumptions=("Centred bins, data in row order; unused last positions are zero.",),
        ),
        Definition(
            "ofdm.modulate",
            "OFDM modulator",
            "OFDM",
            Params,
            {"grid": GRID},
            {"blocks": BLOCKS},
            _blocks,
            _ifft,
            assumptions=("Complex baseband, FFT normalized by 1/sqrt(N).",),
        ),
        Definition(
            "ofdm.prefix",
            "Cyclic prefix and serialization",
            "OFDM",
            Prefix,
            {"blocks": BLOCKS},
            {"waveform": IQ},
            _stream,
            _serialize,
            assumptions=("Uniform CP, no windowing or inter-symbol reset.",),
        ),
        Definition(
            "ofdm.demodulate",
            "OFDM demodulator",
            "OFDM",
            Window,
            {"waveform": IQ},
            {"grid": GRID},
            _demod_layout,
            _fft,
            assumptions=("Explicit start index, no implicit timing, phase or CFO correction.",),
        ),
        Definition(
            "ofdm.extract",
            "Extract data symbols",
            "OFDM",
            Params,
            {"grid": GRID},
            {"symbols": SYMBOLS},
            _data,
            _extract,
            assumptions=(
                "Remove leading pilots, guard bins and zero padding using the declared allocation.",
            ),
        ),
    ]
