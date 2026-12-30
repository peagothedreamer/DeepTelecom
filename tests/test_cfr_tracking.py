"""Receiver-clock, physical diagonal and information-flow controls in native graphs."""

from dataclasses import replace

import numpy as np
import pytest
from test_radio_graph import node, transmit

from deeptelecom.experiments import (
    Experiment,
    Project,
    Workspace,
    compile_graph,
    execute,
    preflight,
    run,
    verify,
)
from deeptelecom.experiments.contracts import Context
from deeptelecom.experiments.storage import manifest_at, read_array

FS = 1_000_000.0
PATHS = [
    {"gain_real": 0.65, "gain_imag": -0.21, "delay_s": 0.25e-6, "doppler_hz": -4200.0},
    {"gain_real": -0.31, "gain_imag": 0.52, "delay_s": 3.5e-6, "doppler_hz": 8700.0},
]


def _link(*, sync=False, interval=2, n=29, cp=8, paths=PATHS):
    e = Experiment(seed=177)
    # Seven data rows. Leave the last three payload positions unoccupied.
    e.add("b", "bits.source", count=2 * (7 * (n - 5) - 3)).add("q", "mod.qam")
    e.add("map", "ofdm.grid", nfft=n, guard=2, null_dc=True, fs=FS)
    e.add("training", "ofdm.pilots", count=2, interval=interval)
    e.add("i", "ofdm.modulate").add("p", "ofdm.prefix", cp=cp)
    e.add("h", "channel.taps", fs=FS, paths=paths).add("rx", "channel.apply", tail_samples=12)
    e.add("fft", "ofdm.demodulate")
    for edge in (
        "b.bits q.bits",
        "q.symbols map.symbols",
        "map.grid training.grid",
        "training.grid i.grid",
        "i.blocks p.blocks",
        "p.waveform rx.waveform",
        "h.cir rx.cir",
    ):
        e.connect(*edge.split())
    if sync:
        e.add("cfo", "waveform.doppler", shift_hz=-1572.5).connect("rx.waveform", "cfo.waveform")
        e.add("sync", "ofdm.sync", search=12, advance=2)
        e.connect("training.pilots", "sync.pilots").connect("cfo.waveform", "sync.waveform")
        e.connect("sync.waveform", "fft.waveform")
        e.add("est", "ofdm.estimate").add("ref", "channel.cfr", nfft=n)
        e.add("score", "metrics.cfr_sync").connect("sync.metrics", "score.timing")
    else:
        e.connect("rx.waveform", "fft.waveform")
        e.add("est", "ofdm.track").add("ref", "channel.cfr_track").connect("fft.grid", "ref.grid")
        e.add("score", "metrics.cfr_track")
    e.connect("fft.grid", "est.grid").connect("training.pilots", "est.pilots")
    e.connect("h.cir", "ref.cir").connect("est.cfr", "score.estimate")
    e.connect("ref.cfr", "score.reference")
    e.clocks.sample = 1 / FS
    e.clocks.symbol = (n + cp) / FS
    return e


def _execute(e, tmp_path):
    ws = Workspace(tmp_path)
    p = Project(experiments=[e])
    check = preflight.request(ws, {"project": p.model_dump(mode="json")})
    assert check["status"] == "ready", check
    assert preflight.verify(ws, check["checkId"], check["sha256"]) == check
    plan = ws.prepare(p, e.id)
    assert plan.estimates == check["estimates"]
    result = execute(plan, tmp_path, force=True)
    root = tmp_path / "runs" / result["runId"]
    assert verify(root, result["sha256"])["integrity"] == "PASS"
    m = manifest_at(root, result["sha256"])

    def value(k, port="cfr"):
        return read_array(root, m["outputs"][k][port], materialize=True)

    return m, value


@pytest.mark.parametrize("n,shift", [(29, -1572.5), (32, 3000.0)])
def test_clocked_sync_window_phase_and_active_bins(tmp_path, n, shift):
    gain = 0.75 - 0.31j
    e = _link(
        sync=True, n=n, paths=[{"delay_s": 7e-6, "gain_real": gain.real, "gain_imag": gain.imag}]
    )
    e.node("cfo").params["shift_hz"] = shift
    m, value = _execute(e, tmp_path)
    sync, score = (m["outputs"][k]["metrics"] for k in ("sync", "score"))
    for key in ("fs", "fc", "frame", "t0", "time_reference"):
        assert sync[key] == score[key]
    assert score["fs"] == FS
    np.testing.assert_allclose(value("sync", "metrics")[:2], [5, shift], atol=1e-10, rtol=0)
    active = np.arange(2, n - 2)
    active = active[active != n // 2]
    expected = gain * np.exp(2j * np.pi * (5 * shift / FS - (active - n // 2) * 2 / n))
    np.testing.assert_allclose(value("est")[active], expected, atol=2e-14, rtol=0)
    nmse, count = value("score", "metrics")
    assert nmse < 1e-26 and count == len(active)
    step = next(s for s in compile_graph(e).steps if s.node.id == "score")
    for bad in (dict(fs=None), dict(fc=None), dict(t0=0.5), dict(shape=(2,))):
        timing = replace(step.inputs["timing"], **bad)
        with pytest.raises(ValueError, match="timing metrics|time origin"):
            step.definition.infer(step.params, step.inputs | {"timing": timing})


@pytest.mark.parametrize("interval", [0, 2])
def test_static_track_exact_sinc_fir_and_no_truth_access(tmp_path, interval):
    e = _link(interval=interval, cp=12, paths=[{"delay_s": 3.5e-6, "gain_imag": 0.6}])
    e.node("h").params.update(kernel="sinc", half_width=4)
    e.add("static", "channel.cfr", nfft=29).connect("h.cir", "static.cir")
    m, value = _execute(e, tmp_path)
    truth = value("ref")
    np.testing.assert_allclose(truth, np.broadcast_to(value("static"), truth.shape), atol=1e-15)
    assert m["outputs"]["ref"]["cfr"]["attrs"]["filter_delay_samples"] == 4
    nmse, tones, rows = value("score", "metrics")
    assert nmse < 1e-27 and (tones, rows) == (24, 7)
    assert {r["node"] for r in m["access"] if r["role"] == "ground_truth"} == {
        "rx",
        "ref",
        "static",
        "score",
    }
    assert set(m["nodes"]["est"]["sources"].values()) == {"fft.grid", "training.pilots"}
    a = m["outputs"]["est"]["cfr"]["attrs"]
    assert not {"doppler_hz", "filter_delay_samples", "paths"} & set(a)
    # A tracked truth tensor has identical shape and axes. It is still inaccessible.
    e.add("eq", "ofdm.equalize_track").connect("fft.grid", "eq.grid").connect("ref.cfr", "eq.cfr")
    with pytest.raises(ValueError, match="access denied"):
        compile_graph(e)


@pytest.mark.parametrize("data_only", [True, False])
def test_receive_time_multipath_and_energy_ratio(tmp_path, data_only):
    e = _link()
    if not data_only:
        e.node("score").params["data_only"] = False
    m, value = _execute(e, tmp_path)
    truth, pred = value("ref"), value("est")
    assert truth.shape == pred.shape == (12, 29)
    times = (37 * np.arange(12)[:, None] + 8 + np.arange(29)) / FS
    k = np.arange(-14, 15)
    expected = np.zeros_like(truth)
    for path in PATHS:
        d = path["delay_s"] * FS
        q = np.floor(d)
        z = np.exp(-2j * np.pi * k / 29)
        response = (path["gain_real"] + 1j * path["gain_imag"]) * z**q * (1 - (d - q) + (d - q) * z)
        avg = np.exp(2j * np.pi * path["doppler_hz"] * times).mean(axis=1)
        expected += avg[:, None] * response
    np.testing.assert_allclose(truth, expected, atol=1e-14, rtol=0)
    active = np.r_[2:14, 15:27]
    assert np.count_nonzero(pred[:, [0, 1, 14, 27, 28]]) == 0
    rows = [2, 3, 5, 6, 8, 9, 11] if data_only else np.arange(12)
    select = np.ix_(rows, active)
    target = expected[select]
    nmse = np.sum(abs(pred[select] - target) ** 2) / np.sum(abs(target) ** 2)
    assert nmse > 0
    np.testing.assert_allclose(value("score", "metrics"), [nmse, 24, len(rows)], rtol=1e-14)
    again = run(e, tmp_path)
    assert {"est", "ref", "score"} <= set(again["cached"])
    assert again["outputs"]["score"] == m["outputs"]["score"]
    e.node("h").params["paths"][0]["doppler_hz"] += 128.0
    assert not ({"est", "ref", "score"} & set(run(e, tmp_path)["cached"]))


@pytest.mark.parametrize("n", [5, 6])
def test_diagonal_from_each_single_tone_and_actual_ici(n):
    # A CP of N also covers the endpoint lag N. Probe every column of the physical operator.
    _, _, g, _ = transmit(count=6 * n, nfft=n, cp=n, fs=FS)
    h = node(
        "channel.taps",
        fs=FS,
        paths=[
            PATHS[0],
            {"gain_real": -0.3, "gain_imag": 0.2, "delay_s": n / FS, "doppler_hz": 31000.0},
        ],
    ).cir
    for tone in range(n):
        g.data.fill(0)
        g.data[:, tone] = 1
        blocks = node("ofdm.modulate", {"grid": g}).blocks
        tx = node("ofdm.prefix", {"blocks": blocks}, cp=n).waveform
        rx = node("channel.apply", {"waveform": tx, "cir": h}).waveform
        observed = node("ofdm.demodulate", {"waveform": rx}).grid
        ref = node("channel.cfr_track", {"cir": h, "grid": observed}).cfr
        np.testing.assert_allclose(observed.data[:, tone], ref.data[:, tone], atol=3e-15, rtol=0)
        assert np.max(abs(np.delete(observed.data, tone, axis=1))) > 1e-3
        # No sample from any past or future row can change the diagonal.
        observed.data.fill(0)
        repeat = node("channel.cfr_track", {"cir": h, "grid": observed}).cfr
        np.testing.assert_array_equal(ref.data, repeat.data)


@pytest.mark.parametrize(
    "which,change,reason",
    [
        ("p", {"cp": 3}, "prefix"),
        ("fft", {"start": 1}, "start=0"),
        ("h", {"fs": FS + 10}, "fs"),
        ("h", {"fc": 2.4e9}, "fc"),
    ],
)
def test_blocked_preflight_is_also_blocked_by_compiler(tmp_path, which, change, reason):
    e = _link()
    if which == "p":
        e.clocks.symbol = (29 + change["cp"]) / FS
    e.node(which).params.update(change)
    p = Project(experiments=[e])
    check = preflight.request(Workspace(tmp_path), {"project": p.model_dump(mode="json")})
    assert check["status"] == "blocked" and reason in check["reason"]
    with pytest.raises(ValueError, match=reason):
        compile_graph(e)


def test_unsuitable_reference_or_layout_fails_explicitly():
    e = _link()
    e.add("static", "channel.cfr", nfft=29).connect("h.cir", "static.cir")
    with pytest.raises(ValueError, match="time-varying"):
        compile_graph(e)
    e = _link(sync=True, paths=[{}])
    e.add("bad", "channel.cfr_track").connect("h.cir", "bad.cir").connect("fft.grid", "bad.grid")
    with pytest.raises(ValueError, match="unsynchronized"):
        compile_graph(e)
    steps = {s.node.id: s for s in compile_graph(_link()).steps}
    step = steps["score"]
    est = step.inputs["estimate"]
    for change in (
        dict(attrs=est.attrs | {"guard": 1}),
        dict(attrs=est.attrs | {"symbol_time_s": 0.1}),
        dict(attrs=est.attrs | {"pilot_interval": 1}),
        dict(attrs=est.attrs | {"cp": 7, "symbol_time_s": 36 / FS}),
        dict(normalization="unit power"),
        dict(fc=None),
        dict(t0=1.0),
        dict(fs=FS + 10),
        dict(shape=(10, 29)),
    ):
        with pytest.raises(ValueError):
            step.definition.infer(step.params, step.inputs | {"estimate": replace(est, **change)})
    with pytest.raises(ValueError, match="ground truth"):
        step.definition.infer(step.params, {"estimate": est, "reference": est})
    ref = steps["ref"]
    h, g = ref.inputs["cir"], ref.inputs["grid"]
    for change in (dict(doppler_hz=[0.0]), dict(doppler_hz=[1.0, FS / 2]), dict(lag_time_s=1e-5)):
        with pytest.raises(ValueError):
            ref.definition.infer(ref.params, {"cir": replace(h, attrs=h.attrs | change), "grid": g})


def test_exact_doppler_bin_null_does_not_admit_nmse(tmp_path):
    e = _link(n=32, paths=[{"doppler_hz": FS / 32}])
    with pytest.raises(ValueError, match="positive reference power"):
        run(e, tmp_path)


@pytest.mark.parametrize("key", ["ref", "score", "est"])
def test_chunked_reference_and_score_cancel_at_checkpoints(key):
    e = _link(n=16384)
    step = next(s for s in compile_graph(e).steps if s.node.id == key)
    checkpoints = 0

    def check():
        nonlocal checkpoints
        checkpoints += 1
        if checkpoints == 2:
            raise InterruptedError("requested stop")

    ctx = Context(0, np.random.default_rng(0), step.inputs, step.outputs, check)
    arrays = {k: np.ones(v.shape, complex) for k, v in step.inputs.items()}
    with pytest.raises(InterruptedError, match="requested stop"):
        step.definition.compute(step.params, arrays, ctx)


def test_tdl_noise_changes_observations_and_estimates_only(tmp_path):
    e = _link()
    e.node("h").kind = "channel.tdl"
    e.node("h").params = dict(fs=FS, profile="TDL-A", oscillators=7, speed_m_s=25.0)
    e.add("noise", "noise.power", variance=0.0).connect("rx.waveform", "noise.waveform")
    next(edge for edge in e.edges if edge.target == "fft.waveform").source = "noise.waveform"
    clean = run(e, tmp_path, force=True)
    e.node("noise").params["variance"] = 0.125
    noisy = run(e, tmp_path)
    assert clean["outputs"]["h"] == noisy["outputs"]["h"]
    assert clean["outputs"]["fft"] != noisy["outputs"]["fft"]
    assert clean["outputs"]["est"] != noisy["outputs"]["est"]
    assert clean["outputs"]["ref"] == noisy["outputs"]["ref"]
    assert clean["outputs"]["score"] != noisy["outputs"]["score"]
