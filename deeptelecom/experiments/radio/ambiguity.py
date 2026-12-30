"""Delay-Doppler processing against a known transmit or measured direct waveform.

https://www.mathworks.com/help/phased/ref/ambgfun.html
https://www.mathworks.com/help/radar/ug/non-cooperative-bistatic-radar-IQ-Simulation-and-Processing.html
"""

from typing import Literal

import numpy as np
from pydantic import Field

from ...channels import C
from ..contracts import Definition, Params
from ..links import PATH
from .contracts import IQ, compare_axes, spec
from .radar import CUBE, TARGETS


class Ambiguity(Params):
    mode: Literal["monostatic", "bistatic"] = "bistatic"
    max_lag: int = Field(
        64, ge=1, le=1048576, description="Largest tested nonnegative lag in IQ samples"
    )
    nfft: int = Field(
        0,
        ge=0,
        le=4194304,
        description="Slow-frequency transform size. Zero uses the common overlap.",
    )
    side_bins: int = Field(
        32, ge=1, le=2097151, description="Doppler bins retained on each side of DC"
    )
    window: Literal["boxcar", "hann"] = "boxcar"


class LabelFrame(Params):
    frame: int = Field(
        0, ge=0, description="Geometric frame for scoring, before slow-time extrapolation"
    )


def _spec(p, x):
    a, b = x["reference"], x["surveillance"]
    compare_axes(a, b)
    if not a.fc or not a.fs or a.fc != b.fc or a.fs != b.fs:
        raise ValueError("A shared physical carrier and IQ clock are required")
    if a.attrs.get("capture_start_s", 0.0) != b.attrs.get("capture_start_s", 0.0):
        raise ValueError("Align the direct reference and surveillance capture starts")
    if any(v.attrs.get("radar_geometry", p.mode) != p.mode for v in (a, b)):
        raise ValueError("Waveform geometry disagrees with the chosen distance convention")
    if b.attrs.get("radar_channel", "surveillance") != "surveillance":
        raise ValueError("Expected the surveillance waveform on the surveillance port")
    expected = "reference" if p.mode == "bistatic" else "transmitted"
    if a.attrs.get("radar_channel", expected) != expected or (
        p.mode == "bistatic" and "radar_channel" in b.attrs and "radar_channel" not in a.attrs
    ):
        raise ValueError(
            "Use the measured direct reference for bistatic processing or TX for monostatic processing"
        )
    n = b.shape[0] - p.max_lag
    length = p.nfft or n
    rows = 2 * p.side_bins + 1
    if n < 3 or not max(n, rows) <= length <= 4194304:
        raise ValueError("FFT must span the common overlap and selected Doppler bins")
    if (p.max_lag + 1) * length > 64_000_000:
        raise ValueError("Ambiguity transform budget exceeded. Reduce lag search or sample count.")
    factor = C / (2.0 if p.mode == "monostatic" else 1.0)
    attrs = dict(
        geometry=p.mode,
        range_reference="one-way range"
        if p.mode == "monostatic"
        else "excess path over direct reference",
        range_bin_m=factor / a.fs,
        velocity_per_bin_m_s=-factor * a.fs / (length * a.fc),
        doppler_bin_hz=a.fs / length,
        zero_doppler_index=p.side_bins,
        integration_samples=n,
        doppler_fft=length,
        window=p.window,
        uncorrelated_noise_bins=False,
    )
    return {
        "cube": spec(
            CUBE,
            (rows, p.max_lag + 1),
            source=b,
            normalization="coherent voltage relative to reference",
            attrs=attrs,
        )
    }


def _transform(p, x, ctx):
    a, b = x["reference"], x["surveillance"]
    src = ctx.outputs["cube"]
    n = src.attrs["integration_samples"]
    length = src.attrs["doppler_fft"]
    out = np.empty(src.shape, complex)
    w = np.hanning(n) if p.window == "hann" else np.ones(n)
    template = w * a[:n].conj()
    energy = np.dot(template, a[:n]).real
    if not np.isfinite(energy) or energy <= 0:
        raise ValueError("The reference channel has no usable energy")
    template /= energy
    bins = np.arange(-p.side_bins, p.side_bins + 1) % length
    for lag in range(p.max_lag + 1):
        ctx.check()
        out[:, lag] = np.fft.fft(b[lag : lag + n] * template, n=length)[bins]
    return {"cube": out}


def _label_spec(p, x):
    s = x["paths"]
    mode = s.attrs.get("mode")
    if (
        not s.fc
        or mode not in ("monostatic", "bistatic")
        or p.frame >= s.shape[0]
        or s.shape[2] != 1
        or s.shape[4] != 6
    ):
        raise ValueError("Select a valid frame of scene.echo paths")
    if mode == "bistatic" and s.attrs.get("direct") == "omit":
        raise ValueError("Bistatic labels require a direct path baseline")
    count = s.shape[3] - int(mode == "bistatic")
    if count < 0:
        raise ValueError("Missing direct baseline")
    return {
        "targets": spec(
            TARGETS,
            (count, 2),
            "float64",
            source=s,
            frame="local",
            attrs={
                "geometry": mode,
                "frame_index": p.frame,
                "names": ["range", "velocity"]
                if mode == "monostatic"
                else ["excess_path", "excess_rate"],
                "units": ["m", "m/s"],
            },
        )
    }


def _labels(p, x, ctx):
    src = ctx.inputs["paths"]
    rays = x["paths"][p.frame, :, 0]
    if src.attrs["mode"] == "bistatic":
        # The sole direct slot is last. Use reference if available, else the mixed slot.
        coordinates = rays[0, :-1, 2:4] - rays[-1, -1, 2:4]
    else:
        coordinates = rays[0, :, 2:4] / 2
    return {"targets": coordinates * [C, -C / src.fc]}


def definitions():
    return [
        Definition(
            "radar.ambiguity",
            "Cross-ambiguity function",
            "Sensing",
            Ambiguity,
            {"reference": IQ, "surveillance": IQ},
            {"cube": CUBE},
            _spec,
            _transform,
            purpose="detector",
            workspace_bytes=lambda p, x, y: y["cube"].attrs["doppler_fft"] * 192,
            assumptions=(
                "All delays use the same overlap and reference-energy normalization. Doppler FFT phase uses the reference sample index. Positive Doppler indicates decreasing path length.",
                "A common clock and coherent reference are required. Monostatic output is one-way range. Bistatic output is excess path length over the direct baseline and its derivative. No target-state inputs.",
            ),
        ),
        Definition(
            "radar.labels",
            "Echo geometry labels",
            "Sensing",
            LabelFrame,
            {"paths": PATH},
            {"targets": TARGETS},
            _label_spec,
            _labels,
            purpose="simulator",
            assumptions=(
                "Geometric labels include all non-endpoint point targets, even when occluded. Bistatic labels subtract the direct-path delay and Doppler. Ground truth is only for evaluation.",
            ),
        ),
    ]
