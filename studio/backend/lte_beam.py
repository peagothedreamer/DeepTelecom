"""Synchronous receive beamforming from pilots and an unspread linear convolution.

Axes R, T, D and N denote receiver, transmitter, causal tap and payload sample.
The input taps already contain sqrt(mW) transmit scaling and the implementation
delay of the fractional-delay filter. Both captures must use the same clock,
phase reference and static channel. No transmitted payload enters this module.
"""

from __future__ import annotations

import numpy as np
from scipy.fft import next_fast_len

from deeptelecom.receiver import RCOND, equalize


def _scalar(value, name):
    a = np.asarray(value)
    if a.ndim or a.dtype.kind not in "iuf" or not np.isfinite(a):
        raise ValueError(f"{name} must be a finite real scalar")
    return float(a)


def _lmmse(h, y, regularizer):
    """Frequency-first matrices [F,R,T] and observations [F,R]."""
    singular = np.linalg.svd(h, compute_uv=False)
    rank = (singular > RCOND * singular[:, :1]).sum(axis=1)
    full = rank == h.shape[-1]
    w = np.empty((len(h), h.shape[-1], h.shape[-2]), dtype=complex)
    if full.any():
        # The SDK's external-channel argument carries only the supplied pilot
        # estimate. Stack all columns to obtain every output row in one call.
        # Ignore the joint-grid QPSK decisions. We retain complex linear IQ.
        count = h.shape[-1]
        result = equalize(
            y[full, :, None],
            streams=count,
            tx_ports=count,
            tx_index=0,
            pilots=0,
            noise_mw=regularizer,
            method="mmse",
            perfect_channel=h[full],
        )
        w[full] = result["combiner"]
    if not full.all():
        # The native joint-grid receiver rejects underdetermined tones. For
        # these tones retain the SVD Wiener estimate, or its noise-free limit.
        u, s, vh = np.linalg.svd(h[~full], full_matrices=False)
        if regularizer:
            gain = s / (s**2 + regularizer)
        else:
            gain = np.divide(1.0, s, out=np.zeros_like(s), where=s > RCOND * s[:, :1])
        w[~full] = (vh.conj().swapaxes(-1, -2) * gain[:, None]) @ u.conj().swapaxes(-1, -2)
    return w, rank


def _sinr(w, h, regularizer):
    """Estimated per-tone desired power / (other streams + amplified AWGN).

    Optional leading batch axes represent separate one-receiver baselines.
    """
    transfer = w @ h
    diag = np.arange(transfer.shape[-1])
    desired = abs(transfer[..., diag, diag]) ** 2
    transfer[..., diag, diag] = 0
    interference = np.sum(abs(transfer) ** 2, axis=-1)
    norm = np.sum(abs(w) ** 2, axis=-1)
    denominator = interference + regularizer * norm
    valid = (desired > 0) & (denominator > 0)
    if not regularizer:
        # At zero noise, a perfectly cancelled interferer can retain roundoff.
        # Do not report a finite dB value for a theoretically infinite ratio.
        power = np.sum(abs(h) ** 2, axis=(-2, -1))
        valid &= interference > (np.finfo(float).eps * 16) ** 2 * norm * power[..., None]
    db = np.zeros_like(desired)
    db[valid] = 10 * (np.log10(desired[valid]) - np.log10(denominator[valid]))
    return db, valid


def combine(rx, estimated_taps, noise_mw, samples, sample_rate_hz) -> dict[str, np.ndarray]:
    """Estimate all TX IQ streams from R simultaneous unspread observations.

    rx [R,N+D-1] has units sqrt(mW). estimated_taps [R,T,D] are pilot FIRs
    in sqrt(mW) per unit-amplitude symbol. noise_mw is the variance of each
    independent circular complex noise sample at each RX. The spectral model
    assumes independent unit-power white payloads and neglects inter-bin
    correlations and CSI uncertainty. The estimator treats each bin separately.
    It neglects the cross-bin information available to a full block estimator.

    Output frequencies are centred baseband offsets in Hz. Joint weights
    [T,R,F] are rows (conjugation included) multiplying Y directly. Single
    weights [R,T,F] are independent scalar LMMSE baselines. Recovered arrays
    end in N samples. The estimated CFR [R,T,F] retains causal filter delay.
    Rank below T signals non-identifiability. SINR is model-based, in dB.
    Only entries selected by the corresponding sinr_valid mask are defined.
    Zero-response and unbounded ratios use zero as a masked placeholder.
    """
    y, taps = np.asarray(rx), np.asarray(estimated_taps)
    if any(a.dtype.kind not in "iufc" or not np.isfinite(a).all() for a in (y, taps)):
        raise ValueError("Expected finite numeric IQ and pilot FIRs")
    if isinstance(samples, bool) or not isinstance(samples, (int, np.integer)) or samples < 1:
        raise ValueError("samples must be a positive integer")
    n = int(samples)
    if taps.ndim != 3 or not taps.size or y.shape != (taps.shape[0], n + taps.shape[2] - 1):
        raise ValueError("Expected taps [R,T,D] and full linear-convolution IQ [R,N+D-1]")
    noise = _scalar(noise_mw, "noise_mw")
    rate = _scalar(sample_rate_hz, "sample_rate_hz")
    if noise < 0 or rate <= 0:
        raise ValueError("Expected nonnegative noise power and positive sample rate")

    # For an unnormalized DFT, the signal variance per stream is N and noise
    # variance is M*noise_mw. Extra zero padding contributes neither power.
    m = y.shape[-1]
    fft_size = next_fast_len(m)
    regularizer = noise * (m / n)
    observed = np.fft.fft(y.astype(complex, copy=False), fft_size, axis=-1).T
    h = np.moveaxis(np.fft.fft(taps.astype(complex, copy=False), fft_size, axis=-1), -1, 0)
    hermitian = h.conj().swapaxes(-1, -2)
    power = np.sum(abs(h) ** 2, axis=1)
    # Unit desired gain wherever the column is above the numerical null floor.
    use = power > RCOND**2 * power.max(axis=0)
    mrc = np.divide(hermitian, power[..., None], out=np.zeros_like(hermitian), where=use[..., None])
    mmse, rank = _lmmse(h, observed, regularizer)

    def centered(a):
        return np.moveaxis(np.fft.fftshift(a, axes=0), 0, -1)

    result = {
        "frequencies_hz": np.fft.fftshift(np.fft.fftfreq(fft_size, d=1 / rate)),
        "estimated_cfr_sqrt_mw": centered(h),
        "rank": centered(rank),
    }

    def save(name, rows, channel, capture):
        spectrum = (rows @ capture[..., None])[..., 0]
        db, valid = _sinr(rows, channel, regularizer)
        recovered = np.fft.ifft(spectrum, axis=0)[:n]
        result[name + "_weights"] = centered(rows[..., 0] if name == "single" else rows)
        result[name + "_recovered"] = np.moveaxis(recovered, 0, -1)
        result[name + "_sinr_db"] = centered(db)
        result[name + "_sinr_valid"] = centered(valid)

    save("mrc", mrc, h, observed)
    save("lmmse", mmse, h, observed)
    # Each station sees one mixture. Other TX streams contribute interference.
    denom = np.sum(abs(h) ** 2, axis=-1, keepdims=True) + regularizer
    single = np.divide(h.conj(), denom, out=np.zeros_like(h), where=denom > 0)
    save("single", single[..., None], h[:, :, None, :], observed[..., None])
    if not all(np.isfinite(value).all() for value in result.values()):
        raise ValueError("Nonfinite beamforming result")
    return result
