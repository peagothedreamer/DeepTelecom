"""Scene composition in metres in a local east, north, up frame."""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Literal

import numpy as np
from pydantic import Field, model_validator

from ..config import AntennaArray, Power, Vec3
from ..weather import WeatherConfig
from .contracts import Params
from .entities import PanelSpec, _Building, _Id, _Panel, _Receiver, _Station
from .geometry import track
from .project import Scene
from .radio.arrays import Steering
from .surfaces import Materials, resolve
from .timebase import ratio


class Motion(Params):
    waypoints: list[Vec3] = Field(min_length=1, max_length=4096)


class Geometry(Params):
    size: Vec3
    offset: Vec3 = [0.0, 0.0, 0.0]
    rf: bool = True

    @model_validator(mode="after")
    def positive(self):
        if min(self.size) < 0.01:
            raise ValueError("minimum box extent is 1 cm")
        return self


class Transform(Params):
    position: Vec3


class Transmitter(Params):
    powerDbm: Power = 30.0


class Scatterer(Params):
    rcs_m2: float = Field(gt=0, le=1e6)


class Sensor(Params):
    range_m: float = Field(gt=0, le=100000)
    noise_m: float = Field(default=0, ge=0, le=1000)


class Antenna(Params):
    array: AntennaArray
    orientation_rad: Vec3 = [0.0, 0.0, 0.0]
    steering: Steering = Steering()


class Object(Params):
    id: _Id
    visual: (
        Literal["generic", "bs", "ue", "uav", "vehicle", "pedestrian", "robot", "building"] | None
    ) = None
    transform: Transform
    motion: Motion | None = None
    geometry: Geometry | None = None
    transmitter: Transmitter | None = None
    receiver: bool = False
    radar: Scatterer | None = None
    sensor: Sensor | None = None
    antenna: Antenna | None = None
    ris: PanelSpec | None = None

    @model_validator(mode="after")
    def check(self):
        if self.transmitter and self.receiver:
            raise ValueError("a colocated full-duplex link needs an explicit isolation model")
        if self.antenna and not (self.transmitter or self.receiver):
            raise ValueError("attach the antenna to a radio")
        if self.antenna and not self.antenna.array.synthetic_array:
            raise ValueError("scene.channel requires a far-field synthetic array")
        if self.ris and (self.motion or self.geometry and self.geometry.rf):
            raise ValueError("a panel requires a static position and no overlapping RF box")
        return self


class World(Params):
    objects: list[Object] = Field(min_length=1, max_length=512)
    duration: float = Field(default=1.0, gt=0, le=86400)
    frequencyGHz: float = Field(default=3.5, ge=1, le=100)
    bandwidthMHz: float = Field(default=20.0, ge=0.001, le=1000)
    noiseFigureDb: float = Field(default=7.0, ge=0, le=100)
    reflectionOrder: int = Field(default=0, ge=0, le=1)
    weather: WeatherConfig = WeatherConfig()
    panels: list[_Panel] = Field(default_factory=list, max_length=8)
    materials: Materials | None = None
    serving: str | None = None
    receiver: str | None = None

    @property
    def reflectors(self):
        return [
            *self.panels,
            *(
                _Panel(id=o.id, position=o.transform.position, **o.ris.model_dump())
                for o in self.objects
                if o.ris
            ),
        ]

    @model_validator(mode="after")
    def topology(self):
        if self.bandwidthMHz > 250 * self.frequencyGHz:
            raise ValueError("fractional bandwidth exceeds 25%")
        tx = [o.id for o in self.objects if o.transmitter]
        rx = [o.id for o in self.objects if o.receiver]
        ids = [o.id for o in (*self.objects, *self.panels)]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate object id")
        if not tx or not rx or len(tx) > 16 or len(rx) > 256:
            raise ValueError("expected 1..16 transmitters and 1..256 receivers")
        if self.serving and self.serving not in tx or self.receiver and self.receiver not in rx:
            raise ValueError("unknown active link")
        panels = self.reflectors
        if len(panels) > 8:
            raise ValueError("at most 8 RIS panels per scene")
        polarizations = {
            o.antenna.array.polarization if o.antenna else "V"
            for o in self.objects
            if o.transmitter or o.receiver
        }
        if len(polarizations) > 1:
            raise ValueError("cross-polar links require a polarimetric backend")
        if "H" in polarizations and (self.reflectionOrder or any(p.enabled for p in panels)):
            raise ValueError("horizontal co-polar arrays are supported only for direct propagation")
        if any(o.antenna for o in self.objects) and any(p.enabled for p in panels):
            raise ValueError("use the multiport RIS solver for combined array and RIS propagation")
        for o in self.objects:
            points = [o.transform.position, *(o.motion.waypoints if o.motion else [])]
            if (o.receiver or o.transmitter) and any(p[2] <= 0 for p in points):
                raise ValueError(f"{o.id}: radio must be above the ground")
            if (
                o.motion
                and sum(
                    float(np.linalg.norm(np.subtract(b, a)))
                    for a, b in zip(points, points[1:], strict=False)
                )
                > 500 * self.duration
            ):
                raise ValueError(f"{o.id}: speed exceeds the 500 m/s SDK limit")
            if o.geometry and o.geometry.rf:
                if any(p[2] + o.geometry.offset[2] < 0 for p in points):
                    raise ValueError(f"{o.id}: RF geometry intersects the ground")
                if self.reflectionOrder and (o.motion or o.transmitter or o.receiver):
                    raise ValueError(
                        "moving or attached RF boxes currently require direct propagation"
                    )
            if (
                o.transmitter
                and o.motion
                and (self.reflectionOrder or any(p.enabled for p in panels))
            ):
                raise ValueError("moving transmitters require direct propagation")
            if o.transmitter and o.geometry and o.geometry.rf and any(p.enabled for p in panels):
                raise ValueError("transmitters with RF boxes require direct propagation")
        return self


@dataclass
class Layout:
    world: World
    tx: list[Object]
    rx: list[Object]
    solids: list[Object]
    serving: int
    receiver: int
    materials: object
    anchors: dict


def layout(asset: Scene | None) -> Layout:
    if not asset:
        raise ValueError("select a scene for this experiment")
    anchors = {}
    if asset.format == "studio-0.4":
        raw = asset.data.get("scene", asset.data)
        sim = raw["simulation"]
        if (
            raw.get("map")
            or sim.get("backend") != "analytic"
            or sim.get("device", "cpu") != "cpu"
            or sim.get("quality", "standard") != "standard"
        ):
            raise ValueError(
                "scene.channel requires a procedural analytic CPU scene. Use Studio's preflighted map or RT solver for this asset."
            )
        stations = [_Station.model_validate(x) for x in raw["stations"]]
        receivers = [_Receiver.model_validate(x) for x in raw["receivers"]]
        buildings = [_Building.model_validate(x) for x in raw["buildings"]]
        if any(x.position[2] != 0 for x in buildings):
            raise ValueError("legacy box bases must be at zero")
        objects = [
            Object(
                id=x.id,
                transform=Transform(position=x.position),
                transmitter=Transmitter(powerDbm=x.powerDbm),
            )
            for x in stations
        ]
        for r in receivers:
            if r.sampling == "anchors":
                anchors[r.id] = len(r.waypoints) + 1
            objects.append(
                Object(
                    id=r.id,
                    transform=Transform(position=r.position),
                    receiver=True,
                    motion=Motion(waypoints=r.waypoints) if r.waypoints else None,
                )
            )
        objects.extend(
            Object(
                id=x.id, transform=Transform(position=x.position), geometry=Geometry(size=x.size)
            )
            for x in buildings
        )
        rain = sim["rainRate"]
        world = World(
            objects=objects,
            duration=sim["duration"],
            serving=raw["serving"],
            receiver=raw["receiver"],
            frequencyGHz=sim["frequencyGHz"],
            bandwidthMHz=sim["bandwidthMHz"],
            noiseFigureDb=sim["noiseFigureDb"],
            reflectionOrder=sim["reflectionOrder"],
            panels=raw["panels"],
            materials=raw.get("materials"),
            weather=WeatherConfig(
                enabled=rain > 0,
                rain_rate_mm_h=rain,
                gas_enabled=False,
                fog_enabled=False,
                elevation_mode="auto",
                polarization_tilt_deg=90,
            ),
        )
    elif asset.format == "components-v1":
        world = World.model_validate(asset.data)
    else:
        raise ValueError("use the SDK configuration runner for this scene format")
    tx = [o for o in world.objects if o.transmitter]
    rx = [o for o in world.objects if o.receiver]
    solids = [o for o in world.objects if o.geometry and o.geometry.rf]
    serving = next((i for i, x in enumerate(tx) if x.id == world.serving), 0)
    receiver = next((i for i, x in enumerate(rx) if x.id == world.receiver), 0)
    materials = resolve(
        SimpleNamespace(map=None, materials=world.materials, simulation=world, buildings=solids)
    )
    return Layout(world, tx, rx, solids, serving, receiver, materials, anchors)


def geometry_ticks(layout, frames, geometry_step):
    if layout.anchors and (
        geometry_step is not None or any(count != frames for count in layout.anchors.values())
    ):
        raise ValueError("anchor count and channel frames must agree")
    if geometry_step is None:
        return frames - 1
    n = layout.world.duration / geometry_step
    if not 1 <= n <= 1_000_000 or not np.isclose(n, round(n), rtol=1e-12, atol=0):
        raise ValueError("geometry clock must span the duration in 1..1000000 updates")
    return round(n)


def sample(layout, frames, geometry_step):
    world = layout.world
    count = geometry_ticks(layout, frames, geometry_step)
    dt = world.duration / (frames - 1)
    grid = np.linspace(0, world.duration, count + 1)
    selected = (
        np.arange(frames, dtype=np.int64) * count // (frames - 1) if count != frames - 1 else None
    )
    return positions_at(layout, grid, selected=selected), dt


def snapshot(layout, time_s, geometry_step):
    if layout.anchors:
        raise ValueError("independent calibration anchors have no continuous time axis")
    if not 0 <= time_s <= layout.world.duration:
        raise ValueError("time outside motion interval")
    if geometry_step and time_s:
        n, d = ratio(time_s / geometry_step)
        time_s = min(layout.world.duration, (n // d) * geometry_step)
    return positions_at(layout, np.asarray([time_s]), duration=layout.world.duration)


def positions_at(layout, grid, *, selected=None, duration=None, object_ids: set[str] | None = None):
    result = {}
    world = layout.world
    if object_ids is not None and not object_ids <= {o.id for o in world.objects}:
        raise ValueError("unknown object in position request")
    for o in world.objects:
        if object_ids is not None and o.id not in object_ids:
            continue
        if o.id in layout.anchors and (selected is not None or layout.anchors[o.id] != len(grid)):
            raise ValueError("independent anchors require one frame per position")
        if object_ids is None and not (
            o.receiver or o.transmitter or o.radar or o.sensor or o.geometry and o.geometry.rf
        ):
            continue
        terminal = SimpleNamespace(
            id=o.id,
            position=o.transform.position,
            waypoints=o.motion.waypoints if o.motion else [],
            sampling="anchors" if o.id in layout.anchors else None,
        )
        positions, velocity = track(terminal, grid, duration=duration)
        if selected is not None:
            positions, velocity = positions[selected], velocity[selected]
        result[o.id] = positions, velocity
    return result
