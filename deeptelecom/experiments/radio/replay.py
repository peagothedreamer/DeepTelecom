"""Causal application of saved or predicted SISO impulse responses.

A row is one channel snapshot, not one IQ sample. A complete centered CSI
grid corresponds to one period of the sampled impulse response. The input
declares its delay origin and assumes no energy outside that period.
"""

from dataclasses import replace
from typing import Literal

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params, Port
from ..learning import FEATURES, MAX_COLUMNS, PREDICTION, TRUTH
from ..timebase import ratio
from .baseband import add_noise
from .channel import CIR, Capture, _observed, check_fir
from .contracts import IQ, spec
from .tdl import UNIT_POWER

HISTORY = Port("CIR", "1", ("snapshot", "lag"))
PREDICTED = replace(HISTORY, role="prediction")


class RadioLayout(Params):
    """Identity of a lag or tone grid. fc and the row clock live in the asset Spec."""

    domain: Literal["cir", "csi"]
    order: Literal["increasing_delay", "fftshift"]
    waveform_fs_hz: float = Field(gt=0, le=2e9)
    filter_delay_samples: int = Field(0, ge=0)
    gain_convention: Literal["absolute_voltage", "relative_voltage"]
    delay_reference: Literal["transmit", "first_arrival", "capture_start"]
    source_type: Literal["simulation", "measurement_unverified"]
    carrier_phase: Literal["included"]

    def columns(self, count: int) -> list[str]:
        if (self.domain == "cir") != (self.order == "increasing_delay"):
            raise ValueError("Expected increasing CIR delay or fftshift ordering for CSI")
        if self.filter_delay_samples >= count:
            raise ValueError("Filter latency must fit inside the recorded delay grid")
        if not 1 <= count <= MAX_COLUMNS // 2 or (self.domain == "csi" and count < 2):
            raise ValueError("Unsupported number of complex CIR taps or CSI bins")
        return [f"{self.domain}_{axis}_{i}" for i in range(count) for axis in ("re", "im")]


class Replay(Capture):
    first_snapshot: int = Field(0, ge=0, description="Record row aligned with IQ sample zero")


class Probes(Params):
    snapshots: int = Field(512, ge=1)
    window_samples: int = Field(
        16, ge=1, le=MAX_COLUMNS // 2, description="Fixed observation window per impulse"
    )
    interval_samples: int = Field(80, ge=1, description="Spacing of unit impulse probes in samples")
    noise_variance: float = Field(1e-3, gt=0, le=1e9, description="Per-sample complex noise power")
    cohort: str = Field("sounding", min_length=1, max_length=120)


def _probes(p, x):
    h = x["cir"]
    paths, taps = h.shape
    check_fir(h)
    if h.attrs.get("bandwidth_hz", h.fs) < h.fs:
        raise ValueError("An impulse probe requires the full sampled bandwidth")
    if not taps <= p.window_samples <= p.interval_samples:
        raise ValueError("Fit all taps inside the sounding window and one window per interval")
    if p.snapshots * p.interval_samples > 2**52:
        raise ValueError("Sounding timeline exceeds sample clock precision")
    if paths * p.window_samples * p.snapshots > 256_000_000:
        raise ValueError("Split the sounding record to fit the path-update budget")
    if len(h.attrs.get("doppler_hz", [])) != paths or any(
        abs(f) * 2 * p.interval_samples >= h.fs for f in h.attrs["doppler_hz"]
    ):
        raise ValueError("Sounding interval aliases a path Doppler")
    relative = h.attrs.get("power_convention") == UNIT_POWER
    layout = RadioLayout(
        domain="cir",
        order="increasing_delay",
        waveform_fs_hz=h.fs,
        filter_delay_samples=h.attrs.get("filter_delay_samples", 0),
        gain_convention="relative_voltage" if relative else "absolute_voltage",
        delay_reference="first_arrival"
        if h.attrs.get("delay_origin") == "first arrival"
        else "transmit",
        source_type="simulation",
        carrier_phase="included",
    )
    fields = dict(
        source=h,
        fs=h.fs / p.interval_samples,
        t0=h.t0 + (p.window_samples - 1) / h.fs,
        time_reference=h.time_reference,
        normalization=h.normalization,
        attrs=dict(
            columns=layout.columns(p.window_samples),
            quantity=layout.model_dump(),
            cohort=p.cohort,
            partition="full",
        ),
    )
    return {
        key: spec(port, (p.snapshots, 2 * p.window_samples), "float64", **fields)
        for key, port in (("features", FEATURES), ("targets", TRUTH))
    }


def _sound(p, x, ctx):
    h = np.pad(x["cir"], ((0, 0), (0, p.window_samples - x["cir"].shape[1])))
    meta = ctx.inputs["cir"]
    width = h.shape[1]
    omega = (2j * np.pi / meta.fs) * np.asarray(meta.attrs["doppler_hz"])
    response = h * np.exp(omega[:, None] * np.arange(width))
    observed = np.empty((p.snapshots, width), complex)
    labels = np.empty_like(observed)
    block = min(4096, max(1, 65536 // len(h)))
    for start in range(0, p.snapshots, block):
        ctx.check()
        stop = min(start + block, p.snapshots)
        at = np.arange(start, stop)[:, None] * p.interval_samples
        # Each observed lag arrives at its own time. The target is the
        # instantaneous FIR when the complete probe has become observable.
        clean = np.exp(at * omega) @ response
        observed[start:stop] = add_noise(clean, p.noise_variance, ctx)
        labels[start:stop] = np.exp((at + width - 1) * omega) @ h
    return {"features": observed.view(np.float64), "targets": labels.view(np.float64)}


def _probe_workspace(p, x, y):
    paths, width = x["cir"].shape[0], p.window_samples
    block = min(p.snapshots, 4096, max(1, 65536 // paths))
    return 64 * paths * width + block * (48 * paths + 128 * width)


def _history(p, x):
    src = x["rows"]
    layout = RadioLayout.model_validate(src.attrs.get("quantity", {}))
    fs = layout.waveform_fs_hz
    if not src.fc or src.fc > 1e12 or fs > 2 * src.fc:
        raise ValueError("Capture needs a carrier and a valid complex baseband")
    if src.fs is None and src.shape[0] != 1:
        raise ValueError("Multiple snapshots require a row sampling rate")
    if src.fs is not None and src.fs > fs:
        raise ValueError("Channel snapshot rate exceeds waveform rate")
    if src.role not in {"observation", "prediction"} or src.attrs.get("partition") == "train":
        raise ValueError("Replay requires observations or held-out predictions")
    n = src.shape[1] // 2
    if (
        src.shape[1] % 2
        or src.attrs.get("columns") != layout.columns(n)
        or not src.shape[0]
        or src.dtype != "float64"
    ):
        raise ValueError("Expected interleaved real and imaginary columns on the declared grid")
    provenance = (
        "asset",
        "origin",
        "sha256",
        "source_sha256",
        "version",
        "key",
        "quantity",
        "partition",
        "cohort",
        "split_id",
        "start_row",
    )
    attrs = {key: src.attrs[key] for key in provenance if key in src.attrs}
    attrs.update(
        snapshot_rate_hz=src.fs,
        lag_time_s=1 / fs,
        carrier_phase=layout.carrier_phase,
        reconstruction="ifft(ifftshift(CSI))" if layout.domain == "csi" else "as supplied",
        information_role=src.role,
    )
    if layout.domain == "csi":
        attrs.update(bin_order="fftshift", spacing_hz=fs / n)
    return {
        "cir": spec(
            PREDICTED if src.role == "prediction" else HISTORY,
            (src.shape[0], n),
            source=src,
            fs=fs,
            time_reference=src.time_reference,
            normalization=layout.gain_convention,
            attrs=attrs,
        )
    }


def _decode(p, x, ctx):
    meta = ctx.outputs["cir"]
    h = np.empty(meta.shape, complex)
    csi = meta.attrs["quantity"]["domain"] == "csi"
    for start in range(0, len(h), 4096):
        ctx.check()
        part = x["rows"][start : start + 4096]
        values = part[:, ::2] + 1j * part[:, 1::2]
        if csi:
            values = np.fft.ifft(np.fft.ifftshift(values, axes=1), axis=1)
        h[start : start + len(values)] = values
    return {"cir": h}


def _ticks(wave, h, p):
    n = wave.shape[0] + p.tail_samples
    remaining = h.shape[0] - p.first_snapshot
    if n < 1 or remaining < 1:
        raise ValueError("Missing waveform or first snapshot outside the capture")
    rate = h.attrs["snapshot_rate_hz"]
    if rate is None:
        if h.shape[0] != 1:
            raise ValueError("Static replay requires exactly one snapshot")
        return n, 1
    num, den = ratio(wave.fs / rate)
    if (n - 1) * den >= remaining * num:
        raise ValueError("Not enough channel snapshots for this receive window")
    if max(num, n * den) > 2**63 - 1:
        raise ValueError("Replay clocks require finer than int64 ticks")
    return num, den


def _replay_spec(p, x):
    w, h = x["waveform"], x["cir"]
    if (
        h.fs != w.fs
        or h.fc != w.fc
        or not w.fc
        or h.frame != w.frame
        or h.time_reference != w.time_reference
        or w.t0 != 0.0
    ):
        raise ValueError("Match sample rate, carrier and reference frame before local IQ replay")
    check_fir(h, w)
    _ticks(w, h, p)
    if (w.shape[0] + p.tail_samples) * h.shape[1] > 256_000_000:
        raise ValueError("Split the record to fit the replay work budget")
    rate = h.attrs["snapshot_rate_hz"]
    return _observed(
        w,
        p.tail_samples,
        domain="continuous time samples",
        interpolation="left hold",
        capture_start_s=h.t0 + (p.first_snapshot / rate if rate else 0.0),
        replay_scale=h.normalization,
        replay_delay_reference=h.attrs["quantity"]["delay_reference"],
    )


def _replay(p, x, ctx):
    wave, h = x["waveform"], x["cir"]
    num, den = _ticks(ctx.inputs["waveform"], ctx.inputs["cir"], p)
    y = np.zeros(ctx.outputs["waveform"].shape, complex)
    for start in range(0, len(y), 8192):
        ctx.check()
        end = min(len(y), start + 8192)
        rows = p.first_snapshot + np.arange(start, end) * den // num
        for lag in range(h.shape[1]):
            lo, hi = max(start, lag), min(end, len(wave) + lag)
            if lo < hi:
                y[lo:hi] += h[rows[lo - start : hi - start], lag] * wave[lo - lag : hi - lag]
    return {"waveform": y}


def definitions():
    return [
        Definition(
            "channel.sounding",
            "Impulse sounding with noise",
            "Propagation",
            Probes,
            {"cir": CIR},
            {"features": FEATURES, "targets": TRUTH},
            _probes,
            _sound,
            purpose="simulator",
            workspace_bytes=_probe_workspace,
            alignment="One snapshot at the final sample of each impulse response, no lookahead.",
            assumptions=(
                "Unit impulses on a known clock. Non-overlapping response records with independent complex noise. Targets are the simultaneous FIR taps at the end of each probe.",
            ),
        ),
        *[
            Definition(
                kind,
                label,
                "Propagation",
                Params,
                {"rows": source},
                {"cir": result},
                _history,
                _decode,
                alignment="The input row clock becomes snapshot_rate_hz. The output fs is the IQ sample rate.",
                assumptions=(
                    "SISO complex voltage gains, carrier phase included. Ordered I/Q pairs. Full centered CSI uses a nonunitary forward DFT and no wrapping of physical delays. No extrapolation of missing tones, power renormalization, calibration or validation as measured ground truth.",
                ),
            )
            for kind, label, source, result in (
                ("channel.recorded", "Recorded CIR or CSI", FEATURES, HISTORY),
                ("channel.learned", "Predicted CIR or CSI", PREDICTION, PREDICTED),
            )
        ],
        Definition(
            "channel.replay",
            "Replay sampled channel",
            "Channel",
            Replay,
            {"cir": HISTORY, "waveform": IQ},
            {"waveform": IQ},
            _replay_spec,
            _replay,
            purpose="simulator",
            workspace_bytes=lambda p, x, y: 64 * min(8192, y["waveform"].shape[0]),
            alignment="Map IQ sample zero to first_snapshot. Each row is valid for one row period. An untimed single row is static.",
            assumptions=(
                "Causal zero-order hold at receive time, full linear convolution with zero extension, including CP and symbol boundaries. No extra Doppler, phase, fading or path loss.",
            ),
        ),
    ]
