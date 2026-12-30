"""Material conventions shared with project graphs. Studio may supply its local reference table."""

from __future__ import annotations

import json
from pathlib import Path

from deeptelecom.experiments.surfaces import (
    DATABASE,
    Resolved,
)
from deeptelecom.experiments.surfaces import EXPOSED as EXPOSED
from deeptelecom.experiments.surfaces import Binding as Binding
from deeptelecom.experiments.surfaces import Effective as Effective
from deeptelecom.experiments.surfaces import FitRecord as FitRecord
from deeptelecom.experiments.surfaces import Material as Material
from deeptelecom.experiments.surfaces import Materials as Materials
from deeptelecom.experiments.surfaces import Point as Point
from deeptelecom.experiments.surfaces import fresnel_te as fresnel_te
from deeptelecom.experiments.surfaces import resolve as resolve
from deeptelecom.experiments.surfaces import roughness as roughness

DATABASE.update(json.loads(Path(__file__).with_name("material-database.json").read_text("utf8")))


def evidence(resolved: Resolved, sim, *, include_coverage: bool):
    """State the actual model, its exclusions, and the values used at the carrier."""
    if not sim.reflectionOrder:
        model = "no-reflections"
        note = "Depth 0 disables reflections. Surface properties do not change direct paths."
    elif sim.backend == "sionna":
        model = "sionna-slab"
        note = (
            "Sionna RT uses lossy single-layer slabs for assigned surfaces. Each specular "
            "bounce includes the coherent Rayleigh roughness factor. No diffuse scattering."
        )
    else:
        model = "analytic-fresnel-te"
        note = (
            "First-order assigned reflections use scalar TE half-space Fresnel coefficients "
            "and coherent Rayleigh roughness. Thickness is ignored. Unassigned faces use "
            "−0.5. Direct and penetration terms are unchanged."
        )
    if not resolved.faces:
        note += " Explicit shape assignments override the global map material."
    if include_coverage and sim.coverageMode == "direct":
        note += " Direct-path coverage ignores surface materials."
    return {
        "frequencyGHz": resolved.frequencyGHz,
        "model": model,
        "note": note,
        "muR": 1,
        "evaluation": (
            "ITU power laws in GHz. With a baseline, use a fit only at its exact carrier "
            "and the original model everywhere else. Legacy single fitted points never "
            "extrapolate. Other single points are constant. Sampled curves interpolate linearly."
        ),
        "database": {
            "source": DATABASE["source"],
            "url": DATABASE["url"],
            "fits": {
                m.ituType: DATABASE["materials"][m.ituType]
                for m in resolved.values.values()
                if m.ituType
            },
        },
        "reference": "https://arxiv.org/pdf/2610.14545#page=5",
        "values": [
            value.model_dump(mode="json", exclude_none=True) for value in resolved.values.values()
        ],
        "bindings": [{"surface": k, "material": v} for k, v in resolved.bindings.items()],
    }
