"""Uninterrupted receiver clocks, timing acquisition and causal scene updates."""

from pathlib import Path

import numpy as np
import pytest
from test_radio_graph import node, preamble, transmit

from deeptelecom.experiments import Project, verify
from deeptelecom.experiments.engine import execute
from deeptelecom.experiments.radio.track import track_block
from deeptelecom.experiments.storage import read_array
from deeptelecom.experiments.workspace import Workspace


def test_moving_example_continuous_time_delay_and_doppler(tmp_path):
    file = Path(__file__).parents[1] / "examples" / "radio_moving.json"
    project = Project.load(file.read_bytes())
    workspace = Workspace(tmp_path)
    e = project.experiment()
    plan = workspace.prepare(project, e.id)
    result = execute(plan, tmp_path, force=True)
    folder = tmp_path / "runs" / result["runId"]
    verify(folder, result["sha256"])

    def output(node, key):
        return read_array(folder, result["outputs"][node][key])

    assert output("link", "cfr").shape == (81, 1, 1, 129)
    c = 299792458.0
    tx = output("prefix", "waveform")
    rx = output("propagate", "waveform")
    i = np.arange(len(rx))
    t = i / 960000.0
    distance = 40.0 + 20.0 * t
    # Magnitude is held between geometry updates. Delay and phase evolve every sample.
    held = 40.0 + 20.0 * 1.0e-4 * (i // 96)
    fc = 3.5e9
    voltage = c / (4 * np.pi * fc * held) * np.exp(-2j * np.pi * fc * distance / c)
    samples = np.interp((t - distance / c) * 960000.0, np.arange(-1, len(tx) + 1), np.pad(tx, 1))
    np.testing.assert_allclose(rx, voltage * samples, atol=1.0e-14)
    assert output("ber", "metrics")[0] == 0
    assert output("evm", "metrics")[0] < 0.03
    assert output("sync", "metrics")[1] == pytest.approx(-fc * 20 / c, abs=3.0)
    assert "stations" not in result["outputs"]["propagate"]["waveform"]["attrs"]
    e.node("propagate").params["first_frame"] = 70
    with pytest.raises(ValueError, match="cover"):
        workspace.prepare(project, e.id)


def test_named_link_reorder_and_explicit_burst_power(tmp_path):
    ws = Workspace(tmp_path)
    p = Project.load((Path(__file__).parents[1] / "examples" / "radio_moving.json").read_bytes())
    e = p.experiment()
    objects = p.scenes[0].data["objects"]
    base = objects[0]
    objects.extend(
        [
            dict(id="other", transform={"position": [10, 18, 6]}, transmitter={"powerDbm": 3}),
            dict(id="parked", transform={"position": [15, 0, 2]}, receiver=True),
        ]
    )
    e.add("freeze", "scene.taps", frame=4).connect("link.paths", "freeze.paths")

    def run():
        plan = ws.prepare(p, e.id, ["propagate", "freeze"])
        r = execute(plan, tmp_path, force=True)
        path = tmp_path / "runs" / r["runId"]
        return tuple(
            read_array(path, r["outputs"][key][port])
            for key, port in [("prefix", "waveform"), ("propagate", "waveform"), ("freeze", "cir")]
        )

    tx, relative, h = run()
    for name in ("freeze", "propagate"):
        e.node(name).params.update(station_id="base", receiver_id="car")
    objects.reverse()
    _, named, moved = run()
    np.testing.assert_array_equal(relative, named)
    np.testing.assert_array_equal(h, moved)
    e.node("propagate").params["power_mode"] = "station_rms"
    _, calibrated, _ = run()
    np.testing.assert_allclose(
        calibrated, relative * np.sqrt(0.001 / np.mean(np.abs(tx) ** 2)), atol=1e-17
    )
    base["transmitter"]["powerDbm"] += 20
    _, higher, same = run()
    np.testing.assert_allclose(higher, 10 * calibrated, atol=1e-17)
    np.testing.assert_array_equal(h, same)
    for name in ("freeze", "propagate"):
        params = e.node(name).params
        for key in ("station", "receiver"):
            params[key] = 0
            with pytest.raises(ValueError, match="Conflicting"):
                ws.prepare(p, e.id)
            params.pop(key)
            original = params[key + "_id"]
            params[key + "_id"] = "missing"
            with pytest.raises(ValueError, match="Unknown"):
                ws.prepare(p, e.id)
            params[key + "_id"] = original


def test_station_rms_rejects_ambiguous_echo_and_repeated_scaling(tmp_path):
    from dataclasses import replace
    from types import SimpleNamespace

    p = Project.load((Path(__file__).parents[1] / "examples" / "radio_moving.json").read_bytes())
    plan = Workspace(tmp_path).prepare(p, "main", ["propagate"])
    spec = plan.steps[-1].inputs["paths"]
    rays = np.zeros(spec.shape)
    rays[..., 0] = rays[..., 4] = 1
    wave = transmit()[3]
    paths = SimpleNamespace(data=rays, spec=spec)
    args = dict(waveform=wave, paths=paths)
    scaled = node("channel.track", args, power_mode="station_rms").waveform
    assert scaled.spec.normalization == "squared magnitude in watts"
    assert np.mean(np.abs(scaled.data) ** 2) == pytest.approx(0.001)
    with pytest.raises(ValueError, match="uncalibrated"):
        node("channel.track", args | {"waveform": scaled}, power_mode="station_rms")
    missing = spec.attrs.copy()
    missing.pop("station_power_dbm")
    paths.spec = replace(spec, attrs=missing)
    with pytest.raises(ValueError, match="per-station"):
        node("channel.track", args, power_mode="station_rms")
    paths.spec = replace(
        spec, attrs=missing | {"receivers": ["car", "car"]}, shape=(81, 2, 1, 1, 6)
    )
    with pytest.raises(ValueError, match="Ambiguous"):
        node("channel.track", args, receiver_id="car")
    paths.spec = spec
    wave.data.fill(0)
    with pytest.raises(ValueError, match="nonzero"):
        node("channel.track", args, power_mode="station_rms")


def test_irregular_blocks_keep_history_and_cannot_see_future_paths():
    rng = np.random.default_rng(431)
    x = rng.normal(size=801) + 1j * rng.normal(size=801)
    rays = np.zeros((12, 2, 6))
    rays[:, :, 0] = np.arange(12.0)[:, None] + 0.5
    rays[:, :, 2] = [2.5e-5, 1.0e-4]
    rays[:, :, 3] = [-14.0, 160.0]
    rays[:, :, 4] = 1.0
    opts = dict(fs=100000.0, fc=2.0e9, period=0.00075, first_frame=0, check=lambda: None)
    full = track_block(x, rays, start=0, count=len(x), **opts)
    pieces = []
    for start, end in ((0, 38), (38, 241), (241, 378), (378, 603), (603, 801)):
        origin = max(0, start - 12)
        pieces.append(
            track_block(
                x[origin:end], rays, start=start, count=end - start, history_start=origin, **opts
            )
        )
    np.testing.assert_allclose(np.concatenate(pieces), full, atol=1.0e-14)
    rays[6:] = np.nan
    np.testing.assert_array_equal(track_block(x, rays, start=0, count=450, **opts), full[:450])
    with pytest.raises(ValueError, match="history"):
        track_block(x[21:], rays, start=21, count=10, history_start=21, **opts)


def test_channel_nmse_references_measured_fft_start_and_cfo():
    _, _, pilots, wave = preamble(fs=1.0e6)
    h = node(
        "channel.taps", fs=1.0e6, paths=[{"delay_s": 7.0e-6, "gain_real": 0.5, "gain_imag": -0.2}]
    ).cir
    exact = node("channel.cfr", {"cir": h}).cfr
    raw = node("channel.apply", {"cir": h, "waveform": wave}, tail_samples=20).waveform
    shifted = node("waveform.doppler", {"waveform": raw}, shift_hz=1234.0).waveform
    synced = node("ofdm.sync", {"waveform": shifted, "pilots": pilots}, search=20, advance=4)
    assert synced.metrics.data[0] == 3
    grid = node("ofdm.demodulate", {"waveform": synced.waveform}).grid
    pred = node("ofdm.estimate", {"grid": grid, "pilots": pilots}).cfr
    inputs = {"reference": exact, "estimate": pred}
    with pytest.raises(ValueError, match="timing"):
        node("metrics.cfr", inputs)
    score = node("metrics.cfr_sync", inputs | {"timing": synced.metrics}).metrics
    assert score.data[0] < 1.0e-25
    with pytest.raises(ValueError, match="advance"):
        node("ofdm.sync", {"waveform": shifted, "pilots": pilots}, search=20, advance=21)


@pytest.mark.parametrize("interval", [0, 1, 3, 7, 256])
def test_interleaved_pilot_timing_and_no_future_access(interval):
    from deeptelecom.experiments.radio.ofdm import pilot_rows

    _, sent, g, _ = transmit(count=3400, guard=3, null_dc=True)
    tx = node("ofdm.pilots", {"grid": g}, count=2, interval=interval)
    blocks = node("ofdm.modulate", {"grid": tx.grid}).blocks
    raw = node("ofdm.prefix", {"blocks": blocks}).waveform
    observed = node("ofdm.demodulate", {"waveform": raw}).grid
    rows = pilot_rows(tx.grid.spec.attrs)
    assert rows[:2].tolist() == [0, 1]
    assert len(rows) == 2 + ((len(g.data) - 1) // interval if interval else 0)
    if interval:
        np.testing.assert_array_equal(np.diff(rows[1:]), np.full(len(rows) - 2, interval + 1))
    change = rows[2] if len(rows) > 2 else len(observed.data)
    observed.data[change:] *= 0.6j
    rx = {"grid": observed, "pilots": tx.pilots}
    fixed = node("ofdm.estimate", rx).cfr
    estimates = node("ofdm.track", rx).cfr
    eq = node("ofdm.equalize_track", {"grid": observed, "cfr": estimates}).grid
    recovered = node("ofdm.extract", {"grid": eq}).symbols
    np.testing.assert_allclose(recovered.data, sent.data, atol=1.0e-14)
    observed.data[change:] *= 1.3 - 1.2j
    changed = node("ofdm.track", rx).cfr
    np.testing.assert_array_equal(estimates.data[:change], changed.data[:change])
    np.testing.assert_array_equal(fixed.data, node("ofdm.estimate", rx).cfr.data)
    if change < len(observed.data):
        assert not np.array_equal(estimates.data[change:], changed.data[change:])


def test_cdl_pilot_receivers_use_same_observation_and_no_channel_truth(tmp_path):
    from deeptelecom.experiments import query, run
    from deeptelecom.experiments.storage import manifest_at

    file = Path(__file__).parents[1] / "examples" / "radio_cdl.json"
    e = Project.load(file.read_bytes()).experiment()
    result = run(e, tmp_path, force=True)
    folder = tmp_path / "runs" / result["runId"]
    m = manifest_at(folder, result["sha256"])
    assert {r["node"] for r in m["access"] if r["role"] == "ground_truth"} == {"rx", "path"}
    assert e.node("track").kind == "ofdm.track"
    values = [query(folder, k, "metrics")["values"] for k in ("ber", "tracked_ber")]
    assert values[0][2] == values[1][2] == 8192
    assert values[1][0] < values[0][0]
