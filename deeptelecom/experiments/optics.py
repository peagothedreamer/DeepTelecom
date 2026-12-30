"""Synthetic pinhole projection of moving ENU boxes on a separate sensor clock.

Projection: https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html
Ray/box intervals: https://www.pbr-book.org/4ed/Shapes/Basic_Shape_Interface
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from types import SimpleNamespace
from typing import Annotated

import numpy as np
from pydantic import Field

from ..config import Vec3
from .contracts import Definition, Params, Port
from .entities import _Id
from .geometry import boxes
from .learning import FEATURES
from .links import Measurements
from .project import Clocks
from .radio.contracts import spec
from .storage import digest
from .timebase import ratio
from .world import Layout, Object, geometry_ticks, layout, positions_at

PIXELS = Port("Observation", "DN", ("frame", "row", "column"))
TIMES = Port("Time", "s", ("frame",))
_TILE = 8192
_BATCH = 64
_Level = Annotated[float, Field(ge=0.0, le=1.0)]


class Camera(Measurements):
    mount: _Id = Field(description="Object bearing the camera")
    offset_m: Vec3 = Field(
        [0.0, 0.0, 0.0], description="Optical centre relative to mount in ENU metres"
    )
    azimuth_deg: float = Field(0.0, ge=-360, le=360, description="From east towards north")
    elevation_deg: float = Field(0.0, ge=-90, le=90, description="Above the horizontal")
    roll_deg: float = Field(0.0, ge=-180, le=180, description="Clockwise about the optical axis")
    horizontal_fov_deg: float = Field(90.0, gt=0.1, lt=179.9)
    width: int = Field(160, ge=1, le=16384)
    height: int = Field(90, ge=1, le=16384)
    near_m: float = Field(0.05, gt=0.0, le=1e5, description="Minimum usable axial depth")
    far_m: float = Field(1000.0, gt=0.0, le=1e6, description="Maximum usable axial depth")
    offset_s: float = Field(0.0, ge=0, description="Time of first exposure in project seconds")
    noise_dn: float = Field(0.0, ge=0, le=255, description="Gaussian read noise before clipping")
    radiance: dict[_Id, _Level] = Field(
        default_factory=dict,
        max_length=512,
        description="Normalized surface brightness by object. Default 0.7",
    )


@dataclass
class _Setup:
    ctx: Layout
    shapes: list[Object]
    ticks: int
    step: Fraction
    start: Fraction
    period: float
    count: int


def _setup(scene, clocks, p):
    ctx = layout(scene)
    objects = ctx.world.objects
    duration = ctx.world.duration
    if ctx.anchors:
        raise ValueError("Independent anchors have no optical timeline")
    if p.mount not in {o.id for o in objects}:
        raise ValueError("Camera mount must be a scene object")
    if p.near_m >= p.far_m:
        raise ValueError("Near plane must precede far plane")
    shapes = [o for o in objects if o.geometry is not None and o.id != p.mount]
    if not shapes or p.radiance.keys() - {o.id for o in shapes}:
        raise ValueError("Use explicit geometry for optical surfaces and radiance assignments")
    if p.offset_s > duration:
        raise ValueError("First exposure falls after the scene")
    ticks = geometry_ticks(ctx, p.frames, clocks.geometry)
    geometry_dt = duration / ticks
    period = clocks.sensor or duration / (p.frames - 1)
    start = Fraction(*ratio(p.offset_s / geometry_dt)) if p.offset_s else Fraction(0)
    step = Fraction(*ratio(period / geometry_dt))
    count = (ticks - start) // step + 1
    if count < 1 or count > 1_000_001 or count * p.width * p.height * len(shapes) > 256_000_000:
        raise ValueError("Optical work budget exceeded. Reduce exposures, pixels or box count.")
    return _Setup(ctx, shapes, ticks, step, start, period, count)


def _focal(p):
    return float(0.5 * p.width / np.tan(np.deg2rad(0.5 * p.horizontal_fov_deg)))


def _basis(p):
    a, e, r = np.deg2rad([p.azimuth_deg, p.elevation_deg, p.roll_deg])
    forward = np.array([np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])
    right = np.array([np.sin(a), -np.cos(a), 0.0])
    down = np.cross(forward, right)
    return forward, right * np.cos(r) + down * np.sin(r), down * np.cos(r) - right * np.sin(r)


def _rays(p, basis, focal, start, stop):
    forward, right, down = basis
    row, col = np.divmod(np.arange(start, stop), p.width)
    u = (col + 0.5 - p.width * 0.5) / focal
    v = (row + 0.5 - p.height * 0.5) / focal
    return forward + u[:, None] * right + v[:, None] * down


def _illuminate(directions, low, high, levels, p):
    """A ray's parameter is axial depth. An out-of-range foreground still blocks light."""
    parallel = np.abs(directions) < 1e-14
    inv = np.divide(1.0, directions, where=~parallel, out=np.zeros_like(directions))
    depth = np.full(len(inv), np.inf)
    intensity = np.zeros(len(inv))
    for lo, hi, value in zip(low, high, levels, strict=True):
        a, b = lo * inv, hi * inv
        enter = np.minimum(a, b)
        leave = np.maximum(a, b)
        enter[parallel] = -np.inf
        leave[parallel] = np.inf
        outside = np.any(parallel & ((lo > 0) | (hi < 0)), axis=1)
        first = enter.max(axis=1)
        last = leave.min(axis=1)
        # Closed silhouettes include a ray through an edge. A quarter-turn
        # can change a grazing interval by a few roundoff units.
        grazing = 32 * np.finfo(float).eps * np.maximum(np.abs(first), np.abs(last))
        visible = (
            (~outside)
            & (first > 0)
            & (last + grazing >= first)
            & (first < depth)
            & (first <= p.far_m)
        )
        depth[visible] = first[visible]
        intensity[visible] = value
    intensity[depth < p.near_m] = 0
    return 255 * intensity


def _render(p, setup, run):
    basis = _basis(p)
    focal = _focal(p)
    pixels = np.empty(run.outputs["pixels"].shape, dtype=np.uint8)
    duration = setup.ctx.world.duration
    period = setup.period
    times = np.minimum(duration, p.offset_s + np.arange(setup.count) * period)
    levels = [p.radiance.get(o.id, 0.7) for o in setup.shapes]
    ids = {p.mount, *(o.id for o in setup.shapes)}
    for start in range(0, setup.count, _BATCH):
        run.check()
        span = range(start, min(setup.count, start + _BATCH))
        ticks = np.fromiter((int(setup.start + k * setup.step) for k in span), np.int64)
        grid = ticks * (duration / setup.ticks)
        grid[ticks == setup.ticks] = duration
        states = positions_at(setup.ctx, grid, duration=duration, object_ids=ids)
        for j, index in enumerate(span):
            origin = states[p.mount][0][j] + p.offset_m
            low, high = boxes(
                [
                    SimpleNamespace(
                        position=states[o.id][0][j] + o.geometry.offset - origin,
                        size=o.geometry.size,
                    )
                    for o in setup.shapes
                ]
            )
            if np.any(np.all((low <= 0) & (high >= 0), axis=1)):
                raise ValueError(f"Camera inside an optical surface at exposure {index}")
            out = pixels[index].reshape(-1)
            for pos in range(0, out.size, _TILE):
                run.check()
                end = min(pos + _TILE, out.size)
                direction = _rays(p, basis, focal, pos, end)
                signal = _illuminate(direction, low, high, levels, p)
                if p.noise_dn:
                    signal += run.rng.normal(0, p.noise_dn, len(signal))
                out[pos:end] = np.rint(np.clip(signal, 0, 255))
    return {"pixels": pixels, "time": times}


def camera(scene=None, clocks=None):
    clocks = clocks or Clocks()

    def infer(p, x):
        c = _setup(scene, clocks, p)
        info = dict(
            period_s=c.period,
            focal_length_px=_focal(p),
            principal_point_px=[(p.width - 1) / 2, (p.height - 1) / 2],
            pixel_axes=["right", "down"],
            projection="pinhole",
            read_noise_dn=p.noise_dn,
        )
        timeline = dict(fs=1 / c.period, t0=p.offset_s, frame="camera_image")
        return {
            "pixels": spec(
                PIXELS,
                (c.count, p.height, p.width),
                "uint8",
                normalization="linear 8-bit digital number",
                attrs=info,
                **timeline,
            ),
            "time": spec(TIMES, (c.count,), "float64", attrs={"event": "exposure"}, **timeline),
        }

    def scratch(p, x, y):
        count = y["pixels"].shape[0]
        motion = (1 + len(_setup(scene, clocks, p).shapes)) * min(_BATCH, count) * 128
        return motion + min(_TILE, p.width * p.height) * 384 + count * 24 + (1 << 20)

    return Definition(
        "scene.camera",
        "Pinhole camera",
        "Sensing",
        Camera,
        {},
        {"pixels": PIXELS, "time": TIMES},
        infer,
        lambda p, x, run: _render(p, _setup(scene, clocks, p), run),
        purpose="simulator",
        workspace_bytes=scratch,
        implementation=digest(
            [scene.model_dump(mode="json") if scene else None, clocks.model_dump()]
        ),
        alignment="First exposure at offset_s. Sensor ticks use the latest nonfuture geometry. The optical mount follows translation and keeps its stated ENU orientation.",
        assumptions=(
            "Square pixels sampled at their centres, no distortion or motion blur. Opaque axis-aligned boxes, including visual-only geometry. Mount excluded. The nearest front face occludes. Axial clip limits.",
            "Assumed constant grayscale radiance per surface. Black background. Optional independent Gaussian read noise, rounded and clipped to 8 bits. No object identity, range, target count or trajectory in the image.",
        ),
    )


class Moments(Params):
    threshold_dn: int = Field(
        8, ge=0, le=254, description="Ignore intensities at or below this level"
    )
    cohort: str = Field("camera", min_length=1, max_length=120)


def _moments(p, x, run):
    images = x["pixels"]
    _, height, width = images.shape
    u = (np.arange(width) + 0.5) / width
    v = (np.arange(height) + 0.5) / height
    out = np.zeros((len(images), 4))
    for i, image in enumerate(images):
        run.check()
        weights = np.where(image > p.threshold_dn, image, 0)
        mass = float(weights.sum())
        if mass:
            out[i] = [
                1.0,
                mass / (255 * height * width),
                weights.sum(axis=0) @ u / mass,
                weights.sum(axis=1) @ v / mass,
            ]
    return {"features": out}


def features():
    def infer(p, x):
        s = x["pixels"]
        if s.dtype != "uint8" or not s.fs:
            raise ValueError("Expected timed 8-bit pixels")
        attrs = dict(
            columns=["valid", "mean_above_threshold", "centroid_u", "centroid_v"],
            partition="full",
            cohort=p.cohort,
            quantity=dict(
                projection="pinhole",
                height=s.shape[1],
                width=s.shape[2],
                focal_length_px=s.attrs["focal_length_px"],
                threshold_dn=p.threshold_dn,
            ),
        )
        return {
            "features": spec(
                FEATURES,
                (s.shape[0], 4),
                "float64",
                source=s,
                time_reference=s.time_reference,
                normalization="unit intensity and pixel-centre coordinates relative to image edges",
                attrs=attrs,
            )
        }

    return Definition(
        "camera.features",
        "Image intensity moments",
        "Sensing",
        Moments,
        {"pixels": PIXELS},
        {"features": FEATURES},
        infer,
        _moments,
        purpose="detector",
        workspace_bytes=lambda p, x, y: (
            4 * x["pixels"].shape[1] * x["pixels"].shape[2] + 64 * sum(x["pixels"].shape[1:])
        ),
        assumptions=(
            "Intensity-weighted aggregate over all above-threshold pixels in each image. Empty frames yield four zeros. No target association or labels.",
        ),
    )
