"""Pinned, per-surface Studio meshes and local Bridge overrides for Sionna RT."""

from __future__ import annotations

import shutil
from bisect import bisect_right
from collections import defaultdict
from xml.etree import ElementTree as ET

import numpy as np

from deeptelecom.config import MaterialSpec
from deeptelecom.scenes import _write_mesh, digest, inspect_xml

from . import materials_parts
from .materials import roughness

_GROUND_GRID = range(-300, 300, 40)


def material_id(key):
    return "studio-" + key


def _slab_shape(key):
    return "mesh-slab-" + material_id(key) if key else "mesh-blocks"


def mesh_key(resolved):
    """Only properties baked into the mesh. Roughness is evaluated per bounce."""
    return {
        "faces": [resolved.bindings.get(face) for face in resolved.faces],
        "slabs": {
            key: [m.epsilonR, m.conductivitySm, m.thicknessM] for key, m in resolved.values.items()
        },
    }


def _slab(scene, mid, material, *, first=False):
    if material is None:
        default = MaterialSpec()
        values = default.relative_permittivity, default.conductivity_s_m, default.thickness_m
    else:
        values = material.epsilonR, material.conductivitySm, material.thicknessM
    bsdf = ET.Element("bsdf", type="radio-material", id=mid)
    if first:
        scene.insert(0, bsdf)
    else:
        scene.append(bsdf)
    names = ("relative_permittivity", "conductivity", "thickness")
    for name, value in zip(names, values, strict=True):
        ET.SubElement(bsdf, "float", name=name, value=str(value))


def geometry(bounds, folder, resolved=None):
    """Group outward faces by radio material. A bare request retains its byte-identical XML/PLY."""
    from .solver_geometry import faces

    groups = defaultdict(list)
    for index, (low, high, axis, sign) in enumerate(faces(bounds)):
        key = resolved.bindings.get(resolved.faces[index]) if resolved else None
        if index == 0:
            # Small ground triangles keep float32 intersections within the SDK angle tolerance.
            for x in _GROUND_GRID:
                for y in _GROUND_GRID:
                    groups[key].append(((x, y, 0), (40, 0, 0), (0, 40, 0)))
            continue
        u, v = np.diag(high - low)[[(axis + 1) % 3, (axis + 2) % 3]]
        if sign < 0:
            u, v = v, u
        groups[key].append((low, u, v))
    scene = ET.Element("scene", version="3.0.0")
    for i, (key, planes) in enumerate(groups.items()):
        mid = material_id(key) if key else "material-0"
        _slab(scene, mid, resolved.values[key] if key else None)
        filename = f"surface-{i}.ply" if key else "blocks.ply"
        _write_mesh(planes, folder / filename)
        shape_id = _slab_shape(key)
        shape = ET.SubElement(scene, "shape", type="ply", id=shape_id)
        ET.SubElement(shape, "string", name="filename", value=filename)
        ET.SubElement(shape, "boolean", name="face_normals", value="true")
        ET.SubElement(shape, "ref", id=mid, name="bsdf")
    path = folder / "scene.xml"
    ET.ElementTree(scene).write(path, encoding="utf-8")
    return inspect_xml(path), sum(map(len, groups.values()))


def _shapes(root):
    """XML shape IDs are stable across runs. Unnamed PLYs retain their document order."""
    result = {}
    for i, shape in enumerate(root.findall("shape")):
        sid = shape.get("id") or f"mesh-unnamed-{i}"
        if sid in result or len(sid) > 507:
            raise ValueError(
                "Bridge material edits require unique shape IDs of at most 507 characters."
            )
        result[sid] = shape
    return result


def map_surfaces(xml, material="Original"):
    """Preserve geography.write_layers group order and triangle offsets in the preview."""

    root = ET.parse(xml).getroot()
    definitions = {node.get("id"): node for node in root.iter("bsdf")}
    result, layers, offsets = [], {}, defaultdict(int)
    for sid, shape in _shapes(root).items():
        original = shape.find("ref").attrib["id"]
        bsdf = definitions[original]
        kind = bsdf.find("string[@name='type']")
        itu = kind.get("value") if kind is not None else None
        label = material if itu == "concrete" and material != "Original" else itu or original
        layer = layers.setdefault(label, len(layers))
        count = materials_parts.face_count(xml.parent / materials_parts.filename(shape))
        item = {
            "surface": "mesh:" + sid,
            "name": shape.get("name") or sid.removeprefix("mesh-"),
            "material": original,
            "ituType": itu,
            "layer": layer,
            "firstFace": offsets[layer],
            "faceCount": count,
        }
        for key, name in (
            ("thickness", "thicknessM"),
            ("relative_permittivity", "epsilonR"),
            ("conductivity", "conductivitySm"),
        ):
            node = bsdf.find(f"float[@name='{key}']")
            if node is not None:
                value = float(node.get("value"))
                if np.isfinite(value):
                    item[name] = value
        result.append(item)
        offsets[layer] += count
    return result


def check_map(xml, resolved):
    if resolved:
        materials_parts.ranges(xml, _shapes(ET.parse(xml).getroot()), resolved)


def bind_map(local, folder, resolved):
    """The global ITU replacement runs first. Explicit bindings win in this private copy."""
    if folder.exists() and any(folder.iterdir()):
        raise ValueError("A private empty directory is required for Bridge surface assignment.")
    doc = ET.parse(local.path)
    root = doc.getroot()
    shapes = _shapes(root)
    parts = materials_parts.ranges(local.path, shapes, resolved)
    if parts and any(
        materials_parts.filename(s).parts[0].casefold() == "studio-parts" for s in shapes.values()
    ):
        raise ValueError("A Bridge mesh already uses the reserved Studio parts directory.")
    existing = {node.get("id", "").removeprefix("mat-") for node in root.iter("bsdf")}
    for key in sorted(resolved.values):
        mid = material_id(key)
        if mid in existing:
            raise ValueError("Studio material ID collides with a Bridge radio material.")
        # Mitsuba resolves references in document order.
        _slab(root, mid, resolved.values[key], first=True)
    for index, (sid, shape) in enumerate(shapes.items()):
        shape.set("id", sid)
        name = materials_parts.filename(shape)
        source = local.path.parent / name
        key = resolved.bindings.get("mesh:" + sid)
        if sid in parts:
            plan = materials_parts.groups(
                sid, index, materials_parts.face_count(source), key, parts[sid]
            )
            if len(plan) > 1:
                root.remove(shape)
                root.extend(materials_parts.split(source, folder, shape, index, plan, material_id))
                continue
            key = plan[0].key
        if key:
            shape.find("ref").set("id", material_id(key))
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            shutil.copyfile(source, dest)
        if parts and digest(dest.read_bytes()) != digest(source.read_bytes()):
            raise ValueError("An unassigned mesh changed during Bridge material binding.")
    _shapes(root)
    path = folder / "scene.xml"
    doc.write(path, encoding="utf-8")
    asset = inspect_xml(path)
    if (not parts and asset.geometry != local.geometry) or inspect_xml(local.path) != local:
        raise ValueError("Bridge geometry changed while assigning surface materials.")
    return asset


def display_lookup(resolved, original_xml=None):
    """Invert grouping once per result. Leave native hit identities intact for field replay."""
    ends = defaultdict(list)
    labels = defaultdict(list)

    def append(sid, length, label):
        offset = ends[sid][-1] if ends[sid] else 0
        ends[sid].append(offset + length)
        labels[sid].append(label)

    if resolved and resolved.faces:
        for face in resolved.faces:
            key = resolved.bindings.get(face)
            if key:
                count = 2 * len(_GROUND_GRID) ** 2 if face == "ground" else 2
                append(_slab_shape(key), count, face)
    elif resolved and original_xml is not None:
        from pathlib import Path

        original_xml = Path(original_xml)
        shapes = _shapes(ET.parse(original_xml).getroot())
        parts = materials_parts.ranges(original_xml, shapes, resolved)
        for index, (sid, shape) in enumerate(shapes.items()):
            surface = "mesh:" + sid
            key = resolved.bindings.get(surface)
            if sid in parts:
                total = materials_parts.face_count(
                    original_xml.parent / materials_parts.filename(shape)
                )
                for group in materials_parts.groups(sid, index, total, key, parts[sid]):
                    for first, end, label in group.segments:
                        append(group.sid, end - first, label)
            elif key:
                # All triangles inherit this assignment, including a tessellated Munich ground.
                append(sid, float("inf"), surface)
    elif resolved and not any(k.startswith("mesh:part:") for k in resolved.bindings):
        for surface in resolved.bindings:
            append(surface.removeprefix("mesh:"), float("inf"), surface)

    def lookup(hit):
        sid, primitive = hit
        if (
            sid not in ends
            or isinstance(primitive, bool)
            or not isinstance(primitive, (int, np.integer))
            or primitive < 0
        ):
            return None
        index = bisect_right(ends[sid], primitive)
        return labels[sid][index] if index < len(labels[sid]) else None

    return lookup


def display_surface(resolved, hit):
    """Convenience for a single box or whole-mesh hit without access to the original XML."""
    return display_lookup(resolved)(hit)


def shape_table(local, resolved):
    """Index native hits by XML shape, never persist a process-local numeric handle."""
    rms = {material_id(k): m.roughnessMm for k, m in resolved.values.items()}
    return [
        (sid, rms.get(shape.find("ref").attrib["id"], 0.0))
        for sid, shape in _shapes(ET.parse(local.path).getroot()).items()
    ]


def coherent_factor(frequency_hz, tx, rx, vertices, heights):
    """Specular turns give cos(incidence) = |u_in - u_out| / 2 at each bounce."""
    if not any(heights):
        return 1.0
    legs = np.diff(np.asarray([tx, *vertices, rx], dtype=float), axis=0)
    lengths = np.linalg.norm(legs, axis=1)
    if (lengths <= 0).any():
        raise ValueError("A zero-length leg has no incidence angle.")
    directions = legs / lengths[:, None]
    cosines = np.linalg.norm(np.diff(directions, axis=0), axis=1) / 2
    return float(np.prod(roughness(frequency_hz, cosines, np.asarray(heights))))


def _primitive_hits(mesh, points, incoming, outgoing):
    """Recover coplanar native primitives from the SDK's saved, specular hit positions.

    The SDK exports object IDs and vertices but not triangle IDs. At a shared
    edge either incident triangle is acceptable only with the same reflection
    normal. A missing geometric match is never interpreted as free space.
    """
    from scipy.spatial import cKDTree

    xyz = mesh.vertex_positions_buffer().numpy().reshape(-1, 3)
    indices = mesh.faces_buffer().numpy().reshape(-1, 3)
    triangles = xyz[indices]
    # Most hits resolve among nearby centroids. Include long skinny triangles
    # and large ground planes in a second, complete bounding-box search on miss.
    nearest = cKDTree(triangles.mean(axis=1)).query(points, k=min(16, len(indices)))[1]
    nearest = nearest.reshape(len(points), -1)
    low = high = None
    result = []
    for point, before, after, ids in zip(points, incoming, outgoing, nearest, strict=True):
        tol = max(2e-5, float(np.abs(point).max()) * 2e-6)
        for attempt in range(2):
            if attempt:
                if low is None:
                    low, high = triangles.min(1), triangles.max(1)
                ids = np.flatnonzero(((low <= point + tol) & (high >= point - tol)).all(1))
            tri = triangles[ids].astype(float)
            edges = np.roll(tri, -1, axis=1) - tri
            normal = np.cross(edges[:, 0], edges[:, 1])
            area = np.linalg.norm(normal, axis=1)
            normal /= np.where(area > 0, area, 1)[:, None]
            plane = abs(np.sum((point - tri[:, 0]) * normal, axis=1))
            side = np.sum(np.cross(edges, point - tri) * normal[:, None], axis=2)
            inside = (side >= -tol * np.linalg.norm(edges, axis=2)).all(1)
            reflected = before - 2 * (normal @ before)[:, None] * normal
            mismatch = np.linalg.norm(reflected - after, axis=1)
            matches = np.flatnonzero((area > 0) & (plane <= tol) & inside & (mismatch <= 1e-3))
            if len(matches):
                chosen = matches[np.argmin(plane[matches] + tol * mismatch[matches])]
                result.append(int(ids[chosen]))
                break
        else:
            raise ValueError("RT reflection has no matching triangle and specular normal.")
    return result


def attach(raw, cache, local, config):
    """Pin hits to stable XML shape order and native mesh triangle indices before caching."""
    if not cache or len(cache) != 1:
        raise ValueError("Expected one local Sionna RT scene for surface attribution.")
    scene = next(iter(cache.values()))
    shapes = _shapes(ET.parse(local.path).getroot())
    objects = {int(obj.object_id): obj.mi_mesh for obj in scene.objects.values()}
    lookup = {name: i for i, name in enumerate(shapes)}
    slots = np.full(raw["objects"].shape, -1, dtype=np.int32)
    primitives = np.full_like(slots, -1)
    interactions = raw["interactions"] != 0
    depth, r, t, j = np.nonzero(interactions & raw["valid"][None])
    if len(depth):
        vertices = raw["vertices"]
        selected = (depth, r, t, j)
        points = vertices[selected].astype(float)
        tx = np.asarray([s.position_m for s in config.transmitters])
        rx = np.asarray([s.position_m for s in config.receivers])
        previous = np.where((depth > 0)[:, None], vertices[depth - 1, r, t, j], tx[t])
        more = depth + 1 < interactions.sum(axis=0)[r, t, j]
        following = np.where(more[:, None], vertices[(depth + 1) % len(vertices), r, t, j], rx[r])
        incoming, outgoing = points - previous, following - points
        for directions in (incoming, outgoing):
            lengths = np.linalg.norm(directions, axis=1)
            if (lengths <= 0).any():
                raise ValueError("Invalid zero-length specular segment.")
            directions /= lengths[:, None]
        ids = raw["objects"][selected]
        for key in np.unique(ids):
            mesh = objects.get(int(key))
            if mesh is None or mesh.id() not in lookup:
                raise ValueError("Unresolved RT shape in surface binding.")
            active = ids == key
            where = tuple(axis[active] for axis in selected)
            slots[where] = lookup[mesh.id()]
            primitives[where] = _primitive_hits(
                mesh, points[active], incoming[active], outgoing[active]
            )
    raw.update(shape_index=slots, primitive=primitives)


def hit(raw, i, j, mask, table, frequency_hz, tx, rx, vertices):
    """Record every hop for calibration and apply the roughness of its own slab."""
    keys = raw["shape_index"][:, i, 0, j][mask]
    triangles = raw["primitive"][:, i, 0, j][mask]
    if (keys < 0).any() or (keys >= len(table)).any() or (triangles < 0).any():
        raise ValueError("Missing surface or triangle for reflected path.")
    surfaces = [(table[k][0], int(p)) for k, p in zip(keys, triangles, strict=True)]
    factor = coherent_factor(frequency_hz, tx, rx, vertices, [table[k][1] for k in keys])
    return factor, surfaces
