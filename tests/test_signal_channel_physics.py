"""Independent equations, cost boundaries and identifiability controls."""

from __future__ import annotations

import numpy as np
import pytest

from deeptelecom.signal_channel import (
    ChannelPath,
    LinkChannel,
    MultiBaseStationScene,
    Waveform,
    artifact_from_cir,
    build_training_frames,
    cir_samples_to_cfr,
    free_space_path,
    load_sionna_artifact,
    orthogonal_pilots,
    pathloss_db_to_gain,
    qpsk_waveform,
    save_sionna_artifact,
    separate_and_recover,
    solve_sionna_link,
)


def test_static_fractional_filter_and_continuous_delay_are_distinct():
    link = LinkChannel([ChannelPath(1, delay_seconds=0.5e-6)], 1e6)
    x = np.arange(7) + 1j * np.arange(7)[::-1]
    h = np.array([0.5, 0.5])
    np.testing.assert_allclose(link.propagate(x), np.convolve(h, x))
    np.testing.assert_allclose(link.frequency_response(8), np.fft.fft(h, 8), atol=1e-7)
    f = np.fft.fftfreq(8, 1e-6)
    ideal = link.frequency_response(8, mode="continuous")
    np.testing.assert_allclose(ideal, np.exp(-2j * np.pi * f * 0.5e-6), atol=1e-7)
    assert abs(ideal[4]) == 1 and abs(link.frequency_response(8)[4]) == 0
    folded = LinkChannel([ChannelPath(1), ChannelPath(0.5, delay_samples=10)], 1e6)
    np.testing.assert_allclose(folded.frequency_response(4), [1.5, 0.5, 1.5, 0.5])
    with pytest.raises(ValueError):
        cir_samples_to_cfr([1, 2, 3, 4], sampling_rate_hz=1e6, n_fft=2)


def test_free_space_delay_phase_and_pathloss():
    fs = 2e6
    fc = 3.5e9
    k = 299792458.0
    p = free_space_path([0, 0, 0], [3, 4, 12], sample_rate_hz=fs, carrier_frequency_hz=fc)
    assert p.distance_m == 13 and p.delay_seconds == 13 / k
    expected = (k / (4 * np.pi * 13 * fc)) * np.exp(-2j * np.pi * fc * 13 / k)
    np.testing.assert_allclose(p.gain, expected, rtol=1e-12)
    np.testing.assert_allclose(
        pathloss_db_to_gain([0.0, 20.0, 60.0], phase_rad=np.pi / 2),
        1j * np.array([1.0, 0.1, 0.001]),
    )


def test_doppler_is_at_receive_time_weather_scales_voltage():
    x = np.ones(4)
    link = LinkChannel(
        [ChannelPath(gain=1, delay_samples=1, doppler_hz=1, weather_loss_db=20)], 4.0
    )
    np.testing.assert_allclose(link.apply(x), [0, 0.1j, -0.1, -0.1j, 0.1], atol=1e-7)
    with pytest.raises(ValueError, match="Doppler"):
        link.frequency_response()
    with pytest.raises(ValueError, match="aliased"):
        LinkChannel([ChannelPath(doppler_hz=-2)], 4.0)


@pytest.mark.parametrize(
    "clock,expected", [("emission", [0.5, 2.0, 4.0, 2.5]), ("arrival", [0.5, 2, 3, 2])]
)
def test_changing_path_fractional_delay_clocks(tmp_path, clock, expected):
    # x=[1,1,1], h=[1, 3, 5] (emission) or [1,2,3,4] (arrival).
    h = [[1], [3], [5]] if clock == "emission" else [[1], [2], [3], [4]]
    art = artifact_from_cir(
        h, [0.5], sample_rate_hz=1, tx_id="b", rx_id="r", snapshot_rate_hz=1, gain_clock=clock
    )
    got = load_sionna_artifact(save_sionna_artifact(tmp_path / "t.npz", art))
    np.testing.assert_allclose(got.channel().apply(np.ones(3)), expected)
    with pytest.raises(ValueError, match="time support"):
        got.channel().apply(np.ones(4))


def test_coherent_sum_and_circular_noise_power():
    a = Waveform(np.ones(65536), 4, center_frequency_hz=1e9)
    s = MultiBaseStationScene()
    for t, gain in (("A", 1j), ("B", -1j)):
        s.add_link("r", t, LinkChannel([ChannelPath(gain)], 4))
    tx = dict(A=a, B=a)
    np.testing.assert_array_equal(s.propagate(tx)["r"], 0.0)
    noise = s.propagate(tx, noise_std=0.2, seed=21)["r"]
    np.testing.assert_array_equal(s.propagate(tx, noise_std=0.2, seed=21)["r"], noise)
    assert np.mean(abs(noise) ** 2) == pytest.approx(0.04, rel=0.02)
    assert np.mean(noise.real**2) == pytest.approx(0.02, rel=0.02)
    assert np.mean(noise.imag**2) == pytest.approx(0.02, rel=0.02)
    with pytest.raises(ValueError, match="carrier"):
        s.propagate(dict(A=a, B=Waveform(np.ones(3), 4, center_frequency_hz=2e9)))
    with pytest.raises(ValueError, match="clock"):
        s.propagate(dict(A=Waveform(np.ones(4), 5)))
    with pytest.raises(ValueError, match="stream"):
        s.propagate(dict(B=Waveform(np.ones((4, 3), complex), 4)))


def _encoded(family="scrambled", gain=5e-7, length=128):
    codes = orthogonal_pilots(2, 128, seed=91, family=family)
    payloads = {
        k: qpsk_waveform(length, samples_per_symbol=1, seed=i).as_1d() for i, k in enumerate(codes)
    }
    tx, layout = build_training_frames(payloads, codes, guard_samples=8)
    scene = MultiBaseStationScene()
    truth = {}
    for i, k in enumerate(codes):
        scene.add_link(
            "r",
            k,
            LinkChannel(
                [
                    ChannelPath(gain * (1 + 1j * i), delay_seconds=(i + 0.5) * 1e-6),
                    ChannelPath(0.04 * gain, delay_samples=i + 3),
                ],
                1e6,
            ),
        )
        taps = np.zeros(5, complex)
        taps[i : i + 2] = 0.5 * gain * (1 + 1j * i)
        taps[i + 3] = 0.04 * gain
        truth[k] = taps
    y = scene.propagate(tx)["r"]
    return y, codes, layout, payloads, truth


@pytest.mark.parametrize("gain", [1.0, 5e-7, 1e-11])
@pytest.mark.parametrize("ridge", [0, 1e-8])
def test_delayed_separation_uses_no_payload_or_tx_frames(gain, ridge):
    y, codes, layout, payloads, taps = _encoded(gain=gain)
    kw = dict(layout=layout, max_delay_samples=4, ridge=ridge)
    got = separate_and_recover(y, pilots=codes, **kw)
    # The legacy argument is a deliberately unusable object. Only y, codes and layout are needed.
    other = separate_and_recover(y, object(), codes, **kw)
    np.testing.assert_array_equal(got["payloads"], other["payloads"])
    assert got["pilot_rank"] == 10 and got["payload_rank"] == 2
    assert 1 <= got["pilot_condition"] < 2 and 1 <= got["payload_condition"] < 2
    assert got["pilot_fit_relative_residual"] < 1e-6
    assert got["mean_block_fit_relative_residual"] < 1e-6
    for key, v in payloads.items():
        np.testing.assert_allclose(got["recovered_payloads"][key], v, rtol=0, atol=1e-6)
        np.testing.assert_allclose(got["estimated_taps"][key], taps[key], rtol=0, atol=gain * 1e-6)


def test_shifted_walsh_rank_failure_cannot_be_hidden_by_ridge():
    y, codes, layout, _, _ = _encoded("walsh")
    for family in ("walsh", "scrambled"):
        rows = np.array(list(orthogonal_pilots(2, 128, seed=91, family=family).values()))
        np.testing.assert_allclose(rows @ rows.conj().T, np.eye(2) * 128, atol=1e-12)
    for ridge in (0, 1e-8, 0.1):
        with pytest.raises(ValueError, match="pilot design: rank 6 of 10"):
            separate_and_recover(y, pilots=codes, layout=layout, max_delay_samples=4, ridge=ridge)


def test_absent_stream_truncated_frame_and_guard_are_rejected():
    codes = orthogonal_pilots(2, 16, seed=11)
    payloads = {k: np.arange(3 + i) for i, k in enumerate(codes)}
    tx, layout = build_training_frames(payloads, codes, guard_samples=1)
    a, b = tx.values()
    with pytest.raises(ValueError, match="payload design"):
        separate_and_recover(a, pilots=codes, layout=layout, max_delay_samples=1)
    with pytest.raises(ValueError, match="silent"):
        separate_and_recover(np.zeros_like(a), pilots=codes, layout=layout)
    with pytest.raises(ValueError, match="guard"):
        separate_and_recover(a + b, pilots=codes, layout=layout, max_delay_samples=2)
    with pytest.raises(ValueError, match="truncated"):
        separate_and_recover((a + b)[:-1], pilots=codes, layout=layout)
    good = separate_and_recover(a + b, pilots=codes, layout=layout)
    for k, v in payloads.items():
        np.testing.assert_allclose(good["recovered_payloads"][k], v, atol=1e-6)


def test_signal_v1_link_file_direct_replay_has_absolute_delays_and_frequency_offsets(tmp_path):
    # Manufacture the per-link numerical schema, independently of the platform generator.
    fs = 3.84e6
    f = np.arange(-256, 256) * 7500.0
    tau = np.array([26.737e-9, 29.127e-9])
    raw = np.array([-0.0011 + 0.00061j, 1.12e-5 - 1.16e-4j], np.complex64)
    loss = np.array([1.5, 0.3])
    g = raw.astype(complex) * 10 ** (-loss / 20)
    h = (np.exp(-2j * np.pi * f[:, None] * tau) * g).sum(axis=1)
    path = tmp_path / "rx000_tx000.npz"
    np.savez(
        path,
        tx_id="bs-001",
        rx_id="point-001",
        sample_rate_hz=fs,
        frequencies_hz=f,
        cfr=h,
        path_gains=g,
        path_delays_s=tau,
        pathloss_db=-20 * np.log10(abs(g)),
        weather_loss_db=loss,
        path_gains_raw=raw,
    )
    a = load_sionna_artifact(path)
    assert (a.tx_id, a.rx_id, a.sample_rate_hz) == ("bs-001", "point-001", fs)
    np.testing.assert_array_equal(a.path_gains, g)
    np.testing.assert_array_equal(a.path_delays_s, tau)
    np.testing.assert_array_equal(a.frequencies_hz, f)
    np.testing.assert_allclose(a.cfr, h, rtol=1e-13)
    np.testing.assert_allclose(a.pathloss_db, -20 * np.log10(abs(g)), rtol=1e-13)


@pytest.mark.rt
def test_live_sionna_los_port_and_scene_restoration():
    from importlib.util import find_spec

    # Initialize Mitsuba's CPU variant before Sionna binds its array types.
    if find_spec("sionna") is None:
        pytest.skip("optional Sionna RT runtime not installed")
    from deeptelecom.channels import rt_runtime

    rt = rt_runtime("cpu")
    scene = rt.load_scene()
    scene.frequency = 2.4e9
    array = dict(
        num_rows=1,
        num_cols=2,
        vertical_spacing=0.5,
        horizontal_spacing=0.5,
        pattern="iso",
        polarization="V",
    )
    scene.tx_array = rt.PlanarArray(**array)
    scene.rx_array = rt.PlanarArray(**array)
    for i in range(2):
        scene.add(rt.Transmitter(name=f"bs{i}", position=[0, i * 4, 10]))
        scene.add(rt.Receiver(name=f"rx{i}", position=[30, i * 4, 10]))
    fc = 3.5e9
    kw = dict(
        tx_id="bs1",
        rx_id="rx1",
        sample_rate_hz=20e6,
        carrier_frequency_hz=fc,
        tx_index=1,
        rx_index=1,
        tx_port=1,
        rx_port=1,
        max_depth=0,
        samples_per_src=256,
    )
    for synthetic in (False, True):
        a = solve_sionna_link(scene, synthetic_array=synthetic, **kw)
        assert float(scene.frequency[0]) == 2.4e9
        assert len(a.path_delays_s) == 1
        assert a.path_delays_s.item() == pytest.approx(30 / 299792458.0, rel=2e-6)
        assert abs(a.path_gains.item()) == pytest.approx(
            299792458.0 / (4 * np.pi * 30 * fc), rel=2e-5
        )
        np.testing.assert_allclose(abs(a.cfr), abs(a.path_gains.item()), rtol=1e-12)
    with pytest.raises(IndexError):
        solve_sionna_link(scene, **(kw | dict(tx_port=3)))


# Call patterns and link parameters adapted from DeepTelecom_Partial examples at
# af1c173fb434a759eab0b4e1be703936e9784935 (Apache-2.0). Numeric fixtures only.
# The rotated copy exercises compatibility. It is not a second independent capture.
@pytest.mark.parametrize("mode", ["flat", "multipath", "artifact"])
def test_prototype_demo_call_patterns(tmp_path, mode):
    from scipy.io import savemat

    from deeptelecom.signal_channel import TimeVaryingFlatChannel, cir_to_cfr, load_rfgpt_waveform

    fs = 1e6
    scene = MultiBaseStationScene()
    if mode == "flat":
        pilots = orthogonal_pilots(3, 16, seed=7)
        payloads = {
            key: qpsk_waveform(128, samples_per_symbol=1, seed=i + 11).as_1d()
            for i, key in enumerate(pilots)
        }
        gains = [0.85 + 0.1j, -0.35 + 0.42j, 0.18 - 0.55j]
        for r in ("rx_rooftop", "rx_street"):
            for key, g in zip(pilots, gains, strict=True):
                scene.add_link(r, key, TimeVaryingFlatChannel(np.array([g]), fs))
        D = 0
    else:
        p = tmp_path / "fixture.mat"
        x = qpsk_waveform(128, samples_per_symbol=1, seed=11).as_1d()
        savemat(p, dict(Fs=fs, y=x))
        wave = load_rfgpt_waveform(p, tx_id="bs-001", technology="synthetic")
        payloads = {"bs-001": wave.as_1d(), "bs-002": (x * np.exp(0.73j)).astype(np.complex64)}
        pilots = orthogonal_pilots(2, 32 if mode == "multipath" else 64, seed=17)
        delays = [[2, 5], [1, 4], [3, 6], [2, 7]]
        gains = [
            [0.72 + 0.16j, 0.13 - 0.04j],
            [-0.31 + 0.42j, 0.08 + 0.05j],
            [0.43 - 0.25j, 0.09 + 0.11j],
            [0.26 + 0.30j, -0.07 + 0.08j],
        ]
        losses = [[4.0, 11.0], [6.5, 13.0], [5.0, 12.0], [7.5, 14.0]]
        for k, d in enumerate(delays):
            r = f"point-00{k // 2 + 1}"
            tx = f"bs-00{k % 2 + 1}"
            if mode == "artifact":
                a = pathloss_db_to_gain(losses[k], phase_rad=[0.15 * k, -0.4 + 0.08 * k])
                t = np.array(d) / fs
                art = artifact_from_cir(
                    a, t, sample_rate_hz=fs, tx_id=tx, rx_id=r, pathloss_db=losses[k]
                )
                art.frequencies_hz = np.fft.fftshift(np.fft.fftfreq(256, d=1 / fs))
                art.cfr = cir_to_cfr(a, t, art.frequencies_hz)
                path = save_sionna_artifact(tmp_path / f"{r}__{tx}.npz", art)
                link = load_sionna_artifact(path, tx_id=tx, rx_id=r, sample_rate_hz=fs).channel()
            else:
                paths = [ChannelPath(g, delay_samples=j) for g, j in zip(gains[k], d, strict=True)]
                link = LinkChannel(paths, sample_rate_hz=fs, tx_id=tx, rx_id=r)
            scene.add_link(r, tx, link)
        D = 8
    frames, layout = build_training_frames(payloads, pilots, guard_samples=8)
    y, parts = scene.propagate(frames, noise_std=1e-4, seed=22, return_contributions=True)
    assert len(y) == 2
    for r, rx in y.items():
        assert set(parts[r]) == set(pilots)
        recovered = separate_and_recover(
            rx, frames, pilots, layout=layout, max_delay_samples=D, ridge=1e-6
        )
        for k, v in payloads.items():
            assert np.max(abs(v - recovered["recovered_payloads"][k])) < 5e-3


def test_inconsistent_source_mapping_rejected():
    rows = orthogonal_pilots(2, 8)
    with pytest.raises(ValueError, match="pilot IDs"):
        build_training_frames({"wrong": [1, 2], "ids": [3, 4]}, rows)
