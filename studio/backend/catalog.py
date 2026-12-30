import importlib
import math
import re
from pathlib import Path

from .job import IMPORTS, ROOT, RUNS, read_json
from .modules import CATALOG, available, describe, integer_field, project_fields, requires_coverage

ID = re.compile(r"\d{8}T\d{6}-[0-9a-f]{10}")


def job_path(key: str) -> Path:
    if not ID.fullmatch(key):
        raise ValueError("Invalid run ID")
    path = (RUNS / key).resolve(strict=True)
    if path.parent != RUNS.resolve() or not path.is_dir():
        raise ValueError("Invalid run folder")
    return path


def local_settings():
    file = ROOT / ".local" / "studio.json"
    return read_json(file) if file.exists() else {}


def workflow(name):
    if name not in CATALOG:
        raise ValueError("Unknown experiment")
    return importlib.import_module(".workflows." + name, __package__)


def fields(name, *, browser=False):
    module = workflow(name)
    source = module.fields() if hasattr(module, "fields") else module.FIELDS
    return project_fields(name, source, shared=False, browser=browser)


def catalog(*, shared=False, browser=False):
    from . import linked

    output = []
    for name in available(shared=shared, browser=browser):
        current = describe(name, shared=shared, browser=browser)
        try:
            current["fields"] = (linked.fields if shared else fields)(name, browser=browser)
        except (ImportError, FileNotFoundError, ValueError) as exc:
            current.update(fields=[], unavailable=str(exc))
        output.append(current)
    return output


def validate_params(name, params, *, controls=None):
    if not isinstance(params, dict):
        raise ValueError("Expected parameters")
    config = {}
    controls = fields(name) if controls is None else controls
    defaults = {field["key"]: field["default"] for field in controls}
    if params.keys() - defaults.keys():
        raise ValueError("Unexpected parameter")
    for f in controls:
        key = f["key"]
        default = f["default"]
        value = params.get(key, default)
        if any(params.get(k, defaults[k]) != v for k, v in f.get("when", {}).items()):
            if key in params and (type(value) is not type(default) or value != default):
                raise ValueError("Inactive parameter: " + key)
            continue
        if "options" in f and value not in f["options"]:
            raise ValueError("Invalid option for " + key)
        if isinstance(default, str):
            if (
                not isinstance(value, str)
                or not value.strip()
                or len(value) > f.get("maxLength", 256)
                or any(
                    ord(c) < 32
                    and not (key in {"coordinates", "observations", "anchors"} and c in "\n\r\t")
                    for c in value
                )
            ):
                raise ValueError("Invalid text for " + key)
        elif isinstance(default, bool):
            if type(value) is not bool:
                raise ValueError("Expected boolean for " + key)
        elif type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Invalid number for " + key)
        else:
            if value < f.get("min", -math.inf) or value > f.get("max", math.inf):
                raise ValueError("Out of range: " + key)
            if integer_field(f):
                if int(value) != value:
                    raise ValueError("Expected integer for " + key)
                value = int(value)
        if not f.get("optional") or value != default:
            config[key] = value
    return config


def normalize(request, *, browser=False):
    if not isinstance(request, dict) or set(request) - {
        "module",
        "name",
        "params",
        "scene",
        "includeCoverage",
    }:
        raise ValueError("Expected a Studio experiment")
    module = request.get("module")
    if not isinstance(module, str):
        raise ValueError("Missing experiment type")
    if (
        browser
        and module != "scene"
        and module not in available(shared="scene" in request, browser=True)
    ):
        raise ValueError("Open this experiment in the local edition of Studio.")
    params = request.get("params", {})
    if "includeCoverage" in request and (
        ("scene" not in request and module != "scene")
        or type(request["includeCoverage"]) is not bool
    ):
        raise ValueError("includeCoverage is a boolean option for scene and shared experiments")
    context = {}
    if "scene" in request:
        from . import linked
        from .solver import validate_scene

        if module not in CATALOG:
            raise ValueError("Only a research module may specify a shared scene")
        required = requires_coverage(module)
        with_coverage = request.get("includeCoverage", required)
        if required and not with_coverage:
            raise ValueError("This experiment requires coverage")
        if with_coverage and not required:
            context["includeCoverage"] = True
        scene = validate_scene(request["scene"], include_coverage=with_coverage)
        controls = linked.fields(module, browser=browser)
        if browser and module == "signal" and isinstance(params, dict):
            # An old/default desktop request denotes LTE. Never substitute a different waveform.
            if params.get("waveform") != "SDK QPSK":
                raise ValueError(
                    "MATLAB LTE requires the local edition. 请在本机版运行 MATLAB LTE。"
                )
            for field in controls:
                key = field["key"]
                if (
                    key in ("samples", "pilot")
                    and key in params
                    and params[key] not in field["options"]
                ):
                    raise ValueError(f"Browser limit for {key}: {max(field['options'])}")
        params = validate_params(module, params, controls=controls)
        linked.validate(module, scene, params)
        context["scene"] = scene
        name = (scene["name"] + " · " + CATALOG[module][0])[:120]
    elif module == "scene":
        from .solver import validate_scene

        with_coverage = request.get("includeCoverage", True)
        params = validate_scene(params, include_coverage=with_coverage)
        if not with_coverage:
            context["includeCoverage"] = False
        sim = params["simulation"]
        if sim.get("device", "cpu") == "gpu" and sim["backend"] != "sionna":
            raise ValueError("GPU execution requires the Sionna scene backend")
        name = params["name"]
    elif module == "native":
        from .native import parse_native

        parse_native(params)
        name = "SDK configuration"
    else:
        params = validate_params(module, params, controls=fields(module, browser=browser))
        name = CATALOG[module][0]
    bound = context.get("scene", params if module == "scene" else None)
    if browser and bound is not None and bound["simulation"]["backend"] != "analytic":
        raise ValueError("Sionna RT requires the local edition of Studio.")
    label = request.get("name", name)
    if not isinstance(label, str) or not label.strip() or len(label) > 120:
        raise ValueError("Invalid experiment name")
    return {"module": module, "name": label, "params": params, **context}


def submission(payload, *, browser=False):
    """Execution controls never alter the scientific request or its cache key."""
    if not isinstance(payload, dict):
        raise ValueError("Expected a Studio experiment")
    config = dict(payload)
    force = config.pop("forceRecompute", False)
    if type(force) is not bool:
        raise ValueError("forceRecompute must be a boolean")
    return normalize(config, browser=browser), force


def import_names():
    if not IMPORTS.exists():
        return []
    return sorted(
        p.name
        for p in IMPORTS.iterdir()
        if p.is_dir() and re.fullmatch("[a-f0-9]{16}", p.name) and (p / "scene.xml").is_file()
    )
