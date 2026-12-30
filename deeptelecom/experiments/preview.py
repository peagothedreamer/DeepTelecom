"""Read bounded desktop previews from verified, immutable experiment outputs."""

from __future__ import annotations

from base64 import b64encode
from math import ceil

import numpy as np

from .storage import manifest_at, read_array


def camera_frame(folder, output, frame=0):
    """Preview one optical exposure and read the time from its paired clock output."""
    m = manifest_at(folder)
    if not isinstance(output, str) or not output.endswith(".pixels"):
        raise ValueError("expected camera node.pixels")
    node = output.removesuffix(".pixels")
    items = m["outputs"].get(node, {})
    pixels, clock = items.get("pixels"), items.get("time")
    if (
        m["status"] != "completed"
        or m["nodes"].get(node, {}).get("kind") != "scene.camera"
        or not pixels
        or pixels["kind"] != "Observation"
        or pixels["role"] != "observation"
        or pixels["dtype"] != "uint8"
        or pixels["axes"] != ["frame", "row", "column"]
        or not clock
        or clock["role"] != "observation"
        or clock["unit"] != "s"
        or clock["axes"] != ["frame"]
        or clock["shape"] != pixels["shape"][:1]
    ):
        raise ValueError("expected a completed camera capture with exposure timestamps")
    count, height, width = pixels["shape"]
    if type(frame) is not int or not 0 <= frame < count:
        raise ValueError("invalid camera frame index")
    stride = ceil(max(height, width) / 512)
    samples = read_array(folder, pixels)[frame, ::stride, ::stride]
    return dict(
        timestampS=float(read_array(folder, clock)[frame]),
        width=samples.shape[1],
        height=samples.shape[0],
        frame=frame,
        frames=count,
        encoding="gray8",
        stride=stride,
        sourceWidth=width,
        sourceHeight=height,
        pixelsBase64=b64encode(samples.tobytes()).decode("ascii"),
    )


def _item(m, key, kind, role):
    if not isinstance(key, str) or key.count(".") != 1:
        raise ValueError("expected node.port")
    node, port = key.split(".")
    item = m["outputs"].get(node, {}).get(port)
    if (
        not item
        or item["kind"] != kind
        or item["axes"] != ["doppler", "range"]
        or item["role"] != role
        or m["status"] != "completed"
    ):
        raise ValueError("expected a completed Doppler by range tensor with the requested role")
    return item


def raster(folder, output, mask=None):
    """Maximum voltage per display cell with exact coordinates for the strongest detections."""
    m = manifest_at(folder)
    cube = _item(m, output, "RadarCube", "observation")
    a = cube["attrs"]
    required = {"range_bin_m", "velocity_per_bin_m_s", "zero_doppler_index", "doppler_bin_hz"}
    if not required <= a.keys() or cube["dtype"] not in {"complex64", "complex128"}:
        raise ValueError("expected a calibrated radar coordinate grid")
    detections = None
    if mask is not None:
        item = _item(m, mask, "DetectionSet", "prediction")
        source = mask.split(".")[0]
        linked = any(
            log["node"] == source and log["source"] == output and log["input"] == "cube"
            for log in m["access"]
        )
        if not linked or item["shape"] != cube["shape"] or item["dtype"] != "bool":
            raise ValueError("mask must have been calculated directly from this radar cube")
        detections = read_array(folder, item)
    n, r = cube["shape"]
    if min(n, r) < 1 or n * r > 32_000_000:
        raise ValueError("desktop radar preview supports up to 32 million cells")
    data = read_array(folder, cube)
    di, ri = ceil(n / 256), ceil(r / 256)
    starts = np.arange(0, r, ri)
    bands = np.arange(0, n, di)
    grid = np.empty((len(bands), len(starts)), float)
    hits = []
    total = 0
    for row, start in enumerate(bands):
        stop = min(n, start + di)
        # Limit the largest temporary even for a very wide single-row input.
        group = max(1, (1 << 19) // (di * ri))
        for j in range(0, len(starts), group):
            left = starts[j]
            right = min(r, left + ri * group)
            amplitude = np.abs(data[start:stop, left:right])
            grid[row, j : j + group] = np.maximum.reduceat(
                amplitude.max(axis=0), starts[j : j + group] - left
            )
            if detections is None:
                continue
            y, x = np.nonzero(detections[start:stop, left:right])
            total += len(y)
            power = amplitude[y, x]
            order = np.argsort(-power, kind="stable")[:512]
            hits.extend((float(power[i]), int(y[i] + start), int(x[i] + left)) for i in order)
            hits = sorted(hits, key=lambda h: (-h[0], h[1], h[2]))[:512]
    offset = a["zero_doppler_index"]
    dv = a["velocity_per_bin_m_s"]
    dr = a["range_bin_m"]

    def centres(s, step, size):
        return (s + np.minimum(s + step, size) - 1) * 0.5

    def db(z):
        return 20 * np.log10(np.maximum(1e-15, z))

    geometry = a.get("geometry", "monostatic")
    return dict(
        rangeM=(centres(starts, ri, r) * dr).tolist(),
        velocityMps=((centres(bands, di, n) - offset) * dv).tolist(),
        dopplerHz=((centres(bands, di, n) - offset) * a["doppler_bin_hz"]).tolist(),
        powerDb=db(grid).tolist(),
        geometry=geometry,
        rangeReference=a.get("range_reference", "one-way range"),
        detections=[
            dict(rangeM=x * dr, velocityMps=(y - offset) * dv, powerDb=float(db(z)))
            for z, y, x in hits
        ],
        totalDetections=total,
        normalization=f"{cube['normalization']}. Power (dB re 1), floor -300 dB. Maximum over {di} × {ri} bins at bin centres. Up to 512 strongest mask crossings at full resolution.",
    )
