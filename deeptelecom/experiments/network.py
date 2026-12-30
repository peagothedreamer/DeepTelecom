"""Multi-cell observations and causal single-user-per-cell scheduling.

The A3 entry inequality follows TS 38.331 §5.5.4.4 with zero frequency and
cell offsets. This is a power proxy with a sampled timer, not an RRC stack.
"""

from __future__ import annotations

import math
from typing import Literal

import numpy as np
from pydantic import Field

from . import links
from .contracts import Definition, Params, Port
from .feedback import Queue, capacity, fluid
from .project import Clocks
from .radio.contracts import spec
from .storage import digest
from .world import snapshot

POWER = Port("Observation", "dBm", ("receiver", "station"))
SINR = Port("Observation", "dB", ("receiver", "station"))
CELL = Port("Action", "index", ("receiver",), "prediction")
SWITCH = Port("Metrics", "1", ("receiver",))
BITS = Port("Metrics", "bit", ("receiver",))
RATE = Port("Metrics", "bit/s", ("receiver",))
GRANT = Port("Action", "1", ("receiver",), "prediction")
SERVICE = dict(sent=BITS, dropped=BITS, backlog=BITS, rate=RATE, grant=GRANT)
CAUSAL = dict(causal=True, stateful=True, cacheable=False)


class Monitor(Params):
    tones: int = Field(default=1, ge=1, le=1048576)
    path_slots: int = Field(default=16, ge=1, le=4096)
    measurement_std_db: float = Field(default=0.0, ge=0, le=40)


class Association(Params):
    margin_db: float = Field(default=3, ge=0, le=40)
    ttt_s: float = Field(default=0.08, ge=0, le=120, description="Time to trigger in seconds")
    initial_station: int | None = Field(default=None, ge=0)


class Scheduler(Queue):
    policy: Literal["round_robin", "max_rate", "proportional_fair"] = "round_robin"
    average_s: float = Field(default=0.5, gt=0, le=3600)


def _sweep(p):
    return links.Sweep(frames=2, chunk=1, tones=p.tones, path_slots=p.path_slots)


def monitor(scene=None, clocks=None):
    clocks = clocks or Clocks()
    geometry = clocks.model_copy(update={"channel": None})
    identity = digest([scene.model_dump(mode="json") if scene else None, clocks.model_dump()])

    def inspect(p, x):
        ctx = links._settings(scene, _sweep(p), geometry)
        if ctx.anchors:
            raise ValueError("independent anchors have no mobility time axis")
        attrs = dict(
            event_clock="channel",
            valid_until_s=ctx.world.duration,
            receivers=[o.id for o in ctx.rx],
            stations=[o.id for o in ctx.tx],
            scene=identity,
            bandwidth_hz=ctx.world.bandwidthMHz * 1e6,
        )
        options = dict(fc=ctx.world.frequencyGHz * 1e9, attrs=attrs, frame="ENU")
        shape = (len(ctx.rx), len(ctx.tx))
        return dict(
            power=spec(POWER, shape, "float64", **options),
            sinr=spec(SINR, shape, "float64", **options),
        )

    def scratch(p, x, y):
        cells = math.prod(y["sinr"].shape)
        internal = links.channel(scene, geometry)
        sweep = _sweep(p)
        return internal.workspace_bytes(sweep, {}, {}) + cells * (
            16 * p.tones + 48 * p.path_slots + 256
        )

    def observe(p, x, c):
        if "scene" not in c.state:
            c.state["scene"] = links._settings(scene, _sweep(p), geometry)
        ctx = c.state["scene"]
        states = snapshot(ctx, c.time_s, clocks.geometry)
        values = links.solve_links(ctx, _sweep(p), states, c.check)
        watts_mw = np.mean(np.abs(values["cfr"][0]) ** 2, axis=-1)
        tx_dbm = np.asarray([o.transmitter.powerDbm for o in ctx.tx])
        power_dbm = tx_dbm + 10 * np.log10(np.maximum(watts_mw, 1e-30))
        power_dbm += c.rng.normal(0, p.measurement_std_db, power_dbm.shape)
        return dict(power=power_dbm, sinr=values["sinr"][0])

    return Definition(
        "scene.observe",
        "Cell power and SINR reports",
        "Network",
        Monitor,
        {},
        dict(power=POWER, sinr=SINR),
        inspect,
        observe,
        "simulator",
        (
            "Carrier-referenced scene model at current geometry. All stations transmit continuously.",
            "Power proxy averages sampled tones with optional Gaussian report error. SINR reporting is ideal.",
            "Cell powers are whole-band values. They are not reference-signal resource element measurements.",
        ),
        workspace_bytes=scratch,
        implementation=identity,
        **CAUSAL,
    )


def _users(value):
    return {k: value.attrs[k] for k in ("scene", "receivers", "stations", "bandwidth_hz")}


def _assoc_specs(p, x):
    power = x["power"]
    n, m = power.shape
    if p.initial_station is not None and p.initial_station >= m:
        raise ValueError("initial station outside observation matrix")
    return {
        k: spec(port, (n,), "int32", attrs=_users(power), frame=power.frame, fc=power.fc)
        for k, port in {"cell": CELL, "switched": SWITCH}.items()
    }


def _associate(p, x, c):
    power = x["power"]
    n, _ = power.shape
    if not c.state:
        initial = (
            np.argmax(power, axis=1) if p.initial_station is None else np.full(n, p.initial_station)
        )
        c.state.update(cells=initial.astype(np.int32), since=np.full(power.shape, np.inf))
    cell = c.state["cells"]
    since = c.state["since"]
    better = power > power[np.arange(n), cell, None] + p.margin_db
    since[~better] = np.inf
    since[better & np.isinf(since)] = c.time_s
    # Compare the timer to the current tick with only a floating-point representation allowance.
    eligible = since + p.ttt_s <= np.nextafter(c.time_s, np.inf)
    switched = np.any(eligible, axis=1)
    if switched.any():
        strongest = np.argmax(np.where(eligible, power, -np.inf), axis=1)
        cell[switched] = strongest[switched]
        since[switched] = np.inf
    return dict(cell=cell.copy(), switched=switched.astype(np.int32))


def _service_specs(p, x):
    sinr, cell = x["sinr"], x["cell"]
    if _users(cell) != _users(sinr) or cell.shape != (sinr.shape[0],):
        raise ValueError("serving cells and channel reports must use the same scene and user order")
    return {
        k: spec(
            port,
            cell.shape,
            "int32" if k == "grant" else "float64",
            attrs=_users(cell),
            frame=cell.frame,
            fc=cell.fc,
        )
        for k, port in SERVICE.items()
    }


def _schedule(p, x, c):
    cell = x["cell"]
    n, m = x["sinr"].shape
    s = c.state
    if not s:
        s.update(
            time=0.0,
            rate=np.zeros(n),
            backlog=np.zeros(n),
            average=np.zeros(n),
            last=np.full(m, -1),
        )
    dt = c.time_s - s["time"]
    sent, backlog, dropped = fluid(p, dt, s["backlog"], s["rate"])
    if dt:
        s["average"] += (-math.expm1(-dt / p.average_s)) * (sent / dt - s["average"])
    snr = x["sinr"][np.arange(n), cell]
    bandwidth = c.inputs["sinr"].attrs["bandwidth_hz"]
    rates = capacity(p, bandwidth, snr)
    grant = np.zeros(n, dtype=np.int32)
    for station in range(m):
        candidates = np.flatnonzero((cell == station) & ((backlog > 0) | (p.offered_bps > 0)))
        if not len(candidates):
            continue
        if p.policy == "round_robin":
            next_index = np.searchsorted(candidates, s["last"][station], side="right") % len(
                candidates
            )
            chosen = candidates[next_index]
        else:
            score = rates[candidates]
            if p.policy == "proportional_fair":
                score = score / np.maximum(s["average"][candidates], 1.0)
            chosen = candidates[np.argmax(score)]
        grant[chosen] = 1
        s["last"][station] = chosen
    rate = rates * grant
    s.update(time=c.time_s, backlog=backlog, rate=rate)
    return dict(sent=sent, dropped=dropped, backlog=backlog, rate=rate, grant=grant)


def definitions():
    return [
        monitor(),
        Definition(
            "network.associate",
            "A3 power comparison and TTT",
            "Network",
            Association,
            dict(power=POWER),
            dict(cell=CELL, switched=SWITCH),
            _assoc_specs,
            _associate,
            "controller",
            (
                "TS 38.331 §5.5.4.4 inspired. The margin combines A3 offset and entry hysteresis.",
                "Per-neighbour continuous sampled condition. Instantaneous handover to the strongest eligible cell.",
                "Absent initial cell selects the strongest first report. No handover interruption or filtering.",
            ),
            **CAUSAL,
        ),
        Definition(
            "network.schedule",
            "Multi-cell downlink scheduler",
            "Network",
            Scheduler,
            dict(sinr=SINR, cell=CELL),
            SERVICE,
            _service_specs,
            _schedule,
            "controller",
            (
                "One user per cell, fixed arrivals per user, equal bandwidth per station.",
                "Scaled Shannon rates at current full-buffer SINR, previous grant services elapsed time.",
                "Per-user queues persist across handover. Fractional bits, no transport block or HARQ model.",
            ),
            **CAUSAL,
        ),
    ]
