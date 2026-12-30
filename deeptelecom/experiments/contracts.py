"""Data exchanged by trusted numerical kernels. Ports describe constraints, Specs bind them."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from math import isfinite, prod
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict

TYPES = (
    "Scene",
    "Geometry",
    "Material",
    "Trajectory",
    "RayPaths",
    "Channel",
    "CIR",
    "CFR",
    "Waveform",
    "ResourceGrid",
    "ArrayResponse",
    "RadarCube",
    "DetectionSet",
    "RadioMap",
    "Dataset",
    "Model",
    "Metrics",
    "Bits",
    "Symbols",
    "Blocks",
    "Pilots",
    "Targets",
    "State",
    "Action",
    "Observation",
    "Features",
    "Labels",
    "Time",
)
ROLES = frozenset(
    (
        "observation",
        "prior",
        "prediction",
        "ground_truth",
        "evaluation_label",
        "future_state",
        "train_label",
        "test_label",
    )
)
PURPOSES = frozenset(
    (
        "source",
        "transform",
        "simulator",
        "detector",
        "estimator",
        "controller",
        "trainer",
        "evaluator",
    )
)


class Params(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, validate_default=True, strict=True
    )


@dataclass(frozen=True)
class Port:
    kind: str
    unit: str
    axes: tuple[str, ...]
    role: str = "observation"


@dataclass(frozen=True)
class Spec:
    kind: str
    unit: str
    axes: tuple[str, ...]
    shape: tuple[int, ...]
    dtype: str
    role: str = "observation"
    fs: float | None = None
    fc: float | None = None
    t0: float = 0.0
    frame: str = "local"
    normalization: str = "none"
    attrs: dict[str, Any] = field(default_factory=dict)
    version: int = 1
    time_reference: str = "project_start"

    @property
    def nbytes(self) -> int:
        return prod(self.shape) * np.dtype(self.dtype).itemsize

    def validate(self) -> None:
        if len(self.shape) != len(self.axes) or len(set(self.axes)) != len(self.axes):
            raise ValueError("tensor axes must be distinct and match rank")
        if any(type(n) is not int or n < 0 for n in self.shape) or len(self.shape) > 12:
            raise ValueError("invalid tensor shape")
        if np.dtype(self.dtype).kind not in "buifc" or self.role not in ROLES:
            raise ValueError("invalid dtype or information role")
        if not all(
            (self.kind, self.unit, self.frame, self.time_reference, self.normalization, *self.axes)
        ):
            raise ValueError("missing physical conventions")
        if not isfinite(self.t0) or any(
            x is not None and (not isfinite(x) or x <= 0) for x in (self.fs, self.fc)
        ):
            raise ValueError("invalid clock or carrier")
        if self.kind == "Waveform" and self.fs is None:
            raise ValueError("waveforms require an explicit sample rate")

    def metadata(self) -> dict:
        return asdict(self)


@dataclass
class Context:
    seed: int
    rng: np.random.Generator
    inputs: dict[str, Spec]
    outputs: dict[str, Spec]
    check: Callable[[], None]
    state: dict = field(default_factory=dict)
    tick: int = 0
    time_s: float = 0.0
    observed_at: dict[str, float | None] = field(default_factory=dict)


Specs = dict[str, Spec]
Arrays = dict[str, np.ndarray]


@dataclass(frozen=True)
class Definition:
    kind: str
    label: str
    category: str
    parameters: type[Params]
    inputs: dict[str, Port]
    outputs: dict[str, Port]
    infer: Callable[[Params, Specs], Specs]
    compute: Callable[[Params, Arrays, Context], Arrays]
    purpose: str = "transform"
    assumptions: tuple[str, ...] = ()
    dependencies: tuple[str, ...] = ("numpy",)
    version: int = 1
    workspace_bytes: Callable[[Params, Specs, Specs], int] | None = None
    scannable: tuple[str, ...] | None = None
    stateful: bool = False
    cacheable: bool = True
    device: str = "cpu"
    preflight: Callable[[Params], None] | None = None
    implementation: str = "unversioned"
    # A rate converter must declare how it aligns and interpolates each input clock.
    alignment: str | None = None
    probe: Callable[[], None] | None = None
    causal: bool = False
    feedback: dict[str, Spec] = field(default_factory=dict)
    block_compute: Callable[[Params, Arrays, Context], Arrays] | None = None
    replay_clock: tuple[int, float] | None = None
    bind_feedback: Callable[[Params], Specs] | None = None

    def scans(self) -> tuple[str, ...]:
        if self.scannable is not None:
            return self.scannable
        fields = self.parameters.model_json_schema()["properties"]
        return tuple(
            k
            for k, v in fields.items()
            if v.get("type") in ("integer", "number", "boolean") or "enum" in v
        )

    def describe(self) -> dict:
        return dict(
            kind=self.kind,
            version=self.version,
            label=self.label,
            category=self.category,
            purpose=self.purpose,
            inputs={k: asdict(v) for k, v in self.inputs.items()},
            outputs={k: asdict(v) for k, v in self.outputs.items()},
            parameters=self.parameters.model_json_schema(),
            scannable=self.scans(),
            assumptions=self.assumptions,
            dependencies=self.dependencies,
            device=self.device,
            stateful=self.stateful,
            cacheable=self.cacheable and not self.stateful and self.implementation != "unversioned",
            implementation=self.implementation,
            alignment=self.alignment,
            seed="node override or deterministic stream from experiment seed and node id",
            time_reference="project_start",
            shape="bound by validate() before allocation",
            access="declared inputs only",
            causal=self.causal,
            modes=["stream", "event"]
            if self.causal
            else (["batch", "stream"] if self.block_compute else ["batch"]),
            feedback={key: s.metadata() for key, s in self.feedback.items()},
        )
