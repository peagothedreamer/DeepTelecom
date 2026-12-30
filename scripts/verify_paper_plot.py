"""Audit published Fig. 10b from a local arXiv:2610.14545v1 PDF (optional pdfplumber).

Only the plot is audited. The simplified paths cannot recover individual test errors.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def _read_curve(points, xticks, yticks, size):
    # The axis labels in Fig. 10b run from 0 to 40 m and from 0 to 1.
    if len(xticks) != 5 or len(yticks) != 6:
        raise ValueError("Unexpected CDF axis layout")
    for ticks in (xticks, yticks):
        if not np.allclose(np.diff(ticks), ticks[1] - ticks[0]):
            raise ValueError("Expected a linear axis")
    x, y = np.asarray(points).T
    errors = (x - xticks[0]) * 40 / (xticks[-1] - xticks[0])
    cdf = (y - yticks[0]) / (yticks[-1] - yticks[0])
    if (
        not np.all(np.isfinite(points))
        or np.any(np.diff(cdf) < 0)
        or np.any(np.diff(errors) < 0)
        or abs(cdf[0] * size - 1) > 1e-4
        or abs(cdf[-1] - 1) > 1e-6
        or np.max(abs(size * cdf - np.rint(size * cdf))) > 1e-4
    ):
        raise ValueError("CDF incompatible with reported test size or monotonicity")
    result = {"retained_vertices": len(points)}
    for label, q in (("median_m", 0.5), ("p90_m", 0.9)):
        i = np.searchsorted(cdf, q)
        result[label] = {
            "first_vertex_at_or_above": float(errors[i]),
            "bracketing_errors": errors[i - 1 : i + 1].tolist(),
            "bracketing_ranks": np.rint(cdf[i - 1 : i + 1] * size).astype(int).tolist(),
            "linear_interpolation": float(np.interp(q, cdf, errors)),
        }
    return result


def audit(path):
    register = Path(__file__).resolve().parents[1] / "registry/claims.json"
    fig = json.loads(register.read_bytes())["papers"]["extension"]["figure_10"]
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != fig["pdf_sha256"]:
            raise ValueError(f"Expected the pinned version from {fig['pdf']}")
    import pdfplumber

    with pdfplumber.open(path) as doc:
        page = doc.pages[11]
        grid = [
            line
            for line in page.lines
            if line["x1"] < 290 and 220 < line["top"] < 380 and line["stroking_color"] == 0.85
        ]
        xticks = sorted(line["x0"] for line in grid if line["height"] > 140)
        yticks = sorted((line["top"] for line in grid if line["width"] > 185), reverse=True)
        curves = {}
        size = fig["split_counts"][-1]
        for curve in page.curves:
            if len(curve["pts"]) < 100:
                continue
            red, _, blue = curve["stroking_color"]
            model = "echo_only" if blue > red else "multimodal"
            curves[model] = _read_curve(curve["pts"], xticks, yticks, size)
    consistent = all(
        round(curves[model][label]["first_vertex_at_or_above"], 2) == fig[label][i]
        for label in ("median_m", "p90_m")
        for i, model in enumerate(("echo_only", "multimodal"))
    )
    return {
        "source": fig["pdf"],
        "sha256": fig["pdf_sha256"],
        "page": 12,
        "panel": "10b",
        "pdfplumber": pdfplumber.__version__,
        "reported_test_size": size,
        "curves": curves,
        "plot_rounding_consistent": consistent,
        "scope": "First retained vertex at or above each quantile. Plot paths are simplified.",
        "original_predictions_available": False,
        "training_reproduced": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = audit(args.pdf)
    text = json.dumps(report, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf8") as out:
            out.write(text + "\n")
    print(text)
    raise SystemExit(int(not report["plot_rounding_consistent"]))
