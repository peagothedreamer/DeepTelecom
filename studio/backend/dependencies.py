"""Scene input projections shared with the editor. No display metadata enters a product key."""

from __future__ import annotations

import json
from pathlib import Path

from .cache import key_digest

RULES = json.loads(Path(__file__).with_name("scene-products.json").read_text("utf8"))


def _material_inputs(data):
    sim = data.simulation
    rt = sim.backend == "sionna"
    if not rt and not sim.reflectionOrder:
        return []
    from .materials import resolve

    used = resolve(data)
    if used is None:
        return []
    order = {face: i for i, face in enumerate(used.faces)}
    result = []
    for surface, name in sorted(used.bindings.items()):
        m = used.values[name]
        result.append(
            [
                surface,
                order.get(surface),
                name if rt else None,
                m.epsilonR,
                m.conductivitySm,
                m.roughnessMm,
                m.thicknessM if rt else None,
            ]
        )
    return result


def product_keys(data, *, include_coverage):
    """Hash product inputs, in dependency order. Retain the solver's exact per-layer keys."""
    scene = data.model_dump(mode="json")
    sim = scene["simulation"]
    site = scene["map"]
    region = scene.get("study") and scene["study"]["coverage"]
    panels = [panel for panel in scene["panels"] if panel["enabled"]]
    stations = scene["stations"]
    serving = scene["serving"]
    inputs = {
        **sim,
        "materials": _material_inputs(data),
        "buildings": [[b["position"], b["size"]] for b in scene["buildings"]],
        "asset": site and [site[k] for k in ("source", "sha256", "material")],
        "area": [site["center"], site["extent"], site["groundZ"]] if site else region,
        "stations": [s["position"] for s in stations],
        "receiver": next(r for r in scene["receivers"] if r["id"] == scene["receiver"]),
        "panels": panels,
        "focus": serving if panels else None,
        "serving": serving,
        "powers": [s["powerDbm"] for s in stations],
        "service": next(s for s in stations if s["id"] == serving),
    }
    products = {}
    for item in ("channel", "power", "sinr", "coverage"):
        if item == "coverage" and not include_coverage:
            continue
        keys = RULES[item]
        if item == "coverage" and sim["coverageMode"] == "sionna":
            keys = keys + RULES["rtCoverage"]
        inputs[item] = products[item] = key_digest({key: inputs[key] for key in keys})
    return products
