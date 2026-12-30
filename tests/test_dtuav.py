"""Deterministic format fixtures, separate from frozen release payload verification."""

import hashlib
import io
import json
import tarfile

import numpy as np
import pytest
from scipy.signal import stft

from deeptelecom.datasets import ETOILE, FLOOR, semantic_sha256, validate_npz
from deeptelecom.datasets.release import ALGORITHM, _scan, _sidecar


def _npz(x):
    out = io.BytesIO()
    np.savez_compressed(out, **x)
    return out.getvalue()


def _fixture(schema, single=True):
    p = 1 if single else 25
    r = 1 if single else 4
    n = 2048
    t = np.arange(n) / 20000
    h = np.exp(2j * np.pi * 250 * t[:, None]) * np.ones((1, p))
    echo = (h**2).sum(axis=1)
    f, w, z = stft(
        echo,
        fs=20000,
        nperseg=48,
        noverlap=36,
        nfft=512,
        return_onesided=False,
        boundary=None,
        padded=False,
    )
    z = np.fft.fftshift(z, axes=0)
    db = 20 * np.log10(abs(z) + 1e-12)
    meta = {
        "class_id": "single_blade_v0" if single else "level_v0",
        "scene_name": "floor_wall" if schema == FLOOR else "etoile",
        "num_snapshots": n,
        "num_scatterers": p,
        "sampling_rate_hz": 20000,
        "stft_window_size": 48,
        "stft_overlap": 36,
    }
    x = {
        "signal_clean": echo,
        "signal_noisy": echo,
        "csi_one_way": h,
        "return_per_scatterer": h**2,
        "S_complex": z.astype("<c8"),
        "S_dB": (db - db.max()).astype("<f4"),
        "f_axis": np.fft.fftshift(f).astype("<f4"),
        "t_axis": w.astype("<f4"),
        "positions": np.zeros((n, p, 3), "<f4"),
        "velocities": np.zeros((n, p, 3), "<f4"),
        "rotor_centers": np.zeros((n, r, 3), "<f4"),
        "monostatic_freq_theory": np.full((n, p), 500, "<f4"),
        "weights": np.ones(p, "<f4"),
        "radii": np.ones(p, "<f4"),
        "scatterer_type_codes": np.ones(p, "<i4"),
        "rotor_ids": np.zeros(p, "<i4"),
        "blade_phase_offsets": np.zeros((r, 1 if single else 2), "<f4"),
        "path_counts": np.ones((n, p), "<i4"),
        "rt_solved_indices": np.arange(n, dtype="<i4"),
        "rt_csi_one_way_solved": h,
        "rt_path_counts_solved": np.ones((n, p), "<i4"),
        "metadata_json": np.asarray(json.dumps(meta)),
        "labels_json": np.asarray(json.dumps(["tip"] * p)),
        "scene_source": np.asarray("test"),
    }
    if schema == ETOILE:
        x.update(
            body_positions=np.zeros((n, 3), "<f4"),
            body_velocities=np.zeros((n, 3), "<f4"),
            uav_positions_m=np.zeros((n, 1, 3), "<f4"),
            uav_velocities_m_s=np.zeros((n, 1, 3), "<f4"),
            uav_speeds_m_s=np.zeros((n, 1), "<f4"),
            uav_ids=np.array(["uav"]),
            etoile_control_points_m=np.zeros((4, 3), "<f4"),
            etoile_path_distance_m=np.zeros(n, "<f4"),
        )
    return x


@pytest.mark.parametrize("schema, count", [(FLOOR, 24), (ETOILE, 32)])
@pytest.mark.parametrize("single", [True, False])
def test_legacy_keeps_distinct_keys(schema, count, single):
    arrays = _fixture(schema, single)
    raw = _npz(arrays)
    got = validate_npz(raw, schema, semantic_hash=semantic_sha256(arrays))
    assert len(got) == count and ("uav_ids" in got) == (schema == ETOILE)
    with pytest.raises(ValueError, match="NPZ keys"):
        validate_npz(raw, ETOILE if schema == FLOOR else FLOOR)


@pytest.mark.parametrize(
    "fault", ["dtype", "axis", "NaN", "missing", "time", "index", "duplicate", "hash"]
)
def test_reject_tensor_fault(fault):
    x = _fixture(ETOILE)
    if fault == "dtype":
        x["signal_noisy"] = x["signal_noisy"].astype("<c8")
    if fault == "axis":
        x["S_complex"] = x["S_complex"].T
    if fault == "NaN":
        x["positions"][0] = np.nan
    if fault == "missing":
        del x["uav_ids"]
    if fault == "time":
        x["t_axis"] *= 2
    if fault == "index":
        x["rt_solved_indices"][1] = 0
    if fault == "duplicate":
        x["metadata_json"] = np.asarray('{"a":0,"a":1}')
    with pytest.raises(ValueError):
        validate_npz(_npz(x), ETOILE, semantic_hash="0" * 64 if fault == "hash" else None)


def test_semantic_hash_encodes_scalar_shape_and_byte_order():
    chunks = [b"k", b"<i4", b"[]", b"\x01\x00\x00\x00"]
    ref = hashlib.sha256(b"".join(len(c).to_bytes(8, "big") + c for c in chunks)).hexdigest()
    assert semantic_sha256({"k": np.array(1, dtype="<i4")}) == ref
    assert semantic_sha256({"k": np.array([1], dtype="<i4")}) != ref
    assert semantic_sha256({"k": np.array(1, dtype=">i4")}) != ref


def test_stream_triple_resume_and_corruption(tmp_path):
    path = tmp_path / "shard-00000.tar"
    ids = {}
    blobs = {}
    for i, tid in enumerate([FLOOR, ETOILE], 1):
        sid = f"DTUAV-V1-{i:06d}"
        x = _fixture(tid)
        data = _npz(x)
        png = b"\x89PNG\r\n\x1a\n" + b"test"
        row = {
            "global_sample_id": sid,
            "source_server": "a100",
            "source_root_id": "test",
            "source_uid": "test",
            "batch_id": None,
            "original_index": i,
            "original_sample_id": "test",
            "tensor_schema_id": tid,
            "source_schema_id": "ignored-for-dispatch",
            "class_id": "single_blade_v0",
            "target_shard": "data/v1/shards/" + path.name,
            "plan_id": "test",
            "semantic_hash_algorithm": ALGORITHM,
            "semantic_sha256": semantic_sha256(x),
            "tensor_member": sid + ".npz",
            "json_member": sid + ".json",
            "image_member": sid + ".png",
            "image_size_bytes": len(png),
            "tensor_size_bytes": len(data),
            "tensor_sha256": hashlib.sha256(data).hexdigest(),
            "image_sha256": hashlib.sha256(png).hexdigest(),
        }
        ids[sid] = row
        blobs[sid + ".npz"] = data
        blobs[sid + ".png"] = png
        blobs[sid + ".json"] = json.dumps(_sidecar(row)).encode()

    def write_tar():
        with tarfile.open(path, "w") as archive:
            for name, raw in blobs.items():
                info = tarfile.TarInfo(name)
                info.size = len(raw)
                archive.addfile(info, io.BytesIO(raw))
        return hashlib.sha256(path.read_bytes()).hexdigest()

    assert _scan(path, ids, "", {})["state"] == "BLOCKED"
    digest = write_tar()
    log = _scan(path, ids, digest, {})
    assert log["state"] == "PASS"
    assert _scan(path, ids, digest, log)["resumed"]
    blobs["DTUAV-V1-000001.json"] = b"{}"
    changed = write_tar()
    assert _scan(path, ids, digest, log)["state"] == "FAIL"
    assert "sidecar" in _scan(path, ids, changed, {})["errors"]["DTUAV-V1-000001"]
    del blobs["DTUAV-V1-000001.json"]
    assert _scan(path, ids, write_tar(), {})["state"] == "FAIL"


def test_unknown_contract_and_corrupt_file():
    with pytest.raises(ValueError, match="unknown"):
        validate_npz(b"npz", "unknown")
    with pytest.raises(ValueError, match="invalid NPZ"):
        validate_npz(b"npz", FLOOR)
