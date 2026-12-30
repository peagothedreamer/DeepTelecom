"""Run immutable experiment variants, pair repeats and retain unsuccessful cases."""

from __future__ import annotations

import math
import time

import numpy as np

from . import checkpoints, design
from .engine import environment, execute
from .statistics import distribution, paired, statistics
from .storage import digest, local, now, read_array, uid


def _variant(project, group, point, seed):
    p = project.model_copy(deep=True)
    e = p.experiment(group.experimentId)
    e.seed = seed
    for key, value in point.items():
        node, field = key.split(".")
        e.node(node).params[field] = value
    return p


def _selectors(g):
    result = [(g.metric, g.index, g.region)]
    if g.secondary:
        result.append((g.secondary, g.secondary_index, None))
    for key, bounds in g.constraints.items():
        if len(bounds) != 2 or bounds[1] < bounds[0]:
            raise ValueError("constraint requires inclusive [minimum,maximum]")
        result.append((key, 0, None))
    return result


def _objective_unit(default, attrs, shape, index, region):
    """A contiguous region may reduce repeated values of one physical quantity only."""
    names = attrs.get("names") or attrs.get("fields") or attrs.get("columns")
    units = attrs.get("units")
    if not names and not units:
        return default
    if not shape or any(len(cols) != shape[-1] for cols in (names, units) if cols):
        raise ValueError("objective column metadata does not match the final tensor axis")
    start, end = region if region else (index, index + 1)
    width = shape[-1]
    for cols in (names, units):
        if cols and any(
            cols[i % width] != cols[start % width]
            for i in range(start + 1, min(end, start + width))
        ):
            raise ValueError("objective region mixes distinct fields or units, select one quantity")
    return units[start % width] if units else default


def _check_metric(plan, group):
    for key, index, region in _selectors(group):
        node, port = key.split(".")
        step = next((s for s in plan.steps if s.node.id == node), None)
        if not step or port not in plan.output_specs(step):
            raise ValueError("unknown metric " + key)
        spec = plan.output_specs(step)[port]
        if step.uses_test_labels or spec.attrs.get("partition") == "test":
            raise ValueError("held-out test_label results cannot drive optimization or selection")
        size = math.prod(spec.shape)
        if spec.role not in {"prediction", "observation"} or np.dtype(spec.dtype).kind not in "fiu":
            raise ValueError("only real-valued observable or evaluation outputs can be objectives")
        if index >= size or region and not 0 <= region[0] < region[1] <= size:
            raise ValueError("objective outside tensor")
        _objective_unit(spec.unit, spec.attrs, spec.shape, index, region)


def _values(folder, result, g):
    values = []
    for key, index, region in _selectors(g):
        node, port = key.split(".")
        data = read_array(folder, result["outputs"][node][port]).reshape(-1)
        if region:
            x = data[slice(*region)]
            value = {"mean": np.mean, "max": np.max, "min": np.min}[g.reduction](x)
        else:
            value = data[index]
        values.append(float(value))
    feasible = all(
        lo <= v <= hi
        for v, (lo, hi) in zip(
            values[1 + int(g.secondary is not None) :], g.constraints.values(), strict=True
        )
    )
    return values, feasible


def study(
    ws,
    project,
    revision,
    group_id,
    *,
    preview=False,
    force=False,
    resume=None,
    batch_size=None,
    check=None,
    before_trial=None,
    group_run_id=None,
):
    """Execute a study or continue the verified prefix of a paused or interrupted one.

    before_trial receives a copy of the trial identity at the first engine checkpoint.
    Raising InterruptedError records a cancelled attempt without committing a result.
    """
    if batch_size is not None and (type(batch_size) is not int or not 1 <= batch_size <= 1024):
        raise ValueError("batchSize must be an integer from 1 to 1024")
    if type(force) is not bool or (resume is not None and force):
        raise ValueError("choose a fresh forced group or resume an existing one")
    g = next((g for g in project.groups if g.id == group_id), None)
    if not g:
        raise ValueError("unknown study")
    e = project.experiment(g.experimentId)
    options, steps = design.domain(g, e, ws.registry_for(project, e))
    n = steps * g.repeats + g.validation_repeats
    peak = 0
    space = 0
    seconds = 0
    for point in options:
        plan = ws.prepare(_variant(project, g, point, g.seed), e.id)
        _check_metric(plan, g)
        peak = max(peak, plan.estimates["memory_bytes"])
        space = max(space, plan.estimates["disk_bytes"])
        seconds = max(seconds, plan.estimates["seconds"])
    estimates = dict(
        runs=n,
        designs=len(options),
        memory_bytes=peak,
        disk_bytes=n * space,
        seconds=n * seconds,
        device=e.budget.device,
        model="upper count times largest per-run estimate",
    )
    if estimates["disk_bytes"] > g.max_disk_bytes:
        raise ValueError("group disk budget exceeded")
    if preview:
        return estimates
    root = ws.directory(project.id)
    group_run = resume if resume is not None else (group_run_id or uid())
    with checkpoints.writer(root, group_run, creating=resume is None):
        result = dict(
            format=1,
            projectSha256=digest(project.model_dump(mode="json")),
            environment=environment(plan),
            designSha256=digest(options),
            axisOrder=list(options[0]),
            force=force,
            created=now(),
            groupRunId=group_run,
            projectId=project.id,
            revision=revision,
            group=g.model_dump(mode="json"),
            estimates=estimates,
            rows=[],
            failures=[],
            interruptions=[],
            attempts=[],
            candidates=[],
            convergence=[],
            validation=[],
            physicalValidation="unvalidated",
            status="running",
            sampling="Identical node ids use common random numbers across variants at each repeat. Explicit node seeds are fixed.",
        )
        if resume is not None:
            old = checkpoints.load_group(root, group_run, project_id=project.id)
            if old["status"] not in {"paused", "cancelled", "running", "interrupted"}:
                raise ValueError("study is not resumable")
            for key in ("revision", "group", "projectSha256", "environment", "designSha256"):
                if result[key] != old[key]:
                    raise ValueError(f"cannot resume study with changed {key}")
            checkpoints.verify_group(
                root, group_run, project_id=project.id, expected_sha256=old["sha256"]
            )
            result = old
        return _advance(
            ws, project, revision, g, options, steps, result, batch_size, check, before_trial
        )


class _Paused(Exception):
    pass


def _advance(ws, project, revision, g, options, steps, result, batch_size, control, before_trial):
    root = ws.directory(project.id)
    e = project.experiment(g.experimentId)
    group_run = result["groupRunId"]
    rows = result["rows"]
    failures = result["failures"]
    previous = sorted(rows + failures, key=lambda r: r["position"])
    if pending := result.pop("pending", None):
        result["interruptions"].append(
            checkpoints.seal(
                dict(
                    **pending, status="interrupted", error="incomplete checkpoint after owner exit"
                )
            )
        )
    elapsed = result.get("elapsed", 0.0)
    attempt = dict(started=now(), startPosition=len(previous), status="running")
    result["attempts"].append(attempt)
    result["status"] = "running"
    start = time.monotonic()
    waiting = 0.0

    def duration():
        return elapsed + time.monotonic() - start - waiting

    def save():
        checkpoints.checkpoint(root, result, duration())

    save()
    cursor = 0

    def evaluate(i, repeat, validation=False):
        nonlocal cursor
        seed = int(digest([g.seed, "validation" if validation else "search", repeat])[:8], 16)
        p = _variant(project, g, options[i], seed)
        variant = p.model_dump(mode="json")
        key = digest([result["projectSha256"], g.id, options[i], repeat, validation, seed])
        if cursor < len(previous):
            prior = previous[cursor]
            if (
                prior["planKey"] != key
                or prior["candidate"] != i
                or digest(variant) != prior["variantSha256"]
            ):
                raise ValueError("committed study prefix differs from planned point")
            cursor += 1
            return prior if prior["status"] == "completed" else None
        if batch_size is not None and cursor - len(previous) >= batch_size:
            raise _Paused
        row = dict(
            position=cursor,
            planKey=key,
            variantSha256=digest(variant),
            started=now(),
            candidate=i,
            params=options[i],
            seed=seed,
            repeat=repeat,
            validation=validation,
            runId=uid(),
        )
        if duration() >= g.timeout_s:
            raise TimeoutError("group time budget reached")
        result["pending"] = row
        save()
        launched = False
        try:

            def check():
                nonlocal waiting, launched
                if not launched and before_trial:
                    launched = True
                    before_trial({**row, "params": dict(row["params"]), "groupRunId": group_run})
                if control:
                    entered = time.monotonic()
                    control()
                    waiting += time.monotonic() - entered
                if duration() >= g.timeout_s:
                    raise TimeoutError("group time budget reached")

            execution = execute(
                ws.prepare(p, e.id),
                root,
                project_id=p.id,
                revision=revision,
                project=variant,
                force=result["force"],
                run_id=row["runId"],
                check=check,
            )
            values, ok = _values(local(root, "runs", execution["runId"]), execution, g)
            row.update(value=values[0], feasible=ok, sha256=execution["sha256"], status="completed")
            node, port = g.metric.split(".")
            record = execution["outputs"][node][port]
            row["unit"] = _objective_unit(
                record["unit"], record["attrs"], record["shape"], g.index, g.region
            )
            if g.secondary:
                row["secondary"] = values[1]
            if g.constraints:
                row["constraints"] = dict(
                    zip(g.constraints, values[-len(g.constraints) :], strict=True)
                )
            rows.append(checkpoints.seal(row))
            item = rows[-1]
        except (ValueError, RuntimeError, FloatingPointError) as exc:
            failures.append(checkpoints.seal({**row, "status": "failed", "error": str(exc)[:240]}))
            item = None
        cursor += 1
        result.pop("pending")
        save()
        return item

    observed = {}
    candidates = []
    convergence = []
    result.update(candidates=candidates, convergence=convergence, validation=[])
    reference = None
    sign = 1 if g.goal == "min" else -1
    try:
        for step in range(steps):
            if g.method == "bayesian":
                i = design.bayesian(options, observed)
            elif g.method == "gradient":
                i = design.gradient(options, observed, g)
                if i is None:
                    break
            else:
                i = step
            trials = [evaluate(i, r) for r in range(g.repeats)]
            if all(row and row["feasible"] for row in trials):
                values = {r["seed"]: r["value"] for r in trials}
                if reference is None:
                    reference = values
                stats = statistics(list(values.values()), g.seed)
                item = dict(
                    candidate=i,
                    params=options[i],
                    value=stats["mean"],
                    statistics=stats,
                    paired_delta=paired(reference, values, g.seed),
                    distribution=distribution(list(values.values())),
                )
                if g.secondary:
                    item["secondary"] = sum(r["secondary"] for r in trials) / len(trials)
                candidates.append(item)
                observed[i] = sign * item["value"]
            else:
                observed[i] = max([abs(v) for v in observed.values()] + [1.0]) * 2
            if candidates:
                convergence.append(min(candidates, key=lambda c: sign * c["value"])["value"])
            save()
        if not candidates:
            raise ValueError(f"study {group_run} has no complete feasible point")
        best = min(candidates, key=lambda c: sign * c["value"])
        if g.secondary:
            result["pareto"] = design.frontier(candidates, g)
        for r in range(g.validation_repeats):
            item = evaluate(best["candidate"], r, True)
            if item:
                result["validation"].append(item)
        if cursor < len(previous):
            raise ValueError("extra committed rows after study termination")
        result.update(
            best=best,
            statistics=statistics([r["value"] for r in rows if not r["validation"]], g.seed),
            status="partial" if failures else "completed",
        )
    except _Paused:
        result["status"] = "paused"
    except (KeyboardInterrupt, InterruptedError) as exc:
        result["status"] = "cancelled" if isinstance(exc, InterruptedError) else "interrupted"
        raise
    except Exception:
        result["status"] = "failed"
        raise
    finally:
        if pending := result.pop("pending", None):
            result["interruptions"].append(
                checkpoints.seal(
                    dict(**pending, status=result["status"], error="uncommitted trial")
                )
            )
        attempt.update(status=result["status"], ended=now(), endPosition=len(rows) + len(failures))
        save()
    return result
