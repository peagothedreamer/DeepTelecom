"""Shared static checks and resource planning. No array is materialised during graph construction."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter

from pydantic import ValidationError

from .contracts import Definition, Params, Port, Spec, Specs
from .project import Experiment, Node
from .registry import Registry, builtin_registry, missing_packages


@dataclass
class Step:
    node: Node
    definition: Definition
    params: Params
    sources: dict[str, str]
    inputs: Specs
    outputs: Specs
    workspace_bytes: int
    uses_test_labels: bool = False


@dataclass
class Plan:
    experiment: Experiment
    steps: list[Step]
    estimates: dict

    def output_specs(self, step):
        if self.experiment.schedule.mode == "batch":
            return step.outputs
        from .timeline import series_specs

        return series_specs(self.experiment, step)

    def describe(self):
        return dict(
            order=[s.node.id for s in self.steps],
            estimates=self.estimates,
            outputs={
                s.node.id: {k: v.metadata() for k, v in self.output_specs(s).items()}
                for s in self.steps
            },
            assumptions={
                s.node.id: s.definition.assumptions for s in self.steps if s.definition.assumptions
            },
        )


def _compatible(port: Port, value: Spec, purpose: str, *, output=False):
    expected = port.kind, port.unit, port.axes
    actual = value.kind, value.unit, value.axes
    if expected != actual:
        raise ValueError(f"expected type/unit/axes {expected}, received {actual}")
    if output:
        if port.role != value.role:
            raise ValueError("output information role does not match declaration")
        return
    role = value.role
    if (
        role == "future_state"
        or (
            role in {"ground_truth", "evaluation_label", "test_label"}
            and purpose != "evaluator"
            and not (role == "ground_truth" and purpose == "simulator")
        )
        or (role == "train_label" and purpose not in {"trainer", "evaluator"})
    ):
        raise ValueError(f"access denied: {purpose} cannot read {role}")
    if port.role == "reference" and purpose == "evaluator":
        return
    if port.role == "observation" and role == "prediction":
        return
    if port.role != role:
        raise ValueError(f"expected {port.role}, received {role}")


def _time(specs: Specs, d: Definition, e: Experiment):
    if not d.alignment:
        for attr in ("fs", "fc", "frame", "t0", "time_reference"):
            values = {getattr(s, attr) for s in specs.values() if getattr(s, attr) is not None}
            if len(values) > 1:
                raise ValueError(f"mismatched {attr}, declare an explicit conversion")
    if e.clocks.sample:
        for s in specs.values():
            if s.kind == "Waveform" and not math.isclose(s.fs * e.clocks.sample, 1.0, rel_tol=1e-9):
                raise ValueError("waveform rate conflicts with sample clock")
    if e.clocks.symbol:
        for s in specs.values():
            duration = s.attrs.get("symbol_time_s")
            if duration is not None and not math.isclose(duration, e.clocks.symbol, rel_tol=1e-12):
                raise ValueError("symbol duration conflicts with symbol clock")


def _bindings(e: Experiment, registry: Registry) -> dict[str, dict]:
    params = {n.id: dict(n.params) for n in e.nodes}

    def field(key):
        node, k = key.split(".")
        n = e.node(node)
        definition = registry.resolve(n.kind, n.version)
        if k not in definition.parameters.model_fields:
            raise ValueError(f"unknown parameter {key}")
        return node, k, definition.parameters.model_fields[k]

    for dest, source in e.bindings.items():
        node, k, _ = field(dest)
        seen = {dest}
        while source in e.bindings:
            if source in seen:
                raise ValueError(f"cyclic parameter binding {dest}")
            seen.add(source)
            source = e.bindings[source]
        owner, param, info = field(source)
        if param not in params[owner] and info.is_required():
            raise ValueError(f"missing bound value {source}")
        params[node][k] = params[owner].get(param, info.get_default(call_default_factory=True))
    return params


def _order(e: Experiment, targets: list[str] | None):
    nodes = {n.id: n for n in e.nodes}
    if not nodes:
        raise ValueError("empty experiment")
    incoming = {nid: {} for nid in nodes}
    for edge in e.edges:
        origin = edge.source.split(".")[0]
        node, port = edge.target.split(".")
        if origin not in nodes or node not in nodes:
            raise ValueError(f"unknown endpoint {edge.source} -> {edge.target}")
        if port in incoming[node]:
            raise ValueError(f"duplicate driver for {edge.target}")
        if edge.delay and e.schedule.mode == "batch":
            raise ValueError("a delayed edge requires a causal execution schedule")
        incoming[node][port] = edge.source
    pending = list(nodes) if targets is None else list(targets)
    if not pending:
        raise ValueError("select at least one target")
    selected = set()
    while pending:
        curr = pending.pop()
        if curr not in nodes:
            raise ValueError(f"unknown target {curr}")
        if curr in selected:
            continue
        selected.add(curr)
        pending.extend(s.split(".")[0] for s in incoming[curr].values())
    delayed = {edge.target for edge in e.edges if edge.delay}
    dependencies = {
        n: [s.split(".")[0] for p, s in incoming[n].items() if f"{n}.{p}" not in delayed]
        for n in nodes
        if n in selected
    }
    try:
        return list(TopologicalSorter(dependencies).static_order()), incoming
    except CycleError as exc:
        raise ValueError(f"zero-delay cycle: {' -> '.join(exc.args[1])}") from None


def _infer(n: Node, d: Definition, p: dict, sources: dict, available: Specs, e: Experiment) -> Step:
    if set(sources) != set(d.inputs):
        raise ValueError(f"input ports differ: {sorted(set(sources) ^ set(d.inputs))}")
    if d.device != e.budget.device:
        raise ValueError(f"requires {d.device}, requested {e.budget.device}")
    missing = missing_packages(d)
    if missing:
        raise ValueError(f"missing dependencies {missing}")
    params = d.parameters.model_validate(p)
    if set(n.origins) - d.parameters.model_fields.keys():
        raise ValueError("unknown parameter provenance")
    if "unknown" in n.origins.values():
        raise ValueError("unknown paper parameters require explicit assumptions")
    inputs = {}
    delayed = {edge.target for edge in e.edges if edge.delay}
    feedback = d.bind_feedback(params) if d.bind_feedback else d.feedback
    if d.causal != (e.schedule.mode != "batch"):
        raise ValueError(
            "use a stream/event schedule for causal kernels and batch for offline tensors"
        )
    if not d.causal and n.clock is not None:
        raise ValueError("per-node clocks require a causal schedule")
    for port, src in sources.items():
        if f"{n.id}.{port}" in delayed:
            if port not in feedback:
                raise ValueError(f"undeclared feedback input {port}")
            value = feedback[port]
        elif src not in available:
            raise ValueError(f"unknown source port {src}")
        else:
            value = available[src]
        _compatible(d.inputs[port], value, d.purpose)
        inputs[port] = value
    _time(inputs, d, e)
    outputs = d.infer(params, inputs)
    if set(outputs) != set(d.outputs):
        raise ValueError("output ports differ from registered definition")
    for port, value in outputs.items():
        value.validate()
        _compatible(d.outputs[port], value, d.purpose, output=True)
        if len(json.dumps(value.attrs, allow_nan=False)) > 32768:
            raise ValueError("oversized metadata, use a tensor port")
    _time(outputs, d, e)
    if not d.alignment:
        for a in inputs.values():
            for b in outputs.values():
                if a.kind == b.kind and a.axes == b.axes:
                    for key in ("fs", "fc", "t0", "frame", "time_reference"):
                        if getattr(a, key) != getattr(b, key):
                            raise ValueError(f"changing {key} requires explicit alignment")
    size = sum(s.nbytes for s in (*inputs.values(), *outputs.values()))
    workspace = d.workspace_bytes(params, inputs, outputs) if d.workspace_bytes else 4 * size
    if not isinstance(workspace, int) or workspace < 0:
        raise ValueError("invalid workspace estimate")
    return Step(n, d, params, sources, inputs, outputs, workspace)


def compile_graph(
    experiment: Experiment, registry: Registry | None = None, *, targets: list[str] | None = None
) -> Plan:
    e = Experiment.model_validate(experiment.model_dump(mode="json"))
    registry = registry or builtin_registry()
    order, incoming = _order(e, targets)
    params = _bindings(e, registry)
    available = {}
    test_derived = set()
    steps = []
    memory = 0
    disk = 0
    work = 0
    for nid in order:
        n = e.node(nid)
        try:
            d = registry.resolve(n.kind, n.version)
            if e.schedule.mode != "batch" and d.block_compute is not None:
                from .blocks import as_block

                d = as_block(d, n, e)
            step = _infer(n, d, params[nid], incoming[nid], available, e)
        except ValidationError as exc:
            first = exc.errors(include_input=False, include_url=False)[0]
            raise ValueError(f"{nid}.{'.'.join(map(str, first['loc']))}: {first['msg']}") from None
        except (ValueError, TypeError, OverflowError, ZeroDivisionError, KeyError) as exc:
            raise ValueError(f"{nid}: {exc}") from None
        step.uses_test_labels = any(
            step.inputs[port].role == "test_label" or src in test_derived
            for port, src in step.sources.items()
        )
        if step.uses_test_labels:
            if d.purpose != "evaluator":
                raise ValueError(f"{nid}: access denied to test_label-derived outputs")
            test_derived.update(f"{nid}.{key}" for key in step.outputs)
        steps.append(step)
        for key, spec in step.outputs.items():
            available[nid + "." + key] = spec
            disk += spec.nbytes + 256
        resident = sum(s.nbytes for s in (*step.inputs.values(), *step.outputs.values()))
        memory = max(memory, resident + step.workspace_bytes)
        work += step.workspace_bytes + resident
        if memory > e.budget.memory_bytes or disk > e.budget.disk_bytes:
            raise ValueError(
                f"{nid}: budget exceeded (memory {memory}, tensor storage {disk} bytes)"
            )
    # A throughput estimate is for ordering studies only. Wall time is enforced at checkpoints.
    estimates = dict(
        memory_bytes=memory,
        disk_bytes=disk,
        seconds=round(0.002 * len(steps) + work / 1e8, 6),
        device=e.budget.device,
        model="tensor working set and 100 MB/s work estimate",
        external_runtime_uncounted=[s.node.id for s in steps if s.definition.preflight],
    )
    if e.schedule.mode != "batch":
        from .timeline import check_schedule

        check_schedule(e, steps, available, estimates)
    for step in steps:
        if step.definition.preflight:
            try:
                step.definition.preflight(step.params)
            except (ImportError, ValueError, RuntimeError, OSError) as exc:
                raise ValueError(f"{step.node.id}: preflight failed: {exc}") from None
    return Plan(e, steps, estimates)


def validate(
    experiment: Experiment, registry: Registry | None = None, *, targets: list[str] | None = None
) -> dict:
    return compile_graph(experiment, registry, targets=targets).describe()
