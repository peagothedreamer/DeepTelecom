"""Shared ENU trajectory, slab visibility and scalar analytical propagation kernels."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..channels import C
from ..weather import loss_db
from .radio.materials import fresnel_te


@dataclass(slots=True)
class Ray:
    """A carrier-referenced CIR tap. Vertices exclude the link endpoints."""

    kind: str
    vertices: list
    delay: float
    field: complex
    doppler: float
    surfaces: list[tuple[str, int]] | None = None


def track(receiver, times, *, duration=None):
    """Sample explicit static sites, or follow a trajectory at constant arc speed."""
    points = np.array([receiver.position, *receiver.waypoints], dtype=float)
    if getattr(receiver, "sampling", None) == "anchors":
        if len(points) != len(times):
            raise ValueError("Each stationary anchor needs exactly one frame.")
        if len(np.unique(points, axis=0)) != len(times):
            raise ValueError("Stationary calibration anchors must have distinct ENU positions.")
        return points, np.zeros_like(points)
    distance = np.linalg.norm(np.diff(points, axis=0), axis=1)
    points = points[np.r_[True, distance > 0]]
    if len(points) == 1:
        return np.repeat(points, len(times), axis=0), np.zeros((len(times), 3))
    arc = np.r_[0.0, np.cumsum(distance[distance > 0])]
    speed = arc[-1] / (times[-1] if duration is None else duration)
    if speed > 500:
        raise ValueError(f"{receiver.id}: speed exceeds the 500 m/s SDK limit.")
    s = np.linspace(0, arc[-1], len(times)) if duration is None else times * speed
    step = np.searchsorted(arc[1:-1], s, side="right")
    direction = np.diff(points, axis=0)[step] / np.diff(arc)[step, None]
    position = points[step] + (s - arc[step])[:, None] * direction
    if duration is None or times[-1] == duration:
        position[-1] = points[-1]
    return position, speed * direction


def boxes(buildings):
    """Convert centre footprints with base z=0 to ordered lower and upper corners."""
    size = np.array([b.size for b in buildings], dtype=float).reshape(-1, 3)
    low = np.array([b.position for b in buildings], dtype=float).reshape(-1, 3)
    low[:, :2] -= size[:, :2] / 2
    return low, low + size


class IndexedBoxes(tuple):
    """Building boxes with an immutable two-level bounding-volume index."""

    def __new__(cls, data, layers=None):
        item = super().__new__(cls, (data["low"], data["high"]))
        item.layers = layers
        item.index = data
        return item


def index_boxes(buildings):
    lo, hi = boxes(buildings)
    centres = 0.5 * (lo + hi)
    groups = []

    def partition(ids):
        if len(ids) <= 8:
            groups.append(ids)
            return
        axis = np.argmax(np.ptp(centres[ids], axis=0))
        ordered = ids[np.argsort(centres[ids, axis], kind="stable")]
        partition(ordered[: len(ids) // 2])
        partition(ordered[len(ids) // 2 :])

    if len(lo):
        partition(np.arange(len(lo)))
    return {
        "low": lo,
        "high": hi,
        "indices": np.concatenate(groups) if groups else np.empty(0, int),
        "offsets": np.cumsum([0, *map(len, groups)]),
        "lower": np.asarray([lo[g].min(0) for g in groups]),
        "upper": np.asarray([hi[g].max(0) for g in groups]),
    }


def _hits(low, high, start, inverse, moving):
    entry, exit_ = 1e-8, 1 - 1e-8
    for k in range(3):
        a = (low[k] - start[:, k]) * inverse[:, k]
        b = (high[k] - start[:, k]) * inverse[:, k]
        near, far = np.minimum(a, b), np.maximum(a, b)
        parallel = ~moving[:, k]
        near[parallel] = 0
        far[parallel] = (start[parallel, k] >= low[k]) & (start[parallel, k] <= high[k])
        entry = np.maximum(entry, near)
        exit_ = np.minimum(exit_, far)
    return entry < exit_


def crossings(bounds, start, end):
    """Cull groups with the same open-segment slab test used on individual buildings."""
    start, end = np.broadcast_arrays(start, end)
    delta = end - start
    count = np.zeros(len(delta), dtype=int)
    moving = delta != 0
    inverse = np.divide(1, delta, where=moving, out=np.zeros_like(delta))
    if not isinstance(bounds, IndexedBoxes) or len(bounds[0]) <= 8:
        for low, high in zip(*bounds, strict=True):
            count += _hits(low, high, start, inverse, moving)
        return count
    tree = bounds.index
    for group, (low, high) in enumerate(zip(tree["lower"], tree["upper"], strict=True)):
        active = np.flatnonzero(_hits(low, high, start, inverse, moving))
        if not len(active):
            continue
        first, last = tree["offsets"][group : group + 2]
        args = start[active], inverse[active], moving[active]
        for idx in tree["indices"][first:last]:
            count[active] += _hits(bounds[0][idx], bounds[1][idx], *args)
    return count


def penetration_db(count):
    """Uncalibrated preview assumption, capped to avoid extrapolating through a city."""
    return np.where(count, np.minimum(42, 12 + 6 * count), 0)


def faces(bounds):
    """Each rectangle is (low corner, high corner, axis, outward sign)."""
    # A 60 m apron covers the 480 m grid. Kilometre-wide triangles introduce
    # avoidable float32 hit-position errors at low receiver heights.
    yield np.array([-300.0, -300.0, 0.0]), np.array([300.0, 300.0, 0.0]), 2, 1
    for low, high in zip(*bounds, strict=True):
        for axis in range(3):
            lo = low.copy()
            lo[axis] = high[axis]
            yield lo, high, axis, 1
            if axis != 2:
                hi = high.copy()
                hi[axis] = low[axis]
                yield low, hi, axis, -1


def _specular(bounds, tx, rx):
    """Generate first-order image points on finite, outward-facing rectangles."""
    lo, hi, axis, sign = map(np.asarray, zip(*faces(bounds), strict=True))
    distance = sign * (tx[axis] - lo[np.arange(len(axis)), axis])
    front = distance > 1e-6
    lo, hi, axis, sign, distance = (v[front] for v in (lo, hi, axis, sign, distance))
    mask = sign * (rx[:, axis] - lo[np.arange(len(axis)), axis])
    i, j = np.nonzero(mask > 1e-6)
    image = np.broadcast_to(tx, (len(i), 3)).copy()
    image[np.arange(len(i)), axis[j]] -= 2 * sign[j] * distance[j]
    t = distance[j] / (distance[j] + mask[i, j])
    point = image + t[:, None] * (rx[i] - image)
    valid = ((point >= lo[j] - 1e-8) & (point <= hi[j] + 1e-8)).all(axis=1)
    surface = np.flatnonzero(front)[j[valid]]
    i, point = i[valid], point[valid]
    # Dense overlapping boxes can produce a quadratic number of redundant
    # candidates. Reject the request before the visibility pass, never drop rays.
    if len(i) * len(bounds[0]) > 16_000_000:
        raise ValueError("Too many reflection candidates. Reduce the frame or building count.")
    clear = crossings(bounds, tx, point) == 0
    i, point, surface = i[clear], point[clear], surface[clear]
    clear = crossings(bounds, point, rx[i]) == 0
    return i[clear], point[clear], surface[clear]


def rain(c, vector):
    if not c.weather.enabled:
        return 0.0
    elevation = np.rad2deg(np.arctan2(vector[:, 2], np.hypot(vector[:, 0], vector[:, 1])))
    return loss_db(c.weather, c.radio.frequency_hz, np.linalg.norm(vector, axis=1), elevation)


def doppler(fc, vector, velocity):
    """One-way Doppler from the final leg of a static-scatterer path."""
    return -fc / C * np.sum(vector * velocity, axis=1) / np.linalg.norm(vector, axis=1)


def trace(c, bounds, rx, velocity, rays, order, *, cache=None, materials=None):
    """Fast preview: scalar Friis field, an attenuated through-path and single bounces."""
    fc = c.radio.frequency_hz
    for s, station in enumerate(c.transmitters):
        tx = np.asarray(station.position_m)
        delta = rx - tx
        distance = np.linalg.norm(delta, axis=1)

        def segments(tx=tx):
            indices, points, faces = (
                _specular(bounds, tx, rx)
                if order
                else (np.empty(0, int), np.empty((0, 3)), np.empty(0, int))
            )
            return {
                "hits": crossings(bounds, tx, rx),
                "indices": indices,
                "points": points,
                "face": faces,
            }

        parts = cache(tx, segments) if cache else segments()
        hits = parts["hits"]
        attenuation = penetration_db(hits) + rain(c, delta)
        direct = C / (4 * np.pi * fc * distance) * 10 ** (-attenuation / 20)
        direct = direct * np.exp(-2j * np.pi * fc * distance / C)
        shift = doppler(fc, delta, velocity)
        for i in range(len(rx)):
            kind = "penetration" if hits[i] else "los"
            rays[i][s].append(Ray(kind, [], distance[i] / C, direct[i], shift[i]))
        if not order:
            continue
        idx, point = parts["indices"], parts["points"]
        if not len(idx):
            continue
        first, last = point - tx, rx[idx] - point
        length = np.linalg.norm(first, axis=1) + np.linalg.norm(last, axis=1)
        # Keep the image construction independent of the material assignment.
        coefficient = -0.5 * C / (4 * np.pi * fc * length)
        if materials:
            coefficient = coefficient.astype(complex)
            for face in np.unique(parts["face"]):
                name = materials.bindings.get(materials.faces[face])
                if name is None:
                    continue
                mask = parts["face"] == face
                axis = 2 if not face else ((face - 1) % 5) // 2
                cosine = np.abs(first[mask, axis]) / np.linalg.norm(first[mask], axis=1)
                gamma = fresnel_te(fc, cosine, materials.values[name])
                coefficient[mask] = gamma * C / (4 * np.pi * fc * length[mask])
        coefficient *= 10 ** (-(rain(c, first) + rain(c, last)) / 20)
        field = coefficient * np.exp(-2j * np.pi * fc * length / C)
        shift = doppler(fc, last, velocity[idx])
        for k, i in enumerate(idx):
            # Unassigned building names are not part of the physical channel cache key.
            face = materials.faces[parts["face"][k]] if materials else None
            rays[i][s].append(
                Ray(
                    "reflection",
                    [point[k].tolist()],
                    length[k] / C,
                    field[k],
                    shift[k],
                    [(face, 0)] if materials and face in materials.bindings else None,
                )
            )
