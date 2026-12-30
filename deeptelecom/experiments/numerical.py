"""Authorize a bounded, typed tensor function in one local project."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

import numpy as np
from pydantic import Field, create_model, model_validator

from ..serialization import parse_json
from .contracts import Definition, Params, Port, Spec
from .storage import canonical

ORIGIN = "python-tensor-v1"
MAX_SOURCE = 24576
MAX_CONTRACT = 24576
MAX_IO = 8 << 20
Name = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,47}$")]
Label = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[^\p{C}]+$")]


class Tensor(Params):
    """A fixed tensor shape with explicit axes and physical reference conventions."""

    kind: Name
    unit: Label
    axes: list[Name] = Field(max_length=12)
    shape: list[Annotated[int, Field(ge=1, le=1 << 20)]] = Field(max_length=12)
    dtype: Literal[
        "float32", "float64", "complex64", "complex128", "int32", "int64", "uint8", "bool"
    ] = "float64"
    role: Literal[
        "observation",
        "prior",
        "prediction",
        "ground_truth",
        "evaluation_label",
        "future_state",
        "test_label",
        "train_label",
    ] = "observation"
    fs: float | None = Field(None, gt=0)
    fc: float | None = Field(None, gt=0)
    t0: float = 0
    time_reference: Label = "project_start"
    frame: Label = "local"
    normalization: Label = "none"
    names: list[Label] = Field(default_factory=list, max_length=128)
    units: list[Label] = Field(default_factory=list, max_length=128)

    def spec(self):
        fields = self.model_dump(exclude={"names", "units"})
        fields.update(shape=tuple(self.shape), axes=tuple(self.axes))
        if self.names or self.units:
            if (
                not self.shape
                or self.shape[-1] != len(self.names)
                or len(self.names) != len(self.units)
                or len(set(self.names)) != len(self.names)
            ):
                raise ValueError("names and units must describe each final-axis quantity once")
            fields.update(attrs={"names": self.names, "units": self.units})
        return Spec(**fields)

    def port(self):
        return Port(self.kind, self.unit, tuple(self.axes), self.role)

    @model_validator(mode="after")
    def valid(self) -> Self:
        self.spec().validate()
        return self


class Parameter(Params):
    unit: Label
    minimum: float
    maximum: float
    scan: bool = True


class Program(Params):
    """Contract for an isolated array transformation. No implicit data access."""

    version: Literal[1] = 1
    purpose: Literal[
        "source",
        "transform",
        "detector",
        "estimator",
        "controller",
        "trainer",
        "evaluator",
        "simulator",
    ] = "transform"
    inputs: dict[Name, Tensor] = Field(default_factory=dict, max_length=16)
    outputs: dict[Name, Tensor] = Field(min_length=1, max_length=16)
    parameters: dict[Name, Parameter] = Field(default_factory=dict, max_length=24)
    assumptions: list[Label] = Field(default_factory=list, max_length=16)
    causal: bool = False
    feedback: list[Name] = Field(default_factory=list, max_length=16)
    alignment: Label | None = None

    @model_validator(mode="after")
    def valid(self) -> Self:
        if any(
            math.prod(t.shape) > 1 << 20 for t in (*self.inputs.values(), *self.outputs.values())
        ):
            raise ValueError("tensor program exceeds 1048576 elements per port")
        if any(
            sum(t.spec().nbytes for t in side.values()) > MAX_IO
            for side in (self.inputs, self.outputs)
        ):
            raise ValueError("tensor program exceeds 8 MiB of inputs or outputs")
        for t in self.inputs.values():
            if t.role not in {"observation", "prediction", "prior"}:
                raise ValueError("project programs cannot access protected tensors")
        if any(t.role not in {"observation", "prediction", "prior"} for t in self.outputs.values()):
            raise ValueError("use a built-in source to declare protected data")
        if self.purpose == "controller" and not self.causal:
            raise ValueError("controllers require a causal schedule")
        if self.feedback and (
            not self.causal
            or set(self.feedback) - self.inputs.keys()
            or len(self.feedback) != len(set(self.feedback))
        ):
            raise ValueError("declare causal feedback input names once")
        if self.purpose == "source" and self.inputs:
            raise ValueError("a source may not have inputs")
        if "time_s" in self.outputs and self.causal:
            raise ValueError("time_s is reserved by the causal engine")
        return self


def _worker(header, body=b""):
    raw = canonical(header)
    if len(raw) >= 131071 or len(body) > MAX_IO:
        raise ValueError("numeric message exceeds budget")
    worker = Path(__file__).with_name("_numeric_worker.py").resolve()
    lib = Path(np.__file__).resolve().parents[1]
    env = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR"}}
    env.update(
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        VECLIB_MAXIMUM_THREADS="1",
    )
    with tempfile.TemporaryDirectory() as folder:
        try:
            task = subprocess.run(
                [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(worker), str(lib)],
                input=raw + b"\n" + body,
                cwd=folder,
                env=env,
                timeout=10,
                capture_output=True,
                close_fds=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise ValueError("tensor program exceeded the 10 second worker limit") from None
    if task.returncode == 3:
        raise ValueError("tensor program isolation unavailable or process memory exhausted")
    if task.returncode:
        message = "unsupported or invalid numeric function"
        try:
            detail = json.loads(task.stderr)
            if type(detail.get("line")) is int and str(detail["reason"]).isidentifier():
                message += f" at line {detail['line']} ({detail['reason']})"
        except (KeyError, ValueError, TypeError, AttributeError):
            pass
        raise ValueError(message)
    return task.stdout


def _bindings(port_map):
    return {k: dict(shape=t.shape, dtype=t.dtype) for k, t in port_map.items()}


def _parameters(info, contract):
    fields = {}
    scans = []
    if contract.parameters.keys() - info["parameters"].keys():
        raise ValueError("parameter bounds refer to an undeclared parameter")
    for key, value in info["parameters"].items():
        if hasattr(Params, key):
            raise ValueError("reserved parameter name")
        p = contract.parameters.get(key)
        lo, hi, unit = (p.minimum, p.maximum, p.unit) if p else (-1e18, 1e18, "1")
        if not lo <= value <= hi:
            raise ValueError(f"{key}: default outside parameter bounds")
        fields[key] = (
            type(value),
            Field(default=value, ge=lo, le=hi, description=f"Project parameter ({unit})"),
        )
        if not p or p.scan:
            scans.append(key)
    return create_model("Program_" + info["id"], __base__=Params, **fields), tuple(scans)


def inspect_source(source, contract):
    if isinstance(contract, str):
        if len(contract.encode()) > MAX_CONTRACT:
            raise ValueError("contract too long")
        contract = parse_json(contract)
    if not isinstance(contract, dict):
        raise ValueError("declare the tensor contract")
    normalized = canonical(Program.model_validate(contract).model_dump(mode="json")).decode()
    if len(normalized.encode()) > MAX_CONTRACT:
        raise ValueError("tensor contract exceeds 24 KiB")
    return copy.deepcopy(_inspect(source, normalized))


@lru_cache(maxsize=64)
def _inspect(source, normalized):
    c = Program.model_validate_json(normalized)
    info = json.loads(
        _worker(dict(source=source, inputs=_bindings(c.inputs), outputs=_bindings(c.outputs)))
    )
    _parameters(info, c)
    sha = hashlib.sha256(("tensor\0" + normalized + "\0" + source).encode()).hexdigest()
    return dict(**info, source=source, contract=normalized, interface="tensor", sha256=sha)


def definition(info, asset):
    c = Program.model_validate_json(info["contract"])
    params, scannable = _parameters(info, c)
    header = dict(source=info["source"], inputs=_bindings(c.inputs), outputs=_bindings(c.outputs))

    def infer(p, x):
        for name, t in c.inputs.items():
            actual = x[name]
            expected = t.spec()
            for key in ("shape", "dtype", "fs", "fc", "frame", "t0", "time_reference"):
                if getattr(expected, key) != getattr(actual, key):
                    raise ValueError(f"{name}: input {key} does not match the function contract")
            if expected.normalization != "none" and expected.normalization != actual.normalization:
                raise ValueError(f"{name}: normalization mismatch")
            if any(list(actual.attrs.get(k, ())) != v for k, v in expected.attrs.items()):
                raise ValueError(f"{name}: quantity conventions mismatch")
        outputs = {name: t.spec() for name, t in c.outputs.items()}
        if not c.alignment:
            for key in ("fs", "fc", "frame", "t0", "time_reference"):
                values = {
                    getattr(s, key)
                    for s in (*x.values(), *outputs.values())
                    if getattr(s, key) is not None
                }
                if len(values) > 1:
                    raise ValueError(f"mismatched {key}, explicitly document the conversion")
        return outputs

    def compute(p, x, ctx):
        ctx.check()
        data = b"".join(x[k].tobytes() for k in sorted(x))
        raw = _worker(
            dict(**header, params=p.model_dump(), seed=ctx.seed, tick=ctx.tick, time_s=ctx.time_s),
            data,
        )
        result = {}
        offset = 0
        for k, s in sorted(ctx.outputs.items()):
            result[k] = np.frombuffer(raw[offset : offset + s.nbytes], dtype=s.dtype).reshape(
                s.shape
            )
            offset += s.nbytes
        if len(raw) != offset:
            raise ValueError("tensor result length mismatch")
        return result

    return Definition(
        "project." + asset.id,
        asset.name,
        "Project",
        params,
        {k: t.port() for k, t in c.inputs.items()},
        {k: t.port() for k, t in c.outputs.items()},
        infer,
        compute,
        purpose=c.purpose,
        implementation=asset.sha256,
        scannable=scannable,
        assumptions=tuple(c.assumptions)
        + (
            "Restricted Python arithmetic and NumPy operations. No imports or file, network or process calls.",
            "One isolated interpreter per invocation. 10 s timeout, one BLAS thread, 8 MiB per direction.",
            "384 MiB process cap on Windows, 1 GiB address space on POSIX. The returned values are finite.",
        ),
        workspace_bytes=lambda p, x, y: (
            (96 << 20) + 3 * sum(s.nbytes for s in (*x.values(), *y.values()))
        ),
        feedback={k: c.inputs[k].spec() for k in c.feedback},
        causal=c.causal,
        stateful=bool(c.feedback),
        cacheable=not c.causal,
        alignment=c.alignment,
    )
