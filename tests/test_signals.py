"""Scientific and request invariants for the af1c173 port."""

import argparse
import json
from pathlib import Path

import numpy as np
import pytest
from scipy.io import savemat

import deeptelecom as dt
from deeptelecom.bundle import hash_file
from deeptelecom.cli import main
from deeptelecom.geometry_check import _ground_hits
from deeptelecom.signal_cli import add_options, configure
from deeptelecom.signal_fields import links, observe


def _pair(root, rate=3.84e6, *, dual=False, copy=False):
    rng = np.random.default_rng(123)
    x = None
    paths = {}
    for j in (1, 2):
        src = root / f"private-mat-{j}.mat"
        if x is None or not copy:
            x = (rng.standard_normal(64) + 1j * rng.standard_normal(64)).astype(np.complex64)
        else:
            x = x * np.exp(0.73j)
        savemat(src, dict(Fs=rate, y=x, **({"samples": x * 2} if dual else {})))
        paths[f"bs-{j:03d}"] = src
    return paths


def _raw(first=0.2, last=1.3):
    return dict(
        valid=np.ones((2, 2, 2), bool),
        tau_s=np.broadcast_to(np.array([first, last]) / 3.84e6, (2, 2, 2)),
        cir=np.broadcast_to([1 + 0j, 0j], (2, 1, 2, 1, 2)).copy(),
        a_raw=np.ones((2, 1, 2, 1, 2), complex),
        weather_loss_db=np.zeros((2, 2, 2)),
    )


@pytest.mark.parametrize(
    "key", ["sample_rate_hz", "payload_samples", "normalized_correlation", "independent_mat_files"]
)
def test_reject_station_metadata_collision(key):
    c = dt.preset("signal")
    c.channel.transmitters[0].name = key
    with pytest.raises(ValueError, match="reserved"):
        dt.preflight(c)


def test_reject_unidentifiable_before_rt():
    c = dt.preset("signal")
    c.pilot_length = 16
    c.payload_samples = 8
    with pytest.raises(ValueError, match="pilot"):
        dt.preflight(c)
    c.pilot_length = 512
    c.delay_limit = 96
    c.half_width = 48
    for i in range(2):
        extra = c.channel.transmitters[i].model_copy(deep=True)
        extra.name = "other" + str(i)
        extra.position_m[0] += 1
        c.channel.transmitters.append(extra)
    with pytest.raises(ValueError, match="pilot"):
        dt.preflight(c)


def test_zero_gain_paths_do_not_extend_impulse_response():
    c = dt.preset("signal")
    c.kernel = "linear"
    d, paths = links(c, _raw(last=33.25))
    assert (d["num_paths"] == 2).all() and d["taps"].shape[-1] == 2
    np.testing.assert_allclose(d["taps"][0, 0], [0.8, 0.2])
    assert len(paths[("point-001", "bs-001")]["path_gains"]) == 1
    with pytest.raises(ValueError, match="delay limit"):
        links(c, _raw(first=33.25))


def test_fir_inband_does_not_measure_blind_separation():
    c = dt.preset("signal")
    c.payload_samples = 8
    c.noise_std = 0.0
    est = []
    for kernel in ("linear", "sinc"):
        c.kernel = kernel
        d, *_ = observe(c, _raw(first=0.45))
        mask = abs(d["frequency_offset_hz"]) <= 1.5e6
        h = d["ideal_cfr"][0, 0, mask]
        est.append(np.linalg.norm(d["fir_cfr"][0, 0, mask] - h) / np.linalg.norm(h))
        np.testing.assert_allclose(d["recovered"][0], d["payload"], atol=3e-6)
        np.testing.assert_array_equal(d["rx_sqrt_mw"], d["contribution_sqrt_mw"].sum(1))
    assert est[0] > 0.2 and est[1] < 2e-4


def test_rectangular_pulses_report_guard_and_dc_only():
    from deeptelecom.signal_fields import diagnostics

    c = dt.preset("signal")
    c.payload_samples = 8
    c.channel.radio.bandwidth_hz = 1
    c.kernel = "linear"
    c.guard_samples = 256
    c.pilot_length = 16
    d, *_ = observe(c, _raw())
    r = diagnostics(c, d)
    assert r["dc_only"] and r["fir_bins"] == 1 and np.isclose(r["active_fraction"], 16 / 272)
    for power in r["stations"].values():
        assert power["active_dbm"] == 0 and abs(power["raw"]["mean_dbm"]) < 1e-5
        assert np.isclose(power["coded"]["mean_dbm"], 10 * np.log10(16 / 272), atol=1e-5)
        assert power["coded"]["out_of_band_energy_fraction"] > 0.9


def test_strict_input_binding(tmp_path):
    c = dt.preset("signal")
    c.payload_samples = 32
    files = _pair(tmp_path)
    with pytest.raises(ValueError):
        dt.bind_waveforms(c, {"bs-001": files["bs-001"]})
    a = dt.bind_waveforms(c, files)
    assert not c.waveforms
    assert dt.preflight(a)["source"] == "bound-iq"
    assert "private-mat" not in a.model_dump_json()
    a.waveforms["bs-001"].payload_sha256 = "0" * 64
    with pytest.raises(ValueError, match="payload digest"):
        dt.preflight(a)
    with pytest.raises(ValueError, match="coincident"):
        dt.bind_waveforms(c, _pair(tmp_path, copy=True))
    with pytest.raises(ValueError, match="rate"):
        dt.bind_waveforms(c, _pair(tmp_path, 1e6))


def test_ground_unfolding_is_local_bounded_and_authenticated():
    digest = "3e16a7c74d5cb36fab41572236909d7cfdd68f2080c7afd08647179676632f09"
    obj = {"3": dict(material="concrete", faces=2, geometry_sha256=digest)}
    tx = np.array([[0.0, 0.0, 2.0]])
    rx = np.array([[6.0, 3.0, 1.0]])
    q = np.array([[4.0, 2.0, 0.0]])
    d = dict(objects=np.full((1, 1, 1, 1), 3))

    def run(offset, which=obj):
        a = q + offset
        b = a.copy()
        one = np.array([0])
        _ground_hits("munich", which, d, one, one, one, one + 1, tx, rx, a, b)
        np.testing.assert_array_equal(a, q + offset)
        return b

    dz = 3 * 100 * 2**-24
    expected = np.array([[6.0, 3.0, 0.0]]) * (2 - dz) / (3 - dz)
    np.testing.assert_allclose(run([0.0001, 0.0, 0.0]), expected, rtol=1e-12)
    with pytest.raises(ValueError, match="pinned plane"):
        run([0.01, 0.0, 0.0])
    with pytest.raises(ValueError, match="pinned plane"):
        run([0.0, 0.0, 0.0001])
    obj["3"]["geometry_sha256"] = "0" * 64
    np.testing.assert_allclose(run([0.01, 0.0, 0.0]), q + [0.01, 0.0, 0.0])


def test_rebinding_does_not_export_replaced_private_iq(tmp_path):
    from deeptelecom.scenes import canonical

    c = dt.preset("signal")
    c.payload_samples = 32
    old = dt.bind_waveforms(c, _pair(tmp_path))
    template = tmp_path / "old.json"
    template.write_bytes(canonical(old.model_dump()))
    before = dt.load_signal(template)
    assert before._original is not None
    new_iq = _pair(tmp_path)
    rng = np.random.default_rng(456)
    savemat(new_iq["bs-001"], dict(Fs=3.84e6, y=rng.normal(size=64) + 1j * rng.normal(size=64)))
    current = dt.bind_waveforms(before, new_iq)
    assert current._original is None and before._original == template.read_bytes()
    assert old.waveforms["bs-001"].payload_c64_le not in current.model_dump_json()
    before.waveforms = current.waveforms
    with pytest.raises(ValueError, match="replace"):
        dt.preflight(before)


def test_cli_bind_and_file_scope(tmp_path, capsys):
    f1, f2 = _pair(tmp_path).values()
    target = tmp_path / "bound.json"
    argv = [
        "signal",
        "bind",
        "--waveform-a",
        str(f1),
        "--waveform-b",
        str(f2),
        "--num-samples",
        "32",
        "--out",
        str(target),
    ]
    assert main(argv) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["config_sha256"] == hash_file(target)
    assert dt.preflight(dt.load_request(target))["payload_samples"] == 32
    assert main(argv) == 2
    assert (
        main(["signal", "bind", "--scene-profile", "bridge", "--out", str(tmp_path / "bad.json")])
        == 2
    )
    assert not (tmp_path / "bad.json").exists()


@pytest.mark.parametrize("kind", ["qpsk", "mat", "artifact"])
def test_af1c173_demo_no_live_claim(tmp_path, kind):
    from deeptelecom.signal_examples import run_example

    f1, _ = _pair(tmp_path).values()
    data = run_example(kind, tmp_path / "demo", num_samples=32, mat=None if kind == "qpsk" else f1)
    assert data["physical_validation"] == "unvalidated" and not data["live_sionna_rt"]
    assert not data["independent_mat_files"]
    assert (
        max(v["max_error"] for row in data["receivers"].values() for v in row["metrics"].values())
        < 0.005
    )
    if kind == "artifact":
        assert len(list((tmp_path / "demo/artifacts").glob("*.npz"))) == 4
        a = dt.signal_channel.load_sionna_artifact(
            tmp_path / "demo/artifacts/point-001__bs-001.npz", rx_id="point-001", tx_id="bs-001"
        )
        assert np.isclose(abs(a.path_gains.sum()), data["links"]["point-001/bs-001"]["dc_abs"])


@pytest.mark.rt
def test_end_to_end_mat_and_allocator(tmp_path):
    import jsonschema

    c = dt.preset("signal")
    c.payload_samples = 32
    files = _pair(tmp_path)
    c = dt.bind_waveforms(c, files)
    out = tmp_path / "signal"
    doc = dt.run(c, out)
    pin = hash_file(out / "signal.json")
    v = dt.verify_run(out, expected_sha256=pin)
    assert v == doc and v["waveforms"]["independent_mat_files"]
    with pytest.raises(ValueError, match="digest"):
        dt.allocate_signal(out, expected_sha256="1" * 64)
    allocation = dt.allocate_signal(out, expected_sha256=pin, require_mat=True)
    assert allocation["rollback_verified"] and len(allocation["reservation"]["assignments"]) == 2
    schema = json.loads(Path("schemas/signal-channel-v0.schema.json").read_text(encoding="utf8"))
    jsonschema.validate(json.loads((out / "legacy_summary.json").read_bytes()), schema)
    r = dt.diagnose_signal(out, expected_sha256=pin)
    assert r["active_paths"] == 8 and r["nonzero_links"] == 4
    assert len(dt.load_data(out)) == 28
    assert dt.replay_run(out, tmp_path / "replay")["run_id"] != v["run_id"]
    pair = dt.compare_runs(out, tmp_path / "replay")
    assert pair["passed"] and pair["reproducible"] and pair["tensor_bytes_equal"]
    (out / "summary.csv").write_text("fake", encoding="utf8")
    with pytest.raises(ValueError):
        dt.allocate_signal(out, expected_sha256=pin)


def test_persistent_signal_uses_joint_ground_stations(tmp_path):
    from deeptelecom.scenes import write_room

    joint = dt.joint_preset("persistent_multimodal_joint")
    xml = write_room(joint.link.scene, tmp_path)
    parser = argparse.ArgumentParser()
    add_options(parser)
    parser.set_defaults(signal_op="run")
    profile = ["--scene-profile", "persistent", "--out", str(tmp_path / "result")]
    with pytest.raises(ValueError, match="scene-source"):
        configure(parser.parse_args(profile))
    c, _, asset = configure(parser.parse_args([*profile, "--scene-source", str(xml)]))
    assert c.channel.scene.asset_sha256 == asset.digest
    assert [s.position_m for s in c.channel.transmitters] == [
        s.position_m for s in joint.link.transmitters
    ]
    assert [r.position_m for r in c.channel.receivers] == [
        r.position_m for r in joint.link.receivers if r.name not in joint.air_receivers
    ]
