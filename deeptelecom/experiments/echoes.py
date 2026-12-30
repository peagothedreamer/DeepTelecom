"""Coherent point scattering in a component world, with optional bistatic direct reference.

The narrowband point RCS equation follows
https://www.mathworks.com/help/radar/ug/radar-equation.html .
Complex voltage gains use the same carrier and path contract as scene.channel.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Literal

import numpy as np
from pydantic import Field

from ..channels import C
from ..city_map import K_B
from ..weather import specific_attenuation
from . import geometry
from .contracts import Definition, Port
from .entities import _Id
from .links import PATH, Measurements, _beam
from .project import Clocks
from .radio.contracts import spec
from .storage import digest
from .world import Layout, Object, geometry_ticks, layout, positions_at

_CW = Port("Observation", "sqrt(W)", ("frame", "receiver"))
_LEGS = Port("Targets", "mixed", ("frame", "path", "field"), "ground_truth")
_FIELDS = [
    "tx_range_m",
    "rx_range_m",
    "tx_doppler_hz",
    "rx_doppler_hz",
    "tx_crossings",
    "rx_crossings",
    "tx_loss_db",
    "rx_loss_db",
    "line_of_sight",
]
_UNITS = ["m", "m", "Hz", "Hz", "1", "1", "dB", "dB", "1"]
_BLOCK = 1024


class Echo(Measurements):
    mode: Literal["monostatic", "bistatic"] = "monostatic"
    transmitter: _Id | None = Field(
        None, description="Illuminator. Default is the serving transmitter"
    )
    receiver: _Id | None = Field(
        None, description="Bistatic listener. Default is the active receiver"
    )
    direct: Literal["omit", "mixed", "reference", "mixed_reference"] = Field(
        "omit", description="Bistatic direct wave in surveillance, a dedicated reference, or both"
    )
    opaque: bool = Field(
        False, description="Block paths crossing any RF box instead of attenuating"
    )
    wall_loss_db: float | None = Field(
        None,
        ge=0,
        le=200,
        description="Loss per traversed RF box per leg, overriding the scene heuristic",
    )
    noise_bandwidth_hz: float | None = Field(
        None,
        gt=0,
        description="Equivalent noise bandwidth for independent CW observations only. Omit for noiseless data",
    )
    sampling: Literal["nyquist", "snapshots"] = Field(
        "nyquist",
        description="Snapshots explicitly allow Doppler aliasing in the slow-time CW samples",
    )


@dataclass
class _Setup:
    ctx: Layout
    tx: Object
    rx: Object
    targets: list[Object]
    tick_count: int
    period: float
    fc: float
    aperture: int


def _setup(scene, clocks, p):
    ctx = layout(scene)
    w = ctx.world
    if ctx.anchors:
        raise ValueError("Independent anchors have no continuous scattering timeline")
    if w.reflectionOrder or any(o.enabled for o in w.reflectors):
        raise ValueError(
            "Point scattering requires direct legs without specular reflections or RIS coupling"
        )
    if p.mode == "monostatic" and (p.receiver is not None or p.direct != "omit"):
        raise ValueError("Monostatic mode uses the transmitting aperture with ideal isolation")
    if p.opaque and p.wall_loss_db is not None:
        raise ValueError("Opaque blockers cannot also have a through loss")
    if p.noise_bandwidth_hz and p.noise_bandwidth_hz > w.bandwidthMHz * 1e6:
        raise ValueError("Noise bandwidth exceeds the scene bandwidth")
    tx = (
        next((o for o in ctx.tx if o.id == p.transmitter), None)
        if p.transmitter
        else ctx.tx[ctx.serving]
    )
    rx = (
        next((o for o in ctx.rx if o.id == p.receiver), None)
        if p.receiver
        else ctx.rx[ctx.receiver]
    )
    if tx is None or rx is None or tx.ris or (p.mode == "bistatic" and rx.ris):
        raise ValueError("Select active radio endpoints, not passive reflecting panels")
    if p.mode == "monostatic":
        rx = tx
    targets = [o for o in w.objects if o.radar and o.id not in {tx.id, rx.id}]
    if any(o.ris for o in targets):
        raise ValueError("A passive panel cannot be approximated as a point target")
    n = geometry_ticks(ctx, p.frames, clocks.geometry)
    period = w.duration / (p.frames - 1)
    if clocks.channel is not None and not math.isclose(period, clocks.channel, rel_tol=1e-10):
        raise ValueError("channel clock must match duration / (frames - 1)")
    fc = w.frequencyGHz * 1e9
    specific_attenuation(fc, w.weather)
    aperture = sum(o.antenna.array.rows * o.antenna.array.columns for o in (tx, rx) if o.antenna)
    rays = p.frames * (2 * len(targets) + int(p.direct != "omit"))
    if rays * (1 + len(ctx.solids) + aperture) > 64_000_000:
        raise ValueError(
            "Scattering work budget exceeded. Reduce frames, blockers, aperture or targets."
        )
    return _Setup(ctx, tx, rx, targets, n, period, fc, aperture)


def _specs(s, p):
    ref = p.direct in ("reference", "mixed_reference")
    channels = ["surveillance", "reference"] if ref else ["surveillance"]
    ids = [o.id for o in s.targets] + ([None] if p.direct != "omit" else [])
    n = len(ids)
    w = s.ctx.world
    timeline = dict(fc=s.fc, frame="ENU")
    info = dict(
        channels=channels,
        mode=p.mode,
        direct=p.direct,
        channel_period_s=s.period,
        geometry_period_s=w.duration / s.tick_count,
        geometry_interpolation="left hold"
        if s.tick_count != p.frames - 1
        else "constant arc speed",
    )
    return {
        "paths": spec(
            PATH,
            (p.frames, len(channels), 1, n, 6),
            "float64",
            **timeline,
            normalization="complex voltage gain",
            attrs=info
            | dict(
                stations=[s.tx.id],
                receivers=[s.rx.id] * len(channels),
                anchors=[],
                bandwidth_hz=w.bandwidthMHz * 1e6,
                carrier_phase="included",
                fields=["gain_real", "gain_imag", "delay_s", "doppler_hz", "valid", "kind"],
                units=["1", "1", "s", "Hz", "1", "enum"],
                kinds=["padding", "LOS", "penetration", "reflection", "RIS", "point"],
                target_ids=ids,
                weather=w.weather.model_dump(mode="json"),
            ),
        ),
        "truth": spec(
            _LEGS,
            (p.frames, n, len(_FIELDS)),
            "float64",
            **timeline,
            attrs=info
            | dict(
                fields=_FIELDS,
                units=_UNITS,
                target_ids=ids,
                direct_index=n - 1 if p.direct != "omit" else None,
            ),
        ),
        "observed": spec(
            _CW,
            (p.frames, len(channels)),
            fs=1 / s.period,
            **timeline,
            normalization="squared magnitude in watts",
            attrs=info
            | dict(
                sampling=p.sampling,
                noise_bandwidth_hz=p.noise_bandwidth_hz,
                noise_figure_db=w.noiseFigureDb,
                tx_power_dbm=s.tx.transmitter.powerDbm,
            ),
        ),
    }


def _crossings(solids, states, source, dest):
    # A translation of both ray endpoints into each moving box's local frame
    # keeps the same open-segment slab convention as the radio link solver.
    hits = np.zeros(len(states[source.id][0]), dtype=int)
    for o in solids:
        if o.id in (source.id, dest.id):
            continue
        center = states[o.id][0] + o.geometry.offset
        size = np.asarray(o.geometry.size)
        low = size * np.array([-0.5, -0.5, 0.0])
        hits += geometry.crossings(
            ([low], [low + size]),
            states[source.id][0] - center,
            states[dest.id][0] - center,
        )
    return hits


def _leg(s, p, states, cfg, source, dest):
    x, v = states[source.id]
    y, u = states[dest.id]
    vector = y - x
    distance = np.linalg.norm(vector, axis=1)
    if np.any(distance < C / s.fc):
        raise ValueError("Point scattering leg is shorter than one wavelength")
    fd = geometry.doppler(s.fc, vector, u - v)
    hits = _crossings(s.ctx.solids, states, source, dest)
    loss = geometry.penetration_db(hits) if p.wall_loss_db is None else hits * p.wall_loss_db
    if p.opaque:
        # A blocked ray is marked invalid. No finite loss stands in for infinity.
        loss = np.zeros_like(distance)
    return vector, distance, fd, hits, loss + geometry.rain(cfg, vector)


def _gain(beam, vectors):
    if beam is None:
        return 1.0
    return np.fromiter((beam(v) for v in vectors), dtype=complex, count=len(vectors))


def _solve(s, p, run):
    w = s.ctx.world
    cfg = SimpleNamespace(weather=w.weather, radio=SimpleNamespace(frequency_hz=s.fc))
    tx_beam = _beam(s.tx.antenna, s.fc) if s.tx.antenna else None
    rx_beam = _beam(s.rx.antenna, s.fc) if s.rx.antenna else None
    objects = {o.id for o in [*s.ctx.solids, *s.targets, s.tx, s.rx]}
    paths = np.zeros(run.outputs["paths"].shape)
    truth = np.empty(run.outputs["truth"].shape)
    obs = np.zeros(run.outputs["observed"].shape, complex)
    wave = C / s.fc
    scale = np.sqrt(10 ** ((s.tx.transmitter.powerDbm - 30.0) / 10))
    targets = s.targets + ([None] if p.direct != "omit" else [])
    for start in range(0, p.frames, _BLOCK):
        run.check()
        stop = min(p.frames, start + _BLOCK)
        sl = slice(start, stop)
        tick, fraction = np.divmod(
            np.arange(start, stop, dtype=np.int64) * s.tick_count, p.frames - 1
        )
        grid = tick / s.tick_count * w.duration
        elapsed = fraction / (p.frames - 1) * (w.duration / s.tick_count)
        states = positions_at(s.ctx, grid, duration=w.duration, object_ids=objects)
        for j, target in enumerate(targets):
            run.check()
            first, rt, ft, nt, lt = _leg(s, p, states, cfg, s.tx, target or s.rx)
            if target is None:
                last = first
                rr = fr = nr = lr = np.zeros_like(rt)
                voltage = wave / (4 * np.pi * rt)
                kind = np.where(nt, 2, 1)
            else:
                last, rr, fr, nr, lr = _leg(s, p, states, cfg, target, s.rx)
                voltage = wave * np.sqrt(target.radar.rcs_m2) / ((4 * np.pi) ** 1.5 * rt * rr)
                kind = 5
            los = nt + nr == 0
            truth[sl, j] = np.column_stack((rt, rr, ft, fr, nt, nr, lt, lr, los))
            valid = los if p.opaque else np.ones(len(rt), bool)
            delay = (rt + rr) / C
            fd = ft + fr
            if p.sampling == "nyquist" and np.any(valid & (np.abs(fd) * s.period >= 0.5)):
                raise ValueError(
                    "CW Doppler aliases. Increase frames or explicitly choose snapshots."
                )
            field = voltage * _gain(tx_beam, first) * _gain(rx_beam, -last)
            field = field * 10 ** (-(lt + lr) / 20) * np.exp(-2j * np.pi * s.fc * delay) * valid
            values = np.column_stack(
                (field.real, field.imag, delay, fd, valid, np.broadcast_to(kind, len(fd)))
            )
            sample = scale * field * np.exp(2j * np.pi * fd * elapsed)
            if target is not None or p.direct in ("mixed", "mixed_reference"):
                paths[sl, 0, 0, j] = values
                obs[sl, 0] += sample
            if target is None and p.direct in ("reference", "mixed_reference"):
                paths[sl, 1, 0, j] = values
                obs[sl, 1] += sample
        if p.noise_bandwidth_hz:
            noise = K_B * 290.0 * p.noise_bandwidth_hz * 10 ** (w.noiseFigureDb / 10)
            z = run.rng.normal(size=(*obs[sl].shape, 2))
            obs[sl] += np.sqrt(noise / 2) * (z[..., 0] + 1j * z[..., 1])
    return dict(paths=paths, truth=truth, observed=obs)


def echo(scene=None, clocks=None):
    clocks = clocks or Clocks()

    def scratch(p, x, y):
        s = _setup(scene, clocks, p)
        return (
            min(p.frames, _BLOCK) * (128 * len(s.ctx.world.objects) + 2048)
            + s.aperture * 256
            + (1 << 20)
        )

    return Definition(
        "scene.echo",
        "Point echoes and direct reference",
        "Sensing",
        Echo,
        {},
        {"paths": PATH, "truth": _LEGS, "observed": _CW},
        lambda p, x: _specs(_setup(scene, clocks, p), p),
        lambda p, x, run: _solve(_setup(scene, clocks, p), p, run),
        purpose="simulator",
        workspace_bytes=scratch,
        implementation=digest(
            [scene.model_dump(mode="json") if scene else None, clocks.model_dump()]
        ),
        assumptions=(
            "Single-scattering far-field radar equation. Constant scalar RCS, zero scattering phase. Direct legs only. Moving points and endpoints sampled at receive time. No retarded geometry.",
            "Co-polar reciprocal phased arrays. Monostatic transmit aperture reused on receive with ideal isolation. Bistatic receiver is passive. Optional ideal direct reference is a separate channel.",
            "RF boxes only. Through loss per leg is min(42,12+6n) dB for n>0 unless overridden. Opaque intersections invalidate the ray. Weather applies once per leg.",
            "Observed samples are continuous-wave voltages including transmit power. Doppler extrapolates the latest geometry. Optional independent thermal noise at 290 K. Paths are unit-input gains for external IQ.",
        ),
    )
