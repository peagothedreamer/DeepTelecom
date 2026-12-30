"""All-pairs link tensor for editable scenes, sharing the original ENU propagation kernels."""

from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
from pydantic import Field

import deeptelecom as dt

from ..antennas import field, ports
from ..channels import C, offsets
from ..city_map import K_B
from . import geometry as geom
from .contracts import Definition, Params, Port
from .panels import panel_paths
from .project import Clocks
from .radio.arrays import steering_weights
from .radio.channel import CIR, Interpolation, LinkSelection, support, taps
from .radio.contracts import spec
from .storage import digest
from .timebase import ratio
from .world import geometry_ticks, layout, sample

PATH = Port("RayPaths", "mixed", ("frame", "receiver", "station", "path", "field"), "ground_truth")
CFR = Port("CFR", "1", ("frame", "receiver", "station", "frequency"), "ground_truth")
SINR = Port("Metrics", "dB", ("frame", "receiver", "station"))
TRACK = Port("Trajectory", "m", ("frame", "receiver", "enu"), "ground_truth")
_TRUTH = Port("Trajectory", "mixed", ("frame", "object", "field"), "ground_truth")
_SENSOR = Port("Observation", "mixed", ("sensor_frame", "sensor", "field"))


class Sweep(Params):
    frames: int = Field(
        default=101, ge=2, le=1_000_001, description="Channel snapshots including both endpoints"
    )
    tones: int = Field(
        default=65, ge=1, le=1048576, description="Equally spaced frequencies over the passband"
    )
    path_slots: int = Field(
        default=16, ge=1, le=4096, description="Capacity per link. Overflow stops the run."
    )
    chunk: int = Field(default=64, ge=1, le=256, description="Frames per kernel batch")
    carrier_ghz: float | None = Field(default=None, ge=1, le=100)
    bandwidth_mhz: float | None = Field(default=None, ge=0.001, le=1000)
    noise_figure_db: float | None = Field(default=None, ge=0, le=100)


def _settings(scene, p, clocks):
    ctx = layout(scene)
    w = ctx.world
    overrides = {
        k: v
        for k, v in (
            ("frequencyGHz", p.carrier_ghz),
            ("bandwidthMHz", p.bandwidth_mhz),
            ("noiseFigureDb", p.noise_figure_db),
        )
        if v is not None
    }
    if overrides:
        from .world import World, resolve

        ctx.world = w = World.model_validate(w.model_dump() | overrides)
        ctx.materials = resolve(
            SimpleNamespace(materials=w.materials, simulation=w, buildings=ctx.solids, map=None)
        )
    geometry_ticks(ctx, p.frames, clocks.geometry)
    period = w.duration / (p.frames - 1)
    if clocks.channel is not None and not math.isclose(period, clocks.channel, rel_tol=1e-10):
        raise ValueError("channel clock must match duration / (frames - 1)")
    if w.frequencyGHz * 1e9 - w.bandwidthMHz * 5e5 <= 0:
        raise ValueError("invalid passband")
    if any(
        q.enabled
        and q.position[2] < C * q.rows / (4 * (w.frequencyGHz * 1e9 + w.bandwidthMHz * 5e5))
        for q in w.reflectors
    ):
        raise ValueError("panel extends below the ground")
    if p.path_slots < 1:
        raise ValueError("no path capacity")
    return ctx


def _specs(scene, p, clocks):
    ctx = _settings(scene, p, clocks)
    w = ctx.world
    shape = (p.frames, len(ctx.rx), len(ctx.tx))
    levels = [float(o.transmitter.powerDbm) for o in ctx.tx]
    meta = dict(
        stations=[o.id for o in ctx.tx],
        receivers=[o.id for o in ctx.rx],
        serving=ctx.serving,
        active_receiver=ctx.receiver,
        channel_period_s=w.duration / (p.frames - 1),
        geometry_period_s=clocks.geometry or w.duration / (p.frames - 1),
        geometry_interpolation="left hold" if clocks.geometry else "constant arc speed",
        anchors=list(ctx.anchors),
        bandwidth_hz=w.bandwidthMHz * 1e6,
    )
    common = dict(frame="ENU", fc=w.frequencyGHz * 1e9)
    return {
        "paths": spec(
            PATH,
            (*shape, p.path_slots, 6),
            "float64",
            **common,
            normalization="complex voltage gain before transmitter power scaling",
            attrs=meta
            | dict(
                station_power_dbm=levels,
                fields=["gain_real", "gain_imag", "delay_s", "doppler_hz", "valid", "kind"],
                units=["1", "1", "s", "Hz", "1", "enum"],
                kinds=["padding", "LOS", "penetration", "reflection", "RIS"],
                carrier_phase="included",
                weather=w.weather.model_dump(mode="json"),
            ),
        ),
        "cfr": spec(
            CFR,
            (*shape, p.tones),
            **common,
            normalization="complex voltage gain",
            attrs=meta
            | dict(tone_spacing_hz=w.bandwidthMHz * 1e6 / p.tones, carrier_bin=p.tones // 2),
        ),
        "sinr": spec(
            SINR,
            shape,
            "float64",
            **common,
            attrs=meta | dict(noise_figure_db=w.noiseFigureDb, station_power_dbm=levels),
        ),
        "trajectory": spec(TRACK, (p.frames, len(ctx.rx), 3), "float64", frame="ENU", attrs=meta),
    }


def _boxes(ctx, states, frame, exclude=()):
    solids = [
        SimpleNamespace(size=o.geometry.size, position=states[o.id][0][frame] + o.geometry.offset)
        for o in ctx.solids
        if o.id not in exclude
    ]
    return geom.IndexedBoxes(geom.index_boxes(solids))


def _config(ctx, states, frame, rx, velocity):
    w = ctx.world
    cfg = dt.SimulationConfig(
        scene=dt.SceneSpec(id="outdoor"),
        radio=dt.RadioConfig(
            frequency_hz=w.frequencyGHz * 1e9,
            bandwidth_hz=w.bandwidthMHz * 1e6,
            sample_rate_hz=w.bandwidthMHz * 1e6,
        ),
        transmitters=[
            dt.Transmitter(
                name=f"tx{i}",
                position_m=states[t.id][0][frame].tolist(),
                power_dbm=t.transmitter.powerDbm,
            )
            for i, t in enumerate(ctx.tx)
        ],
        receivers=[
            dt.Receiver(name=f"rx{i}", position_m=x.tolist(), velocity_m_s=v.tolist())
            for i, (x, v) in enumerate(zip(rx, velocity, strict=True))
        ],
        solver=dt.SolverConfig(device="cpu", max_paths=len(rx)),
        weather=w.weather,
        outputs=["paths", "cir", "cfr"],
    )
    dt.preflight(cfg, execution=False)
    return cfg


def _beam(mount, fc):
    node = SimpleNamespace(position_m=np.zeros(3), orientation_rad=mount.orientation_rad)
    positions = ports(mount.array, node, fc)
    weights = steering_weights(mount.steering, positions, fc)
    aperture = 2 * np.max(np.linalg.norm(positions, axis=1))
    far_field = max(C / fc, 2 * aperture**2 * fc / C)

    def response(delta):
        distance = np.linalg.norm(delta)
        if distance < far_field:
            raise ValueError("array leg shorter than far-field distance")
        phase = (2j * np.pi * fc / C) * (positions @ (delta / distance))
        return field(mount.array, node, delta) * (np.exp(phase) @ weights)

    return response


def _compute(ctx, p, clocks, run):
    states, _ = sample(ctx, p.frames, clocks.geometry)
    return solve_links(ctx, p, states, run.check)


def solve_links(ctx, p, states, check):
    w = ctx.world
    rx_out = np.stack([states[o.id][0] for o in ctx.rx], axis=1)
    frames = rx_out.shape[0]
    shape = (frames, len(ctx.rx), len(ctx.tx))
    paths = np.zeros((*shape, p.path_slots, 6))
    cfr = np.empty((*shape, p.tones), complex)
    sinr = np.empty(shape)
    power = np.array([10 ** (o.transmitter.powerDbm / 10) for o in ctx.tx])
    noise = K_B * 290 * w.bandwidthMHz * 1e9 * 10 ** (w.noiseFigureDb / 10)
    varying = any(o.motion for o in (*ctx.solids, *ctx.tx))
    attached = {o.id for o in ctx.solids if o.receiver or o.transmitter}
    tx_boxes = any(o.id in attached for o in ctx.tx)
    beams = {o.id: _beam(o.antenna, w.frequencyGHz * 1e9) for o in w.objects if o.antenna}
    reflectors = w.reflectors
    block = 1 if varying else p.chunk
    bounds = None if varying or attached else _boxes(ctx, states, 0)
    tone_offsets = offsets(
        SimpleNamespace(subcarriers=p.tones, bandwidth_hz=w.bandwidthMHz * 1e6, offsets_hz=None)
    )
    for r, receiver in enumerate(ctx.rx):
        pos, vel = states[receiver.id]
        for first in range(0, frames, block):
            check()
            stop = min(first + block, frames)
            sl = slice(first, stop)
            rx, velocity = pos[sl], vel[sl]
            boxes = bounds if bounds is not None else _boxes(ctx, states, first, (receiver.id,))
            config = _config(ctx, states, first, rx, velocity)
            rays = [[[] for _ in ctx.tx] for _ in rx]
            for tx in config.transmitters:
                if np.any(
                    np.linalg.norm(rx - tx.position_m, axis=1) < C / config.radio.frequency_hz
                ):
                    raise ValueError("radio separation less than a wavelength")
            if tx_boxes:
                # Each attached radio sees every blocker except its own and the receiving body.
                for t, tx in enumerate(config.transmitters):
                    subset = config.model_copy(update={"transmitters": [tx]})
                    bounds_tx = _boxes(ctx, states, first, (receiver.id, ctx.tx[t].id))
                    geom.trace(subset, bounds_tx, rx, velocity, [[row[t]] for row in rays], 0)
            else:
                geom.trace(
                    config, boxes, rx, velocity, rays, w.reflectionOrder, materials=ctx.materials
                )
            for t, obj in enumerate(ctx.tx):
                if obj.motion:
                    relative = velocity - states[obj.id][1][sl]
                    rays[0][t][0].doppler = geom.doppler(
                        config.radio.frequency_hz, rx - states[obj.id][0][sl], relative
                    )[0]
            for panel in reflectors:
                if panel.enabled:
                    panel_paths(
                        config,
                        panel,
                        boxes,
                        rx,
                        velocity,
                        ctx.serving,
                        rays,
                        focus_rx=rx_out[sl, ctx.receiver],
                    )
            used = 0
            for i, row in enumerate(rays):
                for t, rayset in enumerate(row):
                    if len(rayset) > p.path_slots:
                        raise ValueError(
                            f"frame {first + i}: {len(rayset)} paths exceed path_slots, increase the budget"
                        )
                    used = max(used, len(rayset))
                    for j, ray in enumerate(rayset):
                        if beams:
                            source = ctx.tx[t].id
                            tx_position = states[source][0][first + i]
                            if source in beams:
                                vertex = ray.vertices[0] if ray.vertices else rx[i]
                                ray.field *= beams[source](vertex - tx_position)
                            if receiver.id in beams:
                                vertex = ray.vertices[-1] if ray.vertices else tx_position
                                ray.field *= beams[receiver.id](vertex - rx[i])
                        paths[first + i, r, t, j] = [
                            ray.field.real,
                            ray.field.imag,
                            ray.delay,
                            ray.doppler,
                            1.0,
                            ("", "los", "penetration", "reflection", "ris").index(ray.kind),
                        ]
            data = paths[sl, r, :, :used]
            fields = data[..., 0] + 1j * data[..., 1]
            delays = data[..., 2]
            freq_block = max(1, 262144 // max(1, delays.size))
            for j in range(0, p.tones, freq_block):
                check()
                band = slice(j, min(j + freq_block, p.tones))
                cfr[sl, r, :, band] = np.einsum(
                    "rtp,rtpf->rtf",
                    fields,
                    np.exp(-2j * np.pi * delays[..., None] * tone_offsets[band]),
                )
            received = np.mean(abs(cfr[sl, r]) ** 2, axis=-1) * power
            for t in range(len(ctx.tx)):
                interference = np.delete(received, t, axis=1).sum(axis=1)
                sinr[sl, r, t] = 10 * np.log10(
                    np.maximum(received[:, t] / (noise + interference), 1e-30)
                )
    return dict(paths=paths, cfr=cfr, sinr=sinr, trajectory=rx_out)


def channel(scene=None, clocks=None):
    clocks = clocks or Clocks()

    def workspace(p, x, y):
        cfg = layout(scene)
        w = cfg.world
        samples = geometry_ticks(cfg, p.frames, clocks.geometry) + 1
        motion = len(w.objects) * p.frames * 48 + max(samples, p.frames) * 224
        temporary = min(262144, p.chunk * len(cfg.tx) * p.path_slots * p.tones) * 48
        panels = max((q.rows * q.columns for q in w.reflectors if q.enabled), default=0)
        chunk = min(p.chunk, p.frames)
        candidates = (
            1 + sum(q.enabled for q in w.reflectors) + (5 * len(cfg.solids) + 1) * w.reflectionOrder
        )
        scratch = chunk * (
            len(cfg.tx) * max(candidates, p.path_slots) * 512
            + len(cfg.tx) * p.tones * 16
            + len(cfg.solids) * 2048
        )
        aperture = sum(
            o.antenna.array.rows * o.antenna.array.columns * 128 for o in w.objects if o.antenna
        )
        return (
            motion
            + temporary
            + scratch
            + panels * (chunk + len(cfg.tx)) * 256
            + p.tones * 16
            + aperture
        )

    return Definition(
        "scene.channel",
        "Scene links",
        "Propagation",
        Sweep,
        {},
        {"paths": PATH, "cfr": CFR, "sinr": SINR, "trajectory": TRACK},
        lambda p, x: _specs(scene, p, clocks),
        lambda p, x, run: _compute(_settings(scene, p, clocks), p, clocks, run),
        purpose="simulator",
        workspace_bytes=workspace,
        implementation=digest(
            [scene.model_dump(mode="json") if scene else None, clocks.model_dump()]
        ),
        assumptions=(
            "Procedural ENU CPU. Friis, through-path loss min(42,12+6n) dB for n>0 crossings.",
            "Optional first reflection uses TE Fresnel or field coefficient -0.5. Carrier phase and weather applied once.",
            "One RIS focus at the active receiver for every cochannel link. Thermal noise at 290 K. SINR floor -300 dB.",
            "Geometric blockage is updated at the geometry clock. Doppler uses terminal motion, static reflectors only.",
            "Co-polar narrowband far-field beams use unit excitation power at the carrier, fixed steering, no beam squint.",
        ),
    )


class Freeze(Interpolation, LinkSelection):
    frame: int = Field(0, ge=0)
    fs: float = Field(960000, gt=0, le=2e9)
    lags: int = Field(64, ge=1, le=1048576)


def _frozen(p, x):
    src = x["paths"]
    receiver, station = p.resolve_link(src)
    if p.frame >= src.shape[0]:
        raise ValueError("path selection outside scene")
    if p.fs > 2 * src.fc or p.fs > src.attrs["bandwidth_hz"]:
        raise ValueError("incompatible sample rate")
    count = src.shape[3]
    return {
        "cir": spec(
            CIR,
            (count, p.lags),
            fs=p.fs,
            fc=src.fc,
            normalization="complex voltage gain",
            attrs=dict(
                kernel=p.kernel,
                filter_delay_samples=p.pad,
                doppler_hz=[0.0] * count,
                lag_time_s=1 / p.fs,
                carrier_phase="included",
                snapshot=[p.frame, receiver, station],
            ),
        )
    }


def _freeze(p, x, run):
    raw = x["paths"][tuple(run.outputs["cir"].attrs["snapshot"])]
    valid = raw[:, 4] == 1
    times = raw[valid, 2]
    if not len(times) or support(max(times) * p.fs, p.pad) > p.lags:
        raise ValueError("FIR lag support insufficient, no paths truncated")
    y = np.zeros(run.outputs["cir"].shape, complex)
    y[valid] = taps(times, raw[valid, 0] + 1j * raw[valid, 1], p.fs, p.pad, p.lags)
    return {"cir": y}


class Measurements(Params):
    frames: int = Field(default=101, ge=2, le=1_000_001)


def sensors(scene=None, clocks=None):
    clocks = clocks or Clocks()

    def setup(p):
        ctx = layout(scene)
        receivers = [o for o in ctx.world.objects if o.sensor]
        targets = [o for o in ctx.world.objects if o.radar]
        if not receivers or not targets:
            raise ValueError("sensor observations require sensors and radar scatterers")
        interval = ctx.world.duration / (p.frames - 1)
        period = clocks.sensor or interval
        ticks = geometry_ticks(ctx, p.frames, clocks.geometry)
        num, den = ratio(period / (ctx.world.duration / ticks))
        count = (ticks * den) // num + 1
        if count > 1_000_001 or count * len(receivers) * len(targets) > 10_000_000:
            raise ValueError("reduce the number of sensor-target pairs or samples")
        return ctx, receivers, targets, count, interval, period

    def infer(p, x):
        ctx, receivers, targets, count, interval, period = setup(p)
        return {
            "truth": spec(
                _TRUTH,
                (p.frames, len(targets), 7),
                "float64",
                frame="ENU",
                attrs=dict(
                    ids=[t.id for t in targets],
                    period_s=interval,
                    fields=["east_m", "north_m", "up_m", "ve_m_s", "vn_m_s", "vu_m_s", "rcs_m2"],
                ),
            ),
            "observations": spec(
                _SENSOR,
                (count, len(receivers), 2),
                "float64",
                frame="ENU",
                attrs=dict(
                    period_s=period, sensors=[s.id for s in receivers], fields=["valid", "range_m"]
                ),
            ),
        }

    def compute(p, x, run):
        ctx, receivers, targets, count, interval, period = setup(p)
        ticks = geometry_ticks(ctx, p.frames, clocks.geometry)
        num, den = ratio(period / (ctx.world.duration / ticks))
        states, _ = sample(ctx, ticks + 1, None)
        indices = np.arange(p.frames, dtype=np.int64) * ticks // (p.frames - 1)
        truth = np.empty(run.outputs["truth"].shape)
        obs = np.zeros(run.outputs["observations"].shape)
        for j, t in enumerate(targets):
            truth[:, j, :3], truth[:, j, 3:6] = (v[indices] for v in states[t.id])
            truth[:, j, 6] = t.radar.rcs_m2
        for start in range(0, count, 4096):
            run.check()
            sl = slice(start, min(count, start + 4096))
            idx = np.fromiter((i * num // den for i in range(sl.start, sl.stop)), dtype=np.int64)
            for k, s in enumerate(receivers):
                pos = states[s.id][0][idx]
                nearest = np.full(len(idx), np.inf)
                for t in targets:
                    if t.id != s.id:
                        nearest = np.minimum(
                            nearest, np.linalg.norm(states[t.id][0][idx] - pos, axis=1)
                        )
                valid = nearest <= s.sensor.range_m
                obs[sl, k, 0] = valid
                obs[sl, k, 1] = np.where(
                    valid,
                    np.maximum(0, nearest + run.rng.normal(0, s.sensor.noise_m, len(idx))),
                    0.0,
                )
        return {"truth": truth, "observations": obs}

    def scratch(p, x, y):
        ctx = layout(scene)
        count = geometry_ticks(ctx, p.frames, clocks.geometry) + 1
        return len(ctx.world.objects) * count * 48 + max(count, p.frames) * 224 + (1 << 20)

    return Definition(
        "scene.sensors",
        "Synchronized ranges",
        "Sensing",
        Measurements,
        {},
        {"observations": _SENSOR, "truth": _TRUTH},
        infer,
        compute,
        purpose="simulator",
        implementation=digest(
            [scene.model_dump(mode="json") if scene else None, clocks.model_dump()]
        ),
        workspace_bytes=scratch,
        alignment="Sample latest nonfuture geometry at sensor ticks independently of the channel.",
        assumptions=(
            "Nearest geometric range in radius with Gaussian noise. No optical occlusion or radar cross-section threshold.",
        ),
    )


def definitions():
    return [
        channel(),
        sensors(),
        Definition(
            "scene.taps",
            "Freeze a link",
            "Propagation",
            Freeze,
            {"paths": PATH},
            {"cir": CIR},
            _frozen,
            _freeze,
            purpose="simulator",
            scannable=("kernel", "half_width", "frame", "receiver", "station", "fs", "lags"),
            alignment="One selected snapshot at local time zero. Fixed taps, no Doppler extrapolation.",
            assumptions=("Explicit fractional delay FIR. No extra phase or loss.",),
        ),
    ]
