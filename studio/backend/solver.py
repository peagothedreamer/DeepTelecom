"""Studio's interactive SISO link adapter, with explicit preview and Sionna modes."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import Field

import deeptelecom as dt
from deeptelecom import channels
from deeptelecom.base import Strict
from deeptelecom.channels import C
from deeptelecom.city_map import K_B
from deeptelecom.config import Vec3
from deeptelecom.experiments.entities import _Building, _Id, _Panel, _Receiver, _Station

from . import materials as surface_materials
from . import solver_geometry as geom
from . import solver_rt
from .cache import key_digest
from .solver_arrays import KINDS, channel_arrays, link_digest, pack_rays, unpack_rays
from .solver_cache import Layers, cached_arrays, load_arrays, save_arrays

_BINS = 65
_RT_GRID_MIN, _RT_GRID_MAX = 16, 48


class _Simulation(Strict):
    frequencyGHz: float = Field(ge=1, le=100)
    bandwidthMHz: float = Field(ge=0.001, le=1000)
    noiseFigureDb: float = Field(ge=0, le=100)
    duration: float = Field(gt=0, le=86400)
    frames: int = Field(ge=2, le=256)
    gridSize: int = Field(ge=8, le=256)
    coverageMode: Literal["direct", "sionna"] = "direct"
    backend: Literal["analytic", "sionna"]
    device: Literal["cpu", "gpu"] = "cpu"
    quality: Literal["standard", "high"] = "standard"
    rainRate: float = Field(ge=0, le=200)
    reflectionOrder: int = Field(ge=0, le=4)


class _Map(Strict):
    source: str = Field(min_length=1, max_length=120)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    material: Literal["Original", "brick", "glass", "wood"]
    center: list[float] = Field(min_length=2, max_length=2)
    extent: float = Field(gt=0, le=100000)
    groundZ: float = Field(ge=-100000, le=99998.5)


class _Region(Strict):
    center: list[float] = Field(min_length=2, max_length=2)
    extent: float = Field(ge=1, le=500)


class _Study(Strict):
    points: list[Vec3] = Field(max_length=2)
    coverage: _Region | None = None


class _Scene(Strict):
    study: _Study | None = None
    map: _Map | None = None
    materials: surface_materials.Materials | None = None
    name: str = Field(min_length=1, max_length=120)
    stations: list[_Station] = Field(min_length=1, max_length=8)
    receivers: list[_Receiver] = Field(min_length=1, max_length=64)
    panels: list[_Panel] = Field(max_length=8)
    buildings: list[_Building] = Field(max_length=256)
    serving: _Id
    receiver: _Id
    simulation: _Simulation


def _parse(scene, *, include_coverage=True):
    if type(include_coverage) is not bool:
        raise ValueError("include_coverage must be a boolean")
    data = _Scene.model_validate(scene)
    sim = data.simulation
    if data.study and data.study.coverage:
        region = data.study.coverage
        if data.map:
            raise ValueError("Use the registered map's coverage region.")
        if any(abs(v) + region.extent > 1000 for v in region.center):
            raise ValueError("Keep all edges of the coverage square within ±1000 m.")
    if data.map is None:
        if len(data.receivers) > 16:
            raise ValueError("Select at most 16 receivers in a procedural scene.")
    else:
        if data.buildings:
            raise ValueError("A registered map cannot be combined with procedural buildings.")
        if include_coverage and any(abs(x) + data.map.extent > 100000 for x in data.map.center):
            raise ValueError("Map coverage must stay inside the SDK coordinate limits.")
        if include_coverage and sim.gridSize > _RT_GRID_MAX:
            raise ValueError(f"Map coverage requires at most {_RT_GRID_MAX} cells per side.")
        if sim.backend == "analytic" and sim.reflectionOrder:
            raise ValueError("Analytic maps support LOS only. Set reflection order to 0.")
    if include_coverage and sim.coverageMode == "sionna":
        if sim.backend != "sionna":
            raise ValueError("Sionna coverage requires the Sionna RT backend.")
        if not _RT_GRID_MIN <= sim.gridSize <= _RT_GRID_MAX:
            raise ValueError(
                f"Sionna coverage requires {_RT_GRID_MIN}–{_RT_GRID_MAX} cells per side."
            )
    if sim.backend == "analytic" and (sim.device != "cpu" or sim.quality != "standard"):
        raise ValueError("Analytic preview requires CPU and standard quality.")
    if sim.backend == "analytic" and sim.reflectionOrder > 1:
        raise ValueError("Analytic preview supports reflection order 0 or 1. Use Sionna for 2–4.")
    if sim.bandwidthMHz > 250 * sim.frequencyGHz:
        raise ValueError("Bandwidth must be at most one quarter of the carrier frequency.")
    if data.serving not in {t.id for t in data.stations}:
        raise ValueError("Select an existing serving station.")
    if data.receiver not in {r.id for r in data.receivers}:
        raise ValueError("Select an existing receiver.")
    terminals = [*data.stations, *data.receivers, *data.panels]
    ids = [t.id for t in terminals + data.buildings]
    if len(ids) != len(set(ids)):
        raise ValueError("Studio entity IDs must be unique.")
    surface_materials.resolve(data)
    for b in data.buildings:
        if b.position[2] != 0 or min(b.size) < 0.01:
            raise ValueError(f"{b.id}: buildings need base z=0 and dimensions of at least 1 cm.")
    ground = data.map.groundZ if data.map else 0
    if any(t.position[2] <= ground for t in terminals) or any(
        p[2] <= ground for r in data.receivers for p in r.waypoints
    ):
        raise ValueError("Place all radio terminals and waypoints above ground.")
    wavelength = C / (sim.frequencyGHz * 1e9)
    pitch = C / (2 * (sim.frequencyGHz * 1e9 + sim.bandwidthMHz * 5e5))
    for p in data.panels:
        if p.enabled and p.position[2] - ground < pitch * p.rows / 2:
            raise ValueError(f"{p.id}: panel extends below ground. Raise the panel or reduce rows.")
    receiver = next(r for r in data.receivers if r.id == data.receiver)
    positions, _ = geom.track(receiver, np.linspace(0, sim.duration, sim.frames))
    for tx in data.stations:
        if np.min(np.linalg.norm(positions - tx.position, axis=1)) < wavelength:
            raise ValueError(
                f"{tx.id} and {receiver.id} must be at least one wavelength apart "
                f"({wavelength:.4g} m)."
            )
    return data


def validate_scene(scene: dict, *, include_coverage: bool = True) -> dict:
    """Normalize a request and verify any registered map binding before cache lookup."""
    data = _parse(scene, include_coverage=include_coverage)
    if data.map:
        from .map_solver import check_source

        check_source(data.map, surface_materials.resolve(data))
    return data.model_dump(mode="json", exclude_defaults=True)


def preload_presets():
    """Generate only geometry. No radio parameters or propagation results are assumed."""
    from .job import ROOT

    presets = ROOT / "studio" / "dist" / "preset-geometry.json"
    if not presets.is_file():
        return 0
    scenes = json.loads(presets.read_bytes())
    if not isinstance(scenes, list) or len(scenes) > 8:
        raise ValueError("Unexpected project preset count")
    for scene in scenes:
        data = _parse(scene)
        if data.map:
            continue
        bounds = geom.indexed_boxes(data.buildings, Layers(None, False, data))
        solver_rt.preload_mesh(bounds)
    return len(scenes)


def capabilities() -> dict:
    sdk = dt.capabilities()
    reason = ""
    if sdk["sionna_rt"] != sdk["required_rt"]:
        reason = (
            f"Sionna RT {sdk['required_rt']} is optional. See README.md and requirements-rt.txt."
        )
    elif (
        os.name == "nt"
        and not Path(
            os.environ.get("DRJIT_LIBLLVM_PATH", Path(sys.executable).with_name("LLVM-C.dll"))
        ).is_file()
    ):
        reason = "Run docker/windows-llvm.ps1 in the project environment to configure LLVM."
    return {
        "analytic": True,
        "sionna": not reason,
        "sionnaReason": reason,
        "sionnaVersion": sdk["sionna_rt"],
        "sdkVersion": dt.__version__,
        "physicalValidation": "unvalidated",
        "limits": {
            "frames": 256,
            "gridSize": 256,
            "sionnaGridSize": {"min": _RT_GRID_MIN, "max": _RT_GRID_MAX},
            "stations": 8,
            "receivers": 16,
            "mapReceivers": 64,
            "mapGridSize": {"min": 8, "max": _RT_GRID_MAX},
            "panels": 8,
            "buildings": 256,
            "reflectionOrder": {"analytic": 1, "sionna": 4},
        },
    }


def _config(data, rx, velocity):
    """One carrier for ray tracing. Apply the SDK's CFR transform after adding RIS taps."""
    sim = data.simulation
    cfg = dt.SimulationConfig(
        scene=dt.SceneSpec(id="outdoor"),
        radio=dt.RadioConfig(
            frequency_hz=sim.frequencyGHz * 1e9,
            bandwidth_hz=sim.bandwidthMHz * 1e6,
            sample_rate_hz=sim.bandwidthMHz * 1e6,
        ),
        transmitters=[
            dt.Transmitter(name=f"tx{i}", position_m=t.position, power_dbm=t.powerDbm)
            for i, t in enumerate(data.stations)
        ],
        receivers=[
            dt.Receiver(name=f"rx{i}", position_m=p.tolist(), velocity_m_s=velocity[i].tolist())
            for i, p in enumerate(rx)
        ],
        solver=dt.SolverConfig(device=sim.device, max_paths=len(rx)),
        weather=dt.WeatherConfig(
            enabled=sim.rainRate > 0,
            rain_rate_mm_h=sim.rainRate,
            gas_enabled=False,
            fog_enabled=False,
            elevation_mode="auto",
            polarization_tilt_deg=90,
        ),
        outputs=["paths", "cir", "cfr"],
    )
    dt.preflight(cfg, execution=False)
    return cfg


def _panel(c, panel, bounds, rx, velocity, serving, rays):
    from deeptelecom.experiments.panels import panel_paths

    def cache(name, meta, fn):
        return cached_arrays(bounds.layers.entry(name, meta), fn)

    return panel_paths(c, panel, bounds, rx, velocity, serving, rays, cache=cache)


def _response(c, rays):
    """Combine carrier taps coherently via the SDK and bound the temporary delay matrix."""
    r = c.radio.model_copy(update={"subcarriers": _BINS})
    # Each path already includes its segment-wise rain loss.
    link = c.model_copy(update={"radio": r, "weather": dt.WeatherConfig()})
    n, m = len(rays), len(c.transmitters)
    depth = max(1, max(len(paths) for frame in rays for paths in frame))
    block = max(1, 1_000_000 // (_BINS * m * depth))
    h = np.empty((n, m, _BINS), complex)
    for first in range(0, n, block):
        batch = rays[first : first + block]
        tau = np.zeros((len(batch), m, depth))
        taps = np.zeros_like(tau, dtype=complex)
        for i, frame in enumerate(batch):
            for j, paths in enumerate(frame):
                for k, path in enumerate(paths):
                    tau[i, j, k] = path.delay
                    taps[i, j, k] = path.field
        raw = {"valid": tau > 0, "tau_s": tau, "a_raw": taps[:, None, :, None, :]}
        h[first : first + len(batch)] = channels.response(link, raw)["cfr"][:, 0, :, 0, :]
    return h, (r.frequency_hz + channels.offsets(r)) * 1e-6


def _db(power):
    """Use an explicit display floor for disconnected links, never NaN or JSON infinity."""
    if not np.isfinite(power).all():
        raise ValueError("Non-finite channel response. Check node spacing and geometry.")
    return channels.db(np.where(power > 0, power, 1e-30))


def _received(c, rays, response=None):
    """Sum complex fields per tone, then average received power in milliwatts."""
    h, freq = _response(c, rays) if response is None else response
    powers = np.array([t.power_dbm for t in c.transmitters])
    received = np.mean(abs(h) ** 2, axis=2) * 10 ** (powers / 10)
    if not np.isfinite(received).all():
        raise ValueError("Non-finite received power. Check node spacing and geometry.")
    return h, freq, received


def _rt_coverage(c, bounds, size, serving, trace, notify, deps):
    if hasattr(bounds, "probes"):
        grid, outside, clear = bounds.probes(size)
    else:
        grid, outside = geom.coverage_grid(bounds, size)
        clear = geom.clear_of_surfaces(grid, bounds)
    station = c.transmitters[serving]
    distance = np.linalg.norm(grid - station.position_m, axis=1)
    # Match the one-wavelength minimum spacing enforced on trajectory receivers.
    probes = outside & clear & (distance >= C / c.radio.frequency_hz)
    if not probes.any():
        raise ValueError(
            "No grid probe meets the 1 m building and one-wavelength station clearances."
        )
    source = c.model_copy(update={"transmitters": [station]})

    def gains():
        powers = []
        for batch, rays in solver_rt.coverage_batches(
            source, bounds, trace["maxDepth"], grid[probes], trace["sceneSha256"], notify
        ):
            h, _ = _response(batch, rays)
            powers.append(np.mean(abs(h) ** 2, axis=2)[:, 0])
        return {"gains": np.concatenate(powers), "batches": np.int64(len(powers))}

    saved = cached_arrays(bounds.layers.entry("coverage_gain", deps), gains)
    levels = saved["gains"] * (10 ** (np.array([station.power_dbm]) / 10))
    valid = levels > 0
    if not valid.any():
        raise ValueError("Sionna RT detected no serving signal on the outdoor coverage grid.")
    mask = probes.copy()
    mask[probes] = valid
    return {
        **geom.coverage_result(size, mask, channels.db(levels[valid]), "sionna"),
        "sampledCells": len(levels),
        "detectedCells": int(valid.sum()),
        "clearanceM": geom.RT_CLEARANCE,
        "excludedNearSurfaceCells": int((outside & ~clear).sum()),
        "excludedNearStationCells": int((outside & clear & ~probes).sum()),
        "excludedIndoorCells": int((~outside).sum()),
        "sceneSha256": trace["sceneSha256"],
        "maxDepth": trace["maxDepth"],
        "samplesPerSource": trace["samplesPerSource"],
        "batches": int(saved["batches"]),
        "powerDbm": station.power_dbm,
    }


def _results(c, serving, rx, rays, response):
    h, freq, received = response
    signal = received[:, serving]
    interference = np.delete(received, serving, axis=1).sum(axis=1)
    tx = c.transmitters[serving].position_m
    cfr = _db(abs(h[:, serving]) ** 2)
    frames, dominant = [], []
    for i, frame in enumerate(rays):
        paths = sorted(frame[serving], key=lambda tap: tap.delay)
        peak = max(paths, key=lambda tap: abs(tap.field), default=None)
        dominant.append(float(peak.doppler) if peak else 0.0)
        position = rx[i].tolist()
        frames.append(
            {
                "position": position,
                "detected": bool(signal[i] > 0),
                "powerDbm": float(_db(signal[i])),
                "cfrDb": cfr[i].tolist(),
                "paths": [
                    {
                        "points": [tx, *p.vertices, position],
                        "kind": p.kind,
                        "delayNs": float(p.delay * 1e9),
                        "gainDb": float(_db(abs(p.field) ** 2)),
                        "phaseRad": float(np.angle(p.field)),
                        "dopplerHz": float(p.doppler),
                        **({"surfaces": [face for face, _ in p.surfaces]} if p.surfaces else {}),
                    }
                    for p in paths
                ],
            }
        )
    return {
        "interferenceMw": interference.tolist(),
        "stationPowerDbm": np.where(received > 0, _db(received).astype(object), None).tolist(),
        "dopplerHz": dominant,
        "interferenceDbm": _db(interference).tolist(),
        "frequenciesMHz": freq.tolist(),
        "frames": frames,
    }


def _trace_channels(c, data, bounds, rx, velocity, serving, notify, entry):
    sim = data.simulation
    cached = entry.load()
    if cached is not None:
        if sim.backend == "sionna":
            solver_rt.preflight_cached(c, bounds, sim.reflectionOrder)
        arrays = load_arrays(cached)
        trace = json.loads(str(arrays["trace"]))
        if trace:
            trace.update(
                freshLinks=0,
                reusedLinks=len(rx) * len(c.transmitters),
                nativeAccelerationReuses=0,
                isolatedBatches=0,
            )
        notify(0.52, "Restored verified complex paths and frequency response")
        return (
            unpack_rays(arrays),
            (arrays["cfr"], arrays["freq"]),
            trace,
            json.loads(str(arrays["notes"])),
        )
    rays = [[[] for _ in data.stations] for _ in rx]
    notes = []
    trace = {}
    if sim.backend == "sionna":
        trace = solver_rt.trace(c, bounds, sim.reflectionOrder, rays, notify)
        notes.append(
            f"Sionna RT · {sim.device.upper()} · {trace['samplesPerSource']:,} samples per station, "
            f"depth {sim.reflectionOrder}. "
            + ("Registered XML/PLY mesh. " if data.map else "Synthetic slabs and ground. ")
            + "No transmission or diffraction."
        )
    elif data.map:
        notify(0.10, "Testing direct paths against registered triangles")
        bounds.trace(c, rx, velocity, rays)
        notes.append(
            "Analytic map · Friis LOS only, with opaque PLY triangles. No penetration, "
            "reflections or diffraction. Material coefficients do not affect LOS."
        )
    else:
        notify(0.10, "Computing direct and image paths on CPU")
        geom.trace(c, bounds, rx, velocity, rays, sim.reflectionOrder)
        notes.append(
            "Analytic preview · Friis propagation. Each crossed building adds 18 dB for the "
            "first and 6 dB thereafter, capped at 42 dB."
        )
        if sim.reflectionOrder and not bounds.layers.materials:
            notes.append(
                "First-order ground, roof and wall reflections use a −0.5 field coefficient."
            )
    notify(0.52, "Applying quantized surface controls")
    enabled = [p for p in data.panels if p.enabled]
    for p in enabled:
        if not _panel(c, p, bounds, rx, velocity, serving, rays):
            notes.append(f"{p.id} has no unobstructed front-side serving link.")
    if enabled:
        notes.append(
            "RIS · SDK scalar fields focused per frame, with centre visibility and one delay "
            "per panel. Doppler excludes control switching."
        )

    if any(p.phaseDeg for p in enabled):
        notes.append("RIS phase offsets are applied before nearest-state quantization.")
    response = _response(c, rays)
    if entry.job is not None:
        save_arrays(
            entry,
            {
                **pack_rays(rays),
                "cfr": response[0],
                "freq": response[1],
                "trace": np.asarray(json.dumps(trace)),
                "notes": np.asarray(json.dumps(notes)),
            },
        )
    return rays, response, trace, notes


def _coverage(c, sim, bounds, serving, trace, notify):
    station = c.transmitters[serving]
    deps = {
        "geometry": bounds.layers.geometry,
        "mode": sim.coverageMode,
        "size": sim.gridSize,
        "tx": station.position_m,
        "fc": c.radio.frequency_hz,
        "height": geom.PROBE_HEIGHT,
        "extent": geom.EXTENT,
        "weather": c.weather.model_dump(mode="json"),
    }
    if hasattr(bounds, "plane"):
        deps.update(bounds.plane)
    else:
        deps.update(bounds.layers.region)
    if sim.coverageMode == "sionna":
        if bounds.layers.materials:
            deps["roughnessMm"] = {
                k: m.roughnessMm for k, m in bounds.layers.materials.values.items()
            }
        deps.update(
            mesh=trace["sceneSha256"],
            device=sim.device,
            depth=sim.reflectionOrder,
            samples=bounds.layers.samples,
            bandwidth=c.radio.bandwidth_hz,
            clearance=geom.RT_CLEARANCE,
            bins=_BINS,
            seed=c.seed,
        )
    entry = bounds.layers.entry("coverage", {**deps, "powerDbm": station.power_dbm})
    cached = entry.load()
    if cached is not None:
        grid = json.loads(str(load_arrays(cached)["map"]))
        if hasattr(bounds, "plane") and sim.coverageMode == "direct":
            # Direct visibility is material-independent. The provenance points to this run's mesh.
            grid["sceneSha256"] = bounds.binding["solverSha256"]
        return grid
    if sim.coverageMode == "sionna":
        grid = _rt_coverage(c, bounds, sim.gridSize, serving, trace, notify, deps)
    elif hasattr(bounds, "plane"):
        grid = bounds.direct_coverage(c, sim.gridSize, serving)
    else:
        grid = geom.coverage(c, bounds, sim.gridSize, serving)
    if hasattr(bounds, "plane"):
        grid.update(bounds.plane)
    else:
        grid.update(bounds.layers.region)
    if entry.job is not None:
        save_arrays(entry, {"map": np.asarray(json.dumps(grid, allow_nan=False))})
    return grid


def _powered(c, sim, serving, rx, rays, transfer, layers, channels_key):
    """A change to noise figure affects only the final thermal budget and SINR."""
    entry = layers.entry(
        "response",
        {
            "channels": channels_key,
            "serving": serving,
            "txDbm": [tx.power_dbm for tx in c.transmitters],
        },
    )
    cached = entry.load()
    if cached is None:
        response = _received(c, rays, transfer)
        result = _results(c, serving, rx, rays, response)
        if entry.job is not None:
            save_arrays(
                entry,
                {"power": response[2], "display": np.asarray(json.dumps(result, allow_nan=False))},
            )
    else:
        arrays = load_arrays(cached)
        response = (*transfer, arrays["power"])
        result = json.loads(str(arrays["display"]))
    # Keep the linear total so callers can distinguish zero interference from the display floor.
    interference = np.asarray(result["interferenceMw"])
    noise = K_B * 290 * c.radio.bandwidth_hz * 1000 * 10 ** (sim.noiseFigureDb / 10)
    result["noiseDbm"] = float(_db(noise))
    result["sinrDb"] = _db(response[2][:, serving] / (noise + interference)).tolist()
    return result, response


def _annotate_surfaces(data, resolved, serving, rays, result):
    """Join the solver's shape/primitive IDs to the exact original editable surface."""
    if data.simulation.backend == "sionna":
        from .geography import source_xml
        from .materials_rt import display_lookup

        lookup = display_lookup(resolved, source_xml(data.map.source) if data.map else None)
    else:

        def lookup(hit):
            return hit[0] if hit[0] in resolved.bindings else None

    for raw, shown in zip(rays, result["frames"], strict=True):
        ordered = sorted(raw[serving], key=lambda tap: tap.delay)
        for tap, path in zip(ordered, shown["paths"], strict=True):
            if tap.surfaces:
                path["studioSurfaces"] = [lookup(hit) for hit in tap.surfaces]
            elif data.simulation.backend == "analytic" and tap.kind == "reflection":
                path["studioSurfaces"] = [None] * len(tap.vertices)


def _record_products(layers, c, rays, response, result, serving):
    arrays = channel_arrays(c, rays, response, result, serving)
    if any(not np.isfinite(a).all() for a in arrays.values()):
        raise ValueError("Nonfinite Scene channel archive")
    products = {
        "geometrySha256": layers.geometry,
        "linkSha256": link_digest(arrays),
        "coverageRequested": layers.include_coverage,
    }
    if layers.include_coverage:
        products["coverageSha256"] = key_digest(result["coverage"])
    result.update(products)
    job = layers.job
    if job is None:
        return
    np.savez(job.path / "scene-channel.npz", **arrays)
    axes = {
        "cir": "frame,station,tap",
        "cfr": "frame,station,frequency",
        "vertices_m": "frame,station,tap,interaction,ENU",
    }
    invalid = "Zero padding. Use valid and vertex_valid."
    if "surface_index" in arrays:
        axes.update(
            surface_index="frame,station,tap,interaction",
            primitive_index="frame,station,tap,interaction",
            surface_names_utf8="UTF-8 JSON array of surface IDs, indexed by surface_index",
        )
        invalid += " Use -1 for no surface. Local triangle indices refer to the pinned RT mesh."
    if layers.include_coverage:
        axes["coverage_dbm"] = "north,east"
        invalid += " Use coverage_mask for the grid."
    job.write(
        "scene-channel.json",
        {
            "schema": "studio-channel-v1",
            "physicalValidation": "unvalidated",
            **products,
            "axes": axes,
            "kind": list(KINDS),
            "tapOrder": "native order, then enabled RIS panels",
            "invalid": invalid,
            "arrays": {
                name: {"shape": list(a.shape), "dtype": str(a.dtype)} for name, a in arrays.items()
            },
        },
    )


def solve(
    scene: dict,
    progress: Callable[[float, str], None] | None = None,
    *,
    job=None,
    force_recompute=False,
    include_coverage: bool = True,
) -> dict:
    notify = progress or (lambda fraction, message: None)
    notify(0.0, "Validating scene and radio parameters")
    data = _parse(scene, include_coverage=include_coverage)
    sim = data.simulation
    if sim.backend == "sionna":
        if sim.device == "gpu":
            from .device_gate import require_gpu

            require_gpu()
        else:
            availability = capabilities()
            if not availability["sionna"]:
                raise RuntimeError(availability["sionnaReason"])
        notify(0.10, f"Preflighting Sionna RT on {sim.device.upper()}")
    notify(0.10, "Preparing scene geometry")
    layers = Layers(job, force_recompute, data, include_coverage=include_coverage)
    if data.map:
        from .map_solver import prepare

        with prepare(data, layers) as bounds:
            return _calculate(data, bounds, notify)
    bounds = geom.indexed_boxes(data.buildings, layers)
    with solver_rt.prepare(bounds) if sim.backend == "sionna" else nullcontext():
        return _calculate(data, bounds, notify)


def _calculate(data, bounds, notify):
    sim = data.simulation
    layers = bounds.layers
    serving = next(i for i, t in enumerate(data.stations) if t.id == data.serving)
    receiver = next(r for r in data.receivers if r.id == data.receiver)
    times = np.linspace(0, sim.duration, sim.frames)
    rx, velocity = geom.track(receiver, times)
    c = _config(data, rx, velocity)
    panels = [p.model_dump(mode="json") for p in data.panels if p.enabled]
    entry = layers.entry(
        "channels",
        {
            "geometry": layers.geometry,
            "mesh": layers.mesh[0].digest if layers.mesh else None,
            "backend": sim.backend,
            "device": sim.device,
            "quality": sim.quality,
            "order": sim.reflectionOrder,
            "bins": _BINS,
            "config": c.model_dump(mode="json", exclude={"transmitters"}),
            "stations": [t.model_dump(mode="json", exclude={"power_dbm"}) for t in c.transmitters],
            "panels": panels,
            "focus": serving if panels else None,
        },
    )
    rays, transfer, trace, notes = _trace_channels(
        c, data, bounds, rx, velocity, serving, notify, entry
    )
    if sim.device == "gpu":
        notes.append(
            "GPU ray tracing. Cross-device equivalence is unvalidated. Scalar controls and channel reductions run on CPU."
        )
    notify(0.68, "Combining complex paths and computing cochannel interference")
    result, response = _powered(c, sim, serving, rx, rays, transfer, layers, entry.key)
    missing = sum(not frame["detected"] for frame in result["frames"])
    if missing:
        notes.append(
            f"No serving signal at {missing} of {sim.frames} frames. "
            "Disconnected frames use a −300 dB display floor and a zero Doppler placeholder."
        )
    if layers.include_coverage:
        notify(0.82, "Sampling outdoor coverage at 1.5 m")
        result["coverage"] = _coverage(c, sim, bounds, serving, trace, notify)
        notes.extend(_coverage_notes(data, result["coverage"]))
    else:
        notes.append("Coverage was not requested for this analysis.")
    if receiver.sampling == "anchors":
        notes.append(
            "Independent stationary ENU samples, one site per frame. No interpolation. "
            "The frame clock orders snapshots and does not describe physical motion."
        )
    if data.map:
        notes.append(f"Registered map · {data.map.source}, material {data.map.material}.")
        if bounds.binding["groundPartitioned"]:
            notes.append("Munich ground tessellated into coplanar triangles for RT precision.")
    notes += [
        "SINR · 65 tones, fully loaded cochannel stations, 290 K and receiver noise figure. "
        "Doppler follows the strongest tap. Missing power is displayed at −300 dB.",
        "Simulation only. No field validation.",
    ]
    output = {
        **result,
        "times": times.tolist(),
        "backend": sim.backend,
        "trace": trace,
        "notes": notes,
        "physicalValidation": "unvalidated",
    }

    if data.map:
        output["map"] = data.map.model_dump(mode="json")
        output["mapBinding"] = bounds.binding
    if layers.materials:
        _annotate_surfaces(data, layers.materials, serving, rays, output)
        report = surface_materials.evidence(
            layers.materials, sim, include_coverage=layers.include_coverage
        )
        output["materials"] = report
        notes.append(report["note"])
        if layers.job is not None:
            layers.job.write(
                "scene-materials.json",
                {
                    **report,
                    "input": data.materials.model_dump(mode="json"),
                    "sceneSha256": layers.mesh[0].digest if layers.mesh else None,
                    "physicalValidation": "unvalidated",
                },
            )
    layers.check()
    _record_products(layers, c, rays, response, output, serving)
    layers.write_dependencies()
    notify(1.0, "Channel and coverage ready" if layers.include_coverage else "Channel ready")
    return output


def _coverage_notes(data, grid):
    sim = data.simulation
    if sim.coverageMode == "sionna":
        yield (
            f"Coverage · Sionna RT at 1.5 m. {grid['detectedCells']} of {grid['sampledCells']} "
            f"outdoor probes received {data.serving}. Grid pitch {2 * grid['extent'] / sim.gridSize:g} m. "
            f"Serving power in dBm averaged over {_BINS} tones with LOS and specular depth "
            f"{sim.reflectionOrder}. No RIS or interference. "
            f"Probes require {grid['clearanceM']:g} m building clearance. "
            f"{grid['excludedNearSurfaceCells']} outdoor cells were too close to a surface. "
            "Other blanks are indoors, within one wavelength of the station or undetected. "
            "One point per cell. Finite ray sampling may miss reflections."
        )
    elif data.map:
        yield (
            f"Coverage · {grid['detectedCells']} of {grid['sampledCells']} outdoor probes have "
            "serving-station LOS. Friis power in dBm with no bounces, RIS or interference."
        )
    else:
        yield (
            "Coverage · Serving station direct-path estimate at 1.5 m with a 1 m distance floor. "
            "Blockage loss is 18 dB, plus 6 dB per extra building up to 42 dB. No bounces or RIS."
        )
    if data.map:
        yield (
            f"Coverage plane z={grid['planeZ']:g} m ENU, 1.5 m above the specified datum. "
            "Probes require mesh support below, open sky above and 1 m surface clearance. "
            "This is a fixed-height slice, not terrain following."
        )
