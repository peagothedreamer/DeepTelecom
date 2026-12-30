"""Geometry and scalar propagation for the interactive ENU scene."""

from __future__ import annotations

import numpy as np

from deeptelecom.channels import C
from deeptelecom.experiments.geometry import (
    IndexedBoxes,
    crossings,
    penetration_db,
    rain,
)
from deeptelecom.experiments.geometry import Ray as Ray
from deeptelecom.experiments.geometry import boxes as boxes
from deeptelecom.experiments.geometry import doppler as doppler
from deeptelecom.experiments.geometry import faces as faces
from deeptelecom.experiments.geometry import index_boxes as _index
from deeptelecom.experiments.geometry import trace as _trace
from deeptelecom.experiments.geometry import track as track

from .solver_cache import cached_arrays

EXTENT = 240.0
PROBE_HEIGHT = 1.5
# At the 240 m boundary, two float32 position ULPs over a 1 m final leg
# already span the SDK's 256-epsilon angular cap. Plan the RT probes first.
RT_CLEARANCE = 1.0


def indexed_boxes(buildings, layers):
    entry = layers.entry("geometry", {"buildings": layers.geometry, "leafSize": 8})
    return IndexedBoxes(cached_arrays(entry, lambda: _index(buildings)), layers)


def trace(c, bounds, rx, velocity, rays, order):
    def cache(tx, segments):
        entry = bounds.layers.entry(
            "paths",
            dict(
                backend="analytic",
                geometry=bounds.layers.geometry,
                order=order,
                tx=tx.tolist(),
                rx=rx.tolist(),
            ),
        )
        return cached_arrays(entry, segments)

    if isinstance(bounds, IndexedBoxes):
        return _trace(
            c, bounds, rx, velocity, rays, order, cache=cache, materials=bounds.layers.materials
        )
    return _trace(c, bounds, rx, velocity, rays, order)


def coverage_grid(bounds, size):
    """Common cell centres for both modes, with north rows and east columns ascending."""
    region = bounds.layers.region if isinstance(bounds, IndexedBoxes) else {}
    extent = region.get("extent", EXTENT)
    east, north = region.get("center", (0, 0))
    axis = (np.arange(size) + 0.5) * (2 * extent / size) - extent
    x, y = np.meshgrid(axis + east, axis + north)
    grid = np.column_stack([x.ravel(), y.ravel(), np.full(size**2, PROBE_HEIGHT)])
    outside = np.ones(size**2, bool)
    for low, high in zip(*bounds, strict=True):
        if high[2] >= PROBE_HEIGHT:
            outside &= (
                (grid[:, 0] < low[0])
                | (grid[:, 0] > high[0])
                | (grid[:, 1] < low[1])
                | (grid[:, 1] > high[1])
            )
    if not outside.any():
        raise ValueError("No outdoor samples exist on the 1.5 m coverage grid.")
    return grid, outside


def clear_of_surfaces(points, bounds):
    """Minimum 3D distance to any building, including its roof and corners."""
    keep = np.ones(len(points), dtype=bool)
    for low, high in zip(*bounds, strict=True):
        displacement = np.maximum(np.maximum(low - points, points - high), 0)
        keep &= np.sum(displacement**2, axis=1) >= RT_CLEARANCE**2
    return keep


def coverage_result(size, mask, power, mode):
    if not len(power) or not np.all(np.isfinite(power)):
        raise ValueError("No finite serving power on the coverage grid.")
    values = np.full(size**2, None, dtype=object)
    values[mask] = power
    return {
        "mode": mode,
        "heightM": PROBE_HEIGHT,
        "unit": "dBm",
        "size": size,
        "min": float(power.min()),
        "max": float(power.max()),
        "values": values.tolist(),
        "extent": EXTENT,
    }


def coverage(c, bounds, size, serving):
    """Fast serving-station budget using the direct path and assumed building loss."""
    station = c.transmitters[serving]
    tx = np.asarray(station.position_m)

    def segments():
        grid, outside = coverage_grid(bounds, size)
        delta = grid[outside] - tx
        return {
            "outside": outside,
            "delta": delta,
            "distance": np.maximum(1.0, np.linalg.norm(delta, axis=1)),
            "loss": penetration_db(crossings(bounds, tx, grid[outside])),
        }

    if isinstance(bounds, IndexedBoxes):
        entry = bounds.layers.entry(
            "coverage_segments",
            {
                "mode": "direct",
                "geometry": bounds.layers.geometry,
                "size": size,
                "tx": tx.tolist(),
                "height": PROBE_HEIGHT,
                "extent": EXTENT,
                **bounds.layers.region,
            },
        )
        parts = cached_arrays(entry, segments)
    else:
        parts = segments()
    distance, delta = parts["distance"], parts["delta"]
    power = station.power_dbm + 20 * np.log10(C / (4 * np.pi * c.radio.frequency_hz * distance))
    power -= parts["loss"] + rain(c, delta)
    return coverage_result(size, parts["outside"], power, "direct")
