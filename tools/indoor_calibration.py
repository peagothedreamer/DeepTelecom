"""Evaluate three single-frequency estimators on the six local OSF T9EDP PL tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from deeptelecom.propagation_calibration import fit, free_space_db, predict
from tools.indoor_data import PL, load_table

FREQUENCY_HZ = 3.5e9
# Observed grid convention: TX letter and number, pitch (m), last letter, last row.
GRIDS = {
    "comms": ("E", 29, 1.0, "P", 57),
    "sse": ("N", 10, 1.0, "N", 10),
    "library": ("N", 16, 1.355, "Y", 27),
}
FEATURES = ("brick", "wood", "glass", "drywall", "column", "elevator")
COUNT_FIELDS = ["Num_brick_wall", "Num_wood_wall", "Num_glass_wall", "Num_drywall", "Num_column"]


@dataclass(frozen=True)
class Point:
    building: str
    height: int
    coord: str
    distance_m: float
    counts: tuple[int, ...]
    loss_db: float

    @property
    def site(self):
        return self.building, self.coord


def _number(value, field):
    try:
        number = float(value)
    except ValueError:
        raise ValueError(f"invalid {field}") from None
    if not math.isfinite(number):
        raise ValueError(f"invalid {field}")
    return number


def _parse(building, height, row):
    coord = row["Coord."]
    letter, y, pitch, last, limit = GRIDS[building]
    if not re.fullmatch(r"[A-Z]-[1-9][0-9]?", coord) or coord[0] > last or int(coord[2:]) > limit:
        raise ValueError("invalid coordinate")
    expected = math.hypot(
        pitch * (ord(coord[0]) - ord(letter)),
        pitch * (int(coord[2:]) - y),
        1.215 if height == 2 else 0,
    )
    distance = _number(row["Distance (m)"], "distance")
    if distance <= 0 or abs(distance - expected) > 0.001:
        raise ValueError("inconsistent grid distance")
    counts = []
    for field in [*COUNT_FIELDS, "Elevator"]:
        # Only the library tables include an elevator column. Blank cells are not zero.
        value = _number(row.get(field, "0"), field)
        if value < 0 or not value.is_integer():
            raise ValueError(f"invalid {field}")
        counts.append(int(value))
    pl = _number(row["PL (dB)"], "path loss")
    if pl <= 0:
        raise ValueError("nonpositive path loss")
    return Point(building, height, coord, distance, tuple(counts), pl), abs(distance - expected)


def parse_table(name: str, contents: str):
    """Reject schema changes. Record every empty, malformed or excluded observation."""
    if name not in PL:
        raise ValueError("Unknown T9EDP table")
    building, height = name.split("_")
    rows = csv.reader(io.StringIO(contents), strict=True)
    header = next(rows, [])
    expected = ["Coord.", "Distance (m)", *COUNT_FIELDS]
    if building == "library":
        expected.append("Elevator")
    expected += ["PL (dB)", "Comments"]
    if header[: len(expected)] != expected or any(header[len(expected) :]):
        raise ValueError(f"Unexpected header in {name}")
    data, excluded, seen = [], [], set()
    comments = Counter()
    max_error = 0.0
    for line, row in enumerate(rows, 2):
        fields = [s.strip() for s in row]
        if not any(fields):
            excluded.append({"line": line, "reason": "empty"})
            continue
        if len(fields) != len(header) or any(fields[len(expected) :]):
            raise ValueError(f"Unexpected CSV width in {name}, line {line}")
        values = dict(zip(expected, fields[: len(expected)], strict=True))
        if values["Coord."] in seen:
            raise ValueError(f"Duplicate coordinate in {name}, line {line}")
        seen.add(values["Coord."])
        try:
            point, error = _parse(building, int(height), values)
        except ValueError as exc:
            excluded.append({"line": line, "coordinate": values["Coord."], "reason": str(exc)})
            continue
        if values["Comments"]:
            comments[" ".join(values["Comments"].split())] += 1
        max_error = max(max_error, error)
        data.append(point)
    if not data:
        raise ValueError(f"No usable rows in {name}")
    return data, {
        "input_rows": len(data) + len(excluded),
        "retained": len(data),
        "excluded": excluded,
        "comments_retained": dict(comments),
        "maximum_distance_discrepancy_m": max_error,
        "distance_range_m": [min(p.distance_m for p in data), max(p.distance_m for p in data)],
        "loss_range_db": [min(p.loss_db for p in data), max(p.loss_db for p in data)],
    }


def split(points: list[Point], building: str, *, transfer: bool):
    """Both antenna heights use the same partition. No measured loss enters the split."""
    guard = GRIDS[building][-1] * 3 // 4
    train, test, gap = [], [], []
    for p in points:
        if transfer:
            (test if p.building == building else train).append(p)
        elif p.building == building:
            y = int(p.coord[2:])
            (test if y > guard else train if y < guard else gap).append(p)
    if not train or not test:
        raise ValueError("Need nonempty train and test partitions")
    return train, test, gap


def _partition(points):
    ids = sorted(f"{p.building}/{p.coord}/C{p.height}" for p in points)
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate observation in partition")
    return {
        "observations": len(ids),
        "sites": len({p.site for p in points}),
        "buildings": sorted({p.building for p in points}),
        "ids_sha256": hashlib.sha256("\n".join(ids).encode()).hexdigest(),
    }


def _vectors(points):
    d = np.array([p.distance_m for p in points])
    y = np.array([p.loss_db for p in points])
    counts = np.array([p.counts for p in points])
    x = dict(zip(FEATURES, counts.T, strict=True))
    return d, y, x


def _metrics(errors):
    return {
        k: {
            "rmse_db": float(np.sqrt(np.mean(e**2))),
            "mae_db": float(np.mean(np.abs(e))),
            "mean_error_db": float(e.mean()),
            "p90_absolute_error_db": float(np.quantile(abs(e), 0.9)),
        }
        for k, e in errors.items()
    }


def compare(train, test, gap):
    """Fit on one partition. Fail explicitly on contamination or insufficient support."""
    a, b, g = ({p.site for p in part} for part in (train, test, gap))
    if a & b or a & g or b & g:
        raise ValueError("Spatial overlap between partitions")
    d0, y0, x0 = _vectors(train)
    bias = fit(d0, y0, frequency_hz=FREQUENCY_HZ)
    walls = fit(d0, y0, x0, frequency_hz=FREQUENCY_HZ)
    d, y, x = _vectors(test)
    unsupported = np.zeros(len(test), dtype=bool)
    for feature in walls.absent_in_training:
        unsupported |= x[feature] > 0
    errors = {
        "fspl": free_space_db(d, FREQUENCY_HZ) - y,
        "offset": predict(bias, d) - y,
        "walls": predict(walls, d, x, allow_unsupported=True) - y,
    }
    scores = _metrics(errors)
    by_height = {}
    for height in (1, 2):
        mask = np.array([p.height == height for p in test])
        if mask.any():
            by_height[f"C{height}"] = {
                "observations": int(mask.sum()),
                "metrics": _metrics({k: e[mask] for k, e in errors.items()}),
            }
    return {
        "train": _partition(train),
        "test": _partition(test),
        "guard": _partition(gap),
        "shared_sites": len(a & b),
        "test_rows_with_unseen_obstacles": int(unsupported.sum()),
        "test_rows_outside_training_distance_interval": int(
            ((d < d0.min()) | (d > d0.max())).sum()
        ),
        "offset": bias.model_dump(mode="json"),
        "walls": walls.model_dump(mode="json"),
        "metrics": scores,
        "wall_minus_offset_rmse_db": scores["walls"]["rmse_db"] - scores["offset"]["rmse_db"],
        "by_height": by_height,
    }, errors


def _regressions(folds):
    """Include all comparisons, including the two individual height configurations."""
    for building, fold in folds.items():
        for height, subset in [("pooled", fold), *fold["by_height"].items()]:
            scores = subset["metrics"]
            for model, baseline in (("offset", "fspl"), ("walls", "offset")):
                delta = scores[model]["rmse_db"] - scores[baseline]["rmse_db"]
                if delta >= 0:
                    yield {
                        "building": building,
                        "height": height,
                        "model": model,
                        "baseline": baseline,
                        "delta_rmse_db": delta,
                    }


def evaluate(folder: Path):
    points, quality = [], {}
    for name, (code, digest) in PL.items():
        data, review = parse_table(name, load_table(folder, name))
        points.extend(data)
        quality[name] = {"osf_id": code, "sha256": digest, **review}
    report = {
        "schema_id": "indoor-calibration-evaluation-v1",
        "source": "https://osf.io/t9edp/",
        "description": "https://doi.org/10.1038/s41597-026-06650-4",
        "authors": "Patricia Perdomo-Reyes, Giselle M. Galvan-Tejada, Amilcar Meneses-Viveros",
        "frequency_hz": FREQUENCY_HZ,
        "scope": "Measurement holdout for empirical path loss only. No validation of RT, RIS or UAV.",
        "error_sign": "predicted minus measured",
        "comparison": "Three-dimensional isotropic FSPL, train-only signed offset, then train-only offset plus nonnegative obstruction losses.",
        "partitions": "Shared coordinates for C1/C2. Spatial trains below guard, tests above it. Transfer holds out each entire building.",
        "input_rows": sum(v["input_rows"] for v in quality.values()),
        "usable": _partition(points),
        "tables": quality,
        "guard_rows": {k: v[-1] * 3 // 4 for k, v in GRIDS.items()},
        "unseen_obstruction_policy": "Zero coefficient when absent during fitting. Count affected test rows.",
    }
    for protocol in ("spatial", "building_transfer"):
        folds = {}
        collected = []
        for building in GRIDS:
            parts = split(points, building, transfer=protocol == "building_transfer")
            folds[building], errors = compare(*parts)
            collected.append(errors)
        pooled = {k: np.concatenate([e[k] for e in collected]) for k in collected[0]}
        report[protocol] = {
            "folds": folds,
            "test_rows": sum(f["test"]["observations"] for f in folds.values()),
            "pooled_metrics": _metrics(pooled),
            "rmse_non_improvements": list(_regressions(folds)),
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="New JSON file")
    args = parser.parse_args()
    report = evaluate(args.folder)
    with args.out.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(report, output, indent=2, allow_nan=False)
        output.write("\n")
    for protocol in ("spatial", "building_transfer"):
        for building, fold in report[protocol]["folds"].items():
            print(
                protocol,
                building,
                fold["test"]["observations"],
                {k: round(e["rmse_db"], 3) for k, e in fold["metrics"].items()},
            )
