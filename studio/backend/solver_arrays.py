"""Lossless, pickle-free numerical records shared by Scene and its frozen-build probe."""

from __future__ import annotations

import hashlib
import json

import numpy as np

KINDS = ("", "los", "penetration", "reflection", "ris")


def surface_names(arrays):
    """Decode XML shape IDs without object arrays or process-local Mitsuba pointers."""
    return (
        json.loads(arrays["surface_names_utf8"].tobytes()) if "surface_names_utf8" in arrays else []
    )


def pack_rays(rays):
    n, m = len(rays), len(rays[0])
    depth = max(1, max(len(link) for frame in rays for link in frame))
    bounces = max(
        (len(tap.vertices) for frame in rays for link in frame for tap in link), default=0
    )
    shape = (n, m, depth)
    out = {
        "cir": np.zeros(shape, complex),
        "tau_s": np.zeros(shape),
        "doppler_hz": np.zeros(shape),
        "kind": np.zeros(shape, np.uint8),
        "valid": np.zeros(shape, bool),
        "vertices_m": np.zeros((*shape, bounces, 3)),
        "vertex_valid": np.zeros((*shape, bounces), bool),
    }
    surfaces = {}
    for i, frame in enumerate(rays):
        for j, link in enumerate(frame):
            for k, tap in enumerate(link):
                out["cir"][i, j, k] = tap.field
                out["tau_s"][i, j, k] = tap.delay
                out["doppler_hz"][i, j, k] = tap.doppler
                out["kind"][i, j, k] = KINDS.index(tap.kind)
                out["valid"][i, j, k] = True
                if tap.vertices:
                    count = len(tap.vertices)
                    out["vertices_m"][i, j, k, :count] = tap.vertices
                    out["vertex_valid"][i, j, k, :count] = True
                    if tap.surfaces:
                        if len(tap.surfaces) != count:
                            raise ValueError("A recorded path must identify each interaction")
                        if not surfaces:
                            out["surface_index"] = np.full((*shape, bounces), -1, np.int32)
                            out["primitive_index"] = np.full((*shape, bounces), -1, np.int32)
                        for b, (name, primitive) in enumerate(tap.surfaces):
                            out["surface_index"][i, j, k, b] = surfaces.setdefault(
                                name, len(surfaces)
                            )
                            out["primitive_index"][i, j, k, b] = primitive
    if surfaces:
        raw = json.dumps(list(surfaces), ensure_ascii=False).encode("utf8")
        out["surface_names_utf8"] = np.frombuffer(raw, dtype=np.uint8)
    return out


def unpack_rays(arrays):
    from .solver_geometry import Ray

    n, m, _ = arrays["valid"].shape
    rays = [[[] for _ in range(m)] for _ in range(n)]
    names = surface_names(arrays)
    for index in zip(*np.nonzero(arrays["valid"]), strict=True):
        i, j, _ = index
        vertices = arrays["vertices_m"][index][arrays["vertex_valid"][index]]
        surfaces = []
        if names:
            for shape, primitive in zip(
                arrays["surface_index"][index], arrays["primitive_index"][index], strict=True
            ):
                if shape >= 0:
                    surfaces.append((names[shape], int(primitive)))
        rays[i][j].append(
            Ray(
                KINDS[arrays["kind"][index]],
                vertices.tolist(),
                arrays["tau_s"][index],
                arrays["cir"][index],
                arrays["doppler_hz"][index],
                surfaces or None,
            )
        )
    return rays


def channel_arrays(c, rays, response, result, serving):
    """Axis order is frame, station, tap or tone. Only requested grids are archived."""
    h, freq, power = response
    arrays = {
        **pack_rays(rays),
        "cfr": h,
        "frequencies_mhz": freq,
        "tx_dbm": np.array([tx.power_dbm for tx in c.transmitters]),
        "tx_m": np.array([tx.position_m for tx in c.transmitters]),
        "rx_m": np.array([rx.position_m for rx in c.receivers]),
        "velocity_m_s": np.array([rx.velocity_m_s for rx in c.receivers]),
        "rx_mw": power,
        "serving": np.int64(serving),
        "noise_dbm": np.float64(result["noiseDbm"]),
        "interference_dbm": np.asarray(result["interferenceDbm"]),
        "sinr_db": np.asarray(result["sinrDb"]),
        "time_s": np.asarray(result["times"]),
        "dominant_doppler_hz": np.asarray(result["dopplerHz"]),
    }
    if "coverage" in result:
        coverage = result["coverage"]
        grid = np.asarray(coverage["values"], float).reshape(coverage["size"], -1)
        arrays["coverage_dbm"] = np.nan_to_num(grid, nan=0.0)
        arrays["coverage_mask"] = np.isfinite(grid)
    return arrays


def link_digest(arrays):
    """Hash the numerical link independently of NPZ packaging and optional grid samples."""
    digest = hashlib.sha256(b"studio-link-v1\n")
    for name in sorted(arrays):
        if name.startswith("coverage_"):
            continue
        data = np.asarray(arrays[name])
        dtype = data.dtype.newbyteorder("<")
        header = json.dumps([name, dtype.str, data.shape], separators=(",", ":"))
        digest.update((header + "\n").encode("ascii"))
        digest.update(np.ascontiguousarray(data, dtype=dtype))
    return digest.hexdigest()
