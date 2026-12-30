"""Immutable, typed tensor assets. Only local operators may introduce data into a project."""

from __future__ import annotations

import re
from dataclasses import replace

import numpy as np

from .contracts import Definition, Params, Port
from .numerical import Tensor
from .project import Asset
from .storage import digest, local, read, read_array, save_array, store

PREFIX = "tensor-v1/"
MAX_BYTES = 32 << 20


def attach_tensor(project, root, asset_id, values, contract, *, origin, version="1"):
    """Store an authorized array, its provenance and physical contract beneath workspace.directory(id).

    Save the project with the current revision after attaching the assets.
    """
    if not isinstance(asset_id, str) or not re.fullmatch("[a-z][a-z0-9_]{0,39}", asset_id):
        raise ValueError("use a lowercase tensor asset name")
    if any(a.id == asset_id for a in (*project.datasets, *project.models)):
        raise ValueError("project dataset limit or duplicate asset")
    if not isinstance(origin, str) or not re.fullmatch(r"[\w][\w .+()@-]{0,104}", origin):
        raise ValueError("use a source identifier without paths, URLs or credentials")
    tensor = contract if isinstance(contract, Tensor) else Tensor.model_validate(contract)
    records = project.models if tensor.kind == "Model" else project.datasets
    if len(records) >= (128 if records is project.models else 256):
        raise ValueError("project asset limit")
    spec = tensor.spec()
    if spec.nbytes > MAX_BYTES:
        raise ValueError("tensor exceeds the 32 MiB local asset budget")
    x = np.asarray(values)
    if x.dtype != np.dtype(spec.dtype) or x.shape != spec.shape or not np.isfinite(x).all():
        raise ValueError("provide a finite array in exactly the declared shape and dtype")
    folder = local(root, "tensors")
    folder.mkdir(parents=True, exist_ok=True)
    record = save_array(folder, x, spec)
    data = dict(
        id=asset_id,
        version=version,
        origin=origin,
        contract=tensor.model_dump(mode="json"),
        output=record,
    )
    asset = Asset(
        id=asset_id,
        name=asset_id,
        version=version,
        origin=PREFIX + origin,
        role=spec.role,
        sha256=digest(data),
    )
    store(local(folder, asset.sha256 + ".json"), data)
    records.append(asset)
    return asset


def definitions(root, asset):
    folder = local(root, "tensors")
    path = local(folder, asset.sha256 + ".json")
    if not path.is_file() or path.stat().st_size > 131072:
        raise ValueError(f"local tensor {asset.id} is unavailable")
    data = read(path)
    if (
        digest(data) != asset.sha256
        or data["id"] != asset.id
        or data["version"] != asset.version
        or PREFIX + data["origin"] != asset.origin
        or data["contract"]["role"] != asset.role
    ):
        raise ValueError("tensor identity or checksum mismatch")
    tensor = Tensor.model_validate(data["contract"])
    spec = tensor.spec()
    if spec.nbytes > MAX_BYTES:
        raise ValueError("asset over budget")
    record = data["output"]
    verify_contract(record, tensor)

    def infer(p, x):
        read_array(folder, record)
        return {"value": spec}

    def compute(p, x, ctx):
        return {"value": read_array(folder, record)}

    def node(prefix, out, bind, run, *, causal=False):
        assumptions = [
            "Registered local tensor. Source " + data["origin"] + ", version " + asset.version + "."
        ]
        if causal:
            assumptions.append(
                "Emit one acquisition per tick, starting at zero, without interpolation."
            )
        return Definition(
            prefix + "." + asset.id,
            asset.name,
            "Dataset",
            Params,
            {},
            {"value": Port(out.kind, out.unit, out.axes, out.role)},
            bind,
            run,
            purpose="source",
            implementation=asset.sha256,
            assumptions=tuple(assumptions),
            causal=causal,
            cacheable=not causal,
            stateful=causal,
            workspace_bytes=lambda p, x, y: spec.nbytes,
            replay_clock=(spec.shape[0], spec.fs) if causal else None,
        )

    nodes = [node("asset", spec, infer, compute)]
    if (
        spec.axes
        and spec.axes[0] in {"time", "frame", "event", "slot", "sample"}
        and spec.fs
        and spec.t0 == 0
        and spec.kind != "Waveform"
        and spec.role in {"observation", "prediction", "ground_truth"}
    ):
        item = replace(
            spec,
            shape=spec.shape[1:],
            axes=spec.axes[1:],
            fs=None,
            attrs=spec.attrs if len(spec.shape) > 1 else {},
        )

        def sample(p, x, ctx):
            if "data" not in ctx.state:
                ctx.state["data"] = read_array(folder, record)
            if ctx.tick >= spec.shape[0] or abs(ctx.tick - ctx.time_s * spec.fs) > 1e-7:
                raise ValueError("tensor replay clock or duration mismatch")
            return {"value": np.asarray(ctx.state["data"][ctx.tick])}

        def bind(p, x):
            infer(p, x)
            return {"value": item}

        nodes.append(node("replay", item, bind, sample, causal=True))
    return nodes


def verify_contract(record, tensor):
    expected = tensor.spec().metadata()
    if set(record) != set(expected) | {"ref", "stats", "bytes"} or digest(
        {key: record[key] for key in expected}
    ) != digest(expected):
        raise ValueError("tensor data and physical contract disagree")
