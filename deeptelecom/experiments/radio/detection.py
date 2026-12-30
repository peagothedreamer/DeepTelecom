"""Blind 2-D cell averaging, peak selection, then separate ground-truth scoring.

For iid exponential power cells, alpha=N*expm1(-log(Pfa)/N).
https://www.mathworks.com/help/radar/ug/constant-false-alarm-rate-cfar-detection.html
"""

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params, Port
from .contracts import METRICS, compare_axes, metrics, spec
from .radar import CUBE, TARGETS

MASK = Port("DetectionSet", "1", CUBE.axes, "prediction")
THRESHOLD = Port("RadioMap", "1", CUBE.axes, "prediction")
ESTIMATES = Port("DetectionSet", "SI", ("candidate", "field"), "prediction")


class Cfar(Params):
    training_range: int = Field(4, ge=1, le=4096, description="Training cells per range side")
    training_doppler: int = Field(4, ge=1, le=4096, description="Training cells per Doppler side")
    guard_range: int = Field(1, ge=0, le=4096, description="Guard cells per range side")
    guard_doppler: int = Field(1, ge=0, le=4096, description="Guard cells per Doppler side")
    pfa: float = Field(
        1.0e-5,
        gt=0,
        lt=1,
        description="Nominal single-cell false alarm probability under iid complex Gaussian noise",
    )

    @property
    def margins(self):
        return self.training_doppler + self.guard_doppler, self.training_range + self.guard_range


class Peaks(Params):
    capacity: int = Field(
        256,
        ge=1,
        le=4096,
        description="Storage budget only. Failure on overflow, no top-K truncation.",
    )
    radius: int = Field(
        1, ge=0, le=64, description="Peak suppression radius in bins (zero retains all crossings)"
    )


class Match(Params):
    range_gate_m: float = Field(3.0, gt=0, description="Maximum absolute range mismatch (m)")
    velocity_gate_m_s: float = Field(
        4.0, gt=0, description="Maximum absolute signed speed mismatch (m/s)"
    )


def _detector_spec(p, x):
    src = x["cube"]
    d, r = p.margins
    if src.shape[0] <= 2 * d or src.shape[1] <= 2 * r:
        raise ValueError("No valid cell under test remains inside the CFAR margins")
    n = (2 * d + 1) * (2 * r + 1) - (2 * p.guard_doppler + 1) * (2 * p.guard_range + 1)
    attrs = src.attrs | {
        "excluded_doppler_edge": d,
        "excluded_range_edge": r,
        "training_cells": n,
        "nominal_pfa": p.pfa,
        "alpha": float(n * np.expm1(-np.log(p.pfa) / n)),
    }
    return {
        "mask": spec(MASK, src.shape, "bool", source=src, attrs=attrs),
        "threshold": spec(
            THRESHOLD,
            src.shape,
            "float64",
            source=src,
            attrs=attrs,
            normalization="squared channel voltage; untested margins zero",
        ),
        "metrics": metrics(("crossing_fraction", "1"), ("crossings", "cell"), ("tested", "cell")),
    }


def _window_sum(power, width):
    """Sum complete horizontal windows without subtracting large nearly equal totals."""
    if width == 1:
        return power
    rows, n = power.shape
    # Each window is one block suffix plus at most one prefix of the next block.
    # Only nonnegative powers are added. Both time and storage remain linear.
    blocks = np.zeros((rows, (n + width - 1) // width, width), dtype=power.dtype)
    flat = blocks.reshape(rows, -1)
    flat[:, :n] = power
    prefix = blocks[:, 1:, :-1].cumsum(axis=-1)
    reverse = blocks[:, :, ::-1]
    np.cumsum(reverse, axis=-1, out=reverse)
    blocks[:, :-1, 1:] += prefix
    return flat[:, : n - width + 1]


def _box(power, height, width):
    return _window_sum(_window_sum(power, width).T, height).T


def _detect(p, x, ctx):
    power = np.abs(x["cube"]) ** 2
    d, r = p.margins
    td, tr = p.training_doppler, p.training_range
    attrs = ctx.outputs["mask"].attrs
    height, width = power.shape[0] - 2 * d, power.shape[1] - 2 * r
    # Do not include the test and guard cells at any stage of the sum.
    horizontal = _box(power, td, 2 * r + 1)
    training = horizontal[:height] + horizontal[-height:]
    del horizontal
    ctx.check()
    sides = _box(power[td:-td], 2 * p.guard_doppler + 1, tr)
    training += sides[:, :width]
    training += sides[:, -width:]
    del sides
    ctx.check()
    threshold = np.zeros(power.shape)
    mask = np.zeros(power.shape, bool)
    cut = np.s_[d:-d, r:-r]
    threshold[cut] = training * (attrs["alpha"] / attrs["training_cells"])
    mask[cut] = power[cut] > threshold[cut]
    count = np.count_nonzero(mask)
    return {
        "mask": mask,
        "threshold": threshold,
        "metrics": np.array([count / training.size, count, training.size]),
    }


def _estimate_spec(p, x):
    cube, mask = x["cube"], x["mask"]
    compare_axes(cube, mask)
    for key in ("range_bin_m", "velocity_per_bin_m_s", "zero_doppler_index", "doppler_bin_hz"):
        if cube.attrs[key] != mask.attrs[key]:
            raise ValueError("Mask bins do not correspond to this range-Doppler transform")
    geometry = cube.attrs.get("geometry", "monostatic")
    if mask.attrs.get("geometry", "monostatic") != geometry:
        raise ValueError("Detection mask geometry differs from the radar cube")
    coordinates = (
        ["excess_path", "excess_rate"] if geometry == "bistatic" else ["range", "velocity"]
    )
    return {
        "detections": spec(
            ESTIMATES,
            (p.capacity, 4),
            "float64",
            source=cube,
            attrs={
                "names": ["valid", *coordinates, "power"],
                "geometry": geometry,
                "units": ["1", "m", "m/s", "1"],
                "velocity_sign": "positive increasing excess path"
                if geometry == "bistatic"
                else "positive receding",
            },
        ),
        "metrics": metrics(
            ("detections", "1"),
        ),
    }


def _peaks(p, x, ctx):
    from scipy.ndimage import maximum_filter

    a = ctx.inputs["cube"].attrs
    power = abs(x["cube"]) ** 2
    keep = x["mask"]
    if p.radius:
        peak = maximum_filter(power, size=2 * p.radius + 1, mode="constant", cval=0)
        keep = keep & (peak == power)
    count = np.count_nonzero(keep)
    if count > p.capacity:
        raise ValueError(
            f"Detection capacity {p.capacity} exceeded by {count} candidates. No truncation."
        )
    d, r = np.nonzero(keep)
    z = np.zeros((p.capacity, 4))
    z[:count, 0] = 1.0
    z[:count, 1] = r * a["range_bin_m"]
    z[:count, 2] = (d - a["zero_doppler_index"]) * a["velocity_per_bin_m_s"]
    z[:count, 3] = power[d, r]
    return {"detections": z, "metrics": np.array([float(count)])}


def _match_spec(p, x):
    if x["targets"].attrs.get("geometry", "monostatic") != x["detections"].attrs.get(
        "geometry", "monostatic"
    ):
        raise ValueError("Monostatic range and bistatic excess path cannot be matched")
    if x["targets"].attrs.get("units", [])[:2] != ["m", "m/s"] or x["detections"].attrs.get(
        "units", []
    )[1:3] != ["m", "m/s"]:
        raise ValueError("Range and signed velocity must be in metres and metres per second")
    return {
        "metrics": metrics(
            ("matches", "1"),
            ("false_alarms", "1"),
            ("misses", "1"),
            ("range_sse", "m²"),
            ("velocity_sse", "m²/s²"),
        )
    }


def _match(p, x, ctx):
    from scipy.optimize import linear_sum_assignment

    ref = x["targets"][:, :2]
    estimated = x["detections"]
    y = estimated[estimated[:, 0] == 1.0, 1:3]
    errors = ref[:, None, :] - y[None, :, :]
    normalized = errors / [p.range_gate_m, p.velocity_gate_m_s]
    ok = (abs(normalized) <= 1.0).all(axis=2)
    # Larger than the total possible feasible cost. Maximize cardinality first.
    cost = np.where(ok, (normalized**2).sum(axis=2), 2 * min(len(y), len(ref)) + 1)
    i, j = linear_sum_assignment(cost)
    good = ok[i, j]
    n = np.count_nonzero(good)
    sse = (errors[i[good], j[good]] ** 2).sum(axis=0)
    return {"metrics": np.array([n, len(y) - n, len(ref) - n, *sse], dtype=float)}


def definitions():
    return [
        Definition(
            "radar.cfar",
            "2-D CA-CFAR",
            "Sensing",
            Cfar,
            {"cube": CUBE},
            {"mask": MASK, "threshold": THRESHOLD, "metrics": METRICS},
            _detector_spec,
            _detect,
            purpose="detector",
            assumptions=(
                "Single-look square-law CA-CFAR. Complete rectangular training ring only. α=N(Pfa^(-1/N)−1) assumes iid exponential cell powers. With tapering, nulls, oversampling or nonuniform QAM the target Pfa is nominal. Crossing fraction equals an empirical false alarm rate only in noise-only controls.",
            ),
        ),
        Definition(
            "radar.estimate",
            "Estimate target peaks",
            "Sensing",
            Peaks,
            {"cube": CUBE, "mask": MASK},
            {"detections": ESTIMATES, "metrics": METRICS},
            _estimate_spec,
            _peaks,
            purpose="detector",
            dependencies=("numpy", "scipy"),
            assumptions=(
                "Bin-centre estimates at local maxima. Tied maxima retained. No true count, range or velocity input.",
            ),
        ),
        Definition(
            "radar.match",
            "Match detections to truth",
            "Metrics",
            Match,
            {"targets": TARGETS, "detections": ESTIMATES},
            {"metrics": METRICS},
            _match_spec,
            _match,
            purpose="evaluator",
            dependencies=("numpy", "scipy"),
            workspace_bytes=lambda p, x, y: (
                100 * x["targets"].shape[0] * x["detections"].shape[0] + 65536
            ),
            assumptions=(
                "Maximum-cardinality one-to-one matching within rectangular gates, then minimum squared normalized error. Errors refer to initial range and signed velocity. RMSE=sqrt(SSE/matches) when matches>0.",
            ),
        ),
    ]
