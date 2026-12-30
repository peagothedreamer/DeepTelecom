# SPDX-License-Identifier: Apache-2.0
# Reservation policy adapted from kygoyuan2004/DeepTelecom_Partial
# af1c173fb434a759eab0b4e1be703936e9784935. Rebuilt for local verified signal runs.
"""Reversible digital twin reservations. This module never dispatches jobs."""

import json
import math
from collections.abc import Mapping
from dataclasses import asdict, is_dataclass
from fractions import Fraction
from pathlib import Path
from typing import Annotated

from pydantic import BeforeValidator, Field, model_validator

from .base import Strict
from .scenes import canonical, digest
from .signals import verify_signal

_LIMIT = 2**53 - 1
_Label = Annotated[str, Field(pattern=r"^\S+$", max_length=128)]
_Count = Annotated[int, Field(ge=0, le=_LIMIT)]
_Fraction = Annotated[float, Field(ge=0, le=1)]


def _capabilities(values):
    if not isinstance(values, (tuple, list, set, frozenset)) or not all(
        isinstance(v, str) for v in values
    ):
        raise ValueError("capabilities must be a collection of identifiers")
    if len(set(values)) != len(values):
        raise ValueError("duplicate capability")
    return sorted(values)


_Capabilities = Annotated[list[_Label], BeforeValidator(_capabilities)]


class TaskRequest(Strict):
    """An EVM proxy may satisfy the quality threshold only when explicitly allowed."""

    task_id: _Label
    task_type: _Label
    receiver_id: _Label | None = None
    required_capabilities: _Capabilities = []
    min_sinr_db: float = -10.0
    max_latency_ms: float = Field(default=1000, ge=0)
    priority: int = Field(default=0, ge=-_LIMIT, le=_LIMIT)
    exclusive: bool = True
    estimated_cost: float = Field(default=0.1, gt=0, le=1)
    allow_evm_proxy: bool = True


class _Station(Strict):
    estimated_latency_ms: dict[_Label, Annotated[float, Field(ge=0)]]
    capabilities: _Capabilities = ["record_iq", "estimate_channel", "recover_iq"]
    cpu_load: _Fraction = 0
    queue_depth: _Count = 0
    max_queue_depth: _Count | None = None
    battery_fraction: _Fraction = 1
    available: bool = True

    @model_validator(mode="after")
    def _capacity(self):
        if self.max_queue_depth is not None and self.queue_depth > self.max_queue_depth:
            raise ValueError("queue_depth exceeds max_queue_depth")
        return self


def _hash(value):
    return digest(canonical(value))


def _tasks(rows, receivers):
    if rows is None:
        rows = [
            dict(task_id=f"recover-{i}", task_type="recover_iq", receiver_id=rx)
            for i, rx in enumerate(receivers)
        ]
    if not isinstance(rows, (list, tuple)):
        raise ValueError("tasks must be a list or tuple")
    tasks = []
    for row in rows:
        if isinstance(row, TaskRequest):
            row = row.model_dump()
        elif is_dataclass(row) and not isinstance(row, type):
            row = asdict(row)
        tasks.append(TaskRequest.model_validate(row))
    if len({t.task_id for t in tasks}) != len(tasks):
        raise ValueError("duplicate task_id")
    return sorted(tasks, key=lambda t: (-t.priority, t.task_id))


def _stations(names, receivers, overrides):
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, Mapping) or set(overrides).difference(names):
        raise ValueError("station_overrides must map known transmitters to resource settings")
    result = {}
    for tx in names:
        settings = overrides.get(tx, {})
        if not isinstance(settings, Mapping):
            raise ValueError("station settings must be a mapping")
        station = _Station.model_validate(
            {"estimated_latency_ms": dict.fromkeys(receivers, 1.0), **settings}
        )
        if set(station.estimated_latency_ms).difference(receivers):
            raise ValueError("unknown latency receiver")
        result[tx] = station
    return result


def _quality(row, tx):
    if row["status"] != "ok" or tx not in row["sources"]:
        return "missing", None
    source = row["sources"][tx]
    if "sinr_db" in source:
        return "reported_sinr_db", source["sinr_db"]
    # Verified signal metrics report EVM as an amplitude ratio, not a percentage.
    return "evm_rms_proxy_db", -20 * math.log10(max(source["evm_rms"], 1e-12))


def _candidate(task, station, busy, quality):
    origin, db = quality
    ms = station.estimated_latency_ms.get(task.receiver_id)
    load = Fraction(str(station.cpu_load)) + Fraction(str(task.estimated_cost))
    cap = station.max_queue_depth
    rejected = []
    if not station.available:
        rejected.append("station_unavailable")
    if {task.task_type, *task.required_capabilities}.difference(station.capabilities):
        rejected.append("missing_capability")
    if busy and (task.exclusive or any(busy.values())):
        rejected.append("exclusive_conflict")
    if load > 1 or float(load) <= station.cpu_load:
        rejected.append("cpu_capacity")
    if station.queue_depth >= (_LIMIT if cap is None else cap):
        rejected.append("queue_capacity")
    if station.battery_fraction == 0:
        rejected.append("battery_empty")
    if db is None:
        rejected.append("missing_quality")
    elif origin == "evm_rms_proxy_db" and not task.allow_evm_proxy:
        rejected.append("proxy_disallowed")
    elif db < task.min_sinr_db:
        rejected.append("quality_below_threshold")
    if ms is None:
        rejected.append("missing_latency")
    elif ms > task.max_latency_ms:
        rejected.append("latency_exceeded")
    if rejected:
        return None, rejected
    margin = (task.max_latency_ms - ms) / max(1.0, task.max_latency_ms)
    score = (
        0.04 * db
        - 0.04 * task.min_sinr_db
        + 0.5 * margin
        - (0.55 * station.cpu_load + 0.05 * station.queue_depth)
        - 0.3 * (1 - station.battery_fraction)
        - task.estimated_cost
    )
    label = "EVM proxy" if origin == "evm_rms_proxy_db" else "reported SINR"
    return dict(
        task_id=task.task_id,
        task_type=task.task_type,
        receiver_id=task.receiver_id,
        gateway_id="gateway-001",
        state="planned",
        exclusive=task.exclusive,
        score=score,
        reasons=[f"{label} {db:.2f} dB", f"latency {ms:.2f} ms", f"load {station.cpu_load:.2f}"],
        quality_source=origin,
        quality_db=db,
        estimated_latency_ms=ms,
        cpu_load_before=station.cpu_load,
        cpu_load_after=float(load),
        queue_depth_after=station.queue_depth + 1,
    ), []


def _reserve(receipt, stations, tasks):
    busy = {name: {} for name in stations}
    quality = {
        tx: {rx: _quality(row, tx) for rx, row in receipt["metrics"].items()} for tx in stations
    }
    manifest = receipt["signal_manifest_sha256"]

    def snapshot():
        return _hash(
            dict(
                manifest=manifest,
                stations={k: s.model_dump() for k, s in stations.items()},
                busy=busy,
            )
        )

    initial = snapshot()
    assigned, rejected = [], []
    for task in tasks:
        candidates, reasons = {}, {}
        for tx, station in stations.items():
            link = quality[tx].get(task.receiver_id, ("missing", None))
            offer, reason = _candidate(task, station, busy[tx], link)
            if offer:
                candidates[link[0] == "reported_sinr_db", offer["score"], tx] = offer
            else:
                reasons[tx] = reason
        if not candidates:
            rejected.append(
                dict(task_id=task.task_id, reason="no_feasible_base_station", by_station=reasons)
            )
            continue
        key = max(candidates)
        tx, item = key[-1], candidates[key]
        busy[tx][task.task_id] = task.exclusive
        stations[tx].cpu_load = item["cpu_load_after"]
        stations[tx].queue_depth += 1
        assigned.append(dict(base_station_id=tx, **item))
    decision = dict(
        schema_version="deeptelecom-allocation-v1",
        gateway_id="gateway-001",
        run_id=receipt["run_id"],
        assignments=assigned,
        rejected=rejected,
        signal_channel_manifest_hash=manifest,
        manifest_pinned=True,
        physical_validation="unvalidated",
        state_sha256=initial,
        tasks_sha256=_hash([t.model_dump() for t in tasks]),
        next_state_sha256=snapshot(),
    )
    decision["rollback_point"] = _hash(decision)
    for item in reversed(assigned):
        tx = item["base_station_id"]
        station = stations[tx]
        if (
            station.cpu_load != item["cpu_load_after"]
            or station.queue_depth != item["queue_depth_after"]
            or busy[tx].pop(item["task_id"]) != item["exclusive"]
        ):
            raise ValueError("inconsistent reservation ledger")
        station.cpu_load = item["cpu_load_before"]
        station.queue_depth -= 1
    if snapshot() != initial:
        raise ValueError("reservation rollback failed")
    return decision, {
        tx: {rx: pair[0] for rx, pair in links.items()} for tx, links in quality.items()
    }


def allocate_signal(
    path, *, expected_sha256, tasks=None, station_overrides=None, require_mat=False
):
    """Verify a pinned signal kit, reserve resources locally, then undo all reservations.

    Pass TaskRequest objects or dictionaries. Per-transmitter overrides describe
    resource availability and latency only. Link quality always comes from the kit.
    """
    if not isinstance(expected_sha256, str) or not expected_sha256:
        raise ValueError("a signal.json SHA-256 digest is required")
    if not isinstance(require_mat, bool):
        raise ValueError("require_mat must be a boolean")
    receipt = verify_signal(path, expected_sha256=expected_sha256)
    raw = (Path(path) / "manifest.json").read_bytes()
    if digest(raw) != receipt["signal_manifest_sha256"]:
        raise ValueError("changed signal manifest")
    manifest = json.loads(raw)
    if manifest["propagation"]["live_sionna_rt"] is not True:
        raise ValueError("a live Sionna RT run is required")
    if require_mat and receipt["waveforms"]["independent_mat_files"] is not True:
        raise ValueError("independent MAT waveforms are required")
    receivers = receipt["metrics"]
    stations = _stations(manifest["scene"]["transmitters"], receivers, station_overrides)
    decision, sources = _reserve(receipt, stations, _tasks(tasks, receivers))
    return dict(
        schema_id="deeptelecom-signal-allocation-v1",
        run_id=receipt["run_id"],
        signal_sha256=expected_sha256,
        manifest_sha256=receipt["signal_manifest_sha256"],
        policy="simulation only, no device dispatch",
        physical_validation="unvalidated",
        quality_source=sources,
        reservation=decision,
        rollback_verified=True,
    )
