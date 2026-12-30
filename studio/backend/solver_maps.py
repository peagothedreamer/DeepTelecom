"""Bounded numerical views of verified Studio workflow arrays."""

import numpy as np


def grid(label, x_label, y_label, unit, x, y, values, *, valid=None):
    x, y = np.asarray(x), np.asarray(y)
    values = np.asarray(values)
    if (
        x.ndim != 1
        or y.ndim != 1
        or not 1 <= len(x) <= 256
        or not 1 <= len(y) <= 128
        or not np.isfinite(x).all()
        or not np.isfinite(y).all()
        or values.shape != (len(y), len(x))
    ):
        raise ValueError(f"{label} must have finite axes and at most 128 × 256 values.")
    keep = np.isfinite(values)
    if valid is not None:
        if np.shape(valid) != keep.shape:
            raise ValueError(f"{label} mask shape differs from its data.")
        keep &= valid
    return {
        "label": label,
        "xLabel": x_label,
        "yLabel": y_label,
        "unit": unit,
        "x": x.tolist(),
        "y": y.tolist(),
        "values": np.where(keep, values, None).tolist(),
    }


def spectrogram(label, time_s, frequency_hz, magnitude_db):
    """Group four consecutive FFT bins and keep the measured maximum of each group."""
    return grid(
        label,
        "Time (ms)",
        "Doppler (Hz)",
        "dB",
        time_s * 1000,
        frequency_hz.reshape(-1, 4).mean(axis=1),
        magnitude_db.reshape(-1, 4, len(time_s)).max(axis=1),
    )
