"""Prepare local ENU map previews from verified Bridge geometry, without importing an RT engine."""

from __future__ import annotations

import hashlib
import json
import math
import re
import tempfile
import threading
from importlib.metadata import PackageNotFoundError
from pathlib import Path

from . import geography as geo
from .job import ROOT, digest, put_json, read_json

MAPS = ROOT / "outputs" / "studio" / "maps"
MATERIALS = ("Original", "brick", "glass", "wood")
_VERSION = "studio-map-v1"
_PREPARE = threading.Lock()


def list_maps():
    """Keep both named choices discoverable when a browser has no local assets."""
    sources = geo.city_sources()
    try:
        munich = geo.source_xml("Munich").is_file()
    except (OSError, PackageNotFoundError):
        munich = False
    result = [
        dict(
            source="Zijingang",
            kind="zijingang",
            available="Zijingang" in sources,
            label="Zijingang",
        ),
        dict(source="Munich", kind="munich", available=munich, label="Munich"),
    ]
    for name in sources:
        if name not in {"Zijingang", "Munich"}:
            result.append(dict(source=name, kind="custom", available=True, label=name))
    return result


def geometry_profile(paths):
    """Triangle bounds and a projected-area estimate of the lower horizontal surface.

    Use the lower fifth of horizontal plan area to pick the floor below roofs.
    Neither a single low vertex nor a heavily tessellated wall determines ground.
    Only vertices used by nondegenerate triangles contribute to the site bounds.
    """
    import numpy as np

    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    heights, weights = [], []
    for mesh in paths:
        xyz, indices = geo.read_triangles(mesh)
        for start in range(0, len(indices), 65536):
            tri = xyz[indices[start : start + 65536]].astype(np.float64)
            normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            area = np.linalg.norm(normal, axis=1)
            valid = area > 0
            if not valid.any():
                continue
            points = tri[valid].reshape(-1, 3)
            low = np.minimum(low, points.min(axis=0))
            high = np.maximum(high, points.max(axis=0))
            projected = np.abs(normal[:, 2])
            level = valid & (projected >= area * 0.9)
            if level.any():
                heights.append(tri[level, :, 2].mean(axis=1))
                weights.append(projected[level])
    if not np.isfinite(low).all():
        raise ValueError("Map has no nondegenerate triangles")
    if np.maximum(np.abs(low), np.abs(high)).max() > 1e6:
        raise ValueError("Expected local ENU coordinates in metres")
    ground = float(low[2])
    if heights:
        z = np.concatenate(heights)
        order = z.argsort()
        cumulative = np.cumsum(np.concatenate(weights)[order])
        ground = float(z[order[np.searchsorted(cumulative, cumulative[-1] * 0.2)]])
    return {
        "bounds": {"min": low.tolist(), "max": high.tolist()},
        "groundZ": ground,
        "center": ((low[:2] + high[:2]) / 2).tolist(),
        "extent": float((high[:2] - low[:2]).max() / 2),
    }


def _layout(source, profile):
    tx, rx = geo.coordinates(source, "Scene defaults", editor=True)
    generated = not tx or not rx
    if generated:
        # Start next to an existing node, or around the mesh centre if none are present.
        low, high = profile["bounds"]["min"], profile["bounds"]["max"]
        axis = int(high[1] - low[1] > high[0] - low[0])
        origin = (tx or rx or [profile["center"]])[0][:2]
        step = min(20.0, profile["extent"] / 3)

        def point(direction, height):
            xy = list(origin)
            if not low[axis] <= xy[axis] + direction * step <= high[axis]:
                direction = -direction
            xy[axis] += direction * step
            return [*xy, profile["groundZ"] + height]

        tx = tx or [point(-1, min(10, max(2.5, (high[2] - profile["groundZ"]) * 0.65)))]
        rx = rx or [point(1, 1.5)]
    # A large campus can include a kilometre-scale ground apron and remote probes.
    # Keep all coordinates but frame nearby links at a useful default grid resolution.
    middle = [sum(p[i] for p in tx) / len(tx) for i in (0, 1)]
    near = [p for p in rx if math.dist(p[:2], middle) <= 200]
    local = [*tx, *(near or [min(rx, key=lambda p: math.dist(p[:2], middle))])]
    low = [min(p[i] for p in local) for i in (0, 1)]
    high = [max(p[i] for p in local) for i in (0, 1)]
    center = [(low[i] + high[i]) / 2 for i in (0, 1)]
    half = max(high[i] - low[i] for i in (0, 1)) * 0.6
    extent = max(1, min(80, profile["extent"]), math.ceil(half / 10) * 10)
    return tx, rx, generated, center, extent


def _key(original, material):
    return hashlib.sha256(f"{_VERSION}|{original}|{material}".encode()).hexdigest()


def _receipt(record):
    payload = json.dumps(record, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _safe(key, name):
    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{64}", key):
        raise FileNotFoundError()
    path = MAPS / key / name
    if path.resolve() != path.absolute():
        raise ValueError("Linked preview files are not supported")
    return path


def _record(key):
    item = read_json(_safe(key, "preview.json"))
    record = item["record"]
    if _key(record["original"], record["material"]) != key or item["sha256"] != _receipt(record):
        raise ValueError("Map preview metadata failed integrity checks")
    return record


def _layer(key, index, record):
    layers = record["meshes"]
    if type(index) is not int or not 0 <= index < len(layers):
        raise FileNotFoundError()
    path = _safe(key, f"{index}.ply")
    if not path.is_file() or digest(path) != layers[index]["sha256"]:
        raise ValueError("Map preview mesh failed integrity checks")
    return path


def mesh_path(key: str, index: int) -> Path:
    """Read-only access by opaque URL key and numeric layer, never a user filename."""
    return _layer(key, index, _record(key))


def mesh_bytes(key: str, index: int) -> bytes:
    return mesh_path(key, index).read_bytes()


def _build(xml, original, material, key):
    from deeptelecom.scenes import inspect_xml

    MAPS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=MAPS) as temp:
        local = Path(temp)
        checked, _, groups = geo.prepare_mesh(xml, material, local)
        if checked.digest != original:
            raise ValueError("Map changed during preparation")
        folder = local / "preview"
        meshes = geo.write_layers(groups, folder, f"/api/maps/{key}/mesh")
        profile = geometry_profile(folder / f"{i}.ply" for i in range(len(meshes)))
        if inspect_xml(xml).digest != original:
            raise ValueError("Map changed during preparation")
        record = dict(original=original, material=material, profile=profile, meshes=meshes)
        put_json(folder / "preview.json", {"record": record, "sha256": _receipt(record)})
        try:
            folder.rename(MAPS / key)
        except OSError:
            # Another local Studio process may already have published this same key.
            if not _safe(key, "preview.json").is_file():
                raise


def prepare_map(source: str, material: str = "Original"):
    """Resolve real geometry for editing. The map identity always refers to the original XML."""
    from deeptelecom.scenes import inspect_xml

    from .materials_rt import map_surfaces
    from .surface_index import named_surfaces

    if not isinstance(source, str) or not any(
        m["source"] == source and m["available"] for m in list_maps()
    ):
        raise ValueError("Choose an available map or import a local Bridge ZIP")
    if not isinstance(material, str) or material not in MATERIALS:
        raise ValueError("Unsupported map material")
    xml = geo.source_xml(source)
    original = inspect_xml(xml).digest
    key = _key(original, material)
    with _PREPARE:
        if not _safe(key, "preview.json").is_file():
            _build(xml, original, material, key)
        record = _record(key)
        for index in range(len(record["meshes"])):
            _layer(key, index, record)
    profile = record["profile"]
    tx, rx, generated, center, extent = _layout(source, profile)
    return {
        "map": dict(
            source=source,
            sha256=original,
            material=material,
            center=center,
            extent=extent,
            groundZ=profile["groundZ"],
        ),
        "bounds": profile["bounds"],
        "meshes": record["meshes"],
        "surfaces": named_surfaces(original, map_surfaces(xml, material)),
        "tx_m": tx,
        "rx_m": rx,
        "generatedLayout": generated,
    }
