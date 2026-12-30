"""Train on known symbols only. The simulated channel never enters the receiver."""

from dataclasses import replace
from typing import Literal

import numpy as np
from pydantic import Field

from ...receiver import CONSTELLATION
from ..contracts import Definition, Params, Port
from . import cfr
from .cfr import TRACKED, clocked_metrics, tracking_layout
from .channel import CHANNEL_ESTIMATE
from .contracts import GRID, IQ, METRICS, compare_axes, metrics, reference, spec
from .ofdm import _layout, active_bins, check_spacing, data_rows, pilot_rows

PILOTS = Port("Pilots", "1", ("pilot_symbol", "subcarrier"), "prior")
ACQUISITION = (("start", "sample"), ("cfo", "Hz"), ("correlation", "1"))


class Training(Params):
    count: int = Field(2, ge=1, le=256, description="Repeated full-band QPSK training blocks")
    interval: int = Field(
        0,
        ge=0,
        description="Additional training after this many data blocks, zero for preamble only",
    )


class Acquisition(Params):
    search: int = Field(16, ge=0, description="Latest candidate prefix start (samples)")
    advance: int = Field(
        0,
        ge=0,
        description="Open FFT windows this many samples before the correlation peak, within the prefix",
    )
    min_correlation: float = Field(0.15, ge=0, le=1, description="Reject weak preamble matches")


class Equalizer(Params):
    method: Literal["zf", "mmse"] = "zf"
    noise_variance: float = Field(0.0, ge=0, description="Complex noise power per tone for MMSE")


def _training(p, x):
    g = x["grid"]
    b, n = _layout(g)
    if g.shape != (b, n) or g.attrs["pilots"]:
        raise ValueError("Pilot insertion expects a resource grid without training blocks")
    extra = (b - 1) // p.interval if p.interval else 0
    training = p.count + extra
    a = g.attrs | {"pilots": training}
    if p.interval:
        a.update(preamble=p.count, pilot_interval=p.interval)
    return {
        "grid": replace(g, shape=(b + training, n), attrs=a, role="observation"),
        "pilots": spec(
            PILOTS,
            (training, n),
            source=g,
            attrs={
                k: a[k]
                for k in ("nfft", "guard", "null_dc", "order_of_bins", "preamble", "pilot_interval")
                if k in a
            },
            normalization="unit energy per active pilot",
        ),
    }


def _insert(p, x, ctx):
    bins = active_bins(ctx.inputs["grid"].attrs)
    pilots = np.zeros(ctx.outputs["pilots"].shape, complex)
    pilots[:, bins] = CONSTELLATION[ctx.rng.integers(0, 4, len(bins))]
    attrs = ctx.outputs["grid"].attrs
    grid = np.empty(ctx.outputs["grid"].shape, complex)
    grid[pilot_rows(attrs)] = pilots
    grid[data_rows(attrs)] = x["grid"]
    return {"grid": grid, "pilots": pilots}


def _check_pilots(src, pilots):
    compare_axes(src, pilots, check_shape=False)
    b, n = _layout(src)
    if (
        pilots.shape != (src.attrs["pilots"], n)
        or pilots.shape[0] < 1
        or any(
            src.attrs.get(k) != pilots.attrs.get(k)
            for k in ("guard", "null_dc", "order_of_bins", "preamble", "pilot_interval")
        )
    ):
        raise ValueError("Training sequence does not match the declared resource allocation")
    return b, n


def _sync_spec(p, x):
    src = x["waveform"]
    b, n = _check_pilots(src, x["pilots"])
    if src.attrs.get("preamble", src.attrs["pilots"]) < 2:
        raise ValueError("Frequency synchronization requires two repeated pilot blocks")
    cp = src.attrs["cp"]
    samples = (n + cp) * b
    if p.advance > cp or p.advance > p.search:
        raise ValueError("Timing advance cannot exceed the prefix or acquisition search")
    if src.attrs.get("synchronized"):
        raise ValueError("Waveform is already synchronized")
    if p.search >= n + cp or p.search + samples > src.shape[0]:
        raise ValueError("Search must fit within one pilot period and the available capture tail")
    return {
        "waveform": replace(
            src,
            shape=(samples,),
            role="observation",
            dtype="complex128",
            attrs=src.attrs | {"synchronized": True},
        ),
        "metrics": clocked_metrics(src, *ACQUISITION),
    }


def _sync(p, x, ctx):
    """Matched timing followed by repeated-symbol phase estimation (Moose, 1994)."""
    from scipy.signal import correlate

    src = ctx.inputs["waveform"]
    y, pilot = x["waveform"], x["pilots"]
    if not np.array_equal(pilot[0], pilot[1]):
        raise ValueError("Repeated pilots required for synchronization")
    cp = src.attrs["cp"]
    n = src.attrs["nfft"]
    period = n + cp
    training = np.fft.ifft(np.fft.ifftshift(pilot[0]), norm="ortho")
    search = y[cp : period + p.search]
    matches = correlate(search, training, mode="valid")
    energy = np.cumsum(np.r_[0.0, abs(search) ** 2])
    scale = np.sqrt(np.maximum(0.0, (energy[n:] - energy[:-n]) * np.vdot(training, training).real))
    score = np.divide(np.abs(matches), scale, out=np.zeros_like(scale), where=scale > 0)
    peak = int(score.argmax())
    if score[peak] < p.min_correlation or score[peak] <= 0:
        raise ValueError("No reliable timing acquisition in the declared search window")
    # The strongest path can arrive after early taps. Use a user-declared part
    # of the cyclic prefix to avoid including the next OFDM symbol in the FFT.
    start = max(0, peak - p.advance)
    length = ctx.outputs["waveform"].shape[0]
    z = y[start : start + length].astype(complex, copy=True)
    cross = np.vdot(z[cp:period], z[period + cp : 2 * period])
    if abs(cross) == 0:
        raise ValueError("No measurable correlation between repeated pilot symbols")
    phase_per_sample = np.angle(cross) / period
    for k in range(0, length, 65536):
        ctx.check()
        block = z[k : k + 65536]
        block *= np.exp(-1j * phase_per_sample * np.arange(k, k + block.size))
    hz = phase_per_sample * src.fs / (2 * np.pi)
    return {"waveform": z, "metrics": np.array([start, hz, score[peak]])}


def _estimate_spec(p, x):
    src = x["grid"]
    b, n = _check_pilots(src, x["pilots"])
    if src.shape != (b, n):
        raise ValueError("Observation has an unexpected grid shape")
    attrs = {k: src.attrs[k] for k in ("nfft", "guard", "null_dc", "order_of_bins", "spacing_hz")}
    attrs.update(start=src.attrs.get("start", 0), synchronized=src.attrs.get("synchronized", False))
    return {
        "cfr": spec(
            CHANNEL_ESTIMATE, (n,), source=src, attrs=attrs, normalization="complex voltage gain"
        )
    }


def _estimate(p, x, ctx):
    a = ctx.inputs["grid"].attrs
    bins = active_bins(a)
    known = x["pilots"][: a.get("preamble", a["pilots"]), bins]
    y = x["grid"][: len(known), bins]
    den = (abs(known) ** 2).sum(axis=0)
    if np.any(den <= 0):
        raise ValueError("An active tone lacks pilot energy")
    h = np.zeros(a["nfft"], complex)
    h[bins] = (known.conj() * y).sum(axis=0) / den
    return {"cfr": h}


def _tracking_spec(p, x):
    base = _estimate_spec(p, x)["cfr"]
    g = x["grid"]
    return {
        "cfr": replace(
            base,
            shape=g.shape,
            axes=TRACKED.axes,
            attrs=tracking_layout(g),
        )
    }


def _tracking(p, x, ctx):
    a = ctx.inputs["grid"].attrs
    bins = active_bins(a)
    rows = pilot_rows(a)
    ctx.check()
    known = x["pilots"][:, bins]
    received = x["grid"][np.ix_(rows, bins)]
    den = abs(known) ** 2
    if np.any(den <= 0):
        raise ValueError("An active tone lacks pilot energy")
    num = known.conj() * received
    n = a.get("preamble", a["pilots"])
    num[:n] = num[:n].cumsum(axis=0)
    den[:n] = den[:n].cumsum(axis=0)
    estimates = num / den
    h = np.zeros(x["grid"].shape, complex)
    step = max(1, 65536 // len(bins))
    for i in range(0, len(h), step):
        ctx.check()
        end = min(i + step, len(h))
        latest = np.searchsorted(rows, np.arange(i, end), side="right") - 1
        h[i:end, bins] = estimates[latest]
    return {"cfr": h}


def _equalized(p, x):
    g, h = x["grid"], x["cfr"]
    compare_axes(g, h, check_shape=False)
    if (
        h.role != "prediction"
        or g.shape != _layout(g)
        or h.shape != (g.shape if h.axes == TRACKED.axes else g.shape[1:])
        or (h.axes == TRACKED.axes and tracking_layout(g) != tracking_layout(h))
        or any(
            g.attrs[k] != h.attrs.get(k)
            for k in ("nfft", "guard", "null_dc", "order_of_bins", "spacing_hz")
        )
    ):
        raise ValueError("An estimated channel on the same active subcarriers is required")
    if (p.method == "zf") != (p.noise_variance == 0):
        raise ValueError("Use zero variance for ZF or a positive per-tone noise variance for MMSE")
    return {
        "grid": replace(
            g, role="observation", dtype="complex128", normalization="equalized symbols"
        )
    }


def _equalize(p, x, ctx):
    g, h = x["grid"], x["cfr"]
    bins = active_bins(ctx.inputs["grid"].attrs)
    channel = h[..., bins]
    denominator = abs(channel) ** 2 + p.noise_variance
    if np.any(denominator <= 0):
        raise ValueError("ZF cannot invert a null on an active tone")
    y = np.zeros(g.shape, complex)
    y[:, bins] = g[:, bins] * (channel.conj() / denominator)
    return {"grid": y}


def _score_spec(p, x):
    compare_axes(x["reference"], x["estimate"])
    for s in (x["reference"], x["estimate"]):
        check_spacing(s, s.shape[0])
        if s.attrs.get("order_of_bins") != "fftshift":
            raise ValueError("CFR bin order mismatch")
    estimate = x["estimate"]
    if estimate.attrs.get("nfft") != estimate.shape[0]:
        raise ValueError("CFR FFT size must match its subcarrier axis")
    if x["estimate"].attrs.get("synchronized", False) != ("timing" in x):
        raise ValueError(
            "Synchronized estimates require metrics.cfr_sync and the observed timing metrics"
        )
    columns = (("nmse", "1"), ("active_tones", "1"))
    if "timing" in x:
        compare_axes(estimate, x["timing"], check_shape=False)
        if x["timing"] != clocked_metrics(estimate, *ACQUISITION):
            raise ValueError("Supply timing metrics from ofdm.sync on the estimate clock")
        return {"metrics": clocked_metrics(estimate, *columns)}
    return {"metrics": metrics(*columns)}


def _score(p, x, ctx):
    s = ctx.inputs["estimate"]
    bins = active_bins(s.attrs)
    ref = x["reference"][bins]
    start = s.attrs.get("start", 0)
    phase = 0.0
    if "timing" in x:
        offset, cfo, _ = x["timing"]
        start += offset
        # ofdm.sync removes CFO relative to the cropped sample zero. Only
        # the crop offset contributes to its residual constant phase.
        phase = offset * cfo / s.fs
    if start:
        n = s.shape[0]
        ref = ref * np.exp(2j * np.pi * (phase + (bins - n // 2) * start / n))
    power = np.vdot(ref, ref).real
    if power <= 0:
        raise ValueError("CFR NMSE requires positive reference power")
    err = x["estimate"][bins] - ref
    return {"metrics": np.array([np.vdot(err, err).real / power, len(bins)])}


def definitions():
    return [
        *cfr.definitions(),
        Definition(
            "ofdm.pilots",
            "Insert repeated pilots",
            "OFDM",
            Training,
            {"grid": GRID},
            {"grid": GRID, "pilots": PILOTS},
            _training,
            _insert,
            assumptions=(
                "Repeated QPSK pilots in a preamble, optionally interleaved with payload. Only pilot symbols are shared with the receiver.",
            ),
        ),
        Definition(
            "ofdm.sync",
            "Timing and CFO acquisition",
            "Receiver",
            Acquisition,
            {"waveform": IQ, "pilots": PILOTS},
            {"waveform": IQ, "metrics": METRICS},
            _sync_spec,
            _sync,
            purpose="estimator",
            dependencies=("numpy", "scipy"),
            assumptions=(
                "Matched timing. Repeated-block phase per Moose (1994), doi:10.1109/26.328961. CFO unambiguous below fs/(2*(N+CP)) in magnitude. Assumes channel constant over both pilots.",
            ),
        ),
        Definition(
            "ofdm.estimate",
            "Pilot LS channel estimate",
            "Receiver",
            Params,
            {"grid": GRID, "pilots": PILOTS},
            {"cfr": CHANNEL_ESTIMATE},
            _estimate_spec,
            _estimate,
            purpose="estimator",
            assumptions=(
                "Per-tone least squares over leading pilots. Null bins excluded, no channel truth input.",
            ),
        ),
        Definition(
            "ofdm.equalize",
            "One-tap equalizer",
            "Receiver",
            Equalizer,
            {"grid": GRID, "cfr": CHANNEL_ESTIMATE},
            {"grid": GRID},
            _equalized,
            _equalize,
            purpose="estimator",
            assumptions=(
                "SISO block-fading estimate. ZF or linear MMSE for unit symbol energy. Residual ISI and ICI remain.",
            ),
        ),
        Definition(
            "ofdm.track",
            "Track channel from pilots",
            "Receiver",
            Params,
            {"grid": GRID, "pilots": PILOTS},
            {"cfr": TRACKED},
            _tracking_spec,
            _tracking,
            purpose="estimator",
            assumptions=(
                "Use running least squares in the preamble, then hold each subsequent pilot estimate until the next pilot. No interpolation from future observations.",
            ),
        ),
        Definition(
            "ofdm.equalize_track",
            "Tracked one-tap equalizer",
            "Receiver",
            Equalizer,
            {"grid": GRID, "cfr": TRACKED},
            {"grid": GRID},
            _equalized,
            _equalize,
            purpose="estimator",
            assumptions=(
                "One estimate per symbol and active subcarrier. ZF or linear MMSE for unit symbol energy. Residual ISI and ICI remain.",
            ),
        ),
        Definition(
            "metrics.cfr",
            "Channel estimate NMSE",
            "Metrics",
            Params,
            {"reference": reference(CHANNEL_ESTIMATE), "estimate": CHANNEL_ESTIMATE},
            {"metrics": METRICS},
            _score_spec,
            _score,
            purpose="evaluator",
            assumptions=("Compare active bins at the declared FFT start. No timing or phase fit.",),
        ),
        Definition(
            "metrics.cfr_sync",
            "Synchronized channel NMSE",
            "Metrics",
            Params,
            {
                "reference": reference(CHANNEL_ESTIMATE),
                "estimate": CHANNEL_ESTIMATE,
                "timing": METRICS,
            },
            {"metrics": METRICS},
            _score_spec,
            _score,
            purpose="evaluator",
            assumptions=(
                "Express the static reference in the measured FFT window. Use only the timing and CFO from ofdm.sync. Assumes a constant receiver frequency offset after the channel.",
            ),
        ),
    ]
