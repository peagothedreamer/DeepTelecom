"""Continuous IQ through evolving geometric paths, using the latest observed channel frame.

At receive time t after the snapshot, tau(t)=tau(0)-t*fd/fc. Carrier phase
at the snapshot is already in the field, so only exp(j*2*pi*fd*t) is added.
"""

from dataclasses import replace
from math import isfinite, sqrt
from typing import Literal

import numpy as np
from pydantic import Field

from ..contracts import Definition
from ..links import PATH
from ..timebase import ratio
from .channel import Capture, LinkSelection, _observed, linear_samples
from .contracts import IQ


class Track(Capture, LinkSelection):
    first_frame: int = Field(0, ge=0, description="Channel frame at which transmission starts")
    power_mode: Literal["as_supplied", "station_rms"] = Field(
        "as_supplied",
        description="Preserve the input envelope or set mean burst power to the scene transmitter's dBm.",
    )


def _station_level(paths, station):
    levels = paths.attrs.get("station_power_dbm")
    if not levels or len(levels) != paths.shape[2] or not isfinite(levels[station]):
        raise ValueError("station_rms requires per-station transmit power from scene.channel")
    return levels[station]


def _drive(samples, dbm, check):
    """Scale the declared transmit burst, excluding the receiver's appended tail."""
    total = 0.0
    for start in range(0, samples.size, 32768):
        check()
        v = np.asarray(samples[start : start + 32768], dtype=np.complex128)
        total += float(np.vdot(v, v).real)
    if not isfinite(total) or total <= 0:
        raise ValueError("station_rms requires a finite nonzero transmit burst")
    return 10 ** ((dbm - 30) / 20) / sqrt(total / samples.size)


def _infer(p, x):
    w, s = x["waveform"], x["paths"]
    if (
        s.attrs.get("fields")
        != ["gain_real", "gain_imag", "delay_s", "doppler_hz", "valid", "kind"]
        or s.attrs.get("carrier_phase") != "included"
    ):
        raise ValueError("Expected carrier-referenced geometric paths with receive-time Doppler")
    if (
        not w.fc
        or w.fc != s.fc
        or w.t0 != 0.0
        or s.t0 != 0.0
        or w.time_reference != s.time_reference
    ):
        raise ValueError("Expected common carrier and a waveform beginning at local time zero")
    if w.fs > s.attrs["bandwidth_hz"]:
        raise ValueError("Channel bandwidth must cover the waveform's full sampled band")
    receiver, station = p.resolve_link(s)
    if p.first_frame >= s.shape[0]:
        raise ValueError("Requested link or start frame outside the scene")
    if s.attrs["receivers"][receiver] in s.attrs.get("anchors", ()):
        raise ValueError("Independent calibration anchors do not represent a continuous trajectory")
    if p.power_mode == "station_rms":
        _station_level(s, station)
        if (
            w.normalization
            not in {
                "unit RMS",
                "unitary inverse FFT; cyclic prefix copied",
                "raw LTE Toolbox complex envelope",
                "unscaled chip amplitude",
            }
            or "domain" in w.attrs
            or "replay_scale" in w.attrs
        ):
            raise ValueError(
                "station_rms requires an uncalibrated transmit waveform with a known normalization"
            )
        w = replace(w, normalization="squared magnitude in watts")
    count = w.shape[0] + p.tail_samples
    num, den = _clock(w.fs, s.attrs["channel_period_s"])
    if not count or (count - 1) * den > (s.shape[0] - 1 - p.first_frame) * num:
        raise ValueError("Scene must cover the entire capture including its tail")
    if count * s.shape[3] > 256_000_000:
        raise ValueError(
            "Path-update work budget exceeded. Reduce unused path slots or split the capture."
        )
    capture = dict(capture_start_s=p.first_frame * s.attrs["channel_period_s"])
    if s.attrs.get("mode") in ("monostatic", "bistatic"):
        capture.update(radar_geometry=s.attrs["mode"], radar_channel=s.attrs["channels"][receiver])
    return _observed(
        w, p.tail_samples, domain="continuous time samples", interpolation="linear", **capture
    )


def _clock(fs, period):
    # Compare integer ticks: rounded decimal timestamps such as 3*0.0001
    # can otherwise miss the coincident receive sample by one ULP.
    return ratio(fs * period)


def track_block(
    tx,
    rays,
    *,
    fs,
    fc,
    period,
    first_frame,
    start,
    count,
    check,
    geometry_period=None,
    history_start=0,
    drive=1.0,
):
    """Return a chunk [start,start+count) of RX samples, using a retained TX history.

    rays has axes [frame,path,field]. tx[0] is the sample history_start of the
    transmitted record. The capture clock starts at first_frame. No subsequent
    frame is read until its timestamp. Time beyond the transmit record is zero.
    """
    y = np.zeros(count, complex)
    num, den = _clock(fs, period)
    updates = len(rays) - 1
    if geometry_period is not None:
        ticks = round(updates * period / geometry_period)
        if (
            ticks < 1
            or abs(ticks * geometry_period - updates * period) > updates * period * 1.0e-10
        ):
            raise ValueError("Geometry clock must span the entire channel timeline")
    pos = start
    while pos < start + count:
        check()
        frame = pos * den // num
        current = first_frame + frame
        if current >= len(rays):
            raise ValueError("Missing channel frame for requested receive time")
        # Split at the next update boundary or at a bounded numerical chunk.
        boundary = ((frame + 1) * num + den - 1) // den
        end = min(start + count, pos + 32768, boundary)
        index = np.arange(pos, end)
        delta = (index - frame * num / den) / fs
        if geometry_period is not None:
            # A held geometry may be older than this channel frame.
            delta += (current * ticks % updates) / updates * geometry_period
        part = y[pos - start : end - start]
        for real, imag, tau, fd, valid, _ in rays[current]:
            if not valid:
                continue
            if abs(fd) >= fs / 2:
                raise ValueError("Doppler aliases at the chosen IQ rate")
            delay = tau - delta * (fd / fc)
            if np.min(delay) < 0:
                raise ValueError("Predicted negative delay. Use faster channel updates.")
            position = index - delay * fs
            if history_start and np.any((position > -1.0) & (position < history_start)):
                raise ValueError("Insufficient transmit history for the delayed samples")
            z = linear_samples(tx, position - history_start)
            if drive != 1.0:
                z *= drive
            part += complex(real, imag) * z * np.exp((2j * np.pi * fd) * delta)
        pos = end
    return y


def _compute(p, x, ctx):
    paths = ctx.inputs["paths"]
    receiver, station = p.resolve_link(paths)
    data = paths.attrs
    wave = ctx.inputs["waveform"]
    drive = 1.0
    if p.power_mode == "station_rms":
        drive = _drive(x["waveform"], _station_level(paths, station), ctx.check)
    observed = track_block(
        x["waveform"],
        x["paths"][:, receiver, station],
        drive=drive,
        fs=wave.fs,
        fc=wave.fc,
        period=data["channel_period_s"],
        first_frame=p.first_frame,
        start=0,
        count=ctx.outputs["waveform"].shape[0],
        check=ctx.check,
        geometry_period=data["geometry_period_s"]
        if data["geometry_interpolation"] == "left hold"
        else None,
    )
    return {"waveform": observed}


def definitions():
    return [
        Definition(
            "channel.track",
            "Moving link through scene",
            "Propagation",
            Track,
            {"waveform": IQ, "paths": PATH},
            {"waveform": IQ},
            _infer,
            _compute,
            purpose="simulator",
            scannable=("receiver", "station", "tail_samples", "first_frame", "power_mode"),
            workspace_bytes=lambda p, x, y: 192 * min(32768, y["waveform"].shape[0]),
            alignment="Local IQ sample zero is the selected ENU channel frame. Frames are sampled by causal left hold.",
            assumptions=(
                "as_supplied preserves transmit amplitude. station_rms sets mean power over the known transmit record, including prefixes, before propagation. Output squared magnitude is then in W. No automatic noise or interference.",
                "Linear envelope interpolation on a zero-extended transmit record. Within each frame, paths follow first-order delay and Doppler from the latest available geometry. Magnitudes and path membership are held. Absolute phase and weather are already in each field.",
            ),
        )
    ]
