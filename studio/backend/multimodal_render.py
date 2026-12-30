"""Deterministic orthographic ENU snapshots, without an optical sensor claim."""

import struct
import zlib
from types import SimpleNamespace

import numpy as np

from .solver_geometry import boxes, faces

# Display colours only. They have no relation to the radio material properties.
SEMANTICS = ["background", "ground", "building", "bridge_mesh", "station", "ris", "ue", "uav"]
PALETTE = np.uint8(
    [
        [22, 34, 44],
        [68, 90, 102],
        [188, 205, 212],
        [155, 183, 187],
        [255, 186, 71],
        [165, 111, 247],
        [14, 244, 208],
        [14, 244, 208],
    ]
)
VIEWS = (("plan", [0, 0, -1]), ("oblique", [-0.7, 0.42, -1]), ("reverse", [0.9, -0.65, -1]))
MAX_TRIANGLES = 4_000_000
MAX_CANDIDATES = 24_000_000


def _triangles(job, scene, output):
    """Yield each surface from the same geometry as the channel, once for all cameras."""
    if "map" not in scene:
        buildings = [SimpleNamespace(**b) for b in scene["buildings"]]
        for n, (lo, hi, axis, _) in enumerate(faces(boxes(buildings))):
            p, q = lo.copy(), lo.copy()
            i, j = [k for k in range(3) if k != axis]
            p[i], q[j] = hi[i], hi[j]
            yield np.array([[lo, p, hi], [lo, hi, q]]), 1 if n == 0 else 2
        return

    from deeptelecom.scenes import inspect_xml

    from . import geography

    binding = output["mapBinding"]
    if binding["triangles"] > MAX_TRIANGLES:
        raise ValueError("Multimodal renderer supports up to 4 million Bridge triangles.")
    xml = geography.source_xml(scene["map"]["source"])
    original, _, groups = geography.prepare_mesh(xml, "Original", job.path / "_private")
    sha = scene["map"]["sha256"]
    if original.digest != sha or binding["sourceSha256"] != sha:
        raise ValueError("Bridge source changed before camera rendering.")
    count = 0
    for paths in groups.values():
        for path in paths:
            job.check_cancelled()
            xyz, indices = geography.read_triangles(path)
            count += len(indices)
            if count > binding["triangles"]:
                raise ValueError("Bridge face count exceeds channel geometry.")
            for start in range(0, len(indices), 32768):
                yield xyz[indices[start : start + 32768]], 3
    job.check(
        "Bridge camera geometry",
        count == binding["triangles"] and inspect_xml(xml).digest == sha,
        f"{count} triangles · {sha}",
    )


class Camera:
    """A fixed metric projection fitted once to the sites and whole track."""

    def __init__(self, name, forward, width, focus):
        self.name = name
        self.w, self.h = width, width * 9 // 16
        forward = forward / np.linalg.norm(forward)
        right = np.cross(forward, [0, 0, 1]) if name != "plan" else np.array([1, 0, 0])
        right = right / np.linalg.norm(right)
        self.basis = np.array([right, np.cross(forward, right), forward])
        targets = focus @ self.basis.T
        self.center = (targets.min(0) + targets.max(0)) / 2
        self.offset = np.array([self.w - 1, self.h - 1]) / 2
        self.scale = float(
            np.min(2 * self.offset / np.maximum(np.ptp(targets[:, :2], 0) * 1.3, [20, 14]))
        )
        self.rgb = np.full((self.h, self.w, 3), PALETTE[0])
        self.labels = np.zeros((self.h, self.w), np.uint8)
        self.depth = np.full((self.h, self.w), np.inf)
        self.near = targets[:, 2].min() - self.center[2]
        self.work = 0

    def project(self, points):
        p = points @ self.basis.T - self.center
        p[..., :2] = p[..., :2] * self.scale + self.offset
        return p

    def draw(self, triangles, label, job):
        """Rasterize bounded candidate chunks. A shared z-buffer resolves overlapping faces."""
        t = self.project(triangles)
        a, b, c = t.transpose(1, 0, 2)
        ab, ac = b - a, c - a
        det = ab[:, 0] * ac[:, 1] - ac[:, 0] * ab[:, 1]
        lo = np.ceil(t[:, :, :2].min(1)).clip(min=0).astype(np.int64)
        hi = np.floor(t[:, :, :2].max(1)).clip(max=[self.w - 1, self.h - 1]).astype(np.int64)
        size = np.maximum(hi - lo + 1, 0)
        counts = np.where(abs(det) > 1e-10, size.prod(1), 0)
        ends = counts.cumsum()
        self.work += int(ends[-1])
        if self.work > MAX_CANDIDATES:
            raise ValueError(
                "Camera raster budget exceeded. Reduce the image width or crop the mesh."
            )
        normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        normals /= np.maximum(1e-16, np.linalg.norm(normals, axis=1, keepdims=True))
        light = 0.52 + 0.48 * abs(normals @ [-0.42, 0.21, 0.88])
        colors = (PALETTE[label] * light[:, None]).astype(np.uint8)
        for start in range(0, int(ends[-1]), 131072):
            job.check_cancelled()
            n = np.arange(start, min(start + 131072, ends[-1]))
            k = np.searchsorted(ends, n, side="right")
            index = n - (ends[k] - counts[k])
            x = lo[k, 0] + index % size[k, 0]
            y = lo[k, 1] + index // size[k, 0]
            dx, dy = x - a[k, 0], y - a[k, 1]
            u = (dx * ac[k, 1] - dy * ac[k, 0]) / det[k]
            v = (dy * ab[k, 0] - dx * ab[k, 1]) / det[k]
            inside = (u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8)
            z = (a[k, 2] + u * ab[k, 2] + v * ac[k, 2])[inside]
            x, y, k = x[inside], y[inside], k[inside]
            np.minimum.at(self.depth, (y, x), z)
            front = self.depth[y, x] == z
            self.rgb[y[front], x[front]] = colors[k[front]]
            self.labels[y[front], x[front]] = label

    def marker(self, xyz, label, rgb, depth, labels):
        """Test the centre and footprint against the mesh, never against earlier icons."""
        u, v, z = self.project(np.asarray(xyz))
        x, y = int(round(u)), int(round(v))
        if not (0 <= x < self.w and 0 <= y < self.h) or z > self.depth[y, x] + 1e-5:
            return False
        radius = 3 if self.w == 192 else 4
        sy = slice(max(y - radius, 0), y + radius + 1)
        sx = slice(max(x - radius, 0), x + radius + 1)
        yy, xx = np.mgrid[sy, sx]
        mask = ((xx - u) ** 2 + (yy - v) ** 2 <= radius**2) & (self.depth[sy, sx] >= z - 1e-5)
        rgb[sy, sx][mask] = PALETTE[label]
        labels[sy, sx][mask] = label
        depth[sy, sx][mask] = z
        return True

    def save(self, job, scene, a, folder):
        # Keep the mesh z-buffer immutable. The overlay is a separate annotated
        # image with the active receiver on top when radio icons overlap.
        base, overlay, classes = self.rgb.copy(), self.depth.copy(), self.labels.copy()
        stations = [
            self.marker(station["position"], 4, base, overlay, classes)
            for station in scene["stations"]
        ]
        for panel in scene["panels"]:
            if panel["enabled"]:
                self.marker(panel["position"], 5, base, overlay, classes)
        origin_z = min(self.near, self.depth.min(), overlay.min()) - 1.0
        geometry = np.where(np.isfinite(self.depth), self.depth - origin_z, 0).astype(np.float32)
        origin = (self.center + [0, 0, origin_z]) @ self.basis
        receiver = next(r for r in scene["receivers"] if r["id"] == scene["receiver"])
        label = SEMANTICS.index(receiver["kind"])
        n = len(a["time_s"])
        visible = np.zeros(n, bool)
        rgb = np.repeat(base[None], n, axis=0)
        depth = np.empty((n, self.h, self.w), np.float32)
        labels = np.repeat(classes[None], n, axis=0)
        for i, xyz in enumerate(a["rx_m"]):
            if i % 16 == 0:
                job.check_cancelled()
            plane = overlay.copy()
            visible[i] = self.marker(xyz, label, rgb[i], plane, labels[i])
            depth[i] = np.where(np.isfinite(plane), plane - origin_z, 0)
        path = folder / (self.name + ".npz")
        arrays = dict(
            frame=np.arange(n),
            time_s=a["time_s"],
            rx_m=a["rx_m"],
            rgb=rgb,
            depth_m=depth,
            geometry_depth_m=geometry,
            semantic=labels,
            target_uv_px=self.project(a["rx_m"])[:, :2],
            target_visible=visible,
            station_visible=np.array(stations, bool),
            origin_m=origin,
            world_to_camera=self.basis,
            pixels_per_m=self.scale,
        )
        np.savez_compressed(path, **arrays)
        with np.load(path, allow_pickle=False) as data:
            job.check(
                f"{self.name} snapshot readback",
                all(np.array_equal(data[k], value) for k, value in arrays.items())
                and np.array_equal(np.any(labels == label, axis=(1, 2)), visible)
                and np.array_equal(depth > 0, labels != 0),
                f"{n} × {self.w} × {self.h} · {visible.sum()} visible",
            )
        preview = path.with_suffix(".png")
        cols = _atlas(preview, rgb)
        return dict(
            id=self.name,
            originM=origin.tolist(),
            worldToCamera=self.basis.tolist(),
            pixelsPerM=self.scale,
            centerPx=self.offset.tolist(),
            width=self.w,
            height=self.h,
            visible=visible.tolist(),
            stationVisible=stations,
            snapshots=path.relative_to(job.path).as_posix(),
            atlas=preview.relative_to(job.path).as_posix(),
            columns=cols,
        )


def _atlas(path, frames):
    """One lossless preview per view, row-major tiles of the exported RGB tensors."""
    n, h, w, _ = frames.shape
    columns = int(np.ceil(np.sqrt(n)))
    rows = (n + columns - 1) // columns
    compress = zlib.compressobj(level=3)

    def chunk(key, data):
        return struct.pack(">I", len(data)) + key + data + struct.pack(">I", zlib.crc32(key + data))

    with path.open("wb") as stream:
        stream.write(b"\x89PNG\r\n\x1a\n")
        stream.write(chunk(b"IHDR", struct.pack(">2I5B", w * columns, h * rows, 8, 2, 0, 0, 0)))
        for start in range(0, n, columns):
            block = np.zeros((h, columns * w * 3 + 1), np.uint8)
            tiles = frames[start : start + columns].transpose(1, 0, 2, 3).reshape(h, -1)
            block[:, 1 : 1 + tiles.shape[1]] = tiles
            data = compress.compress(block.tobytes())
            if data:
                stream.write(chunk(b"IDAT", data))
        stream.write(chunk(b"IDAT", compress.flush()))
        stream.write(chunk(b"IEND", b""))
    return columns


def render(job, scene, params, a, output):
    focus = np.vstack((a["rx_m"], a["tx_m"]))
    # A plan also includes nearby context when the link crosses an empty plaza.
    # Oblique views stay tighter, so a short displacement remains inspectable.
    context = focus
    if scene["buildings"]:
        centers = np.asarray([b["position"] for b in scene["buildings"]])
        xy = focus[:, :2]
        distance = np.linalg.norm(centers[:, :2] - (xy.max(0) + xy.min(0)) / 2, axis=1)
        near = np.argsort(distance)[:4]
        near = near[distance[near] <= 1.4 * np.linalg.norm(np.ptp(xy, 0))]
        context = np.vstack((focus, centers[near]))
    cameras = [
        Camera(name, d, params["width"], context if name == "plan" else focus)
        for name, d in VIEWS[: params["views"]]
    ]
    job.progress(None, "Rasterizing synchronized camera geometry")
    for triangles, label in _triangles(job, scene, output):
        for camera in cameras:
            camera.draw(triangles, label, job)
    folder = job.path / "multimodal" / "snapshots"
    folder.mkdir(parents=True, exist_ok=True)
    views = []
    for camera in cameras:
        job.progress(
            None,
            "Writing synchronized cameras",
            completed=len(views),
            total=len(cameras),
            unit="views",
        )
        views.append(camera.save(job, scene, a, folder))
    return views
