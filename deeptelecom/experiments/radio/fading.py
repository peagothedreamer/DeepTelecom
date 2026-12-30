"""Unit average power block fading for simulated SISO paths.

https://www.mathworks.com/help/comm/ug/fading-channels.html
https://www.mathworks.com/help/stats/nakagami-distribution.html
"""

from dataclasses import replace
from typing import Literal

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params, Port
from .channel import CIR
from .contracts import spec

FACTORS = Port("Channel", "1", ("path",), "ground_truth")


class Fading(Params):
    law: Literal["rayleigh", "rician", "nakagami"] = "rayleigh"
    k_db: float = Field(6.0, ge=-100, le=100, description="Rician LOS/diffuse power ratio (dB)")
    m: float = Field(2.0, ge=0.5, le=1000, description="Nakagami power shape parameter")


def factors(p, rng, count):
    """Random multiplier on a deterministic complex field. E|a|²=1 in all three cases."""
    if p.law == "nakagami":
        radius = np.sqrt(rng.gamma(p.m, 1 / p.m, count))
        return radius * np.exp(2j * np.pi * rng.random(count))
    z = (rng.standard_normal(count) + 1j * rng.standard_normal(count)) / np.sqrt(2.0)
    if p.law == "rayleigh":
        return z
    k = 10 ** (p.k_db / 10)
    return (np.sqrt(k) + z) / np.sqrt(1.0 + k)


def _infer(p, x):
    if (p.law != "rician" and p.k_db != 6.0) or (p.law != "nakagami" and p.m != 2.0):
        raise ValueError("k_db applies to Rician fading and m to Nakagami fading only")
    src = x["cir"]
    if "fading" in src.attrs:
        raise ValueError("Fading law already applied")
    return {
        "cir": replace(src, attrs=src.attrs | {"fading": p.law}),
        "factors": spec(FACTORS, (src.shape[0],), source=src, normalization="unit expected power"),
    }


def _compute(p, x, ctx):
    h = x["cir"]
    a = factors(p, ctx.rng, len(h))
    return {"cir": h * a[:, None], "factors": a}


def definitions():
    return [
        Definition(
            "channel.fading",
            "Block fading",
            "Channel",
            Fading,
            {"cir": CIR},
            {"cir": CIR, "factors": FACTORS},
            _infer,
            _compute,
            purpose="simulator",
            assumptions=(
                "Independent draws per input path, held constant for the entire record. Unit expected power. Rician mean aligned with each incoming complex field. Nakagami has independent uniform phase. No spatial or temporal correlation.",
            ),
        )
    ]
