"""Non-preset clocks, FFT sizes, overrun and multi-link selection controls."""

from pathlib import Path

import numpy as np
import pytest

from deeptelecom.experiments import (
    Experiment,
    Project,
    Workspace,
    builtin_registry,
    compile_graph,
    execute,
    run,
    verify,
)
from deeptelecom.experiments.storage import read_array

_FS = 1_234_567.89
_EXAMPLES = Path(__file__).parents[1] / "examples"


def _iq(n, guard, cp, dc):
    e = Experiment(seed=321)
    # Deliberately exercise an incomplete last 16-QAM block.
    nbits = 4 * ((n - 2 * guard - int(dc)) * 13 - 1)
    e.add("b", "bits.source", count=nbits).add("q", "mod.qam", order=16).add(
        "g", "ofdm.grid", nfft=n, guard=guard, null_dc=dc, fs=_FS
    )
    e.add("i", "ofdm.modulate").add("p", "ofdm.prefix", cp=cp).add("f", "ofdm.demodulate").add(
        "s", "ofdm.extract"
    ).add("d", "mod.decision", order=16)
    for edge in (
        "b.bits q.bits",
        "q.symbols g.symbols",
        "g.grid i.grid",
        "i.blocks p.blocks",
        "p.waveform f.waveform",
        "f.grid s.grid",
        "s.symbols d.symbols",
    ):
        e.connect(*edge.split())
    e.clocks.sample = 1 / _FS
    e.clocks.symbol = (n + cp) / _FS
    return e


@pytest.mark.parametrize(
    "n,guard,cp,dc",
    [
        (3, 0, 3, True),
        (17, 2, 0, True),
        (73, 4, 13, False),
        (127, 11, 19, True),
        (511, 32, 71, False),
    ],
)
def test_nonpreset_fft_roundtrip_and_exact_clocks(tmp_path, n, guard, cp, dc):
    e = _iq(n, guard, cp, dc)
    result = run(e, tmp_path, force=True)
    root = tmp_path / "runs" / result["runId"]
    assert verify(root, result["sha256"])["integrity"] == "PASS"

    def out(k, name):
        return read_array(root, result["outputs"][k][name])

    np.testing.assert_array_equal(out("b", "bits"), out("d", "bits"))
    np.testing.assert_allclose(out("q", "symbols"), out("s", "symbols"), atol=1e-13, rtol=0)
    assert result["outputs"]["p"]["waveform"]["attrs"]["symbol_time_s"] == (n + cp) / _FS


def test_sample_and_symbol_conflict_rejected_at_compile_time():
    e = _iq(17, 0, 7, False)
    e.clocks.symbol *= 1.01
    with pytest.raises(ValueError, match="symbol duration conflicts with symbol clock"):
        compile_graph(e)
    e = _iq(17, 0, 7, False)
    e.clocks.sample *= 1.01
    with pytest.raises(ValueError, match="sample clock"):
        compile_graph(e)
    with pytest.raises(ValueError, match="prefix"):
        compile_graph(_iq(17, 0, 18, False))


def test_fractional_geometry_channel_and_iq_ticks(tmp_path):
    p = Project.load((_EXAMPLES / "radio_moving.json").read_bytes())
    w = p.scenes[0].data
    w.update(duration=0.00423456789, bandwidthMHz=1.25)
    e = p.experiment()
    e.clocks.sample = 1 / _FS
    e.clocks.symbol = 80 / _FS
    e.clocks.geometry = w["duration"] / 95
    e.clocks.channel = w["duration"] / 126
    e.node("grid").params.update(fs=_FS)
    e.node("link").params.update(frames=127, tones=137)
    ws = Workspace(tmp_path)
    result = execute(ws.prepare(p, "main"), tmp_path, force=True)
    root = tmp_path / "runs" / result["runId"]

    def out(node):
        return read_array(root, result["outputs"][node]["waveform"])

    src, rx = out("prefix"), out("propagate")
    t = np.arange(rx.size) / _FS
    g = np.floor(np.floor(t / e.clocks.channel) * 95 / 126) * e.clocks.geometry

    def distance(t):
        return 40 + 0.08 * t / w["duration"]

    c = 299792458.0
    fc = 3.5e9
    delayed = np.interp(
        (t - distance(t) / c) * _FS, np.arange(-1, len(src) + 1), np.pad(src, 1), left=0, right=0
    )
    expected = (
        delayed * c / (4 * np.pi * fc * distance(g)) * np.exp(-2j * np.pi * fc * distance(t) / c)
    )
    assert np.linalg.norm(rx - expected) / np.linalg.norm(expected) < 5e-11
    e.node("propagate").params.update(first_frame=125)
    with pytest.raises(ValueError, match="capture"):
        ws.prepare(p, "main")


def test_missing_rt_dependency_rejected_before_solving(monkeypatch):
    from deeptelecom.experiments import registry

    version = registry.version

    def without_rt(package):
        if package == "sionna-rt":
            raise registry.PackageNotFoundError(package)
        return version(package)

    monkeypatch.setattr(registry, "version", without_rt)
    pair = Project.load((_EXAMPLES / "radio_lte_sionna.json").read_bytes()).experiment()
    with pytest.raises(ValueError, match="rt: missing dependencies .*sionna-rt"):
        compile_graph(pair)


@pytest.mark.rt
@pytest.mark.parametrize("tx,rx,tones", [(1, 3, 1), (3, 2, 137), (2, 2, 1024)])
def test_static_matrix_can_outgrow_two_stream_adapter(tx, rx, tones):
    import deeptelecom as dt
    from deeptelecom.experiments.radio import rt

    cfg = rt.RT().config
    cfg.transmitters = [
        dt.Transmitter(name=f"tx{j}", position_m=[0.0, 4.0 * j, 2.0]) for j in range(tx)
    ]
    cfg.receivers = [dt.Receiver(name=f"rx{i}", position_m=[8.0, 4.0 * i, 1.5]) for i in range(rx)]
    cfg.radio.subcarriers = tones
    if tones == 137:
        cfg.radio.offsets_hz = np.r_[0, np.linspace(-934567.0, 903456.0, 136)].tolist()
    delay_limit = 16
    rec = Experiment().add(
        "solve", "channel.sionna", config=cfg.model_dump(mode="json"), delay_limit=delay_limit
    )
    rec.add("pick", "channel.link", tx=tx - 1, rx=rx - 1).connect("solve.matrix", "pick.matrix")
    outputs = compile_graph(rec).steps[0].outputs
    assert outputs["matrix"].shape == (rx, 1, tx, 1, delay_limit + 1)
    assert outputs["cfr"].shape == (rx, 1, tx, 1, tones)
    rec.node("pick").params.update(rx=rx)
    with pytest.raises(ValueError, match="antenna port"):
        compile_graph(rec)
    pair = Project.load((_EXAMPLES / "radio_lte_sionna.json").read_bytes()).experiment()
    pair.node("rt").params.update(config=cfg.model_dump(mode="json"))
    if (tx, rx) != (2, 2):
        with pytest.raises(ValueError, match="two-link"):
            compile_graph(pair)
    elif builtin_registry().describe("matlab.lte")["available"]:
        compile_graph(pair)
    else:
        with pytest.raises(ValueError, match=r"^lte: preflight failed: .*MATLAB"):
            compile_graph(pair)


@pytest.mark.rt
@pytest.mark.parametrize(
    "params,msg",
    [
        ({"guard": 15}, "guard"),
        ({"chips": 47}, "power-of-two"),
        ({"chips": 16}, "unidentifiable"),
        ({"chips": 8192}, "limit"),
    ],
)
def test_guard_and_spreading_refuse_before_matlab(params, msg):
    pair = Project.load((_EXAMPLES / "radio_lte_sionna.json").read_bytes()).experiment()
    pair.node("tx").params.update(params)
    with pytest.raises(ValueError, match=msg):
        compile_graph(pair)
