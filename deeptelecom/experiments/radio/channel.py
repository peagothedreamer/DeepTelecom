"""Carrier-referenced FIR paths and continuous receive-time propagation.

y[n] = sum_p exp(j 2π f_p n/fs) sum_l h[p,l] x[n-l].
The discrete channel convention follows the Sionna time-domain model
https://nvlabs.github.io/sionna/v2.1.0/phy/api/channel/wireless/time_domain.html .
The interpolation kernel is the existing DeepTelecom linear or Kaiser FIR.
"""

from dataclasses import replace
from math import ceil, floor, isclose, isfinite
from typing import Literal

import numpy as np
from pydantic import Field

from ...signal_fields import _kernel
from ..contracts import Definition, Params, Port
from ..entities import _Id
from .baseband import add_noise
from .contracts import IQ, compare_axes, spec

CIR = Port("CIR", "1", ("path", "lag"), "ground_truth")
CFR = Port("CFR", "1", ("subcarrier",), "ground_truth")
CHANNEL_ESTIMATE = replace(CFR, role="prediction")


class Clock(Params):
    fs: float = Field(960000.0, gt=0, le=2e9, description="Sampling rate (Hz)")
    fc: float = Field(3500000000.0, gt=0, le=1e12, description="Carrier frequency (Hz)")


class Interpolation(Params):
    kernel: Literal["linear", "sinc"] = "linear"
    half_width: int = Field(12, ge=2, le=48, description="Kaiser half width (samples) for sinc")

    @property
    def pad(self):
        if self.kernel == "linear" and self.half_width != 12:
            raise ValueError("half_width requires the sinc kernel")
        return self.half_width if self.kernel == "sinc" else 0


class Tap(Params):
    delay_s: float = Field(0.0, ge=0, le=10, description="Physical delay (s)")
    gain_real: float = Field(1.0, ge=-1e6, le=1e6)
    gain_imag: float = Field(0.0, ge=-1e6, le=1e6)
    doppler_hz: float = Field(0.0, description="Receive-time Doppler (Hz)")


class Taps(Clock, Interpolation):
    paths: list[Tap] = Field(
        default=[Tap()],
        min_length=1,
        max_length=256,
        description="Carrier-referenced complex field gains at t=0, one entry per ray",
    )


class Capture(Params):
    tail_samples: int = Field(0, ge=0, description="Extra clocked output samples after TX stops")


class LinkSelection(Params):
    receiver: int | None = Field(
        None, ge=0, description="Zero-based row. Defaults to 0 without an ID."
    )
    station: int | None = Field(
        None, ge=0, description="Zero-based column. Defaults to 0 without an ID."
    )
    receiver_id: _Id | None = Field(None, description="Receiver object ID in the connected scene")
    station_id: _Id | None = Field(None, description="Transmitter object ID in the connected scene")

    def resolve_link(self, paths):
        def select(axis, size, index, name):
            ids = paths.attrs[axis + "s"]
            if len(ids) != size or (index is not None and index >= size):
                raise ValueError(f"Invalid {axis} index or scene axis")
            if name is None:
                return 0 if index is None else index
            if index is not None:
                if ids[index] != name:
                    raise ValueError(f"Conflicting {axis} index and {axis}_id")
                return index
            if name not in ids:
                raise ValueError(f"Unknown {axis}_id {name}")
            if ids.count(name) != 1:
                raise ValueError(f"Ambiguous {axis}_id. Select a channel with {axis} as well.")
            return ids.index(name)

        return (
            select("receiver", paths.shape[1], self.receiver, self.receiver_id),
            select("station", paths.shape[2], self.station, self.station_id),
        )


class Delay(Interpolation, Capture):
    delay_s: float = Field(0.0, ge=0, le=10, description="Nonnegative baseband delay (s)")


class Doppler(Params):
    shift_hz: float = Field(100.0, description="Positive shift increases baseband frequency (Hz)")


class NoisePower(Params):
    variance: float = Field(
        1.0e-3, ge=0, le=1e9, description="Per-sample circular noise power E|N|²"
    )


class Response(Params):
    nfft: int = Field(64, ge=2, le=262144)


def support(delay_samples, pad):
    return 1 + (floor(delay_samples) + 2 * pad if pad else ceil(delay_samples))


def fir_spec(p, delays, shifts, *, attrs=None):
    if not len(delays) or len(delays) != len(shifts):
        raise ValueError("Each FIR row requires a delay extent and one Doppler frequency")
    if p.fs > 2 * p.fc:
        raise ValueError("Complex baseband must fit above zero passband frequency")
    if any(abs(f) >= p.fs / 2 for f in shifts):
        raise ValueError("Aliased Doppler: |shift| must be below half the sample rate")
    n = support(max(delays) * p.fs, p.pad)
    return spec(
        CIR,
        (len(delays), n),
        fs=p.fs,
        fc=p.fc,
        normalization="complex voltage gain",
        attrs={
            "kernel": p.kernel,
            "filter_delay_samples": p.pad,
            "doppler_hz": shifts,
            "lag_time_s": 1 / p.fs,
            "carrier_phase": "included",
        }
        | (attrs or {}),
    )


def taps(delays, gains, fs, pad, width):
    """Reuse the SDK interpolator. Common causal sinc latency is declared, never removed."""
    return np.stack(
        [
            _kernel([delay * fs], [gain], width - 1, pad)
            for delay, gain in zip(delays, gains, strict=True)
        ]
    )


def _paths(p, x):
    return {"cir": fir_spec(p, [a.delay_s for a in p.paths], [a.doppler_hz for a in p.paths])}


def _taps(p, x, ctx):
    gains = [complex(a.gain_real, a.gain_imag) for a in p.paths]
    return {
        "cir": taps([a.delay_s for a in p.paths], gains, p.fs, p.pad, ctx.outputs["cir"].shape[1])
    }


def _observed(wave, tail, **attrs):
    return {
        "waveform": replace(
            wave,
            shape=(wave.shape[0] + tail,),
            dtype="complex128",
            role="observation",
            attrs=wave.attrs | attrs,
        )
    }


def check_fir(h, *waves):
    """Validate the sampled lag grid before applying an FIR or interpreting its DFT."""
    if not h.fs or not h.fc or not h.shape[-1]:
        raise ValueError("A nonempty channel requires a sample clock and carrier")
    step = h.attrs.get("lag_time_s")
    if not isinstance(step, (float, int)) or not isclose(step * h.fs, 1.0, rel_tol=1e-12):
        raise ValueError("FIR lag grid must agree with the sample clock")
    if h.attrs.get("carrier_phase") != "included":
        raise ValueError("Path gains must include the carrier phase exactly once")
    bandwidth = h.attrs.get("bandwidth_hz", h.fs)
    if not 0 < bandwidth <= h.fs:
        raise ValueError("Invalid FIR bandwidth")
    for wave in waves:
        if not wave.fs or not wave.fc or wave.fs != h.fs or wave.fc != h.fc:
            raise ValueError("Channel and waveform require the same sample clock and carrier")
        if not 0 < wave.attrs.get("bandwidth_hz", wave.fs) <= bandwidth:
            raise ValueError("Channel bandwidth must cover the occupied waveform bandwidth")


def _apply_spec(p, x):
    wave, paths = x["waveform"], x["cir"]
    compare_axes(wave, paths, check_shape=False)
    check_fir(paths, wave)
    shifts = paths.attrs.get("doppler_hz", [])
    if len(shifts) != paths.shape[0] or any(
        not isfinite(f) or abs(f) >= wave.fs / 2 for f in shifts
    ):
        raise ValueError("One unaliased receive-time Doppler is required per path")
    # No delays, gain values, velocity or path counts may reach the estimator through metadata.
    return _observed(wave, p.tail_samples, domain="continuous time samples")


def linear_samples(tx, at):
    """Linear envelope interpolation on a zero-extended, finite sample record."""
    i = np.floor(at).astype(np.int64)
    f = at - i
    z = np.zeros(at.shape, complex)
    for pos, weight in ((i, 1 - f), (i + 1, f)):
        ok = (pos >= 0) & (pos < tx.size)
        z[ok] += weight[ok] * tx[pos[ok]]
    return z


def accumulate(y, x, h, shift, fs, check, *, start_sample=0):
    """Linear convolution across the entire record, including symbol boundaries and the CP."""
    nonzero = np.flatnonzero(h)
    if not nonzero.size:
        return
    first, last = int(nonzero[0]), int(nonzero[-1])
    kernel = h[first : last + 1]
    if first >= y.size:
        return
    for k in range(0, x.size, 65536):
        check()
        begin = k + first
        if begin >= y.size:
            break
        part = x[k : k + 65536]
        if kernel.size <= 128:
            block = np.convolve(part, kernel)
        else:
            from scipy.signal import oaconvolve

            block = oaconvolve(part, kernel)
        end = min(y.size, begin + block.size)
        v = block[: end - begin]
        if shift:
            v *= np.exp((2j * np.pi * shift / fs) * (np.arange(begin, end) + start_sample))
        y[begin:end] += v


def _apply(p, x, ctx):
    y = np.zeros(ctx.outputs["waveform"].shape, complex)
    paths = ctx.inputs["cir"]
    for h, f in zip(x["cir"], paths.attrs["doppler_hz"], strict=True):
        accumulate(y, x["waveform"], h, f, paths.fs, ctx.check)
    return {"waveform": y}


def _delay_spec(p, x):
    src = x["waveform"]
    size = support(p.delay_s * src.fs, p.pad)
    if size > src.shape[0] + p.tail_samples:
        raise ValueError("Fractional-delay support exceeds the requested capture")
    return _observed(src, p.tail_samples, interpolation=p.kernel, filter_delay_samples=p.pad)


def _delay(p, x, ctx):
    fs = ctx.inputs["waveform"].fs
    h = taps([p.delay_s], [1], fs, p.pad, support(p.delay_s * fs, p.pad))[0]
    y = np.zeros(ctx.outputs["waveform"].shape, complex)
    accumulate(y, x["waveform"], h, 0.0, fs, ctx.check)
    return {"waveform": y}


def _shift_spec(p, x):
    src = x["waveform"]
    if abs(p.shift_hz) >= src.fs / 2:
        raise ValueError("Aliased Doppler: |shift| must be below half the sample rate")
    return _observed(src, 0)


def _shift(p, x, ctx):
    fs = ctx.inputs["waveform"].fs
    y = x["waveform"].astype(complex, copy=True)
    for k in range(0, y.size, 65536):
        ctx.check()
        z = y[k : k + 65536]
        z *= np.exp((2j * np.pi * p.shift_hz / fs) * np.arange(k, k + z.size))
    return {"waveform": y}


def _sum_spec(p, x):
    a, b = x["first"], x["second"]
    compare_axes(a, b)
    if a.normalization != b.normalization:
        raise ValueError("Normalize the IQ streams to the same convention before adding")
    return _observed(a, 0)


def _cfr_spec(p, x):
    src = x["cir"]
    check_fir(src)
    if len(src.attrs.get("doppler_hz", [])) != src.shape[0] or any(src.attrs["doppler_hz"]):
        raise ValueError("A time-varying channel cannot be collapsed into one static CFR")
    return {
        "cfr": spec(
            CFR,
            (p.nfft,),
            source=src,
            normalization="complex voltage gain",
            attrs={
                "order_of_bins": "fftshift",
                "spacing_hz": src.fs / p.nfft,
                "bandwidth_hz": src.attrs.get("bandwidth_hz", src.fs),
                "filter_delay_samples": src.attrs.get("filter_delay_samples", 0),
            },
        )
    }


def _cfr(p, x, ctx):
    h = x["cir"].sum(axis=0)
    folded = np.zeros(p.nfft, complex)
    np.add.at(folded, np.arange(h.size) % p.nfft, h)
    return {"cfr": np.fft.fftshift(np.fft.fft(folded))}


def definitions():
    return [
        Definition(
            "channel.taps",
            "Multipath FIR",
            "Channel",
            Taps,
            {},
            {"cir": CIR},
            _paths,
            _taps,
            purpose="source",
            assumptions=(
                "Carrier phase is included in each input gain. Sinc uses a Kaiser window and a common positive latency.",
            ),
        ),
        Definition(
            "channel.apply",
            "Time-varying channel",
            "Channel",
            Capture,
            {"waveform": IQ, "cir": CIR},
            {"waveform": IQ},
            _apply_spec,
            _apply,
            purpose="simulator",
            dependencies=("numpy", "scipy"),
            assumptions=(
                "Full linear convolution across symbols. Fixed delays, per-path receive-time phase rotation. Zeros before/after TX. Capture length is TX length plus tail_samples.",
            ),
        ),
        Definition(
            "channel.cfr",
            "Static sampled CFR",
            "Channel",
            Response,
            {"cir": CIR},
            {"cfr": CFR},
            _cfr_spec,
            _cfr,
            purpose="simulator",
            assumptions=(
                "DFT of the static sampled FIR including any implementation delay. No ISI/ICI approximation is used for propagation.",
            ),
        ),
        Definition(
            "waveform.delay",
            "Fractional delay",
            "Channel",
            Delay,
            {"waveform": IQ},
            {"waveform": IQ},
            _delay_spec,
            _delay,
            purpose="simulator",
            assumptions=(
                "Baseband delay only. No carrier phase or additional loss. Output length equals input length plus tail_samples.",
            ),
        ),
        Definition(
            "waveform.doppler",
            "Doppler shift",
            "Channel",
            Doppler,
            {"waveform": IQ},
            {"waveform": IQ},
            _shift_spec,
            _shift,
            purpose="simulator",
            assumptions=("Narrowband constant frequency translation, no time dilation.",),
        ),
        Definition(
            "waveform.sum",
            "Coherent sum",
            "Channel",
            Params,
            {"first": IQ, "second": IQ},
            {"waveform": IQ},
            _sum_spec,
            lambda p, x, c: {"waveform": np.add(x["first"], x["second"], dtype=complex)},
            purpose="simulator",
            assumptions=(
                "Shared complex reference. The first signal supplies the receiver's framing.",
            ),
        ),
        Definition(
            "noise.power",
            "Fixed-power AWGN",
            "Channel",
            NoisePower,
            {"waveform": IQ},
            {"waveform": IQ},
            lambda p, x: _observed(x["waveform"], 0),
            lambda p, x, c: {"waveform": add_noise(x["waveform"], p.variance, c)},
            purpose="simulator",
            assumptions=(
                "Independent circular complex Gaussian noise. No signal power measurement.",
            ),
        ),
    ]
