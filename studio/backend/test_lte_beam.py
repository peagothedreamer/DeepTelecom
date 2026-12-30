"""Analytical controls independent of the LTE payload source or a physical tracer."""

import numpy as np
import pytest
from scipy.fft import next_fast_len

from .lte_beam import combine

FS = 1.92e6


def _payload(n):
    rng = np.random.default_rng(41)
    return np.array([1, 1j, -1, -1j])[rng.integers(0, 4, (2, n))]


def _observe(x, taps):
    return np.stack(
        [sum(np.convolve(a, b, mode="full") for a, b in zip(x, row, strict=True)) for row in taps]
    )


def _selective():
    h = np.zeros((2, 2, 4), complex)
    h[0, 0, 0] = 1
    h[0, 1, 1] = 0.2 - 0.5j
    h[1, 0, 2] = -0.3j
    h[1, 1, 3] = 1.2
    return h


def test_orthogonal_complex_channels_and_analytical_sinr():
    # H^H H = 2I, with a nontrivial imaginary phase on each cross link.
    h = np.array([[1, 1j], [1j, 1]])
    x = _payload(32)
    y = h @ x
    noise = 0.25
    out = combine(y, h[..., None], noise, x.shape[-1], FS)
    assert np.all(out["rank"] == 2)
    assert np.allclose(out["mrc_weights"], h.conj().T[..., None] / 2)
    assert np.allclose(out["lmmse_weights"], h.conj().T[..., None] / (2 + noise))
    assert np.allclose(out["mrc_recovered"], x)
    assert np.allclose(out["lmmse_recovered"], 2 * x / (2 + noise))
    assert np.allclose(out["single_weights"], h.conj()[..., None] / (2 + noise))
    assert np.allclose(out["single_recovered"], h.conj()[..., None] * y[:, None, :] / (2 + noise))
    for method in ("mrc", "lmmse", "single"):
        ideal = 1 / (1 + noise) if method == "single" else 2 / noise
        assert out[method + "_sinr_valid"].all()
        assert np.allclose(out[method + "_sinr_db"], 10 * np.log10(ideal))


def test_frequency_selective_weights_match_the_normal_equations():
    # N=26, M=29, F=30. The last padded FFT input carries no extra noise.
    x = _payload(26)
    h = _selective()
    y = _observe(x, h)
    noise = 0.07
    out = combine(y, h, noise, x.shape[1], FS)
    bins = next_fast_len(y.shape[1])
    assert bins > y.shape[1]
    assert np.allclose(out["frequencies_hz"], np.fft.fftshift(np.fft.fftfreq(bins, d=1 / FS)))
    lam = noise * y.shape[1] / x.shape[1]
    for k, f in enumerate(out["frequencies_hz"]):
        tf = h @ np.exp(-2j * np.pi * np.arange(h.shape[2]) * f / FS)
        assert np.allclose(out["estimated_cfr_sqrt_mw"][:, :, k], tf)
        mmse = np.linalg.solve(tf.conj().T @ tf + lam * np.eye(2), tf.conj().T)
        mrc = tf.conj().T / np.sum(abs(tf) ** 2, axis=0)[:, None]
        single = tf.conj() / (np.sum(abs(tf) ** 2, axis=1)[:, None] + lam)
        for name, expected in (("lmmse", mmse), ("mrc", mrc), ("single", single)):
            assert np.allclose(out[name + "_weights"][:, :, k], expected)
        for t in (0, 1):
            w = mmse[t]
            snr = abs(w @ tf[:, t]) ** 2 / (abs(w @ tf[:, 1 - t]) ** 2 + lam * np.sum(abs(w) ** 2))
            assert out["lmmse_sinr_db"][t, k] == pytest.approx(10 * np.log10(snr))
    # The returned centered row weights act directly on the unspread FFT.
    spectrum = np.fft.fftshift(np.fft.fft(y, bins, axis=-1), axes=-1)
    filtered = np.sum(out["lmmse_weights"] * spectrum[None], axis=1)
    rebuilt = np.fft.ifft(np.fft.ifftshift(filtered, axes=-1), axis=-1)
    assert np.allclose(rebuilt[:, :26], out["lmmse_recovered"])
    exact = combine(y, h, 0, 26, FS)
    assert np.allclose(exact["lmmse_recovered"], x, atol=1e-12, rtol=0)
    assert not exact["lmmse_sinr_valid"].any()


def test_estimated_pilot_firs_recover_a_different_unspread_payload():
    from deeptelecom.signal_channel import (
        build_training_frames,
        orthogonal_pilots,
        separate_and_recover,
    )

    h = _selective()
    codes = orthogonal_pilots(2, 64, seed=53)
    training, layout = build_training_frames(
        dict(zip(codes, _payload(11), strict=True)), codes, guard_samples=8
    )
    estimates = []
    for received in _observe(np.stack(list(training.values())), h):
        record = separate_and_recover(received, pilots=codes, layout=layout, max_delay_samples=3)
        estimates.append([record["estimated_taps"][key] for key in codes])
    x = _payload(128)[:, ::-1]
    y = _observe(x, h)
    result = combine(y, np.asarray(estimates), 1e-10, 128, FS)
    relative_error = np.linalg.norm(result["lmmse_recovered"] - x) / np.linalg.norm(x)
    assert relative_error < 1e-5
    assert np.linalg.norm(result["mrc_recovered"] - x) > 0.1


@pytest.mark.parametrize("noise", [0.0, 0.4])
def test_rank_one_mixture_remains_a_projection(noise):
    h = np.array([[1, 1j], [2, 2j]])
    x = _payload(19)
    out = combine(h @ x, h[..., None], noise, 19, FS)
    projection = h.conj().T / (10 + noise)
    assert np.all(out["rank"] == 1)
    assert np.allclose(out["lmmse_weights"], projection[..., None])
    assert np.allclose(out["lmmse_recovered"], projection @ h @ x)
    assert not np.allclose(out["lmmse_recovered"], x)
    assert np.allclose(out["lmmse_sinr_db"], 10 * np.log10(5 / (5 + noise)))
    assert all(np.isfinite(a).all() for a in out.values())


def test_one_station_is_the_scalar_lmmse_baseline():
    h = _selective()
    x = _payload(31)
    y = _observe(x, h)
    out = combine(y, h, 0.01, 31, FS)
    for r in range(2):
        alone = combine(y[r : r + 1], h[r : r + 1], 0.01, 31, FS)
        assert np.all(alone["rank"] == 1)
        assert np.allclose(alone["lmmse_weights"][:, 0], out["single_weights"][r])
        assert np.allclose(alone["lmmse_recovered"], out["single_recovered"][r])
        assert np.allclose(alone["lmmse_sinr_db"], out["single_sinr_db"][r])


def test_noise_only_and_unequal_observability():
    h = np.array([[[1, -1], [0, 0]], [[1j, -1j], [0, 0]]])
    rng = np.random.default_rng(310)
    noise = rng.standard_normal((2, 16)) + 1j * rng.standard_normal((2, 16))
    out = combine(noise, h, 2, 15, FS)
    rotated = combine(1j * noise, h, 2, 15, FS)
    dc = np.flatnonzero(out["frequencies_hz"] == 0).item()
    assert out["rank"][dc] == 0 and out["rank"].max() == 1
    for method in ("mrc", "lmmse", "single"):
        recovered = out[method + "_recovered"]
        assert np.any(recovered[..., 0, :])
        assert not np.any(recovered[..., 1, :])
        assert np.allclose(rotated[method + "_recovered"], 1j * recovered)
        valid = out[method + "_sinr_valid"]
        assert not valid[..., dc].any() and not valid[..., 1, :].any()
        assert not out[method + "_sinr_db"][~valid].any()
        assert np.array_equal(rotated[method + "_sinr_db"], out[method + "_sinr_db"])
    dead = combine(noise, np.zeros_like(h), 0, 15, FS)
    for key, value in dead.items():
        if key != "frequencies_hz":
            assert not value.any()


@pytest.mark.parametrize(
    ("noise", "n", "rate"),
    [(-1, 4, FS), (np.nan, 4, FS), (0, 0, FS), (0, True, FS), (0, 4, 0), (0, 4, np.inf)],
)
def test_bad_scalar_rejected(noise, n, rate):
    with pytest.raises(ValueError):
        combine(np.ones((2, 4)), np.ones((2, 2, 1)), noise, n, rate)


def test_reject_truncation_or_invalid_csi():
    taps = _selective()
    with pytest.raises(ValueError, match="full linear-convolution"):
        combine(np.ones((2, 8)), taps, 0.01, 8, FS)
    taps[0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        combine(np.ones((2, 11)), taps, 0.01, 8, FS)
