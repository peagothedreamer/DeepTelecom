"""Static, preflighted Sionna RT to sample-domain channel matrices."""

from importlib.metadata import version

import numpy as np
from pydantic import Field

from ... import channels
from ...api import preflight
from ...config import (
    RadioConfig,
    Receiver,
    SceneSpec,
    SimulationConfig,
    SolverConfig,
    Transmitter,
)
from ...signal_fields import _kernel
from ..contracts import Definition, Params, Port
from .channel import CIR, Interpolation, support
from .contracts import spec

MATRIX = Port("CIR", "1", ("receiver", "rx_port", "transmitter", "tx_port", "lag"), "ground_truth")
GEOMETRY = Port("RayPaths", "SI", ("receiver", "transmitter", "path", "field"), "ground_truth")
TRANSFER = Port(
    "CFR", "1", ("receiver", "rx_port", "transmitter", "tx_port", "subcarrier"), "ground_truth"
)


class RT(Interpolation):
    config: SimulationConfig = Field(
        default=SimulationConfig(
            scene=SceneSpec(id="outdoor"),
            radio=RadioConfig(
                frequency_hz=3.5e9,
                bandwidth_hz=1.92e6,
                sample_rate_hz=1.92e6,
                subcarriers=17,
                power_dbm=0.0,
            ),
            transmitters=[
                Transmitter(name="tx1", position_m=[0.0, -2.0, 2.0]),
                Transmitter(name="tx2", position_m=[0.0, 2.0, 2.0]),
            ],
            receivers=[
                Receiver(name="rx1", position_m=[8.0, -2.0, 1.5]),
                Receiver(name="rx2", position_m=[8.0, 2.0, 1.5]),
            ],
            solver=SolverConfig(
                backend="sionna",
                device="cpu",
                max_depth=0,
                samples=1000,
                max_paths=64,
                deterministic=True,
            ),
            outputs=["paths", "cir", "cfr"],
        ),
        description="SDK config-v1. Static, CPU, synthetic arrays. Channel gain independent of transmit power.",
    )
    delay_limit: int = Field(
        32,
        ge=1,
        le=65536,
        description="Largest accepted FIR lag in samples, including interpolation latency",
    )


class Select(Params):
    tx: int = Field(0, ge=0)
    rx: int = Field(0, ge=0)
    tx_port: int = Field(0, ge=0)
    rx_port: int = Field(0, ge=0)


def _probe():
    if version("sionna-rt") != "2.2.1":
        raise RuntimeError("The SDK requires sionna-rt 2.2.1")


def _validate(p, *, execution):
    c = p.config
    if c.solver.backend != "sionna" or c.solver.device != "cpu":
        raise ValueError("Select the CPU Sionna backend explicitly")
    if set(c.outputs) != {"paths", "cir", "cfr"}:
        raise ValueError("This adapter exposes paths, cir and cfr only")
    if any(any(n.velocity_m_s) for n in [*c.transmitters, *c.receivers]):
        raise ValueError("Static Sionna FIRs cannot discard motion")
    if p.delay_limit < 2 * p.pad:
        raise ValueError("FIR delay limit cannot contain the sinc kernel")
    preflight(c, execution=execution)
    return c


def _preflight(p):
    _validate(p, execution=True)
    channels.rt_runtime("cpu")


def _rt_spec(p, x):
    c = _validate(p, execution=False)
    fs, fc = c.radio.sample_rate_hz, c.radio.frequency_hz
    nr, nt = len(c.receivers), len(c.transmitters)
    shape = (nr, c.rx_array.rows * c.rx_array.columns, nt, c.antenna.rows * c.antenna.columns)
    info = {
        "rx": [r.name for r in c.receivers],
        "tx": [t.name for t in c.transmitters],
        "carrier_phase": "included",
        "bandwidth_hz": c.radio.bandwidth_hz,
        "weather_applied": c.weather.enabled,
        "backend": "Sionna RT",
        "scene_frame": c.scene.frame,
    }
    grid = channels.offsets(c.radio)
    return {
        "matrix": spec(
            MATRIX,
            (*shape, p.delay_limit + 1),
            fs=fs,
            fc=fc,
            normalization="complex voltage gain",
            attrs=info
            | {
                "kernel": p.kernel,
                "filter_delay_samples": p.pad,
                "lag_time_s": 1 / fs,
                "rx_array": c.rx_array.model_dump(),
                "tx_array": c.antenna.model_dump(),
                "rx_orientation_rad": [v.orientation_rad for v in c.receivers],
                "tx_orientation_rad": [v.orientation_rad for v in c.transmitters],
            },
        ),
        "paths": spec(
            GEOMETRY,
            (nr, nt, c.solver.padded_paths, 3),
            "float64",
            fs=fs,
            fc=fc,
            attrs=info | {"names": ["valid", "delay", "weather_loss"], "units": ["1", "s", "dB"]},
        ),
        "cfr": spec(
            TRANSFER,
            (*shape, len(grid)),
            fs=fs,
            fc=fc,
            normalization="complex voltage gain",
            attrs=info | {"offsets_hz": grid.tolist(), "delays": "continuous"},
        ),
    }


def _rt(p, x, ctx):
    c = p.config
    ctx.check()
    raw = channels.SionnaBackend().solve(c)
    ctx.check()
    data = channels.response(c, raw)
    paths = np.zeros(ctx.outputs["paths"].shape)
    n = raw["valid"].shape[-1]
    paths[:, :, :n, :] = np.stack([raw["valid"], raw["tau_s"], data["weather_loss_db"]], axis=-1)
    matrix = np.zeros(ctx.outputs["matrix"].shape, complex)
    delay = raw["tau_s"].astype(float) * c.radio.sample_rate_hz
    if support(float(delay.max(initial=0.0)), p.pad) > matrix.shape[-1]:
        raise ValueError("Solved rays exceed declared FIR delay limit; no paths were truncated")
    for rx, tx in np.ndindex(delay.shape[:2]):
        ctx.check()
        ok = raw["valid"][rx, tx]
        for i, j in np.ndindex(matrix.shape[1], matrix.shape[3]):
            gains = data["cir"][rx, i, tx, j, ok]
            matrix[rx, i, tx, j] = _kernel(delay[rx, tx, ok], gains, p.delay_limit, p.pad)
    return {"matrix": matrix, "paths": paths, "cfr": data["cfr"].astype(complex)}


def _workspace(p, x, out):
    c = p.config
    # Bound native path/time/port temporaries in addition to materialised output tensors.
    rays = (
        len(c.transmitters) * max(c.solver.samples, c.solver.max_paths) * (1 + c.solver.max_depth)
    )
    m = len(c.receivers) * len(c.transmitters) * c.solver.padded_paths
    return (
        256 * rays
        + m
        * (192 + 64 * out["matrix"].shape[1] * out["matrix"].shape[3] + 24 * c.radio.subcarriers)
        + 4 * sum(s.nbytes for s in out.values())
    )


def _select_spec(p, x):
    src = x["matrix"]
    if any(i >= s for i, s in zip((p.rx, p.rx_port, p.tx, p.tx_port), src.shape[:-1], strict=True)):
        raise ValueError("Unknown link or antenna port")
    return {
        "cir": spec(
            CIR,
            (1, src.shape[-1]),
            source=src,
            normalization=src.normalization,
            attrs=src.attrs | {"doppler_hz": [0.0], "representation": "superposed static paths"},
        )
    }


def definitions():
    return [
        Definition(
            "channel.sionna",
            "Sionna RT channel matrix",
            "Propagation",
            RT,
            {},
            {"matrix": MATRIX, "paths": GEOMETRY, "cfr": TRANSFER},
            _rt_spec,
            _rt,
            purpose="source",
            preflight=_preflight,
            probe=_probe,
            workspace_bytes=_workspace,
            cacheable=False,
            dependencies=("numpy", "sionna-rt", "drjit", "mitsuba"),
            assumptions=(
                "SDK config-v1. Static synthetic arrays. Absolute carrier phase and configured segment weather applied once. CFR uses continuous delays; matrix uses sampled FIRs. Unit excitation. Native JIT startup and scene assets require additional memory.",
            ),
        ),
        Definition(
            "channel.link",
            "Select matrix link",
            "Channel",
            Select,
            {"matrix": MATRIX},
            {"cir": CIR},
            _select_spec,
            lambda p, x, c: {"cir": x["matrix"][p.rx, p.rx_port, p.tx, p.tx_port][None, :].copy()},
            purpose="simulator",
            assumptions=("Zero-based link and port indices; static paths already superposed.",),
        ),
    ]
