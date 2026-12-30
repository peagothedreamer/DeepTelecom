"""Monostatic point returns in the continuous IQ stream, then OFDM sensing.

Radar equation: https://www.mathworks.com/help/radar/ug/radar-equation.html
Periodogram: Braun et al., 2013, doi:10.1186/1687-1499-2013-207.
"""

from dataclasses import replace
from typing import Literal

import numpy as np
from pydantic import Field

from ...channels import C
from ..contracts import Definition, Params, Port
from .channel import linear_samples
from .contracts import GRID, IQ, compare_axes, spec
from .ofdm import _layout, active_bins

TARGETS = Port("Targets", "SI", ("target", "field"), "ground_truth")
CUBE = Port("RadarCube", "1", ("doppler", "range"))


class Target(Params):
    range_m: float = Field(gt=0, le=1e7, description="One-way initial range (m)")
    velocity_m_s: float = Field(
        0.0, ge=-1e4, le=1e4, description="Radial velocity (m/s), positive receding"
    )
    rcs_m2: float = Field(
        1.0, gt=0, le=1.0e6, description="Nonfluctuating radar cross section (m²)"
    )
    phase_rad: float = Field(0.0, ge=-1.0e6, le=1.0e6, description="Scattering phase offset (rad)")


class Targets(Params):
    targets: list[Target] = Field(
        default=[Target(range_m=30.0)],
        max_length=256,
        description="Point scatterers; an empty list is a noise-only control",
    )


class Periodogram(Params):
    range_fft: int = Field(
        0,
        ge=0,
        le=1048576,
        description="Range transform length. Zero uses the OFDM transform length.",
    )
    doppler_fft: int = Field(
        0, ge=0, le=1048576, description="Doppler transform length. Zero uses all OFDM symbols."
    )
    window: Literal["boxcar", "hann"] = "boxcar"


def _truth_spec(p, x):
    return {
        "targets": spec(
            TARGETS,
            (len(p.targets), 4),
            "float64",
            attrs={
                "names": ["range_m", "velocity_m_s", "rcs_m2", "phase_rad"],
                "units": ["m", "m/s", "m²", "rad"],
                "reference": "monostatic radar at record start; positive velocity receding",
            },
        )
    }


def _truth(p, x, ctx):
    y = [[a.range_m, a.velocity_m_s, a.rcs_m2, a.phase_rad] for a in p.targets]
    return {"targets": np.asarray(y, dtype=float).reshape(-1, 4)}


def _echo_spec(p, x):
    raw = x["waveform"]
    if not raw.fs or not raw.fc or raw.fs > 2 * raw.fc:
        raise ValueError("Point echoes need a physical carrier and sample rate")
    if x["targets"].shape[1] != 4 or x["targets"].attrs.get("units") != ["m", "m/s", "m²", "rad"]:
        raise ValueError("Expected range, receding speed, RCS and phase")
    if raw.shape[0] * x["targets"].shape[0] > 256_000_000:
        raise ValueError("Point echo work budget exceeded; shorten the capture or split scatterers")
    return {"waveform": replace(raw, dtype="complex128", role="observation")}


def _echo(p, x, ctx):
    """t_reflection=t_receive-R/c, so R=(R0+v*t_receive)/(1+v/c)."""
    src = ctx.inputs["waveform"]
    fc, fs = src.fc, src.fs
    wavelength = C / fc
    tx = x["waveform"]
    rx = np.zeros(tx.size, complex)
    for r0, v, rcs, phi in x["targets"]:
        end = r0 + v * (len(tx) - 1) / fs
        if min(r0, end) <= wavelength or rcs <= 0:
            raise ValueError(
                "Point model requires positive RCS and range greater than a wavelength"
            )
        if abs(2 * v * fc / (C + v)) >= fs / 2:
            raise ValueError("Aliased carrier Doppler: increase the sample rate")
        scale = wavelength * np.sqrt(rcs) / (4 * np.pi) ** 1.5
        for first in range(0, len(rx), 32768):
            ctx.check()
            part = rx[first : first + 32768]
            index = np.arange(first, first + part.size)
            r = (r0 + v * index / fs) / (1 + v / C)
            delay = 2 * r / C
            z = linear_samples(tx, index - delay * fs)
            part += scale * z * np.exp(1j * (phi - 2 * np.pi * fc * delay)) / (r * r)
    return {"waveform": rx}


def _cube_spec(p, x):
    tx, rx = x["transmitted"], x["observed"]
    if rx.attrs.get("radar_geometry") == "bistatic":
        raise ValueError(
            "Bistatic samples require an excess-path transform with a direct reference"
        )
    compare_axes(tx, rx)
    nsym, nfft = _layout(tx)
    if (
        tx.shape != (nsym, nfft)
        or rx.shape != _layout(rx)
        or any(
            tx.attrs[k] != rx.attrs[k]
            for k in ("nfft", "guard", "null_dc", "pilots", "data_symbols")
        )
    ):
        raise ValueError("Transmit and observed resource layouts differ")
    if (
        not tx.fc
        or rx.attrs.get("start") != 0
        or rx.attrs.get("synchronized")
        or "symbol_time_s" not in rx.attrs
    ):
        raise ValueError(
            "Monostatic radar needs a carrier and aligned TX/RX clocks with zero FFT start"
        )
    if tx.attrs.get("zero_padding", 0):
        raise ValueError(
            "Use complete OFDM symbols for sensing; partially occupied final blocks bias the periodogram"
        )
    r = p.range_fft or nfft
    d = p.doppler_fft or nsym
    if r < nfft or d < nsym or nsym < 2:
        raise ValueError("Use at least two symbols and FFT lengths covering the entire observation")
    if p.window == "hann" and min(nfft, nsym) < 3:
        raise ValueError("Hann windows require at least three time and frequency bins")
    period = rx.attrs["symbol_time_s"]
    a = {
        "geometry": "monostatic",
        "range_bin_m": C * nfft / (2 * tx.fs * r),
        "doppler_bin_hz": 1 / (d * period),
        "velocity_per_bin_m_s": -C / (2 * tx.fc * d * period),
        "zero_doppler_index": d // 2,
        "range_period_m": C * nfft / (2 * tx.fs),
        "cp_range_m": C * rx.attrs["cp"] / (2 * tx.fs),
        "sample_interval_s": 1 / tx.fs,
        "symbol_time_s": period,
        "window": p.window,
        "uncorrelated_noise_bins": p.window == "boxcar"
        and r == nfft
        and d == nsym
        and tx.attrs.get("order") == 4
        and not (tx.attrs["guard"] or tx.attrs["null_dc"]),
    }
    return {"cube": spec(CUBE, (d, r), source=tx, normalization="coherent voltage gain", attrs=a)}


def _periodogram(p, x, ctx):
    tx, rx = x["transmitted"], x["observed"]
    d, r = ctx.outputs["cube"].shape
    nsym, nfft = tx.shape
    bins = active_bins(ctx.inputs["transmitted"].attrs)
    if not np.all(np.abs(tx[:, bins]) > 0):
        raise ValueError("Zero transmitted symbol on a declared active tone")
    window = np.hanning if p.window == "hann" else np.ones
    weight = window(nsym)[:, None] * window(nfft)[bins]
    norm = weight.sum()
    if not norm:
        raise ValueError("Window suppresses every active tone")
    # Populate signed subcarrier indices modulo the padded DFT length.
    z = np.zeros((nsym, r), complex)
    z[:, (bins - nfft // 2) % r] = weight * rx[:, bins] / tx[:, bins]
    ctx.check()
    ranges = np.fft.ifft(z, axis=1)
    ctx.check()
    cube = np.fft.fftshift(np.fft.fft(ranges, n=d, axis=0), axes=0) * (r / norm)
    return {"cube": cube}


def definitions():
    return [
        Definition(
            "radar.targets",
            "Point targets",
            "Sensing",
            Targets,
            {},
            {"targets": TARGETS},
            _truth_spec,
            _truth,
            purpose="source",
            assumptions=("Constant velocity and RCS. Ranges refer to t=0.",),
        ),
        Definition(
            "radar.echo",
            "Moving-target IQ echo",
            "Sensing",
            Params,
            {"waveform": IQ, "targets": TARGETS},
            {"waveform": IQ},
            _echo_spec,
            _echo,
            purpose="simulator",
            assumptions=(
                "Isotropic monostatic point radar. Power gain λ²σ/((4π)³R⁴), at retarded range R. Linear fractional delay. Carrier phase from round-trip time only. No clutter, target occlusion or extra Doppler multiplier.",
            ),
        ),
        Definition(
            "radar.range_doppler",
            "Range-Doppler transform",
            "Sensing",
            Periodogram,
            {"transmitted": GRID, "observed": GRID},
            {"cube": CUBE},
            _cube_spec,
            _periodogram,
            assumptions=(
                "Braun et al. (2013), doi:10.1186/1687-1499-2013-207. Known transmitted symbols, monostatic shared clock. Frequency IFFT then slow-time FFT. Beyond-CP returns, migration and high Doppler can bias peaks.",
            ),
        ),
    ]
