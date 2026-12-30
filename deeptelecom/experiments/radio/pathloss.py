"""Large-scale path loss, TR 38.901 v18.1.0 Tables 7.4.1-1 and 7.4.2-1.

https://www.etsi.org/deliver/etsi_tr/138900_138999/138901/18.01.00_60/tr_138901v180100p.pdf#page=28

The optional IQ link is a scalar equivalent with geometric delay. No phase model,
angular spread or delayed cluster is inferred from the path-loss table.
"""

from math import exp, floor, hypot, log10, pi
from typing import Literal

import numpy as np
from pydantic import Field

from ...channels import C
from ..contracts import Definition, Port
from .channel import CIR, Clock, Interpolation, fir_spec, taps
from .contracts import spec

LOSS = Port("Channel", "dB", ("component",), "ground_truth")
C_BP = 3e8


class PathLoss(Clock, Interpolation):
    scenario: Literal["UMi", "UMa", "RMa", "InH"] = "UMi"
    los: bool = Field(True, description="Specified propagation condition")
    shadow: bool = Field(
        False, description="Independent shadowing per realization, no spatial consistency"
    )
    distance_m: float = Field(100.0, ge=0, le=10000, description="Horizontal separation (m)")
    ut_height_m: float = Field(1.5, ge=1.0, le=22.5, description="Terminal height (m)")
    uma_environment_seed: int | None = Field(
        None,
        ge=0,
        le=2**32 - 1,
        description="Independent per-link effective height draw for UMa terminals above 13 m",
    )
    rma_bs_m: float = Field(35.0, ge=10.0, le=150.0, description="RMa base height (m)")
    rma_street_m: float = Field(20.0, ge=5.0, le=50.0, description="RMa mean street width (m)")
    rma_roof_m: float = Field(5.0, ge=5.0, le=50.0, description="RMa mean building height (m)")


def geometry(p):
    if not 5e8 < p.fc < (30e9 if p.scenario == "RMa" else 100e9):
        raise ValueError("Carrier outside the TR 38.901 path-loss interval")
    if p.scenario != "RMa" and (p.rma_bs_m, p.rma_street_m, p.rma_roof_m) != (35.0, 20.0, 5.0):
        raise ValueError("Rural street and height parameters apply only to RMa")
    if p.scenario != "UMa" and p.uma_environment_seed is not None:
        raise ValueError("Effective environment height sampling applies only to UMa")
    base = {"UMi": 10.0, "UMa": 25.0, "RMa": p.rma_bs_m, "InH": 3.0}[p.scenario]
    d = hypot(p.distance_m, base - p.ut_height_m)
    if p.scenario == "InH":
        if not 1 <= d <= 150:
            raise ValueError("InH requires 3D distance from 1 to 150 m")
    else:
        if not 10 <= p.distance_m <= (10000 if p.scenario == "RMa" and p.los else 5000):
            raise ValueError("Outdoor horizontal distance outside the standard's interval")
        if p.scenario == "RMa" and p.ut_height_m > 10:
            raise ValueError("RMa requires terminal height 1 to 10 m")
        if p.scenario in {"UMi", "UMa"} and p.ut_height_m < 1.5:
            raise ValueError("Urban terminals must be at least 1.5 m high")
        if p.scenario == "UMa" and p.ut_height_m > 13:
            if p.ut_height_m < 13.5:
                raise ValueError("No discrete effective height in [12, terminal height - 1.5] m")
            if p.uma_environment_seed is None:
                raise ValueError("Set uma_environment_seed for elevated UMa terminals")
    return base, d


def _height_factor(p):
    if p.scenario != "UMa" or p.distance_m <= 18 or p.ut_height_m <= 13:
        return 0.0
    d = p.distance_m
    return ((p.ut_height_m - 13) / 10) ** 1.5 * 1.25 * (d / 100) ** 3 * exp(-d / 150)


def _effective_height(p):
    c = _height_factor(p)
    if not c:
        return 1.0
    rng = np.random.default_rng(p.uma_environment_seed)
    if rng.random() < 1 / (1 + c):
        return 1.0
    levels = 1 + floor((p.ut_height_m - 13.5) / 3)
    return 12.0 + 3.0 * int(rng.integers(levels))


def _los_prior(p):
    """Horizontal-distance prior only. The configured LOS flag stays authoritative."""
    d = p.distance_m
    if p.scenario == "InH":
        return {
            "mixed": exp(-max(0.0, d - 1.2) / 4.7) if d < 6.5 else 0.32 * exp(-(d - 6.5) / 32.6),
            "open": exp(-max(0.0, d - 5) / 70.8) if d <= 49 else 0.54 * exp(-(d - 49) / 211.7),
        }
    if p.scenario == "RMa":
        return {"outdoor": exp(-max(0.0, d - 10) / 1000)}
    if d <= 18:
        return {"outdoor": 1.0}
    scale = 36 if p.scenario == "UMi" else 63
    value = (18 / d + (1 - 18 / d) * exp(-d / scale)) * (1 + _height_factor(p))
    return {"outdoor": min(1.0, value)}


def pathloss(p):
    """Return the primary LOS/NLOS median and the shadow standard deviation, both in dB."""
    b, d = geometry(p)
    u = p.ut_height_m
    f = p.fc / 1e9
    ld, lf = log10(d), log10(f)
    if p.scenario == "InH":
        los = 32.4 + 17.3 * ld + 20 * lf
        candidate = 38.3 * ld + 17.30 + 24.9 * lf
        sd_los, sd_nlos = 3.0, 8.03
    elif p.scenario == "RMa":
        h, w = p.rma_roof_m, p.rma_street_m
        bp = 2 * pi * b * u * p.fc / C_BP

        def near(r):
            return (
                20 * log10(40 * pi * r * f / 3)
                + min(0.03 * h**1.72, 10) * log10(r)
                - min(0.044 * h**1.72, 14.77)
                + 0.002 * log10(h) * r
            )

        los = near(d) if p.distance_m <= bp else near(bp) + 40 * log10(d / bp)
        candidate = (
            161.04
            - 7.1 * log10(w)
            + 7.5 * log10(h)
            - (24.37 - 3.7 * (h / b) ** 2) * log10(b)
            + (43.42 - 3.1 * log10(b)) * (ld - 3)
            + 20 * lf
            - (3.2 * log10(11.75 * u) ** 2 - 4.97)
        )
        sd_los, sd_nlos = (4.0 if p.distance_m <= bp else 6.0), 8.0
    else:
        he = _effective_height(p)
        bp = 4 * (b - he) * (u - he) * p.fc / C_BP
        if p.scenario == "UMi":
            offset, slope = 32.4, 21.0
            candidate = 35.3 * ld + 22.4 + 21.3 * lf - 0.3 * (u - 1.5)
            sd_los, sd_nlos = 4.0, 7.82
        else:
            offset, slope = 28.0, 22.0
            candidate = 13.54 + 39.08 * ld + 20 * lf - 0.6 * (u - 1.5)
            sd_los, sd_nlos = 4.0, 6.0
        los = offset + 20 * lf + slope * ld
        if p.distance_m > bp:
            los += (40 - slope) * log10(d / hypot(bp, b - u))
    return (los, sd_los) if p.los else (max(los, candidate), sd_nlos)


def _infer(p, x):
    base, d = geometry(p)
    return {
        "loss": spec(
            LOSS,
            (4,),
            "float64",
            fc=p.fc,
            attrs={
                "names": ["median", "shadow_std", "shadow_sample", "total"],
                "los": p.los,
                "scenario": p.scenario,
                "reference": "3GPP TR 38.901 v18.1.0, Tables 7.4.1-1 and 7.4.2-1",
                "distance_3d_m": d,
                "los_probability": _los_prior(p),
                **(
                    {"effective_height_m": _effective_height(p)}
                    if p.scenario in {"UMa", "UMi"}
                    else {}
                ),
            },
        ),
        "cir": fir_spec(
            p,
            [d / C],
            [0.0],
            attrs={
                "approximation": "Equivalent single path with geometric delay and phase",
                "bs_height_m": base,
                "path_loss": p.scenario,
                "los": p.los,
            },
        ),
    }


def _compute(p, x, ctx):
    pl, sd = pathloss(p)
    shadow = ctx.rng.normal(0.0, sd) if p.shadow else 0.0
    delay = geometry(p)[1] / C
    gain = 10 ** (-(pl + shadow) / 20) * np.exp(-2j * np.pi * p.fc * delay)
    return {
        "loss": np.array([pl, sd, shadow, pl + shadow]),
        "cir": taps([delay], [gain], p.fs, p.pad, ctx.outputs["cir"].shape[-1]),
    }


def definitions():
    return [
        Definition(
            "channel.3gpp",
            "3GPP median path loss",
            "Propagation",
            PathLoss,
            {},
            {"loss": LOSS, "cir": CIR},
            _infer,
            _compute,
            purpose="source",
            scannable=tuple(PathLoss.model_fields),
            assumptions=(
                "TR 38.901 v18.1.0 Table 7.4.1-1 primary LOS/NLOS forms. UMi street canyon, UMa (1.5–13 m or seeded 13.5–22.5 m terminals), RMa or InH office. No penetration. RMa above 7 GHz has limited empirical coverage.",
                "Table 7.4.2-1 horizontal-distance LOS probabilities are descriptive, capped at one. The configured LOS condition is explicit, including for paired TDL/CDL studies.",
                "Equivalent single-tap geometric phase and delay are an additional simulation assumption, including NLOS. Optional independent shadowing. No cluster or spatial consistency model.",
            ),
        )
    ]
