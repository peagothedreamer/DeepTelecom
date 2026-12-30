from __future__ import annotations

import json
import math
from pathlib import Path

from .bundle import hash_file
from .catalog import preset
from .config import SceneSpec, SignalConfig, unique
from .scenes import canonical, inspect_xml
from .signal_inputs import bind_waveforms
from .signals import load_signal, validate_signal
from .weather import WeatherConfig


def _weather(path):
    p = Path(path)
    if p.stat().st_size > 64_000:
        raise ValueError("weather file exceeds 64 KiB")
    data = json.loads(p.read_bytes(), object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError("expected a weather object")
    if "weather" in data:
        if (
            set(data) - {"weather", "outdoor", "noise_power", "stft_reference_db"}
            or data.get("outdoor") is not True
        ):
            raise ValueError("a legacy outdoor weather profile must be explicit")
        # Legacy echo display/noise fields do not set communication receiver noise.
        for name in ("noise_power", "stft_reference_db"):
            x = data.get(name, 0)
            if (
                type(x) not in (int, float)
                or not math.isfinite(x)
                or (name == "noise_power" and x < 0)
            ):
                raise ValueError("invalid legacy echo setting")
        data = data["weather"]
    return WeatherConfig.model_validate(data)


def _select(c, args):
    for name in [
        "payload_samples",
        "pilot_length",
        "noise_std",
        "kernel",
        "half_width",
        "delay_limit",
        "guard_samples",
    ]:
        value = getattr(args, name, None)
        if value is not None:
            setattr(c, name, value)
    for name in ["frequency_hz", "sample_rate_hz", "bandwidth_hz"]:
        value = getattr(args, name, None)
        if value is not None:
            setattr(c.channel.radio, name, value)
    solver = c.channel.solver
    for name in ["device", "samples", "max_paths", "max_depth"]:
        value = getattr(args, name, None)
        if value is not None:
            setattr(solver, name, value)
    if args.max_depth == 0:
        c.channel.propagation.specular = False
    if args.weather_config is not None:
        c.channel.weather = _weather(args.weather_config)
    return c


def _bind(c, args):
    items = {}
    if args.waveform_a or args.waveform_b:
        if args.waveform or not (args.waveform_a and args.waveform_b):
            raise ValueError("use an A/B pair or named --waveform bindings")
        items = {"bs-001": args.waveform_a, "bs-002": args.waveform_b}
    for pair in args.waveform:
        name, sep, path = pair.partition("=")
        if not sep or name in items or not path:
            raise ValueError("expected unique --waveform TX=PATH")
        items[name] = Path(path)
    if items:
        opts = {name: {"key": args.key} for name in items} if args.key else None
        return bind_waveforms(c, items, options=opts)
    if args.key:
        raise ValueError("--key requires IQ input")
    return c


def configure(args):
    profile = args.scene_profile
    src = args.scene_source
    if args.template and profile:
        raise ValueError("choose one signal template or scene profile")
    c = (
        load_signal(args.template)
        if args.template
        else preset("signal_munich" if profile in ("bridge", "munich") else "signal")
    )
    local = None
    if profile in ("bridge", "persistent") or c.channel.scene.id == "local":
        if not src:
            raise ValueError(
                "explicit --scene-source is required for Bridge or persistent geometry"
            )
        local = inspect_xml(src)
    elif src:
        from .scenes import public_scene

        if profile != "munich" or src.resolve() != public_scene():
            raise ValueError("unexpected scene source")
    if profile in ("bridge", "persistent"):
        c.channel.scene = SceneSpec(id="local", asset_sha256=local.digest)
        if profile == "bridge":
            tx_positions = [[0.0, 20.0 * i, 0.0] for i in range(2)]
            rx_positions = [[100.0, 20.0 * i, 0.0] for i in range(2)]
        else:
            tx_positions = [[0.0, 0.0, 10.0], [72.0, -18.0, 15.0]]
            rx_positions = [[40.0, 0.0, 1.5], [52.0, -8.0, 1.5]]
        for tx, rx, tx_position, rx_position in zip(
            c.channel.transmitters,
            c.channel.receivers,
            tx_positions,
            rx_positions,
            strict=True,
        ):
            tx.position_m = tx_position
            rx.position_m = rx_position
        for tx, rx in zip(c.channel.transmitters, c.channel.receivers, strict=True):
            x, y, z = [b - a for a, b in zip(tx.position_m, rx.position_m, strict=True)]
            tx.orientation_rad = [math.atan2(y, x), math.atan2(-z, math.hypot(x, y)), 0.0]
    c = _bind(_select(c, args), args)
    if args.signal_op == "bind" and not c.waveforms:
        raise ValueError("bind requires explicit local waveforms")
    report = validate_signal(c, local_scene=local)
    return c, report, local


def add_options(cmd):
    cmd.add_argument("--template", type=Path)
    cmd.add_argument("--scene-profile", choices=["munich", "bridge", "persistent", "outdoor"])
    cmd.add_argument("--scene-source", type=Path)
    cmd.add_argument("--waveform-a", type=Path)
    cmd.add_argument("--waveform-b", type=Path)
    cmd.add_argument("--waveform", action="append", default=[], metavar="TX=PATH")
    cmd.add_argument("--key", help="Explicit MAT/NPZ sample array name")
    cmd.add_argument(
        "--weather-config",
        type=Path,
        help="WeatherConfig or legacy outdoor JSON. Legacy echo/STFT display options are not receiver settings.",
    )
    cmd.add_argument("--num-samples", "--payload-samples", dest="payload_samples", type=int)
    cmd.add_argument("--pilot-length", type=int)
    cmd.add_argument("--guard-samples", type=int)
    cmd.add_argument("--delay-limit", type=int)
    cmd.add_argument("--half-width", type=int)
    cmd.add_argument("--noise-std", type=float)
    cmd.add_argument("--frequency-hz", type=float)
    cmd.add_argument("--sample-rate-hz", type=float)
    cmd.add_argument("--bandwidth-hz", type=float)
    cmd.add_argument("--kernel", choices=["linear", "sinc"])
    cmd.add_argument("--max-depth", type=int)
    cmd.add_argument("--max-paths", type=int)
    cmd.add_argument("--samples", type=int)
    cmd.add_argument("--device", choices=["cpu", "gpu"])
    cmd.add_argument("--out", "--output", dest="out", type=Path, required=True)


def register(sub):
    cli = sub.add_parser("signal", help="Static time-domain IQ and pilot-based source recovery")
    modes = cli.add_subparsers(dest="signal_op", required=True)
    demo = modes.add_parser("demo", help="af1c173 deterministic examples without live RT")
    demo.add_argument("kind", choices=["qpsk", "mat", "artifact"])
    demo.add_argument("--out", "--output", dest="out", type=Path, required=True)
    demo.add_argument("--mat", type=Path)
    demo.add_argument("--key")
    demo.add_argument("--num-samples", type=int)
    demo.add_argument("--noise-std", type=float)
    for name in ("bind", "run"):
        add_options(modes.add_parser(name))
    diag = modes.add_parser("diagnose", help="Measure spectral occupancy and coded mean power")
    diag.add_argument("path", type=Path)
    diag.add_argument("--expect-sha256", required=True)


def run(args):
    from .api import run as solve

    if args.signal_op == "demo":
        from .signal_examples import run_example

        return run_example(
            args.kind,
            args.out,
            mat=args.mat,
            key=args.key,
            num_samples=args.num_samples,
            noise_std=args.noise_std,
        )
    if args.signal_op == "diagnose":
        from .signals import diagnose_signal

        return diagnose_signal(args.path, expected_sha256=args.expect_sha256)
    config, report, local = configure(args)
    if args.signal_op == "bind":
        if args.out.suffix.lower() != ".json":
            raise ValueError("write the bound request to a private local JSON file")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("xb") as stream:
            stream.write(canonical(config.model_dump()) + b"\n")
        return dict(config_sha256=hash_file(args.out), preflight=report, contains_iq=True)
    if not isinstance(config, SignalConfig):
        raise ValueError("a signal request is required")
    receipt = solve(config, args.out, local_scene=local)
    return dict(
        run_id=receipt["run_id"],
        signal_sha256=hash_file(args.out / "signal.json"),
        manifest_sha256=receipt["signal_manifest_sha256"],
        physical_validation="unvalidated",
        device=receipt["runtime"]["device"],
        metrics=receipt["metrics"],
        preflight=report,
    )
