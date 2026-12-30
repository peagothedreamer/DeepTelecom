"""Separate channel observation, prediction and evaluation roles through the project data layer."""

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from test_radio_graph import node, transmit

from deeptelecom.experiments import Experiment, Project, Workspace, compile_graph, run, verify
from deeptelecom.experiments.learning import import_dataset
from deeptelecom.experiments.radio.replay import RadioLayout
from deeptelecom.experiments.storage import read_array


def _source():
    return node(
        "channel.taps",
        paths=[
            dict(delay_s=0.5e-6, gain_real=0.3, gain_imag=-0.8, doppler_hz=3100.0),
            dict(delay_s=4.0e-6, gain_real=0.5, gain_imag=0.25, doppler_hz=-1300.0),
        ],
    ).cir


def test_soundings_equal_direct_impulse_train_and_keep_fixed_window():
    h = _source()
    n, stride, width = 256, 23, 12
    train = np.zeros(n * stride, complex)
    train[::stride] = 1
    wave = transmit()[-1]
    wave.data = train
    wave.spec = replace(wave.spec, shape=train.shape)
    reference = node("channel.apply", {"cir": h, "waveform": wave}).waveform
    window = reference.data.reshape(n, stride)[:, :width]
    probe = node(
        "channel.sounding",
        {"cir": h},
        interval_samples=stride,
        window_samples=width,
        snapshots=n,
        noise_variance=1e-4,
    )
    raw = node("channel.recorded", {"rows": probe.features}).cir
    assert raw.spec.shape == (n, width) and raw.spec.role == "observation"
    assert raw.spec.t0 == (width - 1) / h.spec.fs
    assert raw.spec.attrs["snapshot_rate_hz"] == h.spec.fs / stride
    assert raw.spec.fs == h.spec.fs and raw.spec.fc == h.spec.fc
    assert "doppler_hz" not in raw.spec.attrs
    assert "doppler_hz" not in probe.features.spec.attrs
    power = np.mean(abs(raw.data - window) ** 2)
    assert power == pytest.approx(1e-4, rel=0.06)
    assert probe.targets.spec.role == "ground_truth"
    t = (np.arange(n) * stride + width - 1) / h.spec.fs
    clean = sum(
        v * np.exp(2j * np.pi * fd * t[:, None])
        for v, fd in zip(h.data, h.spec.attrs["doppler_hz"], strict=True)
    )
    np.testing.assert_allclose(
        probe.targets.data.view(complex),
        np.pad(clean, ((0, 0), (0, width - h.data.shape[1]))),
        atol=3e-14,
    )
    for p in (
        dict(window_samples=1),
        dict(interval_samples=8),
        dict(interval_samples=200),
        dict(noise_variance=0),
    ):
        with pytest.raises(ValueError):
            node("channel.sounding", {"cir": h}, **p)


def _capture(domain, width):
    physical = _source()
    t = np.arange(140) / 400000
    a = np.asarray(physical.spec.attrs["doppler_hz"])
    h = np.exp(2j * np.pi * np.outer(t, a)) @ physical.data
    meta = RadioLayout(
        domain=domain,
        order="fftshift" if domain == "csi" else "increasing_delay",
        waveform_fs_hz=physical.spec.fs,
        gain_convention="absolute_voltage",
        delay_reference="transmit",
        source_type="simulation",
        carrier_phase="included",
    )
    return meta, np.pad(h, ((0, 0), (0, width - h.shape[1])))


def _import(root, meta, h, *, fps=400000.0, first=2):
    ws = Workspace(root)
    e = (
        Experiment()
        .add("asset", "dataset.features", asset="capture")
        .add("recorded", "channel.recorded")
    )
    e.connect("asset.features", "recorded.rows")
    e.add("bits", "bits.source", count=512).add("map", "mod.qam").add("grid", "ofdm.grid")
    e.add("ifft", "ofdm.modulate").add("tx", "ofdm.prefix")
    e.connect("bits.bits", "map.bits").connect("map.symbols", "grid.symbols")
    e.connect("grid.grid", "ifft.grid").connect("ifft.blocks", "tx.blocks")
    e.add("replay", "channel.replay", first_snapshot=first, tail_samples=5)
    e.connect("tx.waveform", "replay.waveform").connect("recorded.cir", "replay.cir")
    project = Project(experiments=[e])
    folder = ws.directory(project.id)
    folder.mkdir(parents=True, exist_ok=True)
    path = root / "capture.npz"
    raw = h if meta.domain == "cir" else np.fft.fftshift(np.fft.fft(h, axis=1), axes=1)
    np.savez_compressed(path, observation=np.ascontiguousarray(raw).view(np.float64))
    asset = import_dataset(
        project,
        folder,
        path,
        asset_id="capture",
        origin="Simulated SISO response",
        role="observation",
        version="2",
        key="observation",
        columns=meta.columns(h.shape[1]),
        fs=fps,
        fc=3.5e9,
        t0=0.32 if fps is not None else 0.0,
        quantity=meta.model_dump(),
    )
    revision = ws.save(project, 0)
    result = ws.dispatch(dict(action="run", revision=revision))
    run_dir = folder / "runs" / result["runId"]
    check = verify(run_dir, result["sha256"])
    assert check["integrity"] == "PASS" and check["physicalValidation"] == "unvalidated"
    items = result["outputs"]
    attrs = items["recorded"]["cir"]["attrs"]
    assert attrs["quantity"] == meta.model_dump()
    assert (
        attrs["sha256"] == asset.sha256
        and attrs["source_sha256"] == sha256(path.read_bytes()).hexdigest()
    )
    assert (
        attrs["version"] == "2"
        and attrs["key"] == "observation"
        and attrs["origin"] == asset.origin
    )
    assert items["recorded"]["cir"]["role"] == "observation"
    assert not set(items["replay"]["waveform"]["attrs"]).intersection(
        {"sha256", "quantity", "lag_time_s", "source_sha256"}
    )
    assert "capture.npz" not in str(items["recorded"]["cir"])
    np.testing.assert_allclose(read_array(run_dir, items["recorded"]["cir"]), h, atol=1e-14)
    return (
        ws,
        project,
        read_array(run_dir, items["tx"]["waveform"]),
        read_array(run_dir, items["replay"]["waveform"]),
    )


@pytest.mark.parametrize("domain,width", [("cir", 7), ("csi", 7), ("csi", 8)])
def test_npz_roundtrip_fractional_clocks_and_no_future(tmp_path, domain, width):
    meta, h = _capture(domain, width)
    ws, p, tx, y = _import(tmp_path / "a", meta, h)
    # fs/f_snap = 12/5. Compute an independent receive-time convolution at every sample.
    ref = [
        sum(h[2 + 5 * k // 12, lag] * tx[k - lag] for lag in range(width) if 0 <= k - lag < len(tx))
        for k in range(len(y))
    ]
    np.testing.assert_allclose(y, ref, atol=1e-14)
    future = h.copy()
    future[75:] *= 5j
    _, _, tx2, y2 = _import(tmp_path / "b", meta, future)
    cut = ((75 - 2) * 12 + 4) // 5
    np.testing.assert_array_equal(tx, tx2)
    np.testing.assert_array_equal(y[:cut], y2[:cut])
    assert np.linalg.norm(y[cut:] - y2[cut:]) > 1
    for key, value in (("fs", 480000.0), ("fc", 28e9)):
        e = p.model_copy(deep=True)
        e.experiment().node("grid").params[key] = value
        with pytest.raises(ValueError, match="Match sample"):
            ws.prepare(e, "main")
    p.experiment().node("replay").params["first_snapshot"] = 10
    with pytest.raises(ValueError, match="Not enough"):
        ws.prepare(p, "main")
    tensor = next((ws.directory(p.id) / "datasets").glob("*.npy"))
    raw = tensor.read_bytes()
    tensor.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    with pytest.raises(ValueError, match="checksum"):
        ws.dispatch(dict(action="run", revision=1))


def test_untimed_single_record_and_invalid_capture_metadata(tmp_path):
    meta, h = _capture("cir", 8)
    _, _, tx, y = _import(tmp_path, meta, h[:1], fps=None, first=0)
    np.testing.assert_allclose(y, np.convolve(tx, h[0])[: len(y)], atol=1e-14)
    with pytest.raises(ValueError, match="fftshift"):
        meta.model_copy(update={"domain": "csi"}).columns(8)
    with pytest.raises(ValueError, match="complex"):
        meta.columns(65)
    with pytest.raises(ValueError, match="carrier_phase"):
        RadioLayout.model_validate(meta.model_dump() | {"carrier_phase": "removed"})
    data = node("channel.sounding", {"cir": _source()}).features
    attrs = data.spec.attrs
    for s in (
        replace(data.spec, fs=None),
        replace(data.spec, fc=None),
        replace(data.spec, attrs=attrs | dict(columns=attrs["columns"][::-1])),
        replace(data.spec, attrs=attrs | dict(quantity={})),
        replace(data.spec, attrs=attrs | dict(partition="train")),
        replace(data.spec, role="test_label"),
    ):
        with pytest.raises(ValueError):
            node("channel.recorded", {"rows": SimpleNamespace(spec=s, data=data.data)})


def test_learned_replay_prediction_and_label_isolation(tmp_path):
    e = Project.load(
        (Path(__file__).parents[1] / "examples/radio_replay.json").read_bytes()
    ).experiment()
    result = run(e, tmp_path, force=True)
    folder = tmp_path / "runs" / result["runId"]
    items = result["outputs"]
    checks = verify(folder, result["sha256"])
    assert checks["integrity"] == "PASS" and checks["physicalValidation"] == "unvalidated"
    model = items["ridge"]["model"]
    assert model["attrs"]["training_rows"] == 1024
    predicted, observed = (items[k]["cir"] for k in ("learned", "recorded"))
    assert predicted["role"] == "prediction" and observed["role"] == "observation"
    for key in ("fs", "t0", "fc", "frame", "shape", "time_reference", "normalization"):
        assert predicted[key] == observed[key]
    assert predicted["attrs"]["quantity"] == observed["attrs"]["quantity"]
    assert predicted["attrs"]["quantity"]["source_type"] == "simulation"
    assert predicted["attrs"]["start_row"] == 1040
    assert predicted["t0"] == pytest.approx((1040 * 80 + 15) / 960000)
    test = read_array(folder, items["split"]["test_y"]).view(complex)

    def mse(item):
        return np.mean(abs(read_array(folder, item) - test) ** 2)

    assert mse(predicted) < mse(observed)
    assert mse(predicted) / np.mean(abs(test) ** 2) == pytest.approx(
        read_array(folder, items["score"]["metrics"])[2]
    )
    for target, source in (
        ("learned.rows", "split.test_y"),
        ("ridge.labels", "split.test_y"),
        ("learned.rows", "probe.targets"),
    ):
        bad = e.model_copy(deep=True)
        next(r for r in bad.edges if r.target == target).source = source
        with pytest.raises(ValueError, match="access denied"):
            compile_graph(bad)


def test_replay_comparisons_require_same_capture_origin_gain_and_delay_reference():
    h = _source()
    wave = transmit()[-1]
    probe = node("channel.sounding", {"cir": h}, snapshots=100, interval_samples=20)
    observed = node("channel.recorded", {"rows": probe.features}).cir
    first = node("channel.replay", {"cir": observed, "waveform": wave}).waveform
    second = node("channel.replay", {"cir": observed, "waveform": wave}, first_snapshot=1).waveform
    assert first.spec.attrs["capture_start_s"] == pytest.approx(15 / wave.spec.fs)
    assert second.spec.attrs["capture_start_s"] == pytest.approx(35 / wave.spec.fs)
    with pytest.raises(ValueError, match="capture_start_s"):
        node("metrics.nmse", {"reference": first, "estimate": second})
    for key, value in (
        ("gain_convention", "relative_voltage"),
        ("delay_reference", "capture_start"),
    ):
        src = probe.features
        changed = SimpleNamespace(
            data=src.data,
            spec=replace(
                src.spec,
                attrs=src.spec.attrs | {"quantity": src.spec.attrs["quantity"] | {key: value}},
            ),
        )
        alternative = node("channel.recorded", {"rows": changed}).cir
        z = node("channel.replay", {"cir": alternative, "waveform": wave}).waveform
        with pytest.raises(ValueError, match="replay_"):
            node("metrics.nmse", {"reference": first, "estimate": z})
