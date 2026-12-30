"""3GPP SISO tapped delay lines on the continuous complex sample clock.

TR 38.901 v18.1.0 §§7.7.2–3, Tables 7.7.2-1 to 7.7.2-5.
https://www.etsi.org/deliver/etsi_tr/138900_138999/138901/18.01.00_60/tr_138901v180100p.pdf#page=75
"""

from dataclasses import replace
from typing import Literal

import numpy as np
from pydantic import Field

from ...channels import C
from ..contracts import Definition, Params, Port
from ._profiles import TDL
from .channel import CIR, Clock, Interpolation, fir_spec, taps
from .contracts import spec
from .pathloss import LOSS

PROFILE = Port("Channel", "mixed", ("component", "field"), "ground_truth")
COEFFICIENTS = Port("Channel", "1", ("component", "oscillator"), "ground_truth")


UNIT_POWER = "unit sum of expected component powers"


class DelayLine(Clock, Interpolation):
    delay_spread_ns: float = Field(
        100.0, gt=0, le=1e6, description="RMS delay scale from TR 38.901 §7.7.3 (ns)"
    )
    speed_m_s: float = Field(
        0.0, ge=0, le=1000.0, description="Speed for classical maximum Doppler (m/s)"
    )

    def maximum_doppler(self):
        if not 5e8 <= self.fc <= 100e9:
            raise ValueError("Delay-line carrier must lie in [0.5,100] GHz")
        fd = self.speed_m_s * self.fc / C
        if fd >= self.fs / 2:
            raise ValueError("Sample rate does not cover the maximum Doppler shift")
        return fd


class Tapped(DelayLine):
    profile: Literal["TDL-A", "TDL-B", "TDL-C", "TDL-D", "TDL-E"] = "TDL-A"
    oscillators: int = Field(
        32, ge=4, le=512, description="Jakes spectral quadrature order for nonzero speed"
    )


def _profile(p):
    fd = p.maximum_doppler()
    rows = np.asarray(TDL[p.profile], float)
    delay = rows[:, 0] * (p.delay_spread_ns * 1e-9)
    power = 10 ** (rows[:, 1] / 10)
    power /= power.sum()
    los = p.profile in ("TDL-D", "TDL-E")
    # Midpoint quadrature of the Jakes autocorrelation integral. Each
    # oscillator receives independent proper Gaussian coefficients per tap.
    # Keep the same underlying random field even at zero speed so that a
    # velocity sweep changes the Doppler phase without redrawing initial taps.
    k = p.oscillators
    shifts = fd * np.cos(np.pi * (np.arange(k) + 0.5) / k)
    if los:
        shifts = np.r_[0.7 * fd, shifts]
    return delay, power, los, shifts


def _spec(p, x):
    delay, _, los, shifts = _profile(p)
    n, m = len(delay), len(shifts)
    meta = {
        "profile": p.profile,
        "los": los,
        "fading": p.profile,
        "delay_origin": "first arrival",
        "power_convention": UNIT_POWER,
        "representation": "taps superposed by Doppler frequency",
    }
    cir = fir_spec(p, [max(delay)] * m, shifts.tolist(), attrs=meta)
    return {
        "cir": cir,
        "profile": spec(
            PROFILE,
            (n, 3),
            "float64",
            source=cir,
            attrs={"names": ["delay", "power", "specular"], "units": ["s", "1", "1"]},
        ),
        "coefficients": spec(
            COEFFICIENTS,
            (n, m),
            source=cir,
            normalization="complex voltage gain",
            attrs={"doppler_hz": shifts.tolist()},
        ),
    }


def _compute(p, x, ctx):
    delay, power, los, shifts = _profile(p)
    profile = np.column_stack([delay, power, np.zeros_like(power)])
    a = np.zeros((len(delay), len(shifts)), complex)
    row = int(los)
    if los:
        profile[0, 2] = 1.0
        a[0, 0] = np.sqrt(power[0]) * np.exp(2j * np.pi * ctx.rng.random())
    diffuse = a[row:, row:]
    diffuse.real = ctx.rng.standard_normal(diffuse.shape)
    diffuse.imag = ctx.rng.standard_normal(diffuse.shape)
    diffuse *= np.sqrt(power[row:, None] / (2 * diffuse.shape[1]))
    basis = taps(delay, np.ones(len(delay)), p.fs, p.pad, ctx.outputs["cir"].shape[-1])
    ctx.check()
    return {"cir": a.T @ basis, "coefficients": a, "profile": profile}


def _workspace(p, x, out):
    return 48 * out["profile"].shape[0] * out["cir"].shape[-1] + 2 * sum(
        s.nbytes for s in out.values()
    )


def _scaled_spec(p, x):
    h, loss = x["cir"], x["loss"]
    if h.attrs.get("path_loss") or h.attrs.get("power_convention") != UNIT_POWER:
        raise ValueError("Apply large-scale loss once to a unit-power small-scale channel")
    if (
        h.fc != loss.fc
        or h.attrs["los"] != loss.attrs.get("los")
        or loss.attrs.get("names") != ["median", "shadow_std", "shadow_sample", "total"]
    ):
        raise ValueError("Large-scale carrier, LOS condition or loss fields do not match")
    return {
        "cir": replace(
            h,
            attrs=h.attrs
            | {
                "path_loss": loss.attrs["scenario"],
                "power_convention": "large-scale power gain times normalized small-scale power",
            },
        )
    }


def definitions():
    return [
        Definition(
            "channel.tdl",
            "3GPP tapped delay line",
            "Propagation",
            Tapped,
            {},
            {"cir": CIR, "profile": PROFILE, "coefficients": COEFFICIENTS},
            _spec,
            _compute,
            purpose="source",
            workspace_bytes=_workspace,
            assumptions=(
                "TR 38.901 v18.1.0 Tables 7.7.2-1 to 7.7.2-5. SISO, unit sum of expected tap powers, excess delay relative to first arrival. Nominal RMS scale before sampling. No absolute flight time, path loss or custom K rescaling.",
                "Independent Gaussian taps use finite midpoint quadrature for the Jakes spectrum. LOS D/E add a specular line at 0.7 times maximum Doppler. Increase oscillators and check convergence for long records.",
            ),
        ),
        Definition(
            "channel.large_scale",
            "Apply large-scale loss",
            "Propagation",
            Params,
            {"cir": CIR, "loss": LOSS},
            {"cir": CIR},
            _scaled_spec,
            lambda p, x, c: {"cir": x["cir"] * 10 ** (-x["loss"][-1] / 20)},
            purpose="simulator",
            assumptions=(
                "Apply the matching median and sampled shadowing to normalized excess-delay taps. The equivalent single-ray carrier phase and delay are excluded.",
            ),
        ),
    ]
