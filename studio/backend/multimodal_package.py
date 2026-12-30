"""Local, opt-in DeepTelecom VIII scenario export from an already solved shared dataset."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from .job import digest, put_json, read_json
from .solver_arrays import KINDS, link_digest, surface_names

FILE = "multimodal/scenario.zip"
_TAPS = "frame,station,tap"
_VERTICES = _TAPS + ",interaction"
_PATHS = {
    "time_s": ("frame", "s"),
    "valid": (_TAPS, "mask"),
    "kind": (_TAPS, "enum"),
    "tau_s": (_TAPS, "s"),
    "doppler_hz": (_TAPS, "Hz"),
    "vertices_m": (_VERTICES + ",ENU", "m"),
    "vertex_valid": (_VERTICES, "mask"),
}
_SURFACES = {
    "surface_index": (_VERTICES, "index"),
    "primitive_index": (_VERTICES, "index"),
    "surface_names_utf8": ("byte", "UTF-8 JSON array"),
}
_CHANNEL = {
    "time_s": ("frame", "s"),
    "cir": (_TAPS, "1"),
    "cfr": ("frame,station,frequency", "1"),
    "frequencies_mhz": ("frequency", "MHz"),
    "tx_dbm": ("station", "dBm"),
    "rx_mw": ("frame,station", "mW"),
    "serving": ("", "station index"),
    "noise_dbm": ("", "dBm"),
    "interference_dbm": ("frame", "dBm"),
    "sinr_db": ("frame", "dB"),
    "dominant_doppler_hz": ("frame", "Hz"),
}


def preflight():
    """Fail before simulation on an unsupported host or unusable HDF5 installation."""
    if sys.platform == "emscripten":
        raise ValueError("Scenario ZIP export requires local Studio and h5py.")
    try:
        import h5py

        with h5py.File("studio-probe.h5", "w", driver="core", backing_store=False) as probe:
            probe["iq"] = np.complex128(1 + 2j)
            if probe["iq"][()] != 1 + 2j:
                raise ValueError("Cannot store complex channels.")
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise RuntimeError("Scenario ZIP requires a working local h5py installation.") from exc
    return h5py


def _hdf5(h5py, path, arrays, layout):
    path.parent.mkdir(exist_ok=True)
    with h5py.File(path, "w") as archive:
        archive.attrs.update(coordinates="ENU", clock="relative seconds", index_base=0)
        for key, (axes, unit) in layout.items():
            dataset = archive.create_dataset(key, data=arrays[key])
            dataset.attrs.update(axes=axes, unit=unit)
            for axis, label in zip(dataset.dims, axes.split(",") if axes else [], strict=True):
                axis.label = label
        if "kind" in layout:
            archive["kind"].attrs["labels_json"] = json.dumps(KINDS)
    with h5py.File(path, "r") as archive:
        for key in layout:
            source = np.asarray(arrays[key])
            if source.dtype != archive[key].dtype or not np.array_equal(source, archive[key][()]):
                raise ValueError(f"HDF5 changed the {key} tensor.")


def _model(folder, scene, output):
    """Only procedural meshes can travel with the package. Never copy a registered asset."""
    folder.mkdir()
    if scene.get("map"):
        ref = {
            "requiresOriginalMap": True,
            "sourceSha256": scene["map"]["sha256"],
            "description": "Supply a local Bridge map with the same XML and PLY digest. Source geometry is not distributed.",
            "binding": {k: v for k, v in output["mapBinding"].items() if k.endswith("Sha256")},
        }
        put_json(folder / "map-reference.json", ref)
        return "model/map-reference.json"
    from . import materials, materials_rt, solver, solver_geometry

    parsed = solver._parse(scene, include_coverage=output["coverageRequested"])
    asset, _ = materials_rt.geometry(
        solver_geometry.boxes(parsed.buildings), folder, materials.resolve(parsed)
    )
    if output["backend"] == "sionna" and output["trace"]["sceneSha256"] != asset.digest:
        raise ValueError("The procedural model differs from the pinned Sionna mesh.")
    return "model/scene.xml"


def _redact(value):
    """Free-form labels and material citations can contain local filenames."""
    if isinstance(value, dict):
        return {k: _redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    if isinstance(value, str) and re.search(r"(?:^|\s)(?:file:|[A-Za-z]:[\\/]|/[^\s]|\\\\)", value):
        return "[local reference removed]"
    return value


def _generated(folder, scene, params, a, output, h5py):
    config = folder / "config"
    config.mkdir()
    portable = _redact(scene)
    if scene.get("map"):
        portable["map"].pop("source", None)
    put_json(config / "scene.json", portable)
    put_json(
        config / "dataset.json",
        dict(params=_redact(params), includeCoverage=output["coverageRequested"]),
    )
    if output.get("materials"):
        put_json(config / "materials.json", _redact(output["materials"]))
    model = _model(folder / "model", scene, output)
    paths = dict(_PATHS)
    if "surface_index" in a:
        labels = surface_names(a)
        if labels != _redact(labels):
            raise ValueError("A native surface ID contains a local path. Rename it before export.")
        paths.update(_SURFACES)
    _hdf5(h5py, folder / "paths/paths.h5", a, paths)
    _hdf5(h5py, folder / "channel/channel.h5", a, _CHANNEL)
    positions = {k: a[k] for k in ("time_s", "tx_m", "rx_m", "velocity_m_s")}
    (folder / "position").mkdir()
    np.savez(folder / "position/trajectory.npz", **positions)
    with np.load(folder / "position/trajectory.npz", allow_pickle=False) as check:
        if not all(np.array_equal(v, check[k]) for k, v in positions.items()):
            raise ValueError("Position export changed the frame clock or coordinates.")
    grid = None
    if output["coverageRequested"]:
        grid = {k: v for k, v in output["coverage"].items() if k != "values"}
        grid["axes"] = "north,east"
        grid["maskFile"] = "heatmaps/coverage_mask.npy"
        grid["valuesFile"] = "heatmaps/coverage_dbm.npy"
        grid["validity"] = "Invalid cells are zero padding. Use the mask."
        values = np.asarray(output["coverage"]["values"], float).reshape(grid["size"], grid["size"])
        if not np.array_equal(np.isfinite(values), a["coverage_mask"]) or not np.array_equal(
            np.nan_to_num(values, nan=0.0), a["coverage_dbm"]
        ):
            raise ValueError("The coverage grid differs from the solved scene.")
        target = folder / "heatmaps"
        target.mkdir()
        for key in ("coverage_mask", "coverage_dbm"):
            path = target / (key + ".npy")
            np.save(path, a[key], allow_pickle=False)
            if not np.array_equal(np.load(path, allow_pickle=False), a[key]):
                raise ValueError("Coverage export changed the grid.")
    return model, grid


def _attachments(job, index):
    """Rewrite the run-relative camera and waveform references for the ZIP root."""
    sources = {}

    def include(name, group):
        relative = PurePosixPath(name)
        path = job.path / name
        if (
            relative.is_absolute()
            or str(relative) != name
            or ".." in relative.parts
            or relative.suffix not in {".npz", ".png", ".f32", ".mat"}
            or ":" in name
            or "\\" in name
            or "_private" in relative.parts
            or not path.resolve(strict=True).is_relative_to(job.path.resolve())
        ):
            raise ValueError("Non-local synchronized dataset file.")
        arcname = group + "/" + relative.name
        if arcname in sources or name not in index["files"]:
            raise ValueError("Missing or ambiguous synchronized dataset file.")
        sources[arcname] = (path, index["files"][name])
        return arcname

    include("echo.npz", "echo")
    for view in index["views"]:
        for key in ("snapshots", "atlas"):
            view[key] = include(view[key], "snapshots")
    if "signal" in index:
        signal = index["signal"]
        signal["files"] = [include(name, "signal") for name in signal["files"]]
    return sources


def _archive(job, path, files, metadata):
    with ZipFile(path, "x", ZIP_DEFLATED, compresslevel=3) as archive:
        for name, (source, receipt) in sorted(files.items()):
            job.check_cancelled()
            archive.write(source, name)
            metadata["files"][name] = receipt
        archive.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False, allow_nan=False))
    with ZipFile(path) as archive:
        if (
            len(archive.infolist()) != len(files) + 1
            or json.loads(archive.read("metadata.json")) != metadata
        ):
            raise ValueError("Inconsistent scenario ZIP metadata.")
        for name, record in metadata["files"].items():
            job.check_cancelled()
            with archive.open(name) as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if record["sha256"] != actual or record["bytes"] != archive.getinfo(name).file_size:
                raise ValueError(f"Scenario ZIP integrity failure for {name}.")


def build(job, scene, params, arrays, output, summary):
    """Package original samples and verified HDF5 projections. No simulation is run here."""
    h5py = preflight()
    job.progress(None, "Packing synchronized scenario")
    source = job.path / "multimodal/index.json"
    index = read_json(source)
    if (
        any(index[key] != summary[key] for key in summary)
        or index["files"]["scene-channel.npz"]["sha256"] != digest(job.path / "scene-channel.npz")
        or index["linkSha256"] != link_digest(arrays)
        or index["geometrySha256"] != output["geometrySha256"]
        or index["physicalValidation"] != "unvalidated"
    ):
        raise ValueError("Synchronized capture and solved channel differ.")
    files = _attachments(job, index)
    destination = job.path / FILE
    if destination.exists():
        raise FileExistsError("This run already has a scenario export.")
    with TemporaryDirectory(dir=destination.parent, prefix="package-") as tmp:
        folder = Path(tmp)
        model, grid = _generated(folder, scene, params, arrays, output, h5py)
        for path in folder.rglob("*"):
            if path.is_file():
                files[path.relative_to(folder).as_posix()] = (
                    path,
                    dict(bytes=path.stat().st_size, sha256=digest(path)),
                )
        metadata = _redact(index)
        metadata.update(
            schema="studio-scenario-v1",
            reference="https://arxiv.org/pdf/2610.14545#page=8",
            sourceIndexSha256=digest(source),
            sourceChannelSha256=index["files"]["scene-channel.npz"]["sha256"],
            files={},
            backend=output["backend"],
            trace={
                key: output["trace"][key]
                for key in ("device", "sceneSha256", "maxDepth", "samplesPerSource")
                if key in output.get("trace", {})
            },
            model=model,
            requiresOriginalMap=bool(scene.get("map")),
            preview="Each link lists up to three strongest taps. paths/paths.h5 contains all active-receiver paths. Additional IQ links are stored as CIRs in the IQ NPZ.",
            layout={
                "root": "All member paths are relative to metadata.json. World coordinates are ENU metres. All indices are zero-based.",
                "model": "PLY coordinates in metres. Analytic runs export equivalent mesh geometry and use the analytic propagation model.",
                "paths/paths.h5": "Mask taps with valid and intersections with vertex_valid. Surface and triangle indices, when recorded, use -1 for missing. The surface_names_utf8 dataset encodes a JSON list. Analytic IDs denote face labels. Sionna IDs refer to the pinned solver mesh.",
                "channel/channel.h5": "CIR and CFR are complex linear field ratios. Tap order matches paths/paths.h5. Carrier axis frequencies_mhz is in MHz.",
                "position/trajectory.npz": "tx_m[station,ENU], rx_m[frame,ENU], velocity_m_s[frame,ENU] in m/s and time_s[frame].",
                "snapshots": index["layout"]["snapshots"],
                "echo/echo.npz": index["layout"]["echo.npz"],
                **({"signal": index["layout"]["signal"]} if "signal" in index else {}),
            },
            surfaceIdentityRecorded="surface_index" in arrays,
            coverage=grid,
        )
        archive = folder / "scenario.zip"
        _archive(job, archive, files, metadata)
        job.check(
            "Scenario HDF5 and ZIP readback",
            True,
            f"{len(files) + 1} members, exact source tensors and file hashes",
        )
        archive.replace(destination)
    return dict(
        file=FILE,
        sha256=digest(destination),
        bytes=destination.stat().st_size,
        entries=len(files) + 1,
    )
