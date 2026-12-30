"""Out-of-core DAG execution. Only the current node's declared inputs are readable."""

from __future__ import annotations

import platform
import shutil
import sys
import time
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

import numpy as np

from .. import __version__
from .contracts import Context
from .graph import Plan, Step, compile_graph
from .project import Experiment
from .registry import Registry
from .storage import (
    array_path,
    checked_id,
    checksum,
    complete,
    digest,
    local,
    manifest_at,
    now,
    read,
    read_array,
    save_array,
    store,
    uid,
)


@lru_cache(maxsize=1)
def source_digest():
    root = Path(__file__).resolve().parents[1]
    return digest(
        {
            p.relative_to(root).as_posix(): checksum(p)
            for p in root.rglob("*")
            if p.is_file() and p.suffix in {".py", ".csv", ".yaml", ".json", ".m", ".ps1"}
        }
    )


def environment(plan: Plan):
    packages = {"numpy", "pydantic", "scipy"}
    for step in plan.steps:
        packages.update(step.definition.dependencies)
    return dict(
        sdk=__version__,
        source_sha256=source_digest(),
        python=platform.python_version(),
        platform=sys.platform,
        machine=platform.machine(),
        device=plan.experiment.budget.device,
        dependencies={p: version(p) for p in sorted(packages)},
    )


def _stream(seed, node):
    if node.seed is not None:
        return node.seed
    return int(digest([seed, node.id])[:16], 16)


def _restore(root, folder, key, step):
    pointer = local(root, "cache", key + ".json")
    if not pointer.exists():
        return None
    record = read(pointer)
    parent = local(root, "runs", checked_id(record["runId"]))
    prior = manifest_at(parent, record["sha256"])
    node = record["node"]
    if prior["status"] != "completed" or prior["nodes"][node]["key"] != key:
        raise ValueError("invalid cache provenance")
    values = prior["outputs"][node]
    if values.keys() != step.outputs.keys():
        raise ValueError("cached outputs differ from declaration")
    for port, item in values.items():
        spec = step.outputs[port].metadata()
        if digest({k: item[k] for k in spec}) != digest(spec):
            raise ValueError("cached output metadata changed")
        read_array(parent, item)
        target = array_path(folder, item["ref"])
        if not target.exists():
            shutil.copyfile(array_path(parent, item["ref"]), target)
    return values, prior["runId"]


def _compute(step: Step, folder, items, seed, check):
    arrays = {k: read_array(folder, v) for k, v in items.items()}
    ctx = Context(seed, np.random.default_rng(seed), step.inputs, step.outputs, check)
    result = step.definition.compute(step.params, arrays, ctx)
    if result.keys() != step.outputs.keys():
        raise ValueError("kernel returned undeclared outputs")
    return {key: save_array(folder, arr, step.outputs[key]) for key, arr in result.items()}


def summary(manifest):
    return {
        k: manifest[k]
        for k in (
            "runId",
            "projectId",
            "experimentId",
            "revision",
            "created",
            "status",
            "cached",
            "outputs",
            "physicalValidation",
            "elapsed",
            "targets",
        )
    } | {"sha256": digest(manifest), "forceRecompute": manifest.get("forceRecompute")}


def execute(
    plan: Plan,
    root: Path,
    *,
    project_id="main",
    revision=0,
    force=False,
    check=None,
    run_id=None,
    project=None,
    parent=None,
):
    root = local(Path(root))
    run_id = checked_id(run_id or uid())
    folder = local(root, "runs", run_id)
    metadata = environment(plan)
    e = plan.experiment
    folder.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    m = dict(
        version=1,
        runId=run_id,
        projectId=project_id,
        experimentId=e.id,
        revision=revision,
        forceRecompute=force,
        created=now(),
        status="running",
        physicalValidation="unvalidated",
        validationLevel="simulation",
        environment=metadata,
        config=e.model_dump(mode="json"),
        project=project,
        parent=parent,
        estimates=plan.estimates,
        targets=[s.node.id for s in plan.steps],
        nodes={},
        outputs={},
        access=[],
        cached=[],
    )
    waiting = 0.0

    def checkpoint():
        nonlocal waiting
        if check:
            entered = time.monotonic()
            check()
            waiting += time.monotonic() - entered
        if time.monotonic() - started - waiting > e.budget.seconds:
            raise TimeoutError("experiment time budget exceeded")

    pending = []
    try:
        if e.schedule.mode != "batch":
            from .timeline import stream

            stream(plan, m, folder, checkpoint)
        for step in plan.steps if e.schedule.mode == "batch" else ():
            checkpoint()
            node = step.node.id
            d = step.definition
            seed = _stream(e.seed, step.node)
            params = step.params.model_dump(mode="json")
            inputs = {}
            for port, src in step.sources.items():
                owner, label = src.split(".")
                inputs[port] = m["outputs"][owner][label]
                m["access"].append(
                    dict(
                        node=node,
                        input=port,
                        source=src,
                        role=inputs[port]["role"],
                        purpose=d.purpose,
                        permitted=True,
                    )
                )
            key = digest(
                dict(
                    kind=d.kind,
                    version=d.version,
                    implementation=d.implementation,
                    environment=metadata,
                    seed=seed,
                    params=params,
                    inputs=inputs,
                    outputs={k: s.metadata() for k, s in step.outputs.items()},
                )
            )
            record = dict(
                key=key,
                kind=d.kind,
                version=d.version,
                implementation=d.implementation,
                seed=seed,
                params=params,
                assumptions=d.assumptions,
                alignment=d.alignment,
                origins=step.node.origins,
                sources=step.sources,
            )
            m["nodes"][node] = record
            cacheable = d.cacheable and not d.stateful and d.implementation != "unversioned"
            t = time.perf_counter()
            hit = _restore(root, folder, key, step) if cacheable and not force else None
            if hit:
                values, record["cached_from"] = hit
                m["cached"].append(node)
            else:
                values = _compute(step, folder, inputs, seed, checkpoint)
                if cacheable:
                    pending.append((key, node))
            record["seconds"] = time.perf_counter() - t
            m["outputs"][node] = values
            checkpoint()
        m["status"] = "completed"
    except Exception as exc:
        m["status"] = "cancelled" if isinstance(exc, InterruptedError) else "failed"
        m["error"] = (
            str(exc)[:512]
            if isinstance(exc, (ValueError, TimeoutError, InterruptedError))
            else type(exc).__name__
        )
        raise
    finally:
        m["elapsed"] = time.monotonic() - started
        m["checkpoint_seconds"] = waiting
        complete(folder, m)
    signature = digest(m)
    for key, node in pending:
        store(local(root, "cache", key + ".json"), dict(runId=run_id, node=node, sha256=signature))
    return summary(m)


def run(
    experiment: Experiment,
    root: Path,
    *,
    registry: Registry | None = None,
    targets=None,
    force=False,
):
    return execute(compile_graph(experiment, registry, targets=targets), root, force=force)
