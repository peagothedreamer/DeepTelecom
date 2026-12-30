"""Reciprocal quadrotor radar. The SDK supplies flight geometry, RT batches and STFT."""

import sys
from types import SimpleNamespace

import numpy as np
from pydantic import Field

from .. import channels, radar
from ..api import preflight
from ..config import (
    PropagationConfig,
    RadarConfig,
    RadioConfig,
    SceneSpec,
    SimulationConfig,
    SolverConfig,
    Transmitter,
)
from ..uav.config import UAV, Position, Trajectory
from ..uav.point import spectrum
from ..weather import WeatherConfig, loss_db, specific_attenuation
from .contracts import Definition, Params, Port
from .radio.contracts import IQ, spec
from .radio.rt import _probe
from .storage import digest

H = Port("Channel", "1", ("sample", "scatterer"), "ground_truth")
W = Port("Targets", "1", ("scatterer",), "ground_truth")
XYZ = Port("Trajectory", "m", ("sample", "scatterer", "xyz"), "ground_truth")
STFT = Port("RadarCube", "1", ("doppler", "frame"))
PATHS = Port("RayPaths", "mixed", ("sample", "scatterer", "field"), "ground_truth")
LOSS = Port("Channel", "dB", H.axes, "ground_truth")
FIELDS = ["real", "imaginary", "length", "elevation"]


class Flight(UAV, Params):
    trajectory: Trajectory = Trajectory(kind="hover", points_m=[[20, 10, 25]])
    samples: int = Field(96, ge=48, le=2048)
    frequency_hz: float = Field(28e9, ge=1e9, le=100e9)
    sample_rate_hz: float = Field(20e3, gt=0, le=2e9, description="Slow-time samples per second")
    station_m: Position = [0, 0, 30]
    group_frames: int = Field(2, ge=1, le=32)


class Echo(Params):
    point_index: int | None = Field(
        None, ge=0, description="Sum all points by default. Zero selects the body alone."
    )


class Atmosphere(WeatherConfig, Params):
    enabled: bool = True
    polarization_tilt_deg: float = 90.0


def _request(p, seed=0):
    uav = UAV.model_validate(p.model_dump(include=set(UAV.model_fields)))
    scene = SceneSpec(id="outdoor")
    flight = SimulationConfig(
        scene=scene,
        radio=RadioConfig(
            frequency_hz=p.frequency_hz,
            sample_rate_hz=p.sample_rate_hz,
            bandwidth_hz=20e6,
            subcarriers=1,
        ),
        transmitters=[Transmitter(name="monostatic", position_m=p.station_m)],
        solver=SolverConfig(backend="point", device="cpu"),
        uav=uav,
        seed=seed % (2**31),
        outputs=["trajectory", "echo", "stft"],
    )
    count = p.group_frames * (1 + 4 * p.blades * p.points_per_blade)
    if sys.platform == "win32" and count > 64:
        raise ValueError("Use at most 64 probes per batch on Windows LLVM. Reduce group_frames.")
    return RadarConfig(
        flight=flight,
        frames=p.samples,
        group_frames=p.group_frames,
        scene=scene,
        rt=SolverConfig(
            backend="sionna",
            device="cpu",
            samples=256,
            max_paths=count,
            max_depth=0,
            deterministic=True,
        ),
        propagation=PropagationConfig(los=True, specular=False),
    )


def _preflight(p):
    c = _request(p)
    preflight(next(radar._specs(c, radar._geometry(c))), execution=True)
    channels.rt_runtime("cpu")


def _specs(p, inputs):
    c = _request(p)
    budget = radar._check(c)
    n = budget["scatterers"]
    clock = dict(fs=p.sample_rate_hz, fc=p.frequency_hz, frame=c.scene.frame)
    layout = digest(p.model_dump(mode="json"))
    out = {
        "one_way": spec(
            H,
            (p.samples, n),
            **clock,
            normalization="complex voltage gain",
            attrs={
                "backend": "Sionna RT",
                "path": "LOS",
                "carrier_phase": "included",
                "weather_applied": False,
                "layout": layout,
                "batches": budget["blocks"],
                "stft": p.model_dump(include={"window", "overlap", "nfft"}),
            },
        ),
        "weight": spec(
            W,
            (n,),
            "float64",
            frame=c.scene.frame,
            normalization="relative field",
            attrs={"layout": layout, "order": "body then rotor, blade, increasing radius"},
        ),
        "xyz": spec(
            XYZ,
            (p.samples, n, 3),
            "float64",
            **clock,
            attrs={"names": ["x", "y", "z"], "rt_coordinates": "float32"},
        ),
    }
    # Bind geometry and the raw field to each other, including the sampled rotor phase.
    # A branch cannot accidentally attenuate another flight's field with these path lengths.
    out["paths"] = spec(
        PATHS,
        (p.samples, n, 4),
        "float64",
        **clock,
        normalization="raw complex voltage gain in fields 0 and 1",
        attrs=out["one_way"].attrs | {"names": FIELDS, "units": ["1", "1", "m", "deg"]},
    )
    return out


def _trace(p, inputs, ctx):
    c = _request(p, ctx.seed)
    geometry = radar._geometry(c)
    h = np.empty(ctx.outputs["one_way"].shape, complex)
    paths = np.empty(ctx.outputs["paths"].shape)
    solver = channels.SionnaBackend()
    for b, cfg in enumerate(radar._specs(c, geometry)):
        ctx.check()
        raw = solver.solve(cfg)
        if not np.all(raw["valid"].sum(axis=-1) == 1):
            raise ValueError("Each point requires exactly one direct ray")
        if cfg.weather.enabled:
            raise ValueError("Raw radar channels must precede atmospheric loss")
        # ray_bundle pads even a direct path with zero-length trailing segments.
        if np.any(raw["lengths_m"][..., 1:] != 0) or np.any(raw["interactions"] != 0):
            raise ValueError("Unexpected interaction on a direct radar ray")
        block = slice(b * p.group_frames, (b + 1) * p.group_frames)
        h[block] = channels.response(cfg, raw)["cfr"][:, 0, 0, 0, 0].reshape(h[block].shape)
        for i, name in enumerate(("lengths_m", "elevations_deg"), start=2):
            paths[block, :, i] = raw[name][..., 0][raw["valid"]].reshape(h[block].shape)
    paths[:, :, 0] = h.real
    paths[:, :, 1] = h.imag
    return {
        "one_way": h,
        "paths": paths,
        "weight": geometry["scatterer_weight"],
        "xyz": geometry["scatterer_m"],
    }


def _weather_specs(p, inputs):
    rays = inputs["paths"]
    if (
        rays.attrs.get("weather_applied") is not False
        or rays.attrs.get("path") != "LOS"
        or rays.attrs.get("names") != FIELDS
        or rays.shape[-1] != len(FIELDS)
    ):
        raise ValueError("Weather requires raw direct rays without prior atmospheric loss")
    if p.rain_rate_mm_h and abs(p.polarization_tilt_deg) != 90:
        raise ValueError("Rotor radar uses vertical polarization")
    specific_attenuation(rays.fc, p)
    attrs = {k: v for k, v in rays.attrs.items() if k not in {"names", "units"}}
    attrs["weather_applied"] = p.enabled
    return {
        "one_way": spec(
            H, rays.shape[:2], source=rays, normalization="complex voltage gain", attrs=attrs
        ),
        "loss": spec(
            LOSS, rays.shape[:2], "float64", source=rays, normalization="one-way field loss"
        ),
    }


def _weather(p, inputs, ctx):
    re, im, d, elevation = np.moveaxis(inputs["paths"], -1, 0)
    loss = loss_db(p, ctx.inputs["paths"].fc, d, elevation)
    return {"one_way": (re + 1j * im) * 10 ** (-loss / 20), "loss": loss}


def _echo_specs(p, inputs):
    h, w = inputs["one_way"], inputs["weight"]
    n, count = h.shape
    if w.shape != (count,) or h.attrs.get("layout") != w.attrs.get("layout"):
        raise ValueError("Channel and weights must use the same scatterer layout")
    if p.point_index is not None and p.point_index >= count:
        raise ValueError("Selected point index exceeds scatterer count")
    settings = h.attrs["stft"]
    window, nfft = settings["window"], settings["nfft"]
    hop = window - settings["overlap"]
    frames = 1 + (n - window) // hop
    common = dict(source=h, normalization="unit excitation, relative two-way voltage")
    return {
        "iq": spec(IQ, (n,), **common, attrs={"axis": "slow time"}),
        "stft": spec(
            STFT,
            (nfft, frames),
            **common,
            attrs=settings
            | {
                "frequency_step_hz": h.fs / nfft,
                "first_frequency_hz": -(nfft // 2) * h.fs / nfft,
                "frame_step_s": hop / h.fs,
                "first_frame_center_s": window / (2 * h.fs),
                "first_available_s": (window - 1) / h.fs,
                "window_function": "periodic Hann",
            },
        ),
    }


def _echo(p, inputs, ctx):
    h, w = inputs["one_way"], inputs["weight"]
    if p.point_index is None:
        iq = (h * h * w).sum(axis=1)
    else:
        i = p.point_index
        iq = h[:, i] ** 2 * w[i]
    src = ctx.inputs["one_way"]
    z = spectrum(iq, SimpleNamespace(**src.attrs["stft"]), src.fs)
    return {"iq": iq, "stft": z["stft"]}


def definitions():
    return [
        Definition(
            "uav.sionna",
            "Rotor point channels",
            "Sensing",
            Flight,
            {},
            {"one_way": H, "paths": PATHS, "weight": W, "xyz": XYZ},
            _specs,
            _trace,
            purpose="source",
            probe=_probe,
            preflight=_preflight,
            cacheable=False,
            dependencies=("numpy", "scipy", "sionna-rt", "drjit", "mitsuba"),
            workspace_bytes=lambda p, x, y: (32 << 20) + 8 * sum(s.nbytes for s in y.values()),
            assumptions=(
                "SDK radar-v1 point geometry. CPU Sionna RT at every sample and scatterer. Open LOS, isotropic single ports, no clutter, weather or interpolation.",
                "Slow time is independent of the 20 MHz RF bandwidth. Initial phase uses the node seed modulo 2^31. Native RT startup memory and time are extra.",
            ),
        ),
        Definition(
            "uav.weather",
            "Atmospheric loss per direct ray",
            "Sensing",
            Atmosphere,
            {"paths": PATHS},
            {"one_way": H, "loss": LOSS},
            _weather_specs,
            _weather,
            purpose="simulator",
            assumptions=(
                "Uniform ITU attenuation, vertical polarization. Apply the one-way field loss once before the reciprocal echo. No extra phase, snow attenuation or clutter.",
            ),
        ),
        Definition(
            "uav.echo",
            "Monostatic echo and STFT",
            "Sensing",
            Echo,
            {"one_way": H, "weight": W},
            {"iq": IQ, "stft": STFT},
            _echo_specs,
            _echo,
            purpose="simulator",
            dependencies=("numpy", "scipy"),
            assumptions=(
                "Scalar reciprocal scattering, sum of w h². No second carrier rotation, calibrated RCS or noise. STFT uses complete windows.",
            ),
        ),
    ]
