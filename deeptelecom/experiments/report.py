"""Bounded, offline result presentation and export. No destinations supplied by clients."""

from __future__ import annotations

import hashlib
import html
import os
import zipfile
from math import prod

import numpy as np

from .storage import (
    array_path,
    canonical,
    checksum,
    local,
    manifest_at,
    query,
    read_array,
    uid,
    verify,
)


def _trace(folder, m, key, item):
    """One labelled column, uniformly indexed over its complete first dimension."""
    data = read_array(folder, item, verify=False)
    n = data.shape[0]
    indices = np.linspace(0, n - 1, min(n, 128), dtype=np.int64)
    trace = data[(indices,) + (0,) * (data.ndim - 1)]
    quantity = "magnitude" if np.iscomplexobj(trace) else "value"
    if np.iscomplexobj(trace):
        trace = np.abs(trace)
    axis = item["axes"][0]
    x = indices
    stamp = item["attrs"].get("timestamps")
    if axis == "event" and stamp:
        owner, port = stamp.split(".")
        x = read_array(folder, m["outputs"][owner][port], verify=False)[indices]
        axis = "time (s)"
    elif axis == "frame" and "channel_period_s" in item["attrs"]:
        x = indices * item["attrs"]["channel_period_s"]
        axis = "time (s)"
    elif axis == "sample" and item["fs"]:
        x = indices / item["fs"] + item["t0"]
        axis = "time (s)"
    fields = item["attrs"].get("names") or item["attrs"].get("fields")
    units = item["attrs"].get("units")
    return dict(
        output=key,
        ref=item["ref"],
        quantity=quantity,
        axis=axis,
        unit=units[0] if units else item["unit"],
        column=fields[0] if fields else None,
        selection={a: 0 for a in item["axes"][1:]},
        x=x.tolist(),
        values=trace.tolist(),
        total=n,
        fs=item["fs"],
        sampling="at most 128 uniformly indexed points",
    )


def report(folder):
    verified = verify(folder)
    m = manifest_at(folder)
    metrics = {}
    plots = []
    for node, ports in m["outputs"].items():
        for name, item in ports.items():
            key = node + "." + name
            if item["role"] not in {"observation", "prediction"}:
                continue
            if item["kind"] == "Metrics" and len(item["shape"]) == 1 and len(metrics) < 32:
                metrics[key] = dict(
                    names=item["attrs"].get("names", []),
                    units=item["attrs"].get("units", []),
                    **query(folder, node, name, limit=256),
                )
            elif (
                len(plots) < 8
                and item["kind"] not in {"Time", "Model", "Bits", "Dataset"}
                and prod(item["shape"])
                and item["shape"]
                and item["shape"][0] > 1
            ):
                plots.append(_trace(folder, m, key, item))
    return {
        **verified,
        "projectId": m["projectId"],
        "experimentId": m["experimentId"],
        "created": m["created"],
        "environment": m["environment"],
        "metrics": metrics,
        "plots": plots,
        "assumptions": {k: v["assumptions"] for k, v in m["nodes"].items()},
        "validationLevel": m["validationLevel"],
        "cached": m["cached"],
        "experimentSeed": m["config"]["seed"],
        "nodeSeeds": {k: v["seed"] for k, v in m["nodes"].items()},
        "elapsed": m["elapsed"],
        "revision": m["revision"],
        "scope": "Preview up to 32 metric vectors and 8 traces. Full arrays are listed in run.json.",
    }


def chart(data):
    """Static vector report. Only numeric coordinates and escaped text can enter the SVG."""
    plots = data["plots"]
    height = 118 + len(plots) * 210 + len(data["metrics"]) * 24
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="864" height="{height}" viewBox="0 0 864 {height}">',
        '<rect width="100%" height="100%" fill="#131b24"/>',
        '<g fill="#dce7f2" font-family="Segoe UI, sans-serif" font-size="13">',
        '<text x="30" y="34" font-size="21" font-weight="600">DeepTelecom Studio · Simulation</text>',
        f'<text x="30" y="56">{html.escape(data["experimentId"])} · {data["runId"]} · {html.escape(data["created"])}</text>',
        '<text x="30" y="78" fill="#9ab0c8">No field validation · Preview only · Uniform index selection, at most 128 points per trace</text>',
    ]
    y = 105
    for key, metric in data["metrics"].items():
        row = ", ".join(f"{v:.6g}" for v in metric["values"][:6])
        svg.append(f'<text x="30" y="{y}">{html.escape(key)}   {row}</text>')
        y += 24
    for trace in plots:
        x = trace["x"]
        values = trace["values"]
        lo, hi = min(values), max(values)

        def point(a, b, x=x, y=y, hi=hi, lo=lo):
            xx = 110 + 709 * (a - x[0]) / (x[-1] - x[0] or 1)
            yy = y + 92 if hi == lo else y + 155 - 126 * (b - lo) / (hi - lo)
            return f"{xx:.2f},{yy:.2f}"

        points = " ".join(point(a, b) for a, b in zip(x, values, strict=True))
        cut = ", ".join(f"{k}=0" for k in trace["selection"])
        col = trace["column"] or trace["quantity"]
        title = html.escape(f"{trace['output']}  ·  {col} [{trace['unit']}]  {cut}")
        svg.extend(
            [
                f'<text x="30" y="{y}" font-weight="600">{title}</text>',
                f'<rect x="110" y="{y + 29}" width="709" height="126" stroke="#344759" fill="none"/>',
                f'<text x="100" text-anchor="end" y="{y + 34}">{hi:.5g}</text>',
                f'<text x="100" text-anchor="end" y="{y + 155}">{lo:.5g}</text>',
                f'<text x="110" y="{y + 176}">{x[0]:.5g}</text>',
                f'<text text-anchor="end" x="819" y="{y + 176}">{x[-1]:.5g}</text>',
                f'<text text-anchor="middle" x="465" y="{y + 176}">{html.escape(trace["axis"])}</text>',
                f'<polyline points="{points}" stroke="#72d4cf" stroke-width="1.8" fill="none"/>',
            ]
        )
        y += 210
    return "\n".join([*svg, "</g></svg>", ""]).encode("utf8")


def export(folder):
    data = report(folder)
    m = manifest_at(folder)
    parent = local(folder.parent.parent, "exports")
    parent.mkdir(exist_ok=True)
    target = local(parent, m["runId"] + ".zip")
    sources = {local(folder, "run.json"), local(folder, "receipt.json")}
    for ports in m["outputs"].values():
        sources.update(array_path(folder, item["ref"]) for item in ports.values())
    project = m["project"] or dict(id=m["projectId"], experiments=[m["config"]])
    additions = {
        "project.json": canonical(project),
        "report.json": canonical(data),
        "plots.svg": chart(data),
        "events.json": canonical(
            {"access": m["access"], "nodes": m["nodes"], "status": m["status"]}
        ),
    }
    checksums = {p.name: checksum(p) for p in sources}
    checksums.update({k: hashlib.sha256(v).hexdigest() for k, v in additions.items()})
    additions["manifest.json"] = canonical(
        dict(
            version=1, runId=m["runId"], files=checksums, physicalValidation=m["physicalValidation"]
        )
    )
    tmp = local(parent, uid() + ".part")
    try:
        with zipfile.ZipFile(tmp, "x") as archive:
            for path in sorted(sources):
                archive.write(path, m["runId"] + "/" + path.name)
            for name, payload in additions.items():
                archive.writestr(zipfile.ZipInfo(m["runId"] + "/" + name), payload)
        with zipfile.ZipFile(tmp) as archive:
            if archive.testzip():
                raise ValueError("invalid export archive")
        if target.exists() and checksum(target) != checksum(tmp):
            raise ValueError("conflicting export, existing file retained")
        if not target.exists():
            os.replace(tmp, target)
        return dict(filename=target.name, bytes=target.stat().st_size, sha256=checksum(target))
    finally:
        tmp.unlink(missing_ok=True)
