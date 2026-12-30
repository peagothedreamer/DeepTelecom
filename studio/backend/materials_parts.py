"""Resolve saved, shape-relative triangle ranges without Blender or a source scene mutation."""

from __future__ import annotations

import re
from collections import defaultdict
from copy import deepcopy
from typing import NamedTuple

import numpy as np

from .geography import _clean_name, read_triangles

_PART = re.compile(r"mesh:part:(0|[1-9]\d{0,8}):([1-9]\d{0,8}):(.+)", re.ASCII)


def filename(shape):
    return _clean_name(shape.find("string[@name='filename']").attrib["value"])


def face_count(path):
    """A geometry already checked by read_triangles needs no second full read."""
    with path.open("rb") as stream:
        while stream.tell() < 65536:
            line = stream.readline(65537)
            if not line or line.split() == [b"end_header"]:
                break
            fields = line.split()
            if fields[:2] == [b"element", b"face"]:
                return int(fields[2])
    raise ValueError("Expected a bounded PLY triangle header.")


def ranges(xml, shapes, resolved):
    """Check names, half-open bounds and non-overlap per source shape."""
    selected = defaultdict(list)
    for surface, key in resolved.bindings.items():
        if surface.startswith("mesh:part:"):
            match = _PART.fullmatch(surface)
            if not match:
                raise ValueError(
                    "Malformed mesh part. Expected first index, positive count and shape ID."
                )
            first, count, sid = match.groups()
            selected[sid].append((int(first), int(first) + int(count), key))
        else:
            sid = surface.removeprefix("mesh:")
        if sid not in shapes:
            raise ValueError("Unknown XML shape in the registered map material bindings.")
    for sid, parts in selected.items():
        limit = face_count(xml.parent / filename(shapes[sid]))
        cursor = 0
        parts.sort()
        for first, end, _ in parts:
            if first < cursor or end > limit:
                raise ValueError("Mesh part ranges overlap or exceed the source triangle count.")
            cursor = end
    return selected


def _write_checked(path, vertices, triangles):
    """Retain oriented triangles exactly. Compact unused vertices independently per group."""
    # Compact only the referenced vertices. Avoid scanning the entire source
    # vertex buffer once per material when there are many tiny assignments.
    used, remap = np.unique(triangles.ravel(), return_inverse=True)
    faces = np.empty(len(triangles), dtype=[("size", "u1"), ("tri", "<i4", (3,))])
    faces["size"] = 3
    faces["tri"] = remap.reshape(-1, 3)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(
            (
                "ply\nformat binary_little_endian 1.0\n"
                f"element vertex {len(used)}\n"
                "property float x\nproperty float y\nproperty float z\n"
                f"element face {len(triangles)}\n"
                "property list uchar int vertex_indices\nend_header\n"
            ).encode("ascii")
        )
        vertices[used].astype("<f4", copy=False).tofile(stream)
        faces.tofile(stream)
    xyz, indices = read_triangles(path)
    if len(triangles) != len(indices):
        raise ValueError("Changed mesh part size after material assignment.")
    for start in range(0, len(indices), 65536):
        segment = slice(start, start + 65536)
        if not np.array_equal(xyz[indices[segment]], vertices[triangles[segment]]):
            raise ValueError("Changed triangle geometry or winding after material assignment.")


class Group(NamedTuple):
    number: int
    sid: str
    key: str | None
    segments: list[tuple[int, int, str | None]]


def groups(sid, index, total, whole, parts):
    """Ordered ranges shared by the private PLY writer and its inverse hit map."""
    by_key = {whole: []}
    cursor = 0
    parent = "mesh:" + sid if whole else None
    for first, end, key in parts:
        if cursor < first:
            by_key[whole].append((cursor, first, parent))
        surface = f"mesh:part:{first}:{end - first}:{sid}"
        by_key.setdefault(key, []).append((first, end, surface))
        cursor = end
    if cursor < total:
        by_key[whole].append((cursor, total, parent))

    plan = []
    for number, (key, segments) in enumerate(by_key.items()):
        if segments:
            name = f"mesh-studio-part-{index}-{number}" if number else sid
            plan.append(Group(number, name, key, segments))
    if len(plan) == 1:
        # One material on the entire shape leaves its native primitive IDs intact.
        plan[0] = plan[0]._replace(number=0, sid=sid)
    return plan


def split(source, folder, shape, index, plan, material_id):
    """One shape per distinct effective material. Preserve source order within each group."""
    xyz, triangles = read_triangles(source)
    outputs = []
    for number, sid, key, segments in plan:
        item = deepcopy(shape)
        if number:
            item.set("id", sid)
            item.attrib.pop("name", None)
        name = f"studio-parts/{index}-{number}.ply"
        item.find("string[@name='filename']").set("value", name)
        if key:
            item.find("ref").set("id", material_id(key))
        selected = np.concatenate([triangles[first:end] for first, end, _ in segments])
        _write_checked(folder / name, xyz, selected)
        outputs.append(item)
    return outputs
