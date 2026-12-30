"""Event scheduler with exact timestamps, zero-order hold and delayed, bounded state."""

from __future__ import annotations

import heapq
import time
from collections import deque
from contextlib import ExitStack
from dataclasses import replace
from fractions import Fraction

import numpy as np

from .contracts import Context, Spec
from .storage import finish_array, local, stats, uid


def _horizon(schedule):
    return Fraction(str(schedule.interval_s)) * (schedule.steps - 1)


def _grid(e, node):
    s = e.schedule
    if node.id in s.events:
        times = s.events[node.id]
        if node.clock or Fraction(str(times[-1])) > _horizon(s):
            raise ValueError(f"{node.id}: explicit events conflict with clock or exceed horizon")
        return len(times), lambda i: Fraction(str(times[i]))
    dt = getattr(e.clocks, node.clock) if node.clock else s.interval_s
    if dt is None:
        raise ValueError(f"{node.id}: missing {node.clock} clock")
    period = Fraction(str(dt))
    count = _horizon(s) // period + 1
    return count, lambda i: period * i


def series_specs(e, step):
    count, _ = _grid(e, step.node)
    if "time_s" in step.outputs:
        raise ValueError("time_s is reserved for the event clock")
    result = {}
    for key, item in step.outputs.items():
        meta = {**item.attrs, "timestamps": step.node.id + ".time_s"}
        result[key] = replace(
            item, axes=("event", *item.axes), shape=(count, *item.shape), attrs=meta
        )
        result[key].validate()
    result["time_s"] = Spec("Time", "s", ("event",), (count,), "float64")
    return result


def check_schedule(e, steps, available, estimates):
    if e.schedule.events.keys() - {n.id for n in e.nodes}:
        raise ValueError("event list refers to an unknown node")
    if e.schedule.mode == "event" and not e.schedule.events:
        raise ValueError("event mode needs explicit event times")
    lookup = {s.node.id: s for s in steps}
    for step in steps:
        count, timestamp = _grid(e, step.node)
        if step.definition.replay_clock:
            samples, fs = step.definition.replay_clock
            ticks = range(count) if step.node.id in e.schedule.events else (count - 1,)
            if count > samples or any(abs(i - float(timestamp(i)) * fs) > 1e-7 for i in ticks):
                raise ValueError(f"{step.node.id}: tensor replay clock or duration mismatch")
        for value in step.outputs.values():
            horizon = value.attrs.get("valid_until_s")
            if horizon is not None and timestamp(count - 1) > Fraction(str(horizon)):
                raise ValueError(f"{step.node.id}: schedule exceeds source duration")
            required = value.attrs.get("event_clock")
            if required and step.node.clock != required:
                raise ValueError(f"{step.node.id}: select the {required} clock")
        if step.definition.block_compute:
            from .blocks import check_block

            check_block(step, e)
        for source in step.sources.values():
            upstream = lookup[source.split(".")[0]]
            if bool(upstream.definition.block_compute) != bool(step.definition.block_compute):
                raise ValueError("a block cannot be observed before its final sample")
    history = 0
    for edge in e.edges:
        node, port = edge.target.split(".")
        if not edge.delay or node not in lookup:
            continue
        src = lookup[edge.source.split(".")[0]]
        value = available.get(edge.source)
        if value is None or value != lookup[node].inputs[port]:
            raise ValueError(f"{edge.target}: incompatible delayed source {edge.source}")
        if src.uses_test_labels or value.role not in {"observation", "prediction"}:
            raise ValueError("delayed feedback cannot transfer protected data")
        history += edge.delay * (value.nbytes + 256)
    disk = memory = work = events = 0
    largest = 0
    for step in steps:
        specs = series_specs(e, step)
        count = specs["time_s"].shape[0]
        events += count
        disk += sum(s.nbytes + 512 for s in specs.values())
        size = sum(s.nbytes for s in step.outputs.values())
        memory += 2 * size + step.workspace_bytes + 16384 * (len(specs) + 1)
        work += count * (size + step.workspace_bytes)
        largest = max(largest, *(min(65536, s.nbytes) * 2 for s in specs.values()))
    # Include the latest sample of every emitter, the queues and streaming NPY buffers.
    memory += history + max(largest, 1 << 20)
    if memory > e.budget.memory_bytes or disk > e.budget.disk_bytes:
        raise ValueError("stream budget exceeded before allocation")
    estimates.update(
        memory_bytes=memory,
        disk_bytes=disk,
        events=events,
        seconds=round(events * 0.00006 + work / 1e8, 6),
        model="60 us per causal event plus 100 MB/s work estimate",
        alignment="latest available sample at or before tick, feedback delayed in receiving ticks",
        history_bytes=history,
    )


class _Writer:
    """Keep the header and a small file buffer open. No complete time series lives in RAM."""

    def __init__(self, stack, folder, spec):
        self.spec = spec
        self.tmp = local(folder, uid() + ".npy")
        stack.callback(self.tmp.unlink, missing_ok=True)
        self.file = stack.enter_context(self.tmp.open("xb", buffering=16384))
        np.lib.format.write_array_header_1_0(
            self.file, dict(descr=np.dtype(spec.dtype).str, fortran_order=False, shape=spec.shape)
        )
        self.rows = 0

    def append(self, value):
        if (
            not isinstance(value, np.ndarray)
            or value.shape != self.spec.shape[1:]
            or value.dtype != np.dtype(self.spec.dtype)
            or not np.isfinite(value).all()
        ):
            raise ValueError("invalid causal kernel output")
        self.file.write(value.tobytes())
        self.rows += 1

    def finish(self):
        self.file.close()
        if self.rows != self.spec.shape[0]:
            raise ValueError("incomplete event series")
        data = np.load(self.tmp, mmap_mode="r", allow_pickle=False)
        try:
            summary = stats(data)
        finally:
            del data
        return finish_array(self.tmp.parent, self.tmp, self.spec, summary)


def stream(plan, manifest, folder, checkpoint):
    from .engine import _stream

    e = plan.experiment
    heap = []
    latest = {}
    contexts = {}
    writers = {}
    grids = {}
    delay = {edge.target: edge.delay for edge in e.edges if edge.delay}
    histories = {}
    access = {}
    with ExitStack() as stack:
        for index, step in enumerate(plan.steps):
            checkpoint()
            node = step.node.id
            d = step.definition
            grids[index] = _grid(e, step.node)
            heap.append((Fraction(0), index, 0))
            seed = _stream(e.seed, step.node)
            contexts[node] = Context(
                seed, np.random.default_rng(seed), step.inputs, step.outputs, checkpoint
            )
            writers[node] = {
                k: _Writer(stack, folder, v) for k, v in plan.output_specs(step).items()
            }
            manifest["nodes"][node] = dict(
                kind=d.kind,
                version=d.version,
                implementation=d.implementation,
                params=step.params.model_dump(mode="json"),
                assumptions=d.assumptions,
                seed=seed,
                clock=step.node.clock,
                origins=step.node.origins,
                sources=step.sources,
                alignment=plan.estimates["alignment"],
                seconds=0.0,
                events=0,
            )
            for port, src in step.sources.items():
                key = f"{node}.{port}"
                ticks = delay.get(key, 0)
                spec = step.inputs[port]
                if ticks:
                    histories[key] = deque(maxlen=ticks)
                access[key] = dict(
                    node=node,
                    input=port,
                    source=src,
                    role=spec.role,
                    purpose=d.purpose,
                    permitted=True,
                    delay=ticks,
                    reads=0,
                    initial_zeros=0,
                    max_age_s=0.0,
                )
                manifest["access"].append(access[key])
        heapq.heapify(heap)
        while heap:
            at = heap[0][0]
            capture = []
            while heap and heap[0][0] == at:
                _, index, tick = heapq.heappop(heap)
                checkpoint()
                step = plan.steps[index]
                node = step.node.id
                record = manifest["nodes"][node]
                ctx = contexts[node]
                ctx.time_s = float(at)
                ctx.tick = tick
                ctx.observed_at.clear()
                inputs = {}
                for port, src in step.sources.items():
                    key = f"{node}.{port}"
                    log = access[key]
                    if key in histories:
                        capture.append((key, src))
                        queue = histories[key]
                        if len(queue) < queue.maxlen:
                            spec = step.inputs[port]
                            inputs[port] = np.zeros(spec.shape, dtype=spec.dtype)
                            inputs[port].setflags(write=False)
                            ctx.observed_at[port] = None
                            log["initial_zeros"] += 1
                            continue
                        stamp, value = queue[0]
                    else:
                        stamp, value = latest[src]
                    if stamp > at:
                        raise ValueError("future observation denied")
                    inputs[port] = value
                    ctx.observed_at[port] = float(stamp)
                    log["reads"] += 1
                    log["max_age_s"] = max(log["max_age_s"], float(at - stamp))
                t = time.perf_counter()
                result = step.definition.compute(step.params, inputs, ctx)
                record["seconds"] += time.perf_counter() - t
                record["events"] += 1
                if result.keys() != step.outputs.keys():
                    raise ValueError("undeclared causal outputs")
                for port, value in result.items():
                    writers[node][port].append(value)
                    # Never let a kernel's mutable state alias a held output or delayed sample.
                    held = value.copy()
                    held.setflags(write=False)
                    latest[f"{node}.{port}"] = (at, held)
                writers[node]["time_s"].append(np.asarray(ctx.time_s))
                count, timestamp = grids[index]
                if tick + 1 < count:
                    heapq.heappush(heap, (timestamp(tick + 1), index, tick + 1))
            # Snapshot feedback only after all emitters at this timestamp have fired.
            for key, src in capture:
                histories[key].append(latest[src])
        for node, ports in writers.items():
            checkpoint()
            manifest["outputs"][node] = {k: out.finish() for k, out in ports.items()}
        checkpoint()
