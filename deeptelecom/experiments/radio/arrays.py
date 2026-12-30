"""Co-polar far-field patterns and fixed beam steering in the SDK's local y-z convention."""

import numpy as np
from pydantic import Field

from ...antennas import C, field, ports
from ...config import AntennaArray, Transmitter, Vec3
from ..contracts import Definition, Params, Port
from .channel import CIR
from .contracts import spec
from .rt import MATRIX

PATTERN = Port("ArrayResponse", "1", ("elevation", "azimuth", "port"), "prior")
BEAM = Port("ArrayResponse", "1", ("elevation", "azimuth"), "prior")
WEIGHTS = Port("ArrayResponse", "1", ("port",), "prior")
POSITIONS = Port("Geometry", "m", ("port", "xyz"), "prior")


class Pattern(AntennaArray, Params):
    fc: float = Field(3.5e9, gt=0, le=1e12, description="Array design carrier (Hz)")
    orientation_rad: Vec3 = [0.0, 0.0, 0.0]
    az_start_deg: float = Field(-180.0, ge=-360.0, le=360.0)
    az_stop_deg: float = Field(180.0, ge=-360.0, le=360.0)
    az_count: int = Field(361, ge=1, le=1048576)
    el_start_deg: float = Field(0.0, ge=-90.0, le=90.0)
    el_stop_deg: float = Field(0.0, ge=-90.0, le=90.0)
    el_count: int = Field(1, ge=1, le=1048576)


class Steering(Params):
    azimuth_deg: float = Field(0.0, ge=-360.0, le=360.0)
    elevation_deg: float = Field(0.0, ge=-90.0, le=90.0)
    phase_bits: int = Field(0, ge=0, le=24, description="Zero uses ideal continuous phase")


class BeamPair(Params):
    rx: int = Field(0, ge=0)
    tx: int = Field(0, ge=0)


def _sweep(start, stop, count):
    if (count == 1 and start != stop) or (count > 1 and stop <= start):
        raise ValueError("Use a single point or a strictly increasing angle grid")
    return [start, 0.0 if count == 1 else (stop - start) / (count - 1), count]


def _spec(p, x):
    if not p.synthetic_array:
        raise ValueError("Only far-field synthetic array manifolds are supported")
    az = _sweep(p.az_start_deg, p.az_stop_deg, p.az_count)
    el = _sweep(p.el_start_deg, p.el_stop_deg, p.el_count)
    n = p.rows * p.columns
    info = {
        "array": p.model_dump(include=set(AntennaArray.model_fields)),
        "orientation_rad": p.orientation_rad,
        "azimuth_deg": az,
        "elevation_deg": el,
        "grid": "start, increment, count",
        "port_order": "column then row, top down",
    }
    return {
        "pattern": spec(
            PATTERN,
            (p.el_count, p.az_count, n),
            fc=p.fc,
            attrs=info,
            normalization="element voltage at unit excitation",
        ),
        "positions": spec(POSITIONS, (n, 3), "float64", fc=p.fc, attrs={"axes": ["x", "y", "z"]}),
    }


def _manifold(az, el):
    a, e = np.deg2rad(az), np.deg2rad(el)
    return np.stack([np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)], axis=-1)


def _geometry(info, fc):
    arr = AntennaArray.model_validate(info["array"])
    node = Transmitter(
        name="array", position_m=[0.0, 0.0, 0.0], orientation_rad=info["orientation_rad"]
    )
    return arr, node, ports(arr, node, fc)


def _compute(p, x, ctx):
    meta = ctx.outputs["pattern"]
    a, node, r = _geometry(meta.attrs, p.fc)
    out = np.empty(meta.shape, complex)
    flat = out.reshape(-1, r.shape[0])
    da = meta.attrs["azimuth_deg"][1]
    de = meta.attrs["elevation_deg"][1]
    for start in range(0, len(flat), 4096):
        ctx.check()
        block = flat[start : start + 4096]
        ie, ia = np.divmod(np.arange(start, start + len(block)), p.az_count)
        u = _manifold(p.az_start_deg + ia * da, p.el_start_deg + ie * de)
        block[:] = field(a, node, u)[:, None] * np.exp((2j * np.pi * p.fc / C) * (u @ r.T))
    return {"pattern": out, "positions": r}


def _steer_spec(p, x):
    s = x["pattern"]
    if not {"array", "orientation_rad"} <= s.attrs.keys():
        raise ValueError("A declared array layout and rotation are required")
    return {
        "weights": spec(
            WEIGHTS,
            (s.shape[-1],),
            source=s,
            normalization="unit total excitation power",
            attrs={k: s.attrs[k] for k in ("array", "orientation_rad")},
        ),
        "beam": spec(
            BEAM,
            s.shape[:2],
            source=s,
            normalization="complex field at unit total excitation",
            attrs=s.attrs.copy(),
        ),
    }


def steering_weights(p: Steering, r: np.ndarray, fc: float) -> np.ndarray:
    """Unit-norm phase-only weights for port offsets in metres relative to array centre."""
    phase = (-2 * np.pi * fc / C) * (r @ _manifold(p.azimuth_deg, p.elevation_deg))
    if p.phase_bits:
        step = 2 * np.pi / (1 << p.phase_bits)
        phase = step * np.rint(phase / step)
    return np.exp(1j * phase) / np.sqrt(len(phase))


def _steer(p, x, ctx):
    s = ctx.inputs["pattern"]
    _, _, r = _geometry(s.attrs, s.fc)
    w = steering_weights(p, r, s.fc)
    return {"weights": w, "beam": x["pattern"] @ w}


def _beam_spec(p, x):
    m = x["matrix"]
    if p.rx >= m.shape[0] or p.tx >= m.shape[2]:
        raise ValueError("Unknown transmitter or receiver")
    for name, i, n in (("rx", p.rx, m.shape[1]), ("tx", p.tx, m.shape[3])):
        w = x[name]
        if (
            w.fc != m.fc
            or w.shape != (n,)
            or w.attrs.get("array") != m.attrs.get(name + "_array")
            or w.attrs.get("orientation_rad") != m.attrs[name + "_orientation_rad"][i]
        ):
            raise ValueError(f"{name} steering weights do not match the link array or orientation")
    if m.attrs.get("carrier_phase") != "included":
        raise ValueError("Matrix must include carrier phase")
    return {
        "cir": spec(
            CIR,
            (1, m.shape[-1]),
            source=m,
            normalization=m.normalization,
            attrs=m.attrs
            | {
                "tx_index": p.tx,
                "rx_index": p.rx,
                "doppler_hz": [0.0],
                "representation": "coherent beam pair, static paths superposed",
            },
        )
    }


def _beamform(p, x, ctx):
    h = x["matrix"][p.rx, :, p.tx]
    return {"cir": np.einsum("i,ijl,j->l", x["rx"], h, x["tx"], optimize=True)[None, :]}


def definitions():
    return [
        Definition(
            "array.response",
            "Array response",
            "Antenna",
            Pattern,
            {},
            {"pattern": PATTERN, "positions": POSITIONS},
            _spec,
            _compute,
            purpose="source",
            workspace_bytes=lambda p, x, y: (
                min(p.el_count * p.az_count, 4096) * (256 + 64 * p.rows * p.columns)
                + 4 * y["positions"].nbytes
            ),
            assumptions=(
                "Far-field, co-polar scalar element response. SDK local y-z plane at the origin, +x boresight. Global azimuth from +x toward +y, elevation above x-y. Positive receive steering phase.",
            ),
        ),
        Definition(
            "array.steer",
            "Form a beam",
            "Antenna",
            Steering,
            {"pattern": PATTERN},
            {"weights": WEIGHTS, "beam": BEAM},
            _steer_spec,
            _steer,
            assumptions=(
                "Constant-modulus phase shifters with unit total excitation. Weights multiply each TX or RX port directly, without additional conjugation.",
            ),
        ),
        Definition(
            "channel.beamform",
            "Select a beam pair",
            "Channel",
            BeamPair,
            {"matrix": MATRIX, "rx": WEIGHTS, "tx": WEIGHTS},
            {"cir": CIR},
            _beam_spec,
            _beamform,
            purpose="simulator",
            assumptions=(
                "Static Sionna matrix with element gains already included. Weights alone are applied, at the carrier frequency.",
            ),
        ),
    ]
