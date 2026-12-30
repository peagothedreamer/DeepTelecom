"""Independent numerical controls for the registered RF nodes."""

import json
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.special import ndtr

from deeptelecom.experiments.contracts import Context
from deeptelecom.experiments.radio import definitions

RADIO = {d.kind: d for d in definitions()}


def node(kind, inputs=None, *, seed=43, **params):
    d = RADIO[kind]
    p = d.parameters.model_validate(params)
    inputs = inputs or {}
    arrays = {k: v.data for k, v in inputs.items()}
    specs = {k: v.spec for k, v in inputs.items()}
    assert set(d.inputs) == set(inputs)
    out = d.infer(p, specs)
    ctx = Context(seed, np.random.default_rng(seed), specs, out, lambda: None)
    values = d.compute(p, arrays, ctx)
    assert set(out) == set(values) == set(d.outputs)
    result = {}
    for k, v in values.items():
        s = out[k]
        s.validate()
        assert s.dtype == v.dtype and s.shape == v.shape
        assert all(
            getattr(d.outputs[k], f) == getattr(s, f) for f in ("kind", "axes", "unit", "role")
        )
        result[k] = SimpleNamespace(spec=s, data=v)
    return SimpleNamespace(**result)


def transmit(order=4, count=1024, cp=16, **grid):
    bits = node("bits.source", count=count).bits
    symbols = node("mod.qam", {"bits": bits}, order=order).symbols
    mapped = node("ofdm.grid", {"symbols": symbols}, **grid).grid
    blocks = node("ofdm.modulate", {"grid": mapped}).blocks
    wave = node("ofdm.prefix", {"blocks": blocks}, cp=cp).waveform
    return bits, symbols, mapped, wave


def receive(bits, symbols, wave, order=4):
    grid = node("ofdm.demodulate", {"waveform": wave}).grid
    soft = node("ofdm.extract", {"grid": grid}).symbols
    hard = node("mod.decision", {"symbols": soft}, order=order).bits
    ber = node("metrics.ber", {"reference": bits, "estimate": hard}).metrics
    evm = node("metrics.evm", {"reference": symbols, "estimate": soft}).metrics
    return ber.data, evm.data


def test_default_chain():
    bits, symbols, mapped, wave = transmit()
    assert mapped.spec.shape == (8, 64) and wave.spec.shape == (640,)
    assert wave.spec.fs == 960000.0 and wave.spec.fc == 3500000000.0
    assert mapped.spec.attrs["spacing_hz"] == 15000
    noisy = node("noise.awgn", {"waveform": wave}).waveform
    assert np.array_equal(noisy.data, node("noise.awgn", {"waveform": wave}).waveform.data)
    ber, evm = receive(bits, symbols, noisy)
    np.testing.assert_array_equal(ber, [0, 0, 1024])
    assert evm[0] == pytest.approx(10 ** (-24 / 20), rel=0.08)
    assert evm[1] == pytest.approx(evm[0] ** 2)
    nmse = node("metrics.nmse", {"reference": wave, "estimate": noisy}).metrics
    assert nmse.data[0] == pytest.approx(10 ** (-24 / 10), rel=0.12)


@pytest.mark.parametrize("order", [4, 16, 64, 256])
@pytest.mark.parametrize("cp", [0, 7, 25])
def test_qam_labels_and_fourier_synthesis(order, cp):
    m = order.bit_length() - 1
    bits, symbols, g, wave = transmit(order, count=m * 179, cp=cp, nfft=25, guard=2, null_dc=True)
    assert not g.data[:, [0, 1, 12, 23, 24]].any()
    assert g.spec.attrs["zero_padding"] == 1
    k = np.arange(-12, 13)
    direct = (g.data @ np.exp(2j * np.pi * k[:, None] * np.arange(-cp, 25) / 25)) / 5
    np.testing.assert_allclose(wave.data, direct.ravel(), atol=2e-14)
    ber, evm = receive(bits, symbols, wave, order)
    assert ber[0] == 0 and evm[0] < 1e-14
    labels = np.arange(order, dtype=np.uint8)[:, None]
    b = np.unpackbits(labels, axis=1)[:, -m:].ravel()
    exact = node("bits.source", count=order * m).bits
    exact.data = b
    constellation = node("mod.qam", {"bits": exact}, order=order).symbols
    z = constellation.data
    assert np.mean(abs(z) ** 2) == pytest.approx(1.0)
    distance = abs(z[:, None] - z)
    near = np.isclose(distance, distance[distance > 0].min())
    hamming = np.sum(b.reshape(order, 1, m) != b.reshape(1, order, m), axis=2)
    assert np.all(hamming[near] == 1)
    np.testing.assert_array_equal(
        node("mod.decision", {"symbols": constellation}, order=order).bits.data, b
    )


def test_theoretical_qpsk_awgn():
    bits, symbols, g, wave = transmit(count=131072, cp=0)
    noisy = node("noise.awgn", {"waveform": wave}, snr_db=3.0).waveform
    ber, evm = receive(bits, symbols, noisy)
    p = ndtr(-np.sqrt(10**0.3))
    assert abs(ber[0] - p) < 4 * np.sqrt(p * (1 - p) / bits.data.size)
    assert evm[0] == pytest.approx(10 ** (-3 / 20), rel=0.012)


def test_invalid_layouts():
    with pytest.raises(ValueError, match="divisible"):
        transmit(order=16, count=1023)
    with pytest.raises(ValueError, match="active"):
        transmit(guard=32)
    with pytest.raises(ValueError, match="prefix"):
        transmit(cp=65)
    bits, symbols, g, wave = transmit()
    with pytest.raises(ValueError, match="order"):
        node("mod.decision", {"symbols": symbols}, order=16)
    with pytest.raises(ValueError, match="exceed"):
        node("ofdm.demodulate", {"waveform": wave}, start=1)
    with pytest.raises(ValueError, match="shape"):
        node("metrics.ber", {"reference": bits, "estimate": node("bits.source", count=128).bits})
    assert len(RADIO) == len(definitions())
    json.dumps([d.describe() for d in definitions()], allow_nan=False)


def preamble(**params):
    bits, symbols, grid, _ = transmit(guard=3, null_dc=True, **params)
    training = node("ofdm.pilots", {"grid": grid})
    blocks = node("ofdm.modulate", {"grid": training.grid}).blocks
    wave = node("ofdm.prefix", {"blocks": blocks}).waveform
    return bits, symbols, training.pilots, wave


def test_path_physics_over_chunk_and_ofdm_boundaries():
    _, _, g, wave = transmit(count=160000, fs=1e6)
    paths = [
        {"delay_s": 0.25e-6, "doppler_hz": 1500.0},
        {"delay_s": 11e-6, "gain_real": -0.4, "gain_imag": 0.2, "doppler_hz": -270.0},
    ]
    h = node("channel.taps", fs=1e6, paths=paths).cir
    y = node("channel.apply", {"waveform": wave, "cir": h}, tail_samples=16).waveform
    z = np.pad(wave.data, (0, 16))
    t = np.arange(z.size) / 1e6
    ref = (0.75 * z + 0.25 * np.roll(z, 1)) * np.exp(2j * np.pi * t * 1500) + (
        -0.4 + 0.2j
    ) * np.roll(z, 11) * np.exp(-2j * np.pi * t * 270)
    np.testing.assert_allclose(y.data, ref, atol=2e-12, rtol=0)
    assert "doppler_hz" not in y.spec.attrs and "paths" not in y.spec.attrs
    with pytest.raises(ValueError, match="static"):
        node("channel.cfr", {"cir": h})
    with pytest.raises(ValueError, match="fs"):
        node("channel.apply", {"waveform": wave, "cir": node("channel.taps").cir})
    with pytest.raises(ValueError, match="Aliased"):
        node("waveform.doppler", {"waveform": wave}, shift_hz=5e5)


def test_no_cp_isi_and_ici_are_retained():
    # Independent two-block example. The last sample of the first symbol moves into the next.
    _, _, g, wave = transmit(cp=0, count=256, nfft=64, fs=1.0e6)
    delayed = node("waveform.delay", {"waveform": wave}, delay_s=1.0e-6, tail_samples=1).waveform
    grid = node("ofdm.demodulate", {"waveform": delayed}).grid.data
    cyclic = g.data * np.exp(-2j * np.pi * np.arange(-32, 32) / 64)
    np.testing.assert_allclose(
        grid[1] - cyclic[1], (wave.data[63] - wave.data[127]) / 8, atol=2e-15
    )
    assert np.max(abs(grid - cyclic)) > 0.05
    # A half-bin offset leaks energy across every subcarrier; a per-tone product cannot.
    wave.data.fill(1.0)
    shifted = node("waveform.doppler", {"waveform": wave}, shift_hz=1.0e6 / 128).waveform
    z = node("ofdm.demodulate", {"waveform": shifted}).grid.data
    assert (abs(z) > 0.01).all()
    np.testing.assert_allclose(abs(z[:, 32]), 1 / (8 * np.sin(np.pi / 128)), atol=1e-13)
    np.testing.assert_allclose((abs(z) ** 2).sum(axis=1), 64.0)


def test_sinc_kernel_common_delay_and_doppler():
    _, _, _, wave = transmit(fs=1.0e6)
    wave.data[:] = 0
    wave.data[0] = 1
    delay = node(
        "waveform.delay", {"waveform": wave}, delay_s=2.5e-6, kernel="sinc", half_width=9
    ).waveform
    raw = np.sinc(np.arange(-9, 10) - 0.5) * np.kaiser(19, 8.6)
    np.testing.assert_allclose(delay.data[2:21], raw / raw.sum())
    assert delay.spec.attrs["filter_delay_samples"] == 9
    assert np.sum(delay.data) == pytest.approx(1)


def test_separate_static_reference_and_pilot_estimator():
    _, ref, pilots, wave = preamble(fs=1.0e6)
    paths = [{}, {"gain_real": 0.35, "gain_imag": -0.2, "delay_s": 3.75e-6}]
    h = node("channel.taps", fs=1.0e6, paths=paths).cir
    measured = node("channel.apply", {"waveform": wave, "cir": h}).waveform
    grid = node("ofdm.demodulate", {"waveform": measured}).grid
    ls = node("ofdm.estimate", {"grid": grid, "pilots": pilots}).cfr
    exact = node("channel.cfr", {"cir": h}).cfr
    k = np.arange(-32, 32)
    ref_h = 1 + (0.35 - 0.2j) * (
        0.25 * np.exp(-2j * np.pi * 3 * k / 64) + 0.75 * np.exp(-2j * np.pi * 4 * k / 64)
    )
    np.testing.assert_allclose(exact.data, ref_h, atol=1e-15)
    assert ls.spec.role == "prediction" and exact.spec.role == "ground_truth"
    nmse = node("metrics.cfr", {"reference": exact, "estimate": ls}).metrics
    assert nmse.data[0] < 1e-29 and nmse.data[1] == 57
    eq = node("ofdm.equalize", {"grid": grid, "cfr": ls}).grid
    est = node("ofdm.extract", {"grid": eq}).symbols
    np.testing.assert_allclose(est.data, ref.data, atol=2e-15)
    with pytest.raises(ValueError, match="estimated channel"):
        node("ofdm.equalize", {"grid": grid, "cfr": exact})
    # Arbitrary changes to the unknown payload cannot change the LS estimate.
    grid.data[len(pilots.data) :] = 12.0 + 17j
    np.testing.assert_array_equal(
        node("ofdm.estimate", {"grid": grid, "pilots": pilots}).cfr.data, ls.data
    )


def test_repeated_pilot_acquisition_recovers_only_observed_timing():
    _, _, pilots, wave = preamble(fs=1.0e6)
    delayed = node("waveform.delay", {"waveform": wave}, delay_s=7e-6, tail_samples=24).waveform
    shifted = node("waveform.doppler", {"waveform": delayed}, shift_hz=-1024.0).waveform
    restored = node("ofdm.sync", {"waveform": shifted, "pilots": pilots}, search=24)
    np.testing.assert_allclose(restored.metrics.data[:2], [7, -1024], atol=1e-12)
    np.testing.assert_allclose(
        restored.waveform.data, wave.data * np.exp(-2j * np.pi * 7 * 1024 / 1e6), atol=1e-14
    )
    shifted.data[:] = 0
    with pytest.raises(ValueError, match="reliable timing"):
        node("ofdm.sync", {"waveform": shifted, "pilots": pilots})


def test_registered_ofdm_example_is_replayable(tmp_path):
    from pathlib import Path

    from deeptelecom.experiments import Project, query, run, verify

    doc = Path(__file__).resolve().parents[1] / "examples" / "radio_ofdm.json"
    e = Project.load(doc.read_bytes()).experiment()
    result = run(e, tmp_path, force=True)
    folder = tmp_path / "runs" / result["runId"]
    assert verify(folder, result["sha256"])["integrity"] == "PASS"
    assert query(folder, "ber", "metrics")["values"] == [0.0, 0.0, 4096.0]
    assert query(folder, "evm", "metrics")["values"][0] < 0.15
    assert result["outputs"]["ls"]["cfr"]["role"] == "prediction"
    # A hidden reference must not enter the receiver even if type and shape agree.
    e.add("truth", "channel.cfr").connect("paths.cir", "truth.cir")
    next(edge for edge in e.edges if edge.target == "eq.cfr").source = "truth.cfr"
    with pytest.raises(ValueError, match="access denied"):
        run(e, tmp_path)


def test_monostatic_round_trip_continuous_delay_and_power():
    c = 299792458.0
    fs, fc = 8.0e6, 5.0e9
    _, _, _, wave = transmit(count=1280, fs=fs, fc=fc)
    wave.data.fill(1.0)
    r0 = 3 * c / (2 * fs)
    known = node("radar.targets", targets=[{"range_m": r0, "rcs_m2": 1.9}]).targets
    idle = node("radar.targets", targets=[]).targets
    echo = node("radar.echo", {"waveform": wave, "targets": known}).waveform
    blank = node("radar.echo", {"waveform": wave, "targets": idle}).waveform
    assert echo.spec == blank.spec and not blank.data.any()
    np.testing.assert_allclose(echo.data[:3], 0.0, atol=1.0e-19)
    g = (c / fc) ** 2 * 1.9 / ((4 * np.pi) ** 3 * r0**4)
    np.testing.assert_allclose(abs(echo.data[3:]) ** 2, g, rtol=1.0e-13, atol=0)
    np.testing.assert_allclose(
        echo.data[3:], np.sqrt(g) * np.exp(-4j * np.pi * r0 * fc / c), rtol=1.0e-10, atol=0
    )
    v = 123.0
    moving = node("radar.targets", targets=[{"range_m": r0, "velocity_m_s": v}]).targets
    z = node("radar.echo", {"waveform": wave, "targets": moving}).waveform.data
    phase = np.unwrap(np.angle(z[6:]))
    fd = (phase[-1] - phase[0]) * fs / (2 * np.pi * (phase.size - 1))
    assert fd == pytest.approx(-2 * fc * v / (c + v), rel=1.0e-9)
    assert abs(z[-1]) < abs(z[6])


def test_range_doppler_periodogram_and_cfar_ring():
    _, _, grid, wave = transmit(count=2 * 31 * 32, nfft=31, cp=8, fs=3.1e6)
    obs = node("ofdm.demodulate", {"waveform": wave}).grid
    m = np.arange(32)[:, None]
    k = np.arange(-15, 16)
    obs.data[:] = grid.data * np.exp(2j * np.pi * (m * 3 / 32 - k * 6 / 31))
    cube = node(
        "radar.range_doppler", {"transmitted": grid, "observed": obs}, range_fft=62, doppler_fft=64
    ).cube
    assert np.unravel_index(abs(cube.data).argmax(), cube.data.shape) == (38, 12)
    assert cube.data[38, 12] == pytest.approx(1.0)
    assert not cube.spec.attrs["uncorrelated_noise_bins"]
    # Compare against an independently masked rectangular ring.
    rng = np.random.default_rng(312)
    cube.data[:] = rng.standard_normal(cube.data.shape) + 1j * rng.standard_normal(cube.data.shape)
    det = node(
        "radar.cfar",
        {"cube": cube},
        training_range=4,
        training_doppler=3,
        guard_range=2,
        guard_doppler=1,
        pfa=0.04,
    )
    i, j = np.indices(cube.data.shape)
    tested = 0
    for a, b in [(4, 6), (21, 33), (59, 55)]:
        keep = ((abs(i - a) <= 4) & (abs(j - b) <= 6)) & ((abs(i - a) > 1) | (abs(j - b) > 2))
        n = int(np.sum(keep))
        truth = np.mean(abs(cube.data[keep]) ** 2) * n * (0.04 ** (-1 / n) - 1)
        assert det.threshold.data[a, b] == pytest.approx(truth, rel=2.0e-12)
        assert det.mask.data[a, b] == (abs(cube.data[a, b]) ** 2 > truth)
        tested += 1
    assert tested == 3 and det.metrics.data[2] == (64 - 8) * (62 - 12)
    assert not det.mask.data[:4].any() and not det.mask.data[:, :6].any()
    with pytest.raises(ValueError, match="valid cell"):
        node("radar.cfar", {"cube": cube}, training_range=33)


def test_blind_cfar_iid_noise_and_overflow():
    _, _, g, wave = transmit(count=2 * 256 * 512, nfft=512, cp=20)
    rx = node("ofdm.demodulate", {"waveform": wave}).grid
    rng = np.random.default_rng(492)
    rx.data[:] = rng.standard_normal(g.data.shape) + 1j * rng.standard_normal(g.data.shape)
    cube = node("radar.range_doppler", {"transmitted": g, "observed": rx}).cube
    assert cube.spec.attrs["uncorrelated_noise_bins"]
    pfa = 0.02
    det = node("radar.cfar", {"cube": cube}, pfa=pfa)
    empirical, _, n = det.metrics.data
    assert abs(empirical - pfa) < 5 * np.sqrt(pfa * (1.0 - pfa) / n)
    with pytest.raises(ValueError, match="capacity"):
        node("radar.estimate", {"cube": cube, "mask": det.mask}, capacity=1)


@pytest.mark.parametrize(
    ("td", "tr", "gd", "gr"), [(1, 1, 0, 0), (3, 2, 1, 3), (9, 4, 2, 1), (1, 8, 1, 6)]
)
def test_cfar_weak_cells_survive_dominant_returns(td, tr, gd, gr):
    _, _, grid, wave = transmit(count=2 * 31 * 23, nfft=31, cp=5)
    observed = node("ofdm.demodulate", {"waveform": wave}).grid
    cube = node("radar.range_doppler", {"transmitted": grid, "observed": observed}).cube
    # A strong excluded cell must not erase a weak, positive training background.
    i, j = np.indices(cube.data.shape)
    cube.data[:] = (1 + (i * 3 + j * 7) % 5) * 1e-19
    cube.data[0, 0] = 2
    cube.data[11, 15] = 1j
    cube.data[12, 16] = 1e-17j
    pfa = 2e-4
    result = node(
        "radar.cfar",
        {"cube": cube},
        training_range=tr,
        training_doppler=td,
        guard_doppler=gd,
        guard_range=gr,
        pfa=pfa,
    )
    d, r = td + gd, tr + gr
    power = abs(cube.data) ** 2
    expected = np.zeros_like(power)
    for y in range(d, power.shape[0] - d):
        for x in range(r, power.shape[1] - r):
            keep = (abs(i - y) <= d) & (abs(j - x) <= r) & ((abs(i - y) > gd) | (abs(j - x) > gr))
            expected[y, x] = power[keep].sum() * np.expm1(-np.log(pfa) / keep.sum())
    np.testing.assert_allclose(result.threshold.data, expected, atol=0, rtol=1e-12)
    assert np.array_equal(result.mask.data, (power > expected) & (expected > 0))


def test_blind_detection_then_bipartite_assignment():
    # Adversarial ordering: a greedy closest match for target 0 loses the second pair.
    targets = node("radar.targets", targets=[{"range_m": 10.0}, {"range_m": 11.0}]).targets
    _, _, grid, wave = transmit(count=2048)
    obs = node("ofdm.demodulate", {"waveform": wave}).grid
    cube = node("radar.range_doppler", {"transmitted": grid, "observed": obs}).cube
    mask = node("radar.cfar", {"cube": cube}).mask
    peaks = node("radar.estimate", {"cube": cube, "mask": mask}).detections
    peaks.data[:] = 0.0
    peaks.data[:3] = [[1, 10.2, 0, 1.0], [1, 9.3, 0, 2.0], [1, 48.0, 0, 1.0]]
    score = node("radar.match", {"targets": targets, "detections": peaks}, range_gate_m=1.0).metrics
    np.testing.assert_allclose(score.data, [2, 1, 0, 0.7**2 + 0.8**2, 0], atol=1.0e-14)
    false = node(
        "radar.match", {"targets": node("radar.targets", targets=[]).targets, "detections": peaks}
    ).metrics
    np.testing.assert_array_equal(false.data, [0, 3, 0, 0, 0])


def test_radar_example_audits_only_simulation_and_evaluation_truth_reads(tmp_path):
    from pathlib import Path

    from deeptelecom.experiments import Project, query, run, verify

    doc = Path(__file__).resolve().parents[1] / "examples" / "radio_radar.json"
    e = Project.load(doc.read_bytes()).experiment()
    result = run(e, tmp_path, force=True)
    folder = tmp_path / "runs" / result["runId"]
    verify(folder, result["sha256"])
    score = query(folder, "match", "metrics")["values"]
    assert score[:3] == [2.0, 0.0, 0.0] and score[3] < 0.1 and score[4] < 0.1
    m = json.loads((folder / "run.json").read_text("utf-8"))
    assert {r["node"] for r in m["access"] if r["role"] == "ground_truth"} == {"echo", "match"}
    e.node("truth").params["targets"] = []
    noise = run(e, tmp_path)
    assert query(tmp_path / "runs" / noise["runId"], "match", "metrics")["values"][0] == 0.0
    assert (
        result["outputs"]["echo"]["waveform"]["attrs"]
        == noise["outputs"]["echo"]["waveform"]["attrs"]
    )


def test_identifiable_spread_frame_and_receiver_has_no_transmitted_samples():
    from deeptelecom.experiments.radio.contracts import spec
    from deeptelecom.experiments.radio.rt import MATRIX

    _, _, _, a = transmit(count=128)
    _, _, _, b = transmit(order=16, count=256)
    tx = {"waveform1": a, "waveform2": b}
    with pytest.raises(ValueError, match="power-of-two"):
        node("signal.spread", tx, chips=31)
    with pytest.raises(ValueError, match="unidentifiable"):
        node("signal.spread", tx, chips=16, guard=16)
    spread = node("signal.spread", tx, chips=16, guard=2)
    assert spread.pilots.spec.role == "prior"
    matrix = np.zeros((2, 1, 2, 1, 3), complex)
    matrix[0, 0, 0, 0] = [0.6, 0.1j, -0.3]
    matrix[0, 0, 1, 0] = [0.4, -0.8j, 0.0]
    matrix[1, 0, 0, 0] = [-0.3, 0.0, 0.9j]
    matrix[1, 0, 1, 0] = [1.2, 0.0, 0.2]

    def mix(h):
        data = SimpleNamespace(
            data=h,
            spec=spec(
                MATRIX,
                h.shape,
                source=a.spec,
                attrs={"carrier_phase": "included", "lag_time_s": 1 / a.spec.fs},
            ),
        )
        return node(
            "signal.mix",
            {"matrix": data, "waveform1": spread.waveform1, "waveform2": spread.waveform2},
        )

    with pytest.raises(ValueError, match="guard"):
        mix(np.pad(matrix, [(0, 0)] * 4 + [(0, 1)]))
    received = mix(matrix)
    for i, y in enumerate([received.waveform1, received.waveform2]):
        reference = sum(
            np.convolve(matrix[i, 0, j, 0], v.data)
            for j, v in enumerate([spread.waveform1, spread.waveform2])
        )
        np.testing.assert_allclose(y.data, reference[: len(y.data)], atol=1.0e-13)
        assert y.spec.attrs == {"guard": 2, "chips": 16}
        out = node("signal.recover", {"waveform": y, "pilots": spread.pilots})
        assert out.metrics.data[:2].tolist() == [6.0, 2.0]
        np.testing.assert_allclose(out.taps.data, matrix[i, 0, :, 0], atol=1.0e-7)
        np.testing.assert_allclose(out.waveform1.data, a.data, atol=3.0e-7)
        np.testing.assert_allclose(out.waveform2.data, b.data, atol=3.0e-7)
        assert out.waveform2.spec.attrs == b.spec.attrs


def test_lte_and_rt_fail_explicitly_on_missing_backend_or_invalid_config(monkeypatch):
    from deeptelecom.experiments.radio import matlab, rt

    monkeypatch.setenv("DEEPTELECOM_MATLAB", "no-such-matlab-000000")
    with pytest.raises(FileNotFoundError, match="MATLAB"):
        RADIO["matlab.lte"].preflight(matlab.LTE())
    schema = rt.RT()
    config = schema.config.model_copy(deep=True)
    config.solver.device = "gpu"
    with pytest.raises(ValueError, match="CPU"):
        RADIO["channel.sionna"].infer(rt.RT(config=config), {})
    config.solver.device = "cpu"
    config.receivers[0].velocity_m_s = [0.0, 1.0, 0.0]
    with pytest.raises(ValueError, match="motion"):
        RADIO["channel.sionna"].infer(rt.RT(config=config), {})
    with pytest.raises(ValueError, match="delay limit"):
        RADIO["channel.sionna"].infer(rt.RT(kernel="sinc", delay_limit=4), {})


@pytest.mark.rt
def test_real_sionna_rt_friis_absolute_phase_and_once_only_weather():
    from importlib.util import find_spec

    if find_spec("sionna") is None or find_spec("drjit") is None:
        pytest.skip("Sionna RT optional dependency unavailable")
    from deeptelecom.experiments.radio import rt
    from deeptelecom.weather import WeatherConfig, path_attenuation_db

    d = RADIO["channel.sionna"]
    p = rt.RT(kernel="sinc", half_width=6, delay_limit=16)
    cfg = p.config
    cfg.weather = WeatherConfig(enabled=True, rain_rate_mm_h=30, liquid_water_density_g_m3=0.2)
    cfg.radio.frequency_hz = 28e9
    d.preflight(p)
    solved = node("channel.sionna", **p.model_dump())
    dist = np.sqrt(8**2 + 0.5**2 + (4 * (1 - np.eye(2))) ** 2)
    f = cfg.radio.frequency_hz
    c = 299792458.0
    loss = path_attenuation_db(f, dist, cfg.weather).total
    np.testing.assert_allclose(solved.paths.data[:, :, 0, 1], dist / c, atol=1e-14)
    np.testing.assert_allclose(solved.paths.data[:, :, 0, 2], loss, rtol=1e-6)
    h = c / (4 * np.pi * f * dist) * np.exp(-2j * np.pi * f * dist / c) * 10 ** (-loss / 20)
    center = solved.cfr.data[:, 0, :, 0, 8]
    np.testing.assert_allclose(center, h, rtol=2e-5)
    np.testing.assert_allclose(solved.matrix.data[:, 0, :, 0].sum(-1), center, rtol=1e-12)
    link = node("channel.link", {"matrix": solved.matrix}, rx=1, tx=0).cir
    np.testing.assert_allclose(link.data.sum(), center[1, 0], rtol=1e-12)
    assert link.spec.attrs["weather_applied"]
    with pytest.raises(ValueError, match="antenna port"):
        node("channel.link", {"matrix": solved.matrix}, rx=1, tx_port=1)
