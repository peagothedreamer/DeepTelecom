"""Per-symbol OFDM channel truth for the sampled, receive-time FIR in channel.apply."""

from dataclasses import replace
from math import isfinite

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params
from .channel import CFR, CHANNEL_ESTIMATE, CIR, check_fir
from .contracts import GRID, METRICS, compare_axes, metrics, reference, spec
from .ofdm import _layout, active_bins, data_rows

TRACKED = replace(CHANNEL_ESTIMATE, axes=GRID.axes)
DIAGONAL = replace(CFR, axes=GRID.axes)
_LAYOUT_KEYS = (
    "nfft",
    "guard",
    "null_dc",
    "order_of_bins",
    "spacing_hz",
    "cp",
    "symbol_time_s",
    "data_blocks",
    "data_symbols",
    "zero_padding",
    "pilots",
    "preamble",
    "pilot_interval",
)


class TrackingScore(Params):
    data_only: bool = Field(
        True,
        description="Exclude leading and in-frame pilot rows. Include every active tone on each selected row.",
    )


def tracking_layout(grid):
    """Only receiver-visible layout fields may be shared between prediction and truth."""
    a = grid.attrs
    return {k: a[k] for k in _LAYOUT_KEYS if k in a} | {
        "start": a.get("start", 0),
        "synchronized": a.get("synchronized", False),
    }


def clocked_metrics(source, *columns):
    return replace(
        metrics(*columns),
        fs=source.fs,
        fc=source.fc,
        frame=source.frame,
        t0=source.t0,
        time_reference=source.time_reference,
    )


def _window(src):
    a = src.attrs
    if src.shape != _layout(src) or "cp" not in a or not src.fc:
        raise ValueError("Expected an OFDM receive layout with prefix and carrier")
    if a.get("synchronized") or a.get("start") != 0:
        raise ValueError("Tracked reference requires unsynchronized FFT windows at start=0")
    if not a.get("pilot_interval") and a.get("preamble", a["pilots"]) != a["pilots"]:
        raise ValueError("Inconsistent OFDM preamble and pilot count")
    active = a["nfft"] - 2 * a["guard"] - int(a["null_dc"])
    if a.get("zero_padding") != a["data_blocks"] * active - a["data_symbols"]:
        raise ValueError("Inconsistent OFDM zero padding")


def _reference_spec(p, x):
    h, g = x["cir"], x["grid"]
    compare_axes(g, h, check_shape=False)
    check_fir(h, g)
    _window(g)
    if (
        g.normalization != "unitary FFT"
        or g.attrs.get("domain") != "continuous time samples"
        or "interpolation" in g.attrs
    ):
        raise ValueError(
            "Use the demodulated channel.apply grid without additional delay or replay"
        )
    if h.normalization != "complex voltage gain":
        raise ValueError("Expected a sampled complex voltage gain FIR")
    delay = h.attrs.get("filter_delay_samples", 0)
    if type(delay) is not int or not 0 <= delay < h.shape[1]:
        raise ValueError("Filter delay must lie within the declared FIR lags")
    if h.shape[1] - 1 > g.attrs["cp"]:
        raise ValueError(
            "The cyclic prefix must cover every declared FIR lag, including filter delay"
        )
    shifts = h.attrs.get("doppler_hz", ())
    if (
        not h.shape[0]
        or len(shifts) != h.shape[0]
        or any(not isfinite(f) or abs(f) >= h.fs / 2 for f in shifts)
    ):
        raise ValueError("One unaliased receive-time Doppler is required per path")
    return {
        "cfr": spec(
            DIAGONAL,
            g.shape,
            source=g,
            normalization="complex voltage gain",
            attrs=tracking_layout(g)
            | {
                "filter_delay_samples": delay,
                "response": "diagonal of the useful-window OFDM operator",
            },
        )
    }


def _chunk(x):
    # Bound both the block of path weights and the block of FFTs.
    return max(1, 32768 // max(x["cir"].shape[0], x["grid"].shape[1]))


def _workspace(p, x, out):
    rows, n = x["grid"].shape
    paths = x["cir"].shape[0]
    return (192 * n + 80 * paths) * min(rows, _chunk(x)) + 96 * paths


def _reference(p, x, ctx):
    """FFT of FIR taps weighted by the mean phasor over each useful RX window."""
    h, g = ctx.inputs["cir"], ctx.inputs["grid"]
    rows, n = g.shape
    cp = g.attrs["cp"]
    step = _chunk(ctx.inputs)
    # D_N(v) = exp(j*pi*(N-1)*v) sinc(N*v)/sinc(v), v in (-1/2, 1/2).
    v = np.asarray(h.attrs["doppler_hz"]) / h.fs
    amplitude = np.sinc(n * v) / np.sinc(v)
    amplitude[(v != 0) & (n * v == np.rint(n * v))] = 0.0
    out = np.empty(g.shape, complex)
    for i in range(0, rows, step):
        ctx.check()
        end = min(i + step, rows)
        center = np.arange(i, end) * (n + cp) + cp + (n - 1) / 2
        phase = np.exp(2j * np.pi * center[:, None] * v)
        phase *= amplitude
        lags = phase @ x["cir"]
        # A full-symbol prefix permits lag N, which wraps exactly onto lag zero.
        if lags.shape[1] == n + 1:
            lags[:, 0] += lags[:, n]
        out[i:end] = np.fft.fftshift(np.fft.fft(lags, n=n, axis=1), axes=1)
    return {"cfr": out}


def _score_spec(p, x):
    ref, est = x["reference"], x["estimate"]
    compare_axes(ref, est)
    if ref.role != "ground_truth" or est.role != "prediction":
        raise ValueError("Expected channel ground truth and a separate prediction")
    for src in (ref, est):
        _window(src)
        if src.normalization != "complex voltage gain":
            raise ValueError("Expected unscaled complex voltage gains")
    if tracking_layout(ref) != tracking_layout(est):
        raise ValueError("Expected identical tracked CFR allocation and FFT windows")
    return {"metrics": clocked_metrics(est, ("nmse", "1"), ("active_tones", "1"), ("symbols", "1"))}


def _score(p, x, ctx):
    src = ctx.inputs["estimate"]
    a = src.attrs
    bins = active_bins(a)
    rows = data_rows(a) if p.data_only else slice(None)
    count = a["data_blocks"] if p.data_only else src.shape[0]
    step = max(1, 65536 // len(bins))
    power = error = 0.0
    for i in range(0, count, step):
        ctx.check()
        if isinstance(rows, slice):
            start = rows.start or 0
            indices = (slice(start + i, start + min(i + step, count)), bins)
        else:
            indices = np.ix_(rows[i : i + step], bins)
        ref = x["reference"][indices]
        err = x["estimate"][indices] - ref
        power += np.vdot(ref, ref).real
        error += np.vdot(err, err).real
    if power <= 0:
        raise ValueError("Tracked CFR NMSE requires positive reference power")
    return {"metrics": np.array([error / power, len(bins), count])}


def definitions():
    return [
        Definition(
            "channel.cfr_track",
            "Per-symbol OFDM channel reference",
            "Channel",
            Params,
            {"cir": CIR, "grid": GRID},
            {"cfr": DIAGONAL},
            _reference_spec,
            _reference,
            purpose="simulator",
            workspace_bytes=_workspace,
            assumptions=(
                "Supply the same FIR as channel.apply and its demodulated receive grid. Only layout metadata is used. Unsynchronized start=0, full FIR within CP, no additional channel or CFO.",
                "All centered tones, including nulls. The diagonal gain is the unscaled DFT of the actual FIR averaged over useful receive samples with each path's Doppler. Continuous IQ propagation retains ICI.",
            ),
        ),
        Definition(
            "metrics.cfr_track",
            "Tracked channel NMSE",
            "Metrics",
            TrackingScore,
            {"reference": reference(TRACKED), "estimate": TRACKED},
            {"metrics": METRICS},
            _score_spec,
            _score,
            purpose="evaluator",
            assumptions=(
                "Sum squared complex errors divided by total reference energy across all active tones and selected rows. Guards and null DC excluded. Data rows by default, including unused payload slots on the final row. No phase fit.",
            ),
        ),
    ]
