"""Studio bridge for self-contained, typed SDK requests. No filename is accepted from a client."""

from __future__ import annotations

import json

from .job import ROOT, Job, digest, read_json

_LIMIT = 64 * 1024
_TEMPLATES = (
    "joint",
    "indoor",
    "blocked",
    "reflector",
    "outdoor",
    "rt_layout",
    "city",
    "ris",
    "ris_mimo",
    "ris_steer",
    "ris_table",
    "ris_lut_base",
    "ris_blocked",
    "uav",
    "uav_fleet",
    "signal",
    "signal_munich",
    "radar",
    "joint_air",
    "joint_rt",
    "joint_isac",
    "joint_city",
    "persistent_multimodal_joint",
)


def templates() -> dict[str, str]:
    """Only ship selected public configuration examples from the project."""
    folder = ROOT / "configs"
    if folder.resolve() != folder:
        raise ValueError("Expected the project's configs directory")
    output = {}
    for name in _TEMPLATES:
        path = folder / f"{name}.yaml"
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= _LIMIT:
            output[path.name] = path.read_text(encoding="utf-8")
    return output


def parse_native(params: dict):
    if not isinstance(params, dict) or set(params) != {"content"}:
        raise ValueError("Supply only the YAML or JSON content")
    raw = params["content"]
    if not isinstance(raw, str) or not raw.strip() or len(raw.encode("utf-8")) > _LIMIT:
        raise ValueError("Expected a nonempty YAML or JSON configuration up to 64 KiB")

    import yaml
    from pydantic import ValidationError

    import deeptelecom as dt
    from deeptelecom.config import Loader, unique

    text = raw.lstrip("\ufeff")
    try:
        if text.lstrip().startswith("{"):
            try:
                obj = json.loads(text, object_pairs_hook=unique)
            except json.JSONDecodeError:
                obj = yaml.load(text, Loader=Loader)
        else:
            obj = yaml.load(text, Loader=Loader)
    except (yaml.YAMLError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("Invalid or excessively nested YAML or JSON configuration") from exc
    if not isinstance(obj, dict):
        raise ValueError("Expected one configuration mapping")
    if obj.get("waveforms"):
        raise ValueError("External and embedded waveform inputs are unavailable in this editor")
    kind = obj.get("schema_id")
    if kind is None:
        kind = (
            "deeptelecom-joint-v1" if "link" in obj and "motion" in obj else "deeptelecom-config-v1"
        )
    schemas = {
        "deeptelecom-config-v1": dt.SimulationConfig,
        "deeptelecom-joint-v1": dt.JointConfig,
        "deeptelecom-signal-v1": dt.SignalConfig,
        "deeptelecom-radar-v1": dt.RadarConfig,
    }
    if not isinstance(kind, str) or kind not in schemas:
        raise ValueError("Supported schemas are config-v1, joint-v1, signal-v1 and radar-v1")
    try:
        config = schemas[kind].model_validate(obj)
    except ValidationError as exc:
        error = exc.errors(include_url=False, include_input=False)[0]
        field = ".".join(map(str, error["loc"])) or "configuration"
        raise ValueError(f"{field} — {error['msg']}") from exc

    if isinstance(config, dt.SignalConfig):
        link = config.channel
    elif isinstance(config, dt.JointConfig):
        link = config.link
    elif isinstance(config, dt.RadarConfig):
        link = config.flight
    else:
        link = config
    scenes = [link.scene]
    if isinstance(config, dt.RadarConfig):
        scenes.append(config.scene)
    if any(scene.id == "local" or scene.asset_sha256 is not None for scene in scenes):
        raise ValueError("Use a built-in scene. Local scene files require the dedicated importer")
    for solver in (link.solver, getattr(config, "rt", None)):
        if solver is not None and solver.device == "gpu":
            raise ValueError("Studio native requests run on CPU. Choose cpu or auto explicitly")
    return config


def _series(data):
    import numpy as np

    def plot(label, x_label, y_label, x, y):
        if x.shape != y.shape or x.ndim != 1:
            raise ValueError("Mismatched chart axes")
        ok = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
        if not ok.size:
            return []
        idx = ok[:1000]
        return [
            {
                "label": label,
                "xLabel": x_label,
                "yLabel": y_label,
                "x": x[idx].tolist(),
                "y": y[idx].tolist(),
            }
        ]

    charts = []
    if "rx_sqrt_mw" in data:
        rx = data["rx_sqrt_mw"][0]
        charts += plot(
            "Unspread IQ · first receiver",
            "Time (µs)",
            "Power (nW)",
            data["time_s"] * 1e6,
            abs(rx) ** 2 * 1e6,
        )
    if "echo" in data:
        echo = data["echo"]
        time = data["echo_time_s"] if "echo_time_s" in data else data["time_s"]
        charts += plot(
            "First monostatic echo",
            "Time (ms)",
            "Magnitude",
            time * 1000,
            abs(echo.reshape(-1, echo.shape[-1])[0]),
        )
    if "offsets_hz" in data and ("cfr" in data or "mimo_cfr" in data):
        h = data["mimo_cfr"] if "mimo_cfr" in data else data["cfr"]
        trace = abs(h.reshape(-1, h.shape[-1])[0])
        charts += plot(
            "CFR · first link and port pair", "Offset (MHz)", "|H|", data["offsets_hz"] / 1e6, trace
        )
    return charts


def run(job: Job, params: dict) -> dict:
    import numpy as np

    import deeptelecom as dt

    config = parse_native(params)
    job.progress(0.06, "Checking the SDK configuration and CPU backend")
    # Analytic joint configurations have no RT device field and reject device overrides.
    options = {} if isinstance(config, dt.JointConfig) and config.rt is None else {"device": "cpu"}
    preflight = dt.preflight(config, execution=True, **options)
    job.write("preflight.json", preflight)
    (job.path / "input.yaml").write_bytes(params["content"].encode("utf-8"))
    root = job.path / "sdk"
    job.progress(0.2, f"Running {config.schema_id}")
    generated = dt.run(config, root, **options)
    job.progress(0.67, "Verifying the SDK output and its receipt")
    primary = {
        dt.JointConfig: "joint.json",
        dt.SignalConfig: "signal.json",
        dt.RadarConfig: "radar.json",
        dt.SimulationConfig: "run_manifest.json",
    }[type(config)]
    pin = digest(root / primary)
    verified = dt.verify_run(root, expected_sha256=pin)
    manifest = read_json(root / "run_manifest.json")
    job.write("verification.json", {"receipt": primary, "sha256": pin, "verification": verified})
    job.check(
        "Run identity",
        generated["run_id"] == verified["run_id"] == manifest["run_id"],
        manifest["run_id"],
    )
    job.check(
        "CPU execution",
        manifest["environment"]["device"] == "cpu"
        and manifest["physical_validation"] == "unvalidated",
        config.schema_id,
    )
    job.progress(0.82, "Reading native tensors with the pinned SDK reader")
    data = dt.load_data(root, expected_sha256=pin)
    job.check("Stable receipt", digest(root / primary) == pin, pin)
    summary = {}
    for name, tensor in data.items():
        row = {"dtype": str(tensor.dtype), "shape": list(tensor.shape), "bytes": tensor.nbytes}
        if np.iscomplexobj(tensor):
            if not np.isfinite(tensor).all():
                raise ValueError(f"Non-finite complex values in {name}")
            row["peak_magnitude"] = float(abs(tensor).max(initial=0))
        summary[name] = row
    complex_count = sum("peak_magnitude" in item for item in summary.values())
    inventory = job.write("tensors.json", summary)
    job.check(
        "Complex tensor inventory",
        complex_count > 0 and read_json(inventory) == summary,
        f"{complex_count} complex arrays out of {len(summary)}",
    )
    metrics = [
        {"label": "Arrays", "value": len(summary)},
        {"label": "Complex arrays", "value": complex_count},
        {"label": "Tensor bytes", "value": sum(row["bytes"] for row in summary.values())},
    ]
    for key, label in (
        ("valid", "Valid paths"),
        ("echo", "Echo samples"),
        ("cfr", "CFR bins"),
        ("payload", "IQ samples"),
    ):
        if key in data:
            n = int(data[key].sum()) if key == "valid" else data[key].shape[-1]
            metrics.append({"label": label, "value": n})
    return {
        "metrics": metrics,
        "series": _series(data),
        "notes": [
            f"{config.schema_id} · CPU. Native tensors retain their original units and complex values.",
            "Plots show up to the first 1,000 samples. See tensors.json for every shape and dtype.",
            "This run checks simulated data integrity. Physical validation remains unvalidated.",
        ],
    }
