"""3GPP CDL, single isotropic element at each endpoint in the global spherical basis.

TR 38.901 v18.1.0 §7.7.1 and §7.5 steps 10–11.
https://www.etsi.org/deliver/etsi_tr/138900_138999/138901/18.01.00_60/tr_138901v180100p.pdf#page=71
"""

from typing import Literal

import numpy as np
from pydantic import Field

from ..contracts import Definition, Port
from ._profiles import CDL, OFFSETS
from .arrays import _manifold
from .channel import CIR, fir_spec, taps
from .contracts import spec
from .tdl import UNIT_POWER, DelayLine

RAYS = Port("RayPaths", "mixed", ("path", "field"), "ground_truth")


class Clustered(DelayLine):
    profile: Literal["CDL-A", "CDL-B", "CDL-C", "CDL-D", "CDL-E"] = "CDL-A"
    coupling_seed: int = Field(
        73, ge=0, le=2**32 - 1, description="Ray angle pairing seed, independent of initial phases"
    )
    motion_azimuth_deg: float = Field(
        0.0, ge=-180, le=180, description="Velocity azimuth from +x toward +y (degrees)"
    )
    motion_elevation_deg: float = Field(
        0.0, ge=-90, le=90, description="Velocity elevation above the x-y plane (degrees)"
    )
    tx_slant_deg: float = Field(
        0.0, ge=-90, le=90, description="TX linear polarization angle from theta toward phi"
    )
    rx_slant_deg: float = Field(
        0.0, ge=-90, le=90, description="RX linear polarization angle from theta toward phi"
    )
    los_phase_rad: float = Field(
        0.0, ge=-np.pi, le=np.pi, description="LOS phase at the relative time origin (D and E only)"
    )


def _rays(p):
    fd = p.maximum_doppler()
    spread, rows = CDL[p.profile]
    los = p.profile in ("CDL-D", "CDL-E")
    if not los and p.los_phase_rad:
        raise ValueError("A LOS phase applies to CDL-D or CDL-E only")
    first = int(los)
    table = np.asarray(rows, float)
    offsets = np.column_stack((OFFSETS, -np.asarray(OFFSETS))).ravel()
    rng = np.random.default_rng(p.coupling_seed)
    angles = table[first:, None, 2:] + offsets[None, :, None] * np.asarray(spread[:4])
    # Keep AOA in its native order. Independently permute the other three
    # angles within each cluster, preserving all four marginal distributions.
    for j in (0, 2, 3):
        angles[:, :, j] = rng.permuted(angles[:, :, j], axis=1)
    angles = angles.reshape(-1, 4)
    if los:
        angles = np.vstack([table[0, 2:], angles])
    copies = np.full(len(table), len(offsets), dtype=int)
    if los:
        copies[0] = 1
    row = np.repeat(np.arange(len(table)), copies)
    delays = table[row, 0] * (p.delay_spread_ns * 1.0e-9)
    powers = 10 ** (table[:, 1] / 10)
    powers = (powers / (powers.sum() * copies))[row]
    arrival = _manifold(angles[:, 1], 90.0 - angles[:, 3])
    unit_velocity = _manifold(p.motion_azimuth_deg, p.motion_elevation_deg)
    shifts = fd * (arrival @ unit_velocity)
    return delays, powers, shifts, angles, row, los, spread[4]


def _infer(p, x):
    d, _, shifts, _, _, los, xpr = _rays(p)
    info = {
        "profile": p.profile,
        "los": los,
        "fading": p.profile,
        "delay_origin": "first arrival",
        "power_convention": UNIT_POWER,
        "polarization": "global theta/phi slants applied after power normalization",
        "xpr_db": xpr,
        "representation": "individual cluster rays",
    }
    h = fir_spec(p, d, shifts.tolist(), attrs=info)
    return {
        "cir": h,
        "rays": spec(
            RAYS,
            (len(d), 11),
            "float64",
            source=h,
            attrs={
                "names": [
                    "gain_real",
                    "gain_imag",
                    "delay",
                    "doppler",
                    "aod",
                    "aoa",
                    "zod",
                    "zoa",
                    "component",
                    "power_before_polarization",
                    "specular",
                ],
                "units": ["1", "1", "s", "Hz", "deg", "deg", "deg", "deg", "index", "1", "1"],
                "xpr_db": xpr,
            },
        ),
    }


def _compute(p, x, ctx):
    d, power, fd, angles, row, los, xpr = _rays(p)
    # A unit-gain linearly polarized element has field (cos(slant), sin(slant)).
    rx, tx = np.deg2rad([p.rx_slant_deg, p.tx_slant_deg])
    coupling = np.outer([np.cos(rx), np.sin(rx)], [np.cos(tx), np.sin(tx)])
    phases = np.exp(1j * ctx.rng.uniform(-np.pi, np.pi, (len(d), 2, 2)))
    phases[:, 0, 1] *= 10 ** (-xpr / 20)
    phases[:, 1, 0] *= 10 ** (-xpr / 20)
    specular = np.zeros(len(d))
    if los:
        phases[0] = np.exp(1j * p.los_phase_rad) * np.diag([1.0, -1.0])
        specular[0] = 1.0
    gain = np.sqrt(power) * np.einsum("ij,nij->n", coupling, phases)
    h = taps(d, gain, p.fs, p.pad, ctx.outputs["cir"].shape[-1])
    rays = np.column_stack([gain.real, gain.imag, d, fd, angles, row, power, specular])
    return {"cir": h, "rays": rays}


def definitions():
    return [
        Definition(
            "channel.cdl",
            "3GPP clustered delay line",
            "Propagation",
            Clustered,
            {},
            {"cir": CIR, "rays": RAYS},
            _infer,
            _compute,
            purpose="source",
            assumptions=(
                "TR 38.901 v18.1.0 §7.7.1. Single isotropic elements at the origin. Fixed global linear polarizations. 20 rays per diffuse component. Tabulated spreads and XPR. Fixed angle-pairing seed and independent node-seeded phases.",
                "Velocity at receiver only. Doppler from each coupled arrival direction. Normalized co-polar power before polarization projection. Excess delays, LOS phase referenced at t=0. No angle/K rescaling, spatial consistency or MIMO channel matrix.",
            ),
        )
    ]
