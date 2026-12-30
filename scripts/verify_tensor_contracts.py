"""Audit local source inventories and, separately, an authorized generator simulation.

No network access, TAR downloads or artifact extraction. Use deeptelecom.datasets
for byte-level validation of a complete, authorized DTUAV-V1 release mirror.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.signal import stft

from deeptelecom.datasets import ETOILE, release, semantic_sha256, validate_npz
from deeptelecom.datasets.tensors import MAX_BYTES, SCHEMAS, parse_json

SOURCES = {
    "a100": "e42363bc166d30ed97b32f12f116785e94c82d67",
    "rtx4090": "89ef71b9c178c22f729b1c4cd2c09cc3e6983d9f",
    "rtx3090x4": "0b3dc2c9e5057bb63f506fe0b08409f7e71f73ff",
}


def _blob(root, source, name):
    ref = f"{SOURCES[source]}:coordination/v1/inventories/{source}/{name}"
    return subprocess.check_output(
        ["git", "-C", str(root), "cat-file", "blob", ref],
        env=os.environ
        | {"GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1", "GIT_TERMINAL_PROMPT": "0"},
    )


def _fields(records):
    fields = {}
    for record in records:
        key, dtype = record["key"], record["dtype"]
        if key in fields:
            raise ValueError(f"duplicate tensor header {key}")
        fields[key] = ("unicode" if dtype.startswith("<U") else dtype, record["shape"])
    return fields


def _expected(contract, category):
    spec = SCHEMAS[contract]
    dims = spec["dimensions"] | spec["geometry"][category]
    return {
        k: (field["dtype"], [dims[d] for d in field["axes"]]) for k, field in spec["arrays"].items()
    }


def _summaries(source, document):
    if source == "a100":
        return {}  # Individual tensor headers are available for this inventory.
    if source == "rtx3090x4":
        return {key: _fields(row["npz_arrays"]) for key, row in document["schemas"].items()}
    result = {}
    for row in document["formal_schemas"]:
        fields = {}
        for key, spec in row["arrays"].items():
            (shape,) = spec["shapes"]
            fields[key] = spec["normalized_dtype"], shape
        result[row["schema_id"]] = fields
    return result


def _triple(row):
    return (
        row["semantic_sha256"],
        row["image_sha256"],
        row.get("tensor_sha256", row.get("npz_sha256")),
    )


def audit_inventory(root):
    shards, _, metadata = release._inventory(root)
    evidence = {}
    for source, revision in SOURCES.items():
        rows = {
            _triple(row): row
            for shard in shards.values()
            for row in shard.values()
            if row["source_server"] == source
        }
        catalog = _blob(root, source, "schemas.json")
        summaries = _summaries(source, parse_json(catalog))
        inventory = _blob(root, source, "samples_manifest.jsonl.gz")
        headers, aggregate = Counter(), Counter()
        with gzip.GzipFile(fileobj=io.BytesIO(inventory)) as stream:
            for line in stream:
                entry = parse_json(line)
                key = _triple(entry)
                if key not in rows:
                    continue
                row = rows.pop(key)
                tid = row["tensor_schema_id"]
                expected = _expected(tid, row["class_id"])
                if source == "a100":
                    actual = _fields(entry["npz_fields"])
                    headers[tid] += 1
                else:
                    actual = summaries[row["source_schema_id"]]
                    aggregate[tid] += 1
                if actual != expected:
                    raise ValueError(
                        f"{source}: tensor header mismatch for {row['global_sample_id']}"
                    )
        if rows:
            raise ValueError(
                f"{source}: {len(rows)} tensor, image or semantic hash triples missing"
            )
        evidence[source] = dict(
            revision=revision,
            schema_sha256=hashlib.sha256(catalog).hexdigest(),
            inventory_sha256=hashlib.sha256(inventory).hexdigest(),
            matched_hash_triples=headers.total() + aggregate.total(),
            individual_headers=headers,
            aggregate_schema_only=aggregate,
        )
    count = sum(row["matched_hash_triples"] for row in evidence.values())
    if count != metadata["unique_semantic_hashes"]:
        raise ValueError("unrecognized inventory source")

    gallery = parse_json((root / "site/data/gallery.json").read_bytes())["samples"]
    site = (root / "site").resolve()
    images = {}
    for sample in gallery:
        sid = sample["global_sample_id"]
        row = shards[sample["target_shard"]][sid]
        path = (site / sample["image_path"]).resolve()
        if not path.is_relative_to(site) or sid in images:
            raise ValueError("invalid gallery reference")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if (
            digest != sample["image_sha256"]
            or digest != row["image_sha256"]
            or sample["class_id"] != row["class_id"]
        ):
            raise ValueError(f"gallery mismatch {sid}")
        images[sid] = dict(class_id=row["class_id"], image_sha256=digest)
    if Counter(v["class_id"] for v in images.values()) != Counter(metadata["class_counts"].keys()):
        raise ValueError("expected one local image for every class")
    return dict(
        metadata=metadata,
        sources=evidence,
        matched_hash_triples=count,
        gallery=images,
        frozen_tensor_payloads_checked=0,
    )


def _faults(arrays, schema):
    failures = {}
    for key in (
        "S_complex",
        "signal_noisy",
        "S_dB",
        "return_per_scatterer",
        "weights",
        "rotor_ids",
        "uav_speeds_m_s",
        "metadata_json",
    ):
        if key not in arrays:
            continue
        changed = arrays | {key: arrays[key].copy()}
        if key == "metadata_json":
            changed[key] = np.array(json.dumps(parse_json(arrays[key].item()) | {"stft_nfft": 256}))
        elif key == "return_per_scatterer":
            changed[key][:, 1 if changed[key].shape[1] > 1 else 0] *= -1
            changed["signal_clean"] = changed[key].sum(1)
        else:
            changed[key].flat[3 if changed[key].size > 3 else 0] += 100
        buf = io.BytesIO()
        np.savez(buf, **changed)
        try:
            validate_npz(buf.getvalue(), schema, semantic_hash=semantic_sha256(changed))
        except ValueError as exc:
            failures[key] = str(exc)
        else:
            raise ValueError(f"accepted inconsistent {key}")
    return failures


def simulation(path, schema):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    arrays = validate_npz(raw, schema)
    meta = parse_json(arrays["metadata_json"].item())
    fs = meta["sampling_rate_hz"]
    nfft = arrays["f_axis"].size
    _, _, z = stft(
        arrays["signal_noisy"],
        fs=fs,
        nperseg=meta["stft_window_size"],
        noverlap=meta["stft_overlap"],
        nfft=nfft,
        return_onesided=False,
        boundary=None,
        padded=False,
    )
    z = np.fft.fftshift(z, axes=0)
    db = 20 * np.log10(np.abs(z) + 1e-12)
    errors = {
        "stft_relative_l2": float(np.linalg.norm(z - arrays["S_complex"]) / np.linalg.norm(z)),
        "stft_db_max": float(np.max(np.abs(db - db.max() - arrays["S_dB"]))),
    }
    # Range rate is evaluated from the saved state, independently of the renderer.
    site = np.array([meta["bs_position_" + axis] for axis in "xyz"])
    delta = arrays["positions"] - site
    rate = np.einsum("ijk,ijk->ij", delta, arrays["velocities"]) / np.linalg.norm(delta, axis=-1)
    doppler = -2 * meta["carrier_frequency_hz"] * rate / 299792458
    errors["monostatic_doppler_max_hz"] = float(
        abs(doppler - arrays["monostatic_freq_theory"]).max()
    )
    # Fit each rotation plane from tip coordinates before consulting the recorded speed.
    t = np.arange(len(arrays["signal_clean"])) / fs
    rates = []
    for i, center in enumerate(np.moveaxis(arrays["rotor_centers"].astype(float), 1, 0)):
        candidates = np.flatnonzero(arrays["rotor_ids"] == i)
        tip = candidates[arrays["radii"][candidates].argmax()]
        offset = arrays["positions"][:, tip] - center
        _, _, basis = np.linalg.svd(offset, full_matrices=False)
        phase = np.unwrap(np.angle(offset @ basis[0] + 1j * (offset @ basis[1])))
        rates.append(float(abs(np.polyfit(t, phase, 1)[0]) / (2 * np.pi)))
    errors["rotor_max_hz"] = max(abs(rate - meta["rotor_frequency_hz"]) for rate in rates)
    tolerances = dict(
        stft_relative_l2=1e-7, stft_db_max=2e-5, monostatic_doppler_max_hz=0.001, rotor_max_hz=0.01
    )
    return dict(
        scope="Local reference generator simulation outside the frozen payload audit",
        sha256=hashlib.sha256(raw).hexdigest(),
        semantic_sha256=semantic_sha256(arrays),
        tensor_schema_id=schema,
        arrays=len(arrays),
        class_id=meta["class_id"],
        samples=len(t),
        sample_rate_hz=fs,
        carrier_hz=meta["carrier_frequency_hz"],
        estimated_rotor_hz=rates,
        reference_rotor_hz=meta["rotor_frequency_hz"],
        errors=errors,
        tolerances=tolerances,
        rejected_in_memory_faults=_faults(arrays, schema),
        passed=bool(all(e <= tolerances[k] for k, e in errors.items())),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--partial-root", type=Path, help="Local Git checkout containing all inventory commits"
    )
    parser.add_argument(
        "--local-simulation", type=Path, help="Authorized local moving-rotor NPZ with BS metadata"
    )
    parser.add_argument("--schema", choices=tuple(SCHEMAS), default=ETOILE)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not (args.partial_root or args.local_simulation):
        parser.error("Specify a metadata checkout or an authorized local simulation")
    report = dict(
        physical_validation="unvalidated",
        paper_main_result_reproduced=False,
        payload_validation="NOT_RUN",
        passed=False,
    )
    try:
        if args.partial_root:
            report["inventory"] = audit_inventory(args.partial_root)
        if args.local_simulation:
            report["simulation"] = simulation(args.local_simulation, args.schema)
        report["passed"] = report.get("simulation", {}).get("passed", True)
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        OSError,
        subprocess.CalledProcessError,
    ) as exc:
        report["error"] = str(exc)
    with args.out.open("x", encoding="utf8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print("PASS" if report["passed"] else "FAIL", report.get("error", ""))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
