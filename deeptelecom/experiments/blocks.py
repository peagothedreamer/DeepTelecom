"""Lift compatible batch PHY kernels to aligned IQ blocks without resetting the channel."""

from dataclasses import replace
from math import isclose

import numpy as np

from .radio.channel import accumulate

INDEPENDENT = frozenset(
    {
        "bits.source",
        "mod.qam",
        "mod.decision",
        "ofdm.grid",
        "ofdm.modulate",
        "ofdm.prefix",
        "ofdm.demodulate",
        "ofdm.extract",
        "ofdm.pilots",
        "ofdm.estimate",
        "ofdm.equalize",
        "metrics.evm",
        "metrics.ber",
        "metrics.nmse",
        "noise.power",
        "noise.awgn",
        "channel.taps",
        "waveform.sum",
    }
)


def _channel(p, x, c):
    # h maps input n-l onto output n. Retaining L-1 source samples also covers L > block length.
    taps = x["cir"]
    offsets = c.inputs["cir"].attrs["doppler_hz"]
    length = taps.shape[1] - 1
    current = x["waveform"]
    history = c.state.get("history")
    if history is None:
        history = np.zeros(length, complex)
    past = np.concatenate((history, current))
    y = np.zeros(past.size, complex)
    for h, shift in zip(taps, offsets, strict=True):
        accumulate(
            y,
            past,
            h,
            shift,
            c.inputs["waveform"].fs,
            c.check,
            start_sample=c.tick * current.size - length,
        )
    c.state["history"] = past[current.size :].copy()
    return {"waveform": y[length:].copy()}


def _shift(p, x, c):
    wave = x["waveform"]
    indices = np.arange(wave.size) + c.tick * wave.size
    return {
        "waveform": wave * np.exp((2j * np.pi * p.shift_hz / c.inputs["waveform"].fs) * indices)
    }


def enable(d):
    if d.kind in INDEPENDENT:
        return replace(d, block_compute=d.compute)
    if d.kind == "channel.apply":
        return replace(d, block_compute=_channel)
    if d.kind == "waveform.doppler":
        return replace(d, block_compute=_shift)
    return d


def as_block(d, node, e):
    if e.schedule.mode != "stream" or node.clock:
        raise ValueError("fixed IQ blocks require stream mode and the common block clock")
    return replace(
        d,
        compute=d.block_compute,
        causal=True,
        stateful=True,
        cacheable=False,
        assumptions=(
            *d.assumptions,
            "Streaming timestamps mark block starts. Noise references, pilot estimates and metrics are per block.",
            "Retain FIR memory and global phase across adjacent blocks. No terminal flush.",
        ),
    )


def check_block(step, e):
    if getattr(step.params, "tail_samples", 0):
        raise ValueError("appending a tail to each block would introduce artificial gaps")
    for s in (*step.inputs.values(), *step.outputs.values()):
        if s.kind != "Waveform":
            continue
        if s.axes == ("sample",) and not isclose(
            s.shape[0] / s.fs, e.schedule.interval_s, abs_tol=1e-15, rel_tol=1e-12
        ):
            raise ValueError(
                f"{step.node.id}: block interval must equal sample count / sampling rate"
            )
        symbol = s.attrs.get("symbol_time_s")
        if symbol and e.clocks.symbol and not isclose(symbol, e.clocks.symbol, rel_tol=1e-12):
            raise ValueError("symbol clock conflicts with prefix and sample rate")
