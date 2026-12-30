"""Run the packaged CPU examples and audit their raw tensors independently.

python -m scripts.verify_science --out outputs/science
Without Sionna RT select --cases uav ris rotor. Each case writes an SDK run.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks

import deeptelecom as dt

C = 299_792_458.0
CASES = ("indoor", "uav", "ris", "rotor")


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _check(actual, expected, tolerance):
    a, b = np.asarray(actual), np.asarray(expected)
    if a.shape != b.shape or not a.size:
        raise ValueError(f"Shape mismatch {a.shape} vs {b.shape} or empty result")
    error = float(np.max(np.abs(a - b)))
    if not np.isfinite(error):
        raise ValueError("Nonfinite result")
    return {"max_abs_error": error, "atol": tolerance, "pass": error <= tolerance}


def _indoor(cfg, x):
    d = np.linalg.norm(np.subtract(cfg.transmitters[0].position_m, cfg.receivers[0].position_m))
    gain = 20 * np.log10(C / (4 * np.pi * cfg.radio.frequency_hz * d))
    h = x["cir"].item() * np.exp(-2j * np.pi * x["offsets_hz"] * d / C)
    return {
        "delay_ns": x["tau_s"].item() * 1e9,
        "path_gain_db": x["path_gain_db"].item(),
        "checks": {
            "friis_db": _check(x["path_gain_db"].item(), gain, 1e-4),
            "delay_s": _check(x["tau_s"].item(), d / C, 1e-13),
            "baseband_cfr": _check(x["cfr"].ravel(), h, 1e-10),
        },
    }


def _uav(cfg, x):
    u = cfg.uav
    start, end = np.array(u.trajectory.points_m)
    xyz = np.linspace(start, end, u.samples, endpoint=False)
    sites = np.array([node.position_m for node in cfg.transmitters])
    ranges = np.linalg.norm(xyz[None, :, :] - sites[:, None, :], axis=-1)
    raw = C / (4 * np.pi * cfg.radio.frequency_hz * ranges)
    echo = (x["one_way"] ** 2 * x["scatterer_weight"]).sum(axis=-1)
    attenuation = -40 * np.log10(abs(x["one_way"] / x["one_way_raw"]))
    # An explicit periodic Hann DFT checks window, normalization, hop, sign and bin order.
    w = np.sin(np.pi * np.arange(u.window) / u.window) ** 2
    frames = np.lib.stride_tricks.sliding_window_view(echo, u.window, axis=-1)
    z = np.fft.fft(frames[:, :: u.window - u.overlap] * w, n=u.nfft, axis=-1) / w.sum()
    return {
        "echo_shape": list(echo.shape),
        "stft_shape": list(x["stft"].shape),
        "checks": {
            "trajectory_m": _check(x["trajectory_m"], xyz, 1e-11),
            "body_delay_s": _check(x["round_trip_delay_s"][:, :, 0], 2 * ranges / C, 1e-16),
            "one_way_amplitude": _check(abs(x["one_way_raw"][:, :, 0]), raw, 1e-16),
            "round_trip_weather_db": _check(attenuation, 2 * x["weather_loss_db"], 1e-10),
            "echo": _check(x["echo"], echo, 1e-22),
            "stft": _check(x["stft"], np.fft.fftshift(z, axes=-1).transpose(0, 2, 1), 1e-22),
        },
    }


def _ris(cfg, x):
    p = cfg.ris
    tx, rx = np.array(cfg.transmitters[0].position_m), np.array(cfg.receivers[0].position_m)
    a, b = tx - x["element_m"], rx - x["element_m"]
    r1, r2 = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    d = np.linalg.norm(tx - rx)
    cosines = (a @ p.normal) * (b @ p.normal) / (r1 * r2)
    area = p.spacing_m * p.row_pitch_m * p.fill_factor
    weights = p.amplitude * area * np.sqrt(cosines) / (4 * np.pi * r1 * r2)
    # Continuous phase alignment at fc leaves a residual frequency-dependent delay.
    df = x["offsets_hz"]
    f = cfg.radio.frequency_hz + df
    paths = np.exp(-2j * np.pi * np.outer(df, r1 + r2 - d) / C)
    h = np.exp(-2j * np.pi * f * d / C) * (C / (4 * np.pi * f * d) + paths @ weights)
    power = cfg.radio.power_dbm + 20 * np.log10(abs(h))
    return {
        "elements": len(weights),
        "bins": len(f),
        "carrier_dbm": float(x["power_dbm"][np.argmin(abs(df))]),
        "checks": {
            "coherent_cfr": _check(x["cfr"], h, 1e-13),
            "power_dbm": _check(x["power_dbm"], power, 1e-9),
            "cascaded_time_s": _check(x["tau_s"], (r1 + r2) / C, 1e-16),
        },
    }


def comb_spacing(echo, fs):
    """Estimate resolved sideband spacing from one observed IQ vector alone."""
    if (
        echo.ndim != 1
        or echo.size < 5
        or not np.all(np.isfinite(echo))
        or not np.isfinite(fs)
        or fs <= 0
    ):
        raise ValueError("Expected one finite IQ vector and a positive sample rate")
    # Median tolerates missing harmonics. Padding interpolates peaks, not resolution.
    nfft = 32 * len(echo)
    spectrum = abs(np.fft.fftshift(np.fft.fft(echo * np.blackman(len(echo)), nfft)))
    peaks, _ = find_peaks(spectrum, height=0.01 * spectrum.max())
    if len(peaks) < 5:
        raise ValueError("Insufficient resolved lines")
    gaps = np.diff(peaks) * (fs / nfft)
    spacing = np.median(gaps)
    half_bin = fs / len(echo) / 2
    if np.mean(abs(gaps - spacing) <= half_bin) <= 0.5:
        raise ValueError("No dominant line spacing")
    # Fit peak frequency against the inferred harmonic number. No rotor data enter the fit.
    harmonics = np.cumsum(np.r_[0, np.rint(gaps / spacing)])
    frequencies = peaks * (fs / nfft)
    slope, intercept = np.polyfit(harmonics, frequencies, 1)
    if np.max(abs(frequencies - slope * harmonics - intercept)) > half_bin:
        raise ValueError("Peaks do not form a resolved frequency comb")
    return float(slope)


def _rotor(cfg, x):
    fs = cfg.radio.sample_rate_hz
    estimate = comb_spacing(x["echo"][0], fs)
    expected = cfg.uav.blades * cfg.uav.rotor_rpm / 60
    return {
        "pitch_deg": cfg.uav.pitch_deg,
        "rpm": cfg.uav.rotor_rpm,
        "estimated_hz": estimate,
        "predicted_hz": expected,
        "unpadded_bin_hz": fs / cfg.uav.samples,
        "checks": {"line_spacing_hz": _check(estimate, expected, 1.0)},
    }


def rotor_config(pitch, rpm):
    """Controlled line-of-sight case for the blade-spacing prediction in section IX-B."""
    cfg = dt.preset("uav")
    cfg.weather = dt.WeatherConfig()
    cfg.transmitters = cfg.transmitters[:1]
    cfg.transmitters[0].position_m = [0, 0, 30]
    cfg.uav.pitch_deg = pitch
    cfg.uav.rotor_rpm = rpm
    length = 10 * cfg.uav.samples / cfg.radio.sample_rate_hz
    cfg.uav.trajectory = dt.Trajectory(
        kind="bezier", points_m=[[500 + i * length / 3, 90, 50] for i in range(4)]
    )
    return dt.SimulationConfig.model_validate(cfg.model_dump())


def _cases(names):
    for name in names:
        if name == "rotor":
            for pitch, rpm in [(0, 1500), (30, 1500), (45, 1500), (30, 1350), (30, 1650)]:
                yield f"rotor-{pitch}-{rpm}", rotor_config(pitch, rpm), _rotor
        else:
            yield name, dt.preset(name), {"indoor": _indoor, "uav": _uav, "ris": _ris}[name]


def _run(folder, cfg, evaluate):
    preflight = dt.preflight(cfg, execution=True, device="cpu")
    receipt = dt.run(cfg, folder, device="cpu")
    pin = _sha(folder / "run_manifest.json")
    verified = dt.verify_run(folder, expected_sha256=pin)
    manifest = json.loads((folder / "run_manifest.json").read_bytes())
    if (
        verified["run_id"] != receipt["run_id"]
        or verified["integrity"] != "PASS"
        or verified["internal_consistency"] != "PASS"
        or verified["physical_validation"] != "unvalidated"
        or manifest["solver"]["backend"] != cfg.solver.backend
        or manifest["environment"]["device"] != "cpu"
    ):
        raise ValueError("Unexpected backend, verification status or run ID")
    with np.load(folder / "data/sample.npz", allow_pickle=False) as arrays:
        numeric = evaluate(cfg, arrays)
    return {
        "status": "PASS" if all(check["pass"] for check in numeric["checks"].values()) else "FAIL",
        "preflight": preflight,
        "manifest_sha256": pin,
        "run_id": receipt["run_id"],
        "source_sha256": manifest["environment"]["source_sha256"],
        **numeric,
    }


def compare_runs(before, after):
    """Compare verified local SDK bundles, including metadata, dtype and raw tensor bytes."""
    manifest = []
    for path in (before, after):
        pin = _sha(path / "run_manifest.json")
        check = dt.verify_run(path, expected_sha256=pin)
        if check["integrity"] != "PASS" or check["internal_consistency"] != "PASS":
            raise ValueError("Invalid SDK run")
        manifest.append(json.loads((path / "run_manifest.json").read_bytes()))
    left, right = manifest
    same_input = left["resolved_sha256"] == right["resolved_sha256"]
    same_metadata = json.loads((before / "metadata.json").read_bytes()) == json.loads(
        (after / "metadata.json").read_bytes()
    )
    with (
        np.load(before / "data/sample.npz", allow_pickle=False) as x,
        np.load(after / "data/sample.npz", allow_pickle=False) as y,
    ):
        changed = sorted(set(x.files) ^ set(y.files))
        count = len(set(x.files) | set(y.files))
        for key in sorted(set(x.files) & set(y.files)):
            a, b = x[key], y[key]
            if a.shape != b.shape or a.dtype != b.dtype or a.tobytes() != b.tobytes():
                changed.append(key)
    return {
        "run_ids": [m["run_id"] for m in manifest],
        "source_sha256": [m["environment"]["source_sha256"] for m in manifest],
        "same_configuration": same_input,
        "same_metadata": same_metadata,
        "arrays": count,
        "changed": changed,
        "pass": same_input and same_metadata and count > 0 and not changed,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=CASES)
    parser.add_argument(
        "--baseline",
        type=Path,
        help="Require exact agreement with each selected case in this SDK run directory",
    )
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=False)
    report = {
        "schema_id": "deeptelecom-science-checks-v1",
        "sdk": dt.__version__,
        "checker_sha256": _sha(Path(__file__)),
        "physical_validation": "unvalidated",
        "runs": {},
    }
    if "rotor" in args.cases:
        report["paper"] = {
            "source": "https://arxiv.org/html/2610.14545v1#S9.SS2",
            "scope": "Controlled test of the blade-pass frequency prediction B*f_rot",
            "given": "28 GHz, 10 m/s, two blades per rotor, 0.02 m nominal radius, 25 Hz nominal rotation",
            "derived": "Expected line spacing in Hz = blade count * RPM / 60",
            "assumed": "Straight cubic Bezier, free-space point scatterers, 20 kHz, 2048 samples, no noise",
            "unknown": "Original scene, trajectory, random draws and Fig. 6 sample IDs",
            "original_figure_reproduced": False,
            "main_result_reproduced": False,
        }
    for name, cfg, evaluate in _cases(dict.fromkeys(args.cases)):
        try:
            result = _run(args.out / name, cfg, evaluate)
            if args.baseline:
                result["baseline"] = compare_runs(args.baseline / name, args.out / name)
                if not result["baseline"]["pass"]:
                    result["status"] = "FAIL"
        except Exception as exc:
            # Keep independent cases runnable after a preflight or numerical failure.
            result = {"status": "FAIL", "error": f"{type(exc).__name__}: {exc}"}
        report["runs"][name] = result
        print(name, result["status"], result.get("error", ""))
    sources = {r.get("source_sha256") for r in report["runs"].values()}
    passed = len(sources) == 1 and all(run["status"] == "PASS" for run in report["runs"].values())
    if len(sources - {None}) > 1:
        report["error"] = "SDK sources changed between runs"
    report["selected_checks"] = "PASS" if passed else "FAIL"
    with (args.out / "science.json").open("x", encoding="utf8") as stream:
        json.dump(report, stream, allow_nan=False, indent=2)
        stream.write("\n")
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
