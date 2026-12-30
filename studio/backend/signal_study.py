"""Same signal analyzer for the Munich experiment and the shared scene.

Only the evaluator receives the original IQ and MATLAB grid. Spatial estimators
operate on simultaneous unspread captures, using a separate pilot observation.
"""

from __future__ import annotations

import json

import numpy as np

from .job import digest
from .lte_beam import combine


def _symbols(pair, payload, rate):
    """Return physical symbol references and a fixed, label-free receive transform."""
    if not pair:
        # The SDK symbol-rate probe has one sample per QPSK symbol.
        return payload.astype(complex), lambda _i, x: x, []
    from .lte_symbols import demodulate, load_plan

    plans = [load_plan(p, required=True) for p in pair]
    samples = payload.shape[-1]
    if any(p.sample_rate_hz != rate or p.modulation != "QPSK" for p in plans):
        raise ValueError("Unexpected MATLAB PUSCH modulation or sample rate.")
    refs = np.stack([p.reference(samples) for p in plans])
    return refs, lambda i, x: demodulate(plans[i], x), [p.metadata(samples) for p in plans]


def _evm(values, ref):
    return np.linalg.norm(values - ref, axis=-1) / np.linalg.norm(ref, axis=-1)


def _complex(z):
    return np.stack([z.real, z.imag], axis=-1).tolist()


def _trace(iq):
    """Keep full IQ in NPZ. Show a 512-point oscilloscope and all-sample Welch PSD."""
    from scipy.signal import welch

    iq = np.asarray(iq, dtype=complex)
    # On wasm32, SciPy's initial all-offset strided view can exceed 2 GiB for
    # a spread capture. Batch on the hop grid and weight each complete window
    # equally, including the final, possibly shorter, batch.
    hop = 256
    windows = (iq.size - 512) // hop + 1
    if windows < 1:
        raise ValueError("A spectrum requires at least 512 IQ samples.")
    power = np.zeros(512)
    for first in range(0, windows, 128):
        last = min(first + 128, windows)
        _, density = welch(
            iq[first * hop : (last + 1) * hop],
            window="hann",
            nperseg=512,
            noverlap=hop,
            detrend=False,
            return_onesided=False,
        )
        power += (last - first) * density
    power /= windows
    peak = float(power.max())
    return dict(
        iq=_complex(iq[:512]),
        spectrumDb=(10 * np.log10(np.maximum(np.fft.fftshift(power) / peak, 1e-15))).tolist()
        if peak
        else [],
    )


def analyze(job, data, pair, transmitters, receivers, noise_mw):
    """Archive spatial IQ and soft estimates, plus a compact, self-contained view."""
    from deeptelecom.receiver import hard_decision

    job.progress(None, "Combining synchronized receiver IQ")
    rate = float(data["sample_rate_hz"])
    n = data["payload"].shape[-1]
    tx = list(transmitters)
    rx = list(receivers)
    estimated = data["estimated_taps_sqrt_mw"]
    if estimated.ndim == 2:
        estimated = estimated[None]
    beam = combine(data["rx_sqrt_mw"], estimated, noise_mw, n, rate)
    y = data["rx_sqrt_mw"]
    freq = beam["frequencies_hz"]
    # Verify the stored weight convention against a fresh multiply on the RX FFT.
    yf = np.fft.fftshift(np.fft.fft(y, len(freq), axis=-1), axes=-1)
    for key in ("mrc", "lmmse", "single"):
        w = beam[key + "_weights"]
        spec = w * yf[:, None] if key == "single" else np.einsum("trf,rf->tf", w, yf)
        iq = np.fft.ifft(np.fft.ifftshift(spec, axes=-1), axis=-1)[..., :n]
        if not np.allclose(iq, beam[key + "_recovered"], atol=1e-10, rtol=1e-8):
            raise ValueError("Receiver weights do not reconstruct the archived IQ.")
    job.check(
        "Spatial weights and raw IQ",
        len(rx) == y.shape[0] and estimated.shape[:2] == (len(rx), len(tx)),
    )
    job.progress(None, "Resolving data symbols and error vectors")
    payload = data["payload"].astype(complex)
    refs, transform, plans = _symbols(pair, payload, rate)
    check = np.stack([transform(i, s) for i, s in enumerate(payload)])
    job.check(
        "MATLAB PUSCH symbol reference" if pair else "SDK QPSK symbol reference",
        np.isfinite(refs).all()
        and np.allclose(check, refs, rtol=0, atol=1e-6)
        and np.allclose(abs(refs), 1, rtol=0, atol=1e-6),
        f"{refs.shape[1]} × {len(tx)} · max |Δ| {float(abs(check - refs).max()):.4g}",
    )
    truth = hard_decision(refs)
    beam.update(
        reference_symbols=refs, noise_mw=np.asarray(noise_mw), sample_rate_hz=np.asarray(rate)
    )
    bins = np.unique(np.linspace(0, len(freq) - 1, min(257, len(freq)), dtype=int))
    outputs = []
    for method in ("spread", "single", "mrc", "lmmse"):
        local = method in ("spread", "single")
        if not local and len(rx) < 2:
            continue
        received = data["recovered"] if method == "spread" else beam[method + "_recovered"]
        values = received.astype(complex)
        symbols = np.stack(
            [transform(i % len(tx), v) for i, v in enumerate(values.reshape(-1, n))]
        ).reshape(*values.shape[:-1], -1)
        iq_evm = _evm(values, payload)
        sym_evm = _evm(symbols, refs)
        wrong = (hard_decision(symbols) != truth).sum(axis=-1)
        for name, arr in (
            ("symbols", symbols),
            ("iq_evm", iq_evm),
            ("symbol_evm", sym_evm),
            ("symbol_errors", wrong),
        ):
            beam[f"{method}_{name}"] = arr
        for pos in np.ndindex(values.shape[:-1]):
            i = pos[-1]
            row = dict(
                method=method,
                tx=i,
                rx=pos[0] if local else None,
                iqEvm=float(iq_evm[pos]),
                symbolEvm=float(sym_evm[pos]),
                symbolErrors=int(wrong[pos]),
                points=_complex(symbols[pos]),
                **_trace(values[pos]),
            )
            if method != "spread":
                valid = beam[method + "_sinr_valid"][pos][bins]
                db = beam[method + "_sinr_db"][pos][bins]
                row["sinrDb"] = [float(v) if ok else None for ok, v in zip(valid, db, strict=True)]
                if not local:
                    row["weights"] = [_complex(z[bins]) for z in beam[method + "_weights"][i]]
            outputs.append(row)
    job.check(
        "IQ recovery and symbol errors",
        np.allclose(
            beam["spread_iq_evm"], np.asarray(data["evm_rms"]).reshape(beam["spread_iq_evm"].shape)
        )
        and all(0 <= r["symbolErrors"] <= refs.shape[-1] for r in outputs),
        f"{len(outputs)} × {refs.shape[-1]}",
    )
    target = job.path / "signal-processing.npz"
    np.savez(target, **beam)
    with np.load(target, allow_pickle=False) as stored:
        job.check(
            "Beamforming archive readback",
            set(stored.files) == set(beam)
            and all(np.isfinite(a).all() and np.array_equal(stored[k], a) for k, a in beam.items()),
            f"{len(beam)} arrays",
        )
    meta = {
        "schema": "studio-signal-v1",
        "id": job.path.name,
        "tx": tx,
        "rx": rx,
        "fsHz": rate,
        "samples": n,
        "symbols": refs.shape[1],
        "waveform": "MATLAB LTE A3-2" if pair else "SDK QPSK",
        "modulation": "QPSK",
        "carrierHz": float(data["frequency_hz"]),
        "rankDeficient": int(np.count_nonzero(beam["rank"] < len(tx))),
        "bins": len(freq),
        "view": "signal-view.json",
    }
    scope = {
        **meta,
        "references": [dict(points=_complex(refs[i]), **_trace(v)) for i, v in enumerate(payload)],
        "raw": [_trace(v) for v in y],
        "coded": [_trace(v) for v in data["coded_rx_sqrt_mw"]],
        "outputs": outputs,
        "freqHz": freq[bins].tolist(),
    }
    snapshot = job.path / meta["view"]
    snapshot.write_text(
        json.dumps(scope, separators=(",", ":"), ensure_ascii=False, allow_nan=False),
        encoding="utf8",
    )
    reloaded = json.loads(snapshot.read_bytes())
    job.check(
        "Signal plots and link identities",
        reloaded == scope and len(outputs) == len(tx) * (2 * len(rx) + (2 if len(rx) > 1 else 0)),
        f"{len(tx)} TX × {len(rx)} RX",
    )
    job.write(
        "signal-processing.json",
        {
            **meta,
            "plans": plans,
            "sha256": digest(target),
            "viewSha256": digest(snapshot),
            "axes": {
                "single, spread": "receiver, transmitter, sample or symbol",
                "mrc, lmmse": "transmitter, sample or symbol",
                "joint weights": "transmitter, receiver, frequency (row includes conjugation)",
                "single weights": "receiver, transmitter, frequency",
                "estimated_cfr_sqrt_mw": "receiver, transmitter, frequency",
            },
            "conditions": [
                "One stationary channel, common clock and phase reference. Separate pilot capture and raw superposition.",
                "Unspread frequency-domain filters use pilot FIRs only. Independent unit-power white streams are assumed per bin.",
                "The spread stream uses guarded orthogonal pilots and a separate coded capture. No LTE transport block decoding.",
                "Spectra use 512-point Hann windows at 50% overlap, relative to each spectrum's peak.",
            ],
            "physicalValidation": "unvalidated",
        },
    )
    return meta
