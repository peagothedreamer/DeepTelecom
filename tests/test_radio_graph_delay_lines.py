"""Independent controls on tabulated powers, angle coupling and time-domain filtering."""

import numpy as np
import pytest
from scipy.special import j0
from test_radio_graph import node, transmit

from deeptelecom.experiments import Experiment, compile_graph
from deeptelecom.experiments.radio._profiles import CDL, OFFSETS


@pytest.mark.parametrize(
    "letter,components,k",
    [("A", 23, None), ("B", 23, None), ("C", 24, None), ("D", 14, 13.3), ("E", 15, 22.0)],
)
def test_tdl_profile_and_jakes_covariance(letter, components, k):
    p = dict(profile="TDL-" + letter, speed_m_s=10.0, delay_spread_ns=300.0)
    out = node("channel.tdl", **p)
    delay, power, los = out.profile.data.T
    assert len(delay) == components and los.sum() == int(k is not None)
    assert power.sum() == pytest.approx(1.0)
    rms = np.sqrt(power @ ((delay - power @ delay) ** 2))
    assert rms == pytest.approx(300.0e-9, rel=0.01)
    fd = p["speed_m_s"] * out.cir.spec.fc / 299792458.0
    shifts = np.asarray(out.cir.spec.attrs["doppler_hz"])
    if k is not None:
        assert 10 * np.log10(power[0] / power[1]) == pytest.approx(k)
        assert shifts[0] == pytest.approx(0.7 * fd)
        assert not out.coefficients.data[0, 1:].any() and not out.coefficients.data[1:, 0].any()
        shifts = shifts[1:]
    t = np.linspace(0.0, 0.02, 51)
    cov = np.mean(np.exp(2j * np.pi * t[:, None] * shifts[None, :]), axis=1)
    np.testing.assert_allclose(cov, j0(2 * np.pi * fd * t), atol=1.0e-13)
    still = node("channel.tdl", **(p | {"speed_m_s": 0.0}))
    np.testing.assert_array_equal(still.coefficients.data, out.coefficients.data)
    np.testing.assert_array_equal(still.cir.data, out.cir.data)


@pytest.mark.parametrize("letter", list("ABCDE"))
def test_cdl_per_cluster_angle_and_power_invariants(letter):
    profile = "CDL-" + letter
    out = node("channel.cdl", profile=profile, speed_m_s=24.0, motion_azimuth_deg=90.0)
    rays = out.rays.data
    spread, rows = CDL[profile]
    start = int(letter in "DE")
    assert len(rays) == (len(rows) - start) * 20 + start
    assert rays[:, 10].sum() == start
    power = 10 ** (np.asarray(rows)[:, 1] / 10)
    power /= power.sum()
    offsets = np.sort(np.r_[OFFSETS, -np.asarray(OFFSETS)])
    for i, cluster in enumerate(rows):
        same = rays[rays[:, 8] == i]
        assert len(same) == (1 if i < start else 20)
        assert np.sum(same[:, 0] ** 2 + same[:, 1] ** 2) == pytest.approx(power[i])
        if i >= start:
            for j in range(4):
                np.testing.assert_allclose(
                    np.sort(same[:, 4 + j]), cluster[2 + j] + spread[j] * offsets, atol=1.0e-12
                )
    fd = 24.0 * out.cir.spec.fc / 299792458.0
    np.testing.assert_allclose(
        rays[:, 3],
        fd * np.sin(np.deg2rad(rays[:, 7])) * np.sin(np.deg2rad(rays[:, 5])),
        atol=1.0e-12,
    )
    cross = node("channel.cdl", profile=profile, rx_slant_deg=90.0).rays.data
    if start:
        assert abs(cross[0, 0] + 1j * cross[0, 1]) < 1.0e-14
    np.testing.assert_allclose(
        cross[start:, 0] ** 2 + cross[start:, 1] ** 2,
        cross[start:, 9] * 10 ** (-spread[-1] / 10),
        rtol=1.0e-13,
    )


@pytest.mark.parametrize("model", ["tdl", "cdl"])
def test_3gpp_sample_domain_direct_superposition_and_loss_guard(model):
    _, _, _, wave = transmit(count=2048, cp=0)
    out = node("channel." + model, delay_spread_ns=1200.0, speed_m_s=26.0)
    loss = node("channel.3gpp", los=False).loss
    scaled = node("channel.large_scale", {"cir": out.cir, "loss": loss}).cir
    y = node("channel.apply", {"waveform": wave, "cir": scaled}).waveform
    fs = wave.spec.fs
    t = np.arange(len(wave.data)) / fs
    expected = np.zeros_like(wave.data)
    if model == "tdl":
        delay = out.profile.data[:, 0]
        tones = out.coefficients.spec.attrs["doppler_hz"]
        gains = out.coefficients.data @ np.exp(2j * np.pi * np.outer(tones, t))
    else:
        data = out.rays.data
        delay = data[:, 2]
        gains = (data[:, 0] + 1j * data[:, 1])[:, None] * np.exp(
            2j * np.pi * np.outer(data[:, 3], t)
        )
    for d in np.unique(delay):
        x = np.interp(np.arange(len(t)) - d * fs, np.arange(-1, len(t) + 1), np.pad(wave.data, 1))
        expected += x * gains[delay == d].sum(axis=0)
    expected *= 10 ** (-loss.data[-1] / 20)
    assert np.linalg.norm(y.data - expected) < 1.0e-11 * np.linalg.norm(expected)
    with pytest.raises(ValueError, match="once"):
        node("channel.large_scale", {"cir": scaled, "loss": loss})
    with pytest.raises(ValueError, match="LOS"):
        node("channel.large_scale", {"cir": out.cir, "loss": node("channel.3gpp", los=True).loss})
    with pytest.raises(ValueError, match="Doppler"):
        node("channel." + model, fs=100.0, speed_m_s=12.0)
    with pytest.raises(ValueError, match="budget"):
        compile_graph(Experiment().add("h", "channel." + model, fs=1e9, delay_spread_ns=100000.0))
