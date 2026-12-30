"""Versioned, portable research definitions. A scene is optional, a run is immutable."""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import Field, JsonValue, TypeAdapter, model_validator

from ..serialization import parse_json
from .contracts import Params

Id = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,47}$")]
Key = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,47}\.[A-Za-z][A-Za-z0-9_]{0,47}$")]
Seed = Annotated[int, Field(ge=0, le=2**32 - 1)]
Name = Annotated[str, Field(min_length=1, max_length=120)]
Kind = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_.-]{0,79}$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Scalar = str | float | int | bool
Ref = TypeAdapter(Id)


class Node(Params):
    id: Id
    kind: Kind
    version: int = Field(default=1, ge=1)
    params: dict[str, JsonValue] = Field(default_factory=dict)
    position: list[float] = Field(default_factory=lambda: [0.0, 0.0], min_length=2, max_length=2)
    group: Name | None = None
    seed: Seed | None = None
    clock: Literal["geometry", "channel", "symbol", "sample", "network", "sensor"] | None = None
    origins: dict[str, Literal["paper", "derived", "assumption", "unknown"]] = Field(
        default_factory=dict
    )


class Edge(Params):
    source: Key
    target: Key
    delay: int = Field(default=0, ge=0, le=4096)


class Budget(Params):
    memory_bytes: int = Field(default=256 << 20, ge=1, le=2 << 30)
    disk_bytes: int = Field(default=1 << 30, ge=1, le=16 << 30)
    seconds: float = Field(default=120, gt=0, le=3600)
    device: Literal["cpu", "gpu"] = "cpu"


class Clocks(Params):
    """Seconds. None means the attached algorithm supplies its own time grid."""

    geometry: float | None = Field(default=None, gt=0)
    channel: float | None = Field(default=None, gt=0)
    symbol: float | None = Field(default=None, gt=0)
    sample: float | None = Field(default=None, gt=0)
    network: float | None = Field(default=None, gt=0)
    sensor: float | None = Field(default=None, gt=0)


def unique(items, what):
    ids = [item.id for item in items]
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate {what} id")


class Schedule(Params):
    mode: Literal["batch", "stream", "event"] = "batch"
    steps: int = Field(default=1, ge=1, le=1_000_000)
    interval_s: float = Field(default=0.001, ge=1e-12, le=86400)
    events: dict[Id, list[float]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.mode == "batch" and (self.steps != 1 or self.events):
            raise ValueError("batch mode has one pass")
        if self.events and self.mode != "event":
            raise ValueError("explicit event times require event mode")
        for times in self.events.values():
            if (
                not times
                or times[0] != 0
                or any(b <= a for a, b in zip(times, times[1:], strict=False))
            ):
                raise ValueError("event timestamps in seconds must start at zero and increase")
        return self


class Experiment(Params):
    id: Id = "main"
    name: Name = "Experiment"
    version: Literal[1] = 1
    seed: Seed = 42
    nodes: list[Node] = Field(default_factory=list, max_length=256)
    edges: list[Edge] = Field(default_factory=list, max_length=1024)
    bindings: dict[Key, Key] = Field(default_factory=dict)
    budget: Budget = Field(default_factory=Budget)
    clocks: Clocks = Field(default_factory=Clocks)
    schedule: Schedule = Field(default_factory=Schedule)
    scene: Id | None = None

    @model_validator(mode="after")
    def identity(self) -> Self:
        unique(self.nodes, "node")
        return self

    def node(self, node_id: str) -> Node:
        for n in self.nodes:
            if n.id == node_id:
                return n
        raise ValueError(f"unknown node {node_id}")

    def add(self, node_id: str, kind: str, **params) -> Self:
        if any(n.id == node_id for n in self.nodes):
            raise ValueError(f"duplicate node {node_id}")
        self.nodes.append(Node(id=node_id, kind=kind, params=params))
        return self

    def connect(self, source: str, target: str, *, delay=0) -> Self:
        if any(e.target == target for e in self.edges):
            raise ValueError(f"{target} is already connected")
        edge = Edge(source=source, target=target, delay=delay)
        self.node(source.split(".")[0])
        self.node(target.split(".")[0])
        self.edges.append(edge)
        return self

    def remove(self, node_id: str) -> Self:
        self.nodes.remove(self.node(node_id))
        self.schedule.events.pop(node_id, None)
        prefix = node_id + "."
        self.edges = [
            e
            for e in self.edges
            if not (e.source.startswith(prefix) or e.target.startswith(prefix))
        ]
        self.bindings = {
            k: v
            for k, v in self.bindings.items()
            if not (k.startswith(prefix) or v.startswith(prefix))
        }
        return self

    def replace(self, node_id: str, kind: str, **params) -> Self:
        old = self.node(node_id)
        self.nodes[self.nodes.index(old)] = Node(
            id=node_id,
            kind=kind,
            params=params,
            position=old.position,
            group=old.group,
            seed=old.seed,
            clock=old.clock,
        )
        return self

    def subgraph(self, group: str) -> Self:
        members = {n.id for n in self.nodes if n.group == group}
        if not members:
            raise ValueError("empty node group")
        out = self.model_copy(deep=True)
        for node in self.nodes:
            if node.id not in members:
                out.remove(node.id)
        return out


class Scene(Params):
    id: Id
    name: Name
    format: Literal["studio-0.4", "components-v1", "sdk-config-v1"]
    data: dict[str, JsonValue]


class Asset(Params):
    id: Id
    name: Name
    sha256: Digest
    version: Name
    origin: Name
    role: Literal[
        "observation",
        "prediction",
        "prior",
        "train_label",
        "test_label",
        "evaluation_label",
        "ground_truth",
        "future_state",
    ] = "observation"


class Study(Params):
    id: Id
    name: Name
    experimentId: Id
    method: Literal[
        "grid", "random", "monte_carlo", "ablation", "sensitivity", "bayesian", "gradient", "pareto"
    ] = "grid"
    variables: dict[Key, list[Scalar]] = Field(default_factory=dict, max_length=12)
    axis_order: list[Key] | None = Field(default=None, max_length=12)
    repeats: int = Field(default=1, ge=1, le=1024)
    seed: Seed = 1
    budget: int = Field(default=32, ge=1, le=1024)
    metric: Key
    index: int = Field(default=0, ge=0)
    goal: Literal["min", "max"] = "min"
    initial: dict[Key, Scalar] = Field(default_factory=dict)
    constraints: dict[Key, list[float]] = Field(default_factory=dict)
    secondary: Key | None = None
    secondary_index: int = Field(default=0, ge=0)
    secondary_goal: Literal["min", "max"] = "min"
    tolerance: float = Field(default=1e-6, gt=0)
    validation_repeats: int = Field(default=0, ge=0, le=64)
    region: list[int] | None = Field(default=None, min_length=2, max_length=2)
    reduction: Literal["min", "max", "mean"] = "mean"
    max_disk_bytes: int = Field(default=2 << 30, ge=1, le=32 << 30)
    timeout_s: float = Field(default=600, gt=0, le=7200)


class Project(Params):
    version: Literal[1] = 1
    id: Id = "main"
    name: Name = "Project"
    scenes: list[Scene] = Field(default_factory=list, max_length=64)
    experiments: list[Experiment] = Field(default_factory=list, max_length=128)
    datasets: list[Asset] = Field(default_factory=list, max_length=256)
    algorithms: list[Asset] = Field(default_factory=list, max_length=128)
    models: list[Asset] = Field(default_factory=list, max_length=128)
    groups: list[Study] = Field(default_factory=list, max_length=128)

    @model_validator(mode="after")
    def references(self) -> Self:
        for key in ("scenes", "experiments", "datasets", "algorithms", "models", "groups"):
            unique(getattr(self, key), key)
        if any(e.scene and not any(s.id == e.scene for s in self.scenes) for e in self.experiments):
            raise ValueError("unknown scene reference")
        for group in self.groups:
            self.experiment(group.experimentId)
        return self

    def experiment(self, experiment_id: str = "main") -> Experiment:
        for e in self.experiments:
            if e.id == experiment_id:
                return e
        raise ValueError(f"unknown experiment {experiment_id}")

    @classmethod
    def load(cls, data: dict | str | bytes) -> Self:
        if isinstance(data, (str, bytes)):
            data = parse_json(data)
        if not isinstance(data, dict):
            raise ValueError("expected project document")
        # Original Studio scene and editor document are kept losslessly as an asset.
        scene = data.get("scene", data)
        if (
            "experiments" not in data
            and isinstance(scene, dict)
            and {"stations", "receivers", "simulation"} <= scene.keys()
        ):
            name = scene.get("name", "Imported scene")
            original = Scene(id="scene", name=name, format="studio-0.4", data=data)
            return cls(
                name=name,
                scenes=[original],
                experiments=[
                    Experiment(scene="scene", name=name).add(
                        "link",
                        "scene.channel",
                        frames=scene["simulation"].get("frames", 101),
                        tones=65,
                    )
                ],
            )
        return cls.model_validate(data)


def diff(before: dict, after: dict) -> list[dict]:
    result = []

    def compare(a, b, path):
        if type(a) is type(b) and isinstance(a, dict):
            for key in sorted(a.keys() | b.keys()):
                field = path + "/" + key.replace("~", "~0").replace("/", "~1")
                if key not in a:
                    result.append(dict(path=field, op="add", value=b[key]))
                elif key not in b:
                    result.append(dict(path=field, op="remove", old=a[key]))
                else:
                    compare(a[key], b[key], field)
        elif type(a) is type(b) and isinstance(a, list) and len(a) == len(b):
            for index, pair in enumerate(zip(a, b, strict=True)):
                compare(*pair, path + "/" + str(index))
        elif type(a) is not type(b) or a != b:
            result.append(dict(path=path, op="replace", old=a, value=b))

    compare(before, after, "")
    return result
