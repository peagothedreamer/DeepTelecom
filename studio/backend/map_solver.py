"""Registered Bridge geometry for Studio. The RT solver always sees the entire asset."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from deeptelecom.channels import C
from deeptelecom.scenes import inspect_xml

from . import geography
from . import solver_geometry as geom
from .cache import key_digest
from .solver_cache import cached_arrays, load_arrays, save_arrays

_LEAF = 24
# Explicit finite segment endpoint tolerance in metres. Contact at the
# mounted terminal itself is not a blocker between the two endpoints.
_CONTACT = 1e-6


def check_source(binding, resolved=None):
    """Only the registry may supply paths. Pin XML and every PLY byte."""
    xml = geography.source_xml(binding.source)
    if inspect_xml(xml).digest != binding.sha256:
        raise ValueError("The registered map has changed. Reload the map before solving.")
    if resolved:
        from .materials_rt import check_map

        check_map(xml, resolved)


def _envelope(data, *, include_coverage=True):
    points = []
    if include_coverage:
        centre = np.asarray(data.map.center)
        points.extend([centre - data.map.extent, centre + data.map.extent])
    receiver = next(r for r in data.receivers if r.id == data.receiver)
    points.extend(t.position[:2] for t in [*data.stations, receiver, *data.panels])
    points.extend(p[:2] for p in receiver.waypoints)
    return np.min(points, axis=0) - geom.RT_CLEARANCE, np.max(points, axis=0) + geom.RT_CLEARANCE


def _spread(x):
    """Interleave x and y bits for spatial locality only, never snap mesh vertices."""
    x = (x | (x << 8)) & 0x00FF00FF
    x = (x | (x << 4)) & 0x0F0F0F0F
    x = (x | (x << 2)) & 0x33333333
    return (x | (x << 1)) & 0x55555555


def _index(groups, low, high, layers):
    """Conservative XY broad phase for straight segments and vertical probe columns.

    All possible straight segments are contained in the envelope of the endpoints.
    Reflected RT paths can leave this envelope and never use this reduced index.
    """
    blocks = []
    count = total = 0
    for meshes in groups.values():
        for path in meshes:
            layers.check()
            vertices, indices = geography.read_triangles(path)
            total += len(indices)
            for start in range(0, len(indices), 65536):
                tri = vertices[indices[start : start + 65536]]
                xy = tri[:, :, :2].astype(float)
                mask = ((xy.min(1) <= high) & (xy.max(1) >= low)).all(1)
                if mask.any():
                    blocks.append(tri[mask])
                    count += len(blocks[-1])
                    if count > 3_000_000:
                        raise ValueError(
                            "Over 3 million candidate triangles. Reduce the map extent."
                        )
    if not blocks:
        raise ValueError("No map surface intersects the requested area.")
    tri = np.concatenate(blocks)
    del blocks
    centres = tri[:, :, :2].mean(1, dtype=float)
    bins = np.clip((centres - low) * (65535 / (high - low)), 0, 65535).astype(np.uint32)
    order = np.argsort(_spread(bins[:, 0]) | (_spread(bins[:, 1]) << 1), kind="stable")
    tri = tri[order]
    offsets = np.arange(0, len(tri), _LEAF)
    return {
        "triangles": tri,
        "total": np.int64(total),
        "low": np.minimum.reduceat(tri.min(1), offsets).astype(float),
        "high": np.maximum.reduceat(tri.max(1), offsets).astype(float),
    }


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def _inside(edges, normals, offsets):
    # The sign of each edge function is independent of triangle winding.
    return np.stack([_dot(np.cross(edges[:, j], offsets[:, j]), normals) for j in range(3)], axis=1)


def _intersections(tri, start, end):
    """Two-sided finite segment tests. Include edges and coplanar overlaps."""
    if not len(tri):
        return False
    delta = end - start
    length = np.linalg.norm(delta)
    if length <= 2 * _CONTACT:
        return False
    trim = _CONTACT / length
    edges = np.roll(tri, -1, axis=1) - tri
    normal = np.cross(edges[:, 0], edges[:, 1])
    n2 = _dot(normal, normal)
    div = normal @ delta
    num = _dot(normal, tri[:, 0] - start)
    t = np.divide(num, div, out=np.zeros_like(num), where=div != 0)
    valid = (t > trim) & (t < 1 - trim)
    if valid.any():
        offset = start + t[valid, None] * delta
        side = _inside(edges[valid], normal[valid], offset[:, None] - tri[valid])
        if np.any((side >= -1e-12 * n2[valid, None]).all(1)):
            return True
    # Clip a coplanar segment to the three triangle half-planes. This handles
    # a path coinciding with a wall, even when both endpoints are off the wall.
    coplanar = (n2 > 0) & (div == 0) & (num == 0)
    if not coplanar.any():
        return False
    a = _inside(edges[coplanar], normal[coplanar], start - tri[coplanar])
    b = _inside(edges[coplanar], normal[coplanar], end - tri[coplanar])
    crossing = np.divide(a, a - b, out=np.zeros_like(a), where=a != b)
    first = np.where(a < b, crossing, trim).max(1)
    last = np.where(a > b, crossing, 1 - trim).min(1)
    return bool(
        np.any(
            (np.maximum(first, trim) <= np.minimum(last, 1 - trim)) & ~((a == b) & (a < 0)).any(1)
        )
    )


def _near(tri, point):
    """Exact perpendicular or nearest-edge distance to each 3D triangle."""
    if not len(tri):
        return False
    edges = np.roll(tri, -1, axis=1) - tri
    normal = np.cross(edges[:, 0], edges[:, 1])
    offset = point - tri
    limit = geom.RT_CLEARANCE**2
    n2 = _dot(normal, normal)
    inside = (_inside(edges, normal, offset) >= 0).all(1)
    if np.any(inside & (_dot(normal, offset[:, 0]) ** 2 < limit * n2)):
        return True
    span = (edges * edges).sum(2)
    t = np.divide((edges * offset).sum(2), span, out=np.zeros_like(span), where=span > 0)
    delta = offset - np.clip(t, 0, 1)[:, :, None] * edges
    return bool(np.any(((delta * delta).sum(2) < limit) & (n2[:, None] > 0)))


class MapSurface:
    """Read-only original triangles for LOS, RIS phase-centre visibility and probe masks."""

    def __init__(self, data, layers, groups, binding):
        self.layers = layers
        self.binding = binding
        self.plane = {
            "center": data.map.center,
            "extent": data.map.extent,
            "groundZ": data.map.groundZ,
            "planeZ": data.map.groundZ + geom.PROBE_HEIGHT,
        }
        low, high = _envelope(data, include_coverage=layers.include_coverage)
        entry = layers.entry(
            "map_index",
            {
                "geometry": layers.geometry,
                "low": low.tolist(),
                "high": high.tolist(),
                "leaf": _LEAF,
            },
        )
        cached = entry.load()
        if cached is None:
            index = _index(groups, low, high, layers)
            save_arrays(entry, index)
        else:
            index = load_arrays(cached)
            layers.mesh_verified = True
        self.tri = index["triangles"]
        self.low, self.high = index["low"], index["high"]
        self.zmin = self.low[:, 2].min() - 1
        self.zmax = self.high[:, 2].max() + 1
        binding.update(triangles=int(index["total"]), indexedTriangles=len(self.tri))

    def _query(self, low, high):
        # AABB tests are broad phase only. Visibility, support and clearances
        # are decided by the original PLY triangles, in double precision.
        keep = ((self.low <= high) & (self.high >= low)).all(1)
        ids = (np.flatnonzero(keep)[:, None] * _LEAF + np.arange(_LEAF)).ravel()
        tri = self.tri[ids[ids < len(self.tri)]].astype(float)
        overlaps = ((tri.min(1) <= high) & (tri.max(1) >= low)).all(1)
        return tri[overlaps]

    def visible(self, origin, targets):
        results = np.empty(len(targets), bool)
        for i, target in enumerate(targets):
            if i % 32 == 0:
                self.layers.check()
            tri = self._query(np.minimum(origin, target), np.maximum(origin, target))
            results[i] = not _intersections(tri, origin, target)
        return results

    def _probe_mask(self, size):
        extent = self.plane["extent"]
        cx, cy = self.plane["center"]
        axis = (np.arange(size) + 0.5) * (2 * extent / size) - extent
        x, y = np.meshgrid(axis + cx, axis + cy)
        grid = np.column_stack([x.ravel(), y.ravel(), np.full(size**2, self.plane["planeZ"])])
        outside, clear = np.zeros((2, len(grid)), bool)
        for i, p in enumerate(grid):
            if i % 32 == 0:
                self.layers.check()
            below = np.array([*p[:2], min(self.zmin, p[2])])
            above = np.array([*p[:2], max(self.zmax, p[2])])
            column = self._query(below, above)
            outside[i] = _intersections(column, below, p) and not _intersections(column, p, above)
            if outside[i]:
                neighbours = self._query(p - geom.RT_CLEARANCE, p + geom.RT_CLEARANCE)
                clear[i] = not _near(neighbours, p)
        return {"grid": grid, "outside": outside, "clear": clear}

    def probes(self, size):
        entry = self.layers.entry(
            "map_probes",
            {
                "geometry": self.layers.geometry,
                "size": size,
                **self.plane,
                "clearance": geom.RT_CLEARANCE,
            },
        )
        values = cached_arrays(entry, lambda: self._probe_mask(size))
        if not values["outside"].any():
            raise ValueError(
                "No open-sky map probes have a mesh surface below the specified plane."
            )
        return values["grid"], values["outside"], values["clear"]

    def relative_link(self, link):
        ground = self.plane["groundZ"]
        if not ground:
            return link

        def translate(item):
            x, y, z = item.position_m
            return item.model_copy(update={"position_m": [x, y, z - ground]})

        return link.model_copy(
            update={
                "ris": translate(link.ris),
                "transmitters": [translate(t) for t in link.transmitters],
                "receivers": [translate(r) for r in link.receivers],
            }
        )

    def trace(self, c, rx, velocity, rays):
        fc = c.radio.frequency_hz
        for s, station in enumerate(c.transmitters):
            tx = np.asarray(station.position_m)
            entry = self.layers.entry(
                "paths",
                {
                    "mode": "mesh-los",
                    "geometry": self.layers.geometry,
                    "tx": tx.tolist(),
                    "rx": rx.tolist(),
                },
            )
            visible = cached_arrays(entry, lambda tx=tx: {"los": self.visible(tx, rx)})["los"]
            delta = rx - tx
            distance = np.linalg.norm(delta, axis=1)
            direct = C / (4 * np.pi * fc * distance) * 10 ** (-geom.rain(c, delta) / 20)
            direct = direct * np.exp(-2j * np.pi * fc * distance / C)
            shift = geom.doppler(fc, delta, velocity)
            for i in np.flatnonzero(visible):
                rays[i][s].append(geom.Ray("los", [], distance[i] / C, direct[i], shift[i]))

    def direct_coverage(self, c, size, serving):
        station = c.transmitters[serving]
        tx = np.asarray(station.position_m)
        grid, outside, clear = self.probes(size)
        probes = outside & clear & (np.linalg.norm(grid - tx, axis=1) >= C / c.radio.frequency_hz)
        entry = self.layers.entry(
            "coverage_segments",
            {
                "mode": "mesh-los",
                "geometry": self.layers.geometry,
                **self.plane,
                "size": size,
                "tx": tx.tolist(),
                "fc": c.radio.frequency_hz,
                "clearance": geom.RT_CLEARANCE,
            },
        )
        visible = cached_arrays(entry, lambda: {"los": self.visible(tx, grid[probes])})["los"]
        mask = probes.copy()
        mask[probes] = visible
        if not mask.any():
            raise ValueError(
                "No outdoor map probe has serving-station LOS. Check the selected area."
            )
        delta = grid[mask] - tx
        distance = np.linalg.norm(delta, axis=1)
        power = station.power_dbm + 20 * np.log10(C / (4 * np.pi * c.radio.frequency_hz * distance))
        return {
            **geom.coverage_result(size, mask, power - geom.rain(c, delta), "direct"),
            "sampledCells": int(probes.sum()),
            "detectedCells": int(mask.sum()),
            "excludedIndoorCells": int((~outside).sum()),
            "excludedNearSurfaceCells": int((outside & ~clear).sum()),
            "excludedNearStationCells": int((outside & clear & ~probes).sum()),
            "clearanceM": geom.RT_CLEARANCE,
            "powerDbm": station.power_dbm,
            "sceneSha256": self.binding["solverSha256"],
        }


@contextmanager
def prepare(data, layers):
    """Bind fresh, verified XML/PLY geometry before consulting any propagation cache."""
    spec = data.map
    xml = geography.source_xml(spec.source)
    with TemporaryDirectory(prefix="dt-map-") as tmp:
        private = Path(tmp)
        original, asset, groups = geography.prepare_mesh(xml, spec.material, private)
        if original.digest != spec.sha256:
            raise ValueError("The registered map has changed. Reload the map before solving.")
        if original.geometry != asset.geometry or not groups:
            raise ValueError("The material binding changed map geometry.")
        local = asset
        partition = None
        if spec.source == "Munich" and data.simulation.backend == "sionna":
            if spec.material == "Original":
                import shutil

                folder = private / "geometry"
                shutil.copytree(xml.parent / "meshes", folder / "meshes")
                shutil.copyfile(xml, folder / "scene.xml")
            local, partition = geography.partition_munich_ground(private)
            if local.materials != asset.materials:
                raise ValueError("Unexpected material change during Munich ground subdivision.")
        binding = {
            "source": spec.source,
            "sourceSha256": original.digest,
            "material": spec.material,
            "assetSha256": asset.digest,
            "geometrySha256": asset.geometry,
            "materialsSha256": asset.materials,
            "solverSha256": local.digest,
            "groundPartitioned": partition is not None,
            "meshes": sum(map(len, groups.values())),
        }
        layers.geometry = key_digest(binding)
        if layers.materials:
            from .materials_rt import bind_map, check_map

            check_map(xml, layers.materials)
            if partition is not None and any(
                k.startswith("mesh:part:") and k.endswith(":mesh-ground")
                for k in layers.materials.bindings
            ):
                raise ValueError(
                    "The subdivided Munich ground supports whole-shape material binding only."
                )
            if data.simulation.backend == "sionna":
                local = bind_map(local, private / "bindings", layers.materials)
                binding["solverSha256"] = local.digest
                binding["solverMaterialsSha256"] = local.materials
        # A finite per-receiver candidate allowance, independent of triangle
        # count. The SDK separately enforces the actual sample and memory caps.
        layers.mesh = local, 256
        bounds = MapSurface(data, layers, groups, binding)
        if layers.job is not None:
            layers.job.write(
                "map-binding.json", {**binding, **bounds.plane, "subdivision": partition}
            )
        yield bounds
        # A concurrent asset replacement must never publish newly stale layers.
        check_source(spec)
