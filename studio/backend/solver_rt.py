"""Local Sionna path tracing for the same editable Studio boxes."""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import numpy as np

import deeptelecom as dt
from deeptelecom.scenes import inspect_xml

from . import materials_rt, solver_adapter
from .solver_cache import load_arrays, save_arrays
from .solver_geometry import Ray

_RT_LOCK = Lock()
_LLVM_SHAPE = None
_SECONDARY = None
_SAMPLES = 20_000
_MAX_LANES = 8_000_000
_PRELOADED = {}


def _geometry(bounds, folder):
    return materials_rt.geometry(bounds, folder)


def preload_mesh(bounds):
    """Hold immutable CPU mesh bytes, with no link state and no native device objects."""
    with TemporaryDirectory(prefix="dt-preset-") as tmp:
        folder = Path(tmp)
        local, count = _geometry(bounds, folder)
        _PRELOADED[bounds.layers.geometry] = (
            local.digest,
            count,
            {key: (folder / key).read_bytes() for key in ("scene.xml", "blocks.ply")},
        )


@contextmanager
def prepare(bounds):
    """Pin one XML/PLY asset for all trajectory and grid batches."""
    layers = bounds.layers
    material = dt.MaterialSpec().model_dump(mode="json")
    if layers.materials:
        material = materials_rt.mesh_key(layers.materials)
    entry = layers.entry("mesh", {"geometry": layers.geometry, "material": material})
    hit = entry.load()
    if hit is not None:
        local = inspect_xml(hit / "scene.xml")
        count = int((hit / "planes").read_text(encoding="ascii"))
        layers.mesh = local, count
        layers.mesh_verified = True
        yield
    else:
        with TemporaryDirectory(prefix="dt-studio-") as tmp:
            folder = Path(tmp)
            prepared = _PRELOADED.get(layers.geometry) if not layers.force else None
            if layers.materials:
                local, count = materials_rt.geometry(bounds, folder, layers.materials)
            elif prepared is None:
                local, count = _geometry(bounds, folder)
            else:
                expected, count, files = prepared
                for name, data in files.items():
                    (folder / name).write_bytes(data)
                local = inspect_xml(folder / "scene.xml")
                if local.digest != expected:
                    raise ValueError("Preloaded scene mesh changed")
                if layers.job is not None:
                    layers.job.log(f"Preloaded project mesh · {local.digest}")
                    layers.job.cache_event(
                        {
                            "namespace": "scene_mesh",
                            "key": entry.key,
                            "outcome": "preloaded",
                            "assetSha256": local.digest,
                        }
                    )
            (folder / "planes").write_text(str(count), encoding="ascii")
            entry.store(folder)
            layers.mesh = local, count
            yield


def _batch_size(stations, order, samples=_SAMPLES):
    # Keep the deterministic candidate generator within the old lane budget,
    # including at high quality. Do not change the sample count to fit a batch.
    return min(256, _MAX_LANES // (samples * stations * max(1, order)))


def coverage_batches(c, bounds, order, positions, scene_digest, notify):
    """Stream one serving station's stationary grid probes within the SDK receiver cap."""
    size = _batch_size(1, order, bounds.layers.samples)
    for first in range(0, len(positions), size):
        probes = positions[first : first + size]
        if bounds.layers.job is None:
            notify(
                0.82 + 0.17 * first / len(positions),
                f"Sionna RT · Grid probes {first + 1}–{first + len(probes)} of {len(positions)}",
            )
        else:
            bounds.layers.job.progress(
                None,
                "Sionna RT · Grid probes",
                completed=first,
                total=len(positions),
                unit="probes",
                batch_size=size,
            )
        batch = c.model_copy(
            update={
                "receivers": [
                    dt.Receiver(name=f"probe{i}", position_m=p.tolist())
                    for i, p in enumerate(probes)
                ]
            }
        )
        rays = [[[]] for _ in probes]
        info = trace(batch, bounds, order, rays, lambda *_: None, True)
        if info["sceneSha256"] != scene_digest:
            raise ValueError("Coverage geometry differs from the trajectory scene.")
        yield batch, rays
        if bounds.layers.job is not None:
            completed = first + len(probes)
            bounds.layers.job.progress(
                0.82 + 0.17 * completed / len(positions),
                "Sionna RT · Grid probes",
                completed=completed,
                total=len(positions),
                unit="probes",
                batch_size=size,
            )


def _solve_batch(config, xml, resident_key=None, verified=False, capture=False):
    local = inspect_xml(xml)
    dt.preflight(config, local_scene=local, execution=True)
    raw, reused = solver_adapter.solve(
        config, local, resident_key=resident_key, verified=verified, capture=capture
    )
    if os.name == "nt" and config.solver.device == "cpu":
        import drjit as dr

        dr.sync_thread()
        dr.flush_kernel_cache()
        dr.flush_malloc_cache()
    return local.digest, raw, reused


def _config(c, layers, order, receivers):
    local, planes = layers.mesh
    cap = max(4096, (1 + planes * order) * len(receivers))
    return c.model_copy(
        update={
            "scene": dt.SceneSpec(id="local", asset_sha256=local.digest),
            "propagation": dt.PropagationConfig(specular=order > 0),
            "receivers": receivers,
            "solver": dt.SolverConfig(
                backend="sionna",
                device=layers.device,
                deterministic=True,
                max_depth=order,
                max_paths=cap,
                samples=layers.samples,
            ),
        }
    )


def preflight_cached(c, bounds, order):
    """Even full channel hits require the same supported device and solver budget."""
    layers = bounds.layers
    size = _batch_size(len(c.transmitters), order, layers.samples)
    for first in range(0, len(c.receivers), size):
        config = _config(c, layers, order, c.receivers[first : first + size])
        dt.preflight(config, local_scene=layers.mesh[0], execution=True)


def _one_source(raw, index):
    # RT's raw synthetic-array axes differ for interaction and array tensors.
    return {
        name: np.take(
            value,
            [index],
            axis=2
            if name in {"a_raw", "interactions", "vertices", "objects", "shape_index", "primitive"}
            else 1,
        )
        for name, value in raw.items()
    }


def _alternate_process(shape):
    """Keep the common tail shard separate, never mix native LLVM graph shapes.

    At most one auxiliary CPU interpreter is retained. Windows Job Objects
    include its descendants. Grids and later shards still get a fresh process.
    """
    global _SECONDARY
    if _SECONDARY is not None and _SECONDARY[0] != shape:
        _SECONDARY[1].shutdown(wait=True, cancel_futures=True)
        _SECONDARY = None
    if _SECONDARY is None:
        _SECONDARY = (shape, ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")))
    return _SECONDARY[1]


def _batch(config, layers, isolated, grid):
    """Cache unattenuated, per-source RT fields and exact SDK segment geometry."""
    global _LLVM_SHAPE
    local = layers.mesh[0]
    dt.preflight(config, local_scene=local, execution=True)
    base = config.model_dump(mode="json", exclude={"transmitters", "weather", "outputs"})
    sources = config.transmitters
    entries, parts, missing = [], {}, []
    for i, source in enumerate(sources):
        entry = layers.entry(
            "coverage_segments" if grid else "paths",
            {
                "solver": base,
                "surfaceInteractions": bool(layers.materials),
                "station": source.model_dump(mode="json", exclude={"power_dbm"}),
                "sourceIndex": i,
                "sourceCount": len(sources),
            },
        )
        entries.append(entry)
        directory = entry.load()
        if directory is None:
            missing.append(i)
        else:
            parts[i] = load_arrays(directory)
    reused = False
    child = False
    if missing:
        # Synthetic arrays, opaque purely specular materials, deterministic
        # Fibonacci launches and per-source deduplication keep sources separable.
        # Retain the original receiver batch, cap and samples per source.
        subset = config.model_copy(update={"transmitters": [sources[i] for i in missing]})
        windows_cpu = os.name == "nt" and config.solver.device == "cpu"
        shape = (
            local.digest,
            len(missing),
            len(config.receivers),
            config.solver.max_depth,
            config.solver.samples,
            config.solver.max_paths,
        )
        resident = layers.job is not None
        child = windows_cpu and (isolated or (resident and _LLVM_SHAPE not in (None, shape)))
        options = {"capture": True} if layers.materials else {}
        if child and not isolated:
            process = _alternate_process(shape)
            fingerprint, raw, reused = process.submit(
                _solve_batch,
                subset,
                local.path,
                layers.job.runtime_key,
                layers.mesh_verified and not layers.force,
                **options,
            ).result()
        elif child:
            with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as process:
                fingerprint, raw, reused = process.submit(
                    _solve_batch, subset, local.path, **options
                ).result()
        else:
            if windows_cpu and resident:
                _LLVM_SHAPE = shape
            fingerprint, raw, reused = _solve_batch(
                subset,
                local.path,
                layers.job.runtime_key if resident else None,
                layers.mesh_verified and not layers.force,
                **options,
            )
        if fingerprint != local.digest:
            raise ValueError("The ray-tracing mesh changed during execution.")
        for slot, i in enumerate(missing):
            parts[i] = _one_source(raw, slot)
            save_arrays(entries[i], parts[i])
    layers.check()
    return parts, len(missing), reused, child


def trace(c, bounds, order, rays, notify, grid=False):
    """Each trajectory sample is a separate receiver with its actual velocity."""
    layers = bounds.layers
    table = None
    if layers.materials:
        table = materials_rt.shape_table(layers.mesh[0], layers.materials)
    size = _batch_size(len(c.transmitters), order, layers.samples)
    count = len(c.receivers)
    caps = []
    fresh = hits = accelerated = isolated = 0
    with _RT_LOCK:
        for first in range(0, count, size):
            receivers = c.receivers[first : first + size]
            if layers.job is None:
                notify(
                    0.12 + 0.37 * first / count,
                    f"Sionna RT · Frames {first + 1}–{first + len(receivers)} of {count}",
                )
            elif not grid:
                layers.job.progress(
                    None,
                    "Sionna RT · Trajectory",
                    completed=first,
                    total=count,
                    unit="frames",
                    batch_size=size,
                )
            config = _config(c, layers, order, receivers)
            caps.append(config.solver.max_paths)
            parts, solved, reused, child = _batch(config, layers, grid or first >= 2 * size, grid)
            fresh += solved * len(receivers)
            hits += (len(c.transmitters) - solved) * len(receivers)
            accelerated += int(reused)
            isolated += int(child)
            for s, tx in enumerate(config.transmitters):
                link = config.model_copy(update={"transmitters": [tx]})
                raw = parts[s]
                wet = solver_adapter.verify(link, raw)[:, 0]
                for i, _, j in zip(*np.nonzero(raw["valid"]), strict=True):
                    mask = raw["interactions"][:, i, 0, j] != 0
                    vertices = raw["vertices"][:, i, 0, j][mask].tolist()
                    factor, surfaces = (1.0, None)
                    if table and vertices:
                        factor, surfaces = materials_rt.hit(
                            raw,
                            i,
                            j,
                            mask,
                            table,
                            c.radio.frequency_hz,
                            tx.position_m,
                            receivers[i].position_m,
                            vertices,
                        )
                    rays[first + i][s].append(
                        Ray(
                            "reflection" if vertices else "los",
                            vertices,
                            raw["tau_s"][i, 0, j],
                            wet[i, j] * factor,
                            raw["doppler"][i, 0, j],
                            surfaces,
                        )
                    )
            if layers.job is not None and not grid:
                completed = first + len(receivers)
                layers.job.progress(
                    0.12 + 0.37 * completed / count,
                    "Sionna RT · Trajectory",
                    completed=completed,
                    total=count,
                    unit="frames",
                    batch_size=size,
                )
    return {
        "device": layers.device,
        "sceneSha256": layers.mesh[0].digest,
        "maxDepth": order,
        "samplesPerSource": layers.samples,
        "maxCandidatesPerSourceByBatch": caps,
        "framesPerBatch": min(count, size),
        "deterministic": True,
        "freshLinks": fresh,
        "reusedLinks": hits,
        "nativeAccelerationReuses": accelerated,
        "isolatedBatches": isolated,
    }
