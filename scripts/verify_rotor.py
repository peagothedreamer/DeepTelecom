"""Test the periodicity prediction in DeepTelecom §IX-B with CPU Sionna RT.

python -m scripts.verify_rotor --out outputs/rotor

Each case runs an editable Studio graph. This checks one reported mechanism in
a controlled line-of-sight flight. It cannot reproduce the original Fig. 6 scene.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks

from deeptelecom.experiments import Project, Workspace, verify
from scripts.verify_science import comb_spacing

CASES = {
    "nominal": (30, 1500),
    "level": (0, 1500),
    "steep": (45, 1500),
    "slower": (30, 1350),
    "faster": (30, 1650),
}
SOURCE = Path(__file__).resolve().parents[1] / "examples/rotor_sionna.json"


def single_tip_rate(iq, fs):
    """Estimate return time from the first strong normalized complex autocorrelation peak."""
    if iq.ndim != 1 or len(iq) < 8 or not np.isfinite(iq).all() or not (0 < fs < np.inf):
        raise ValueError("expected one finite slow-time signal")
    corr = []
    for lag in range(1, len(iq) // 2 + 1):
        x, y = iq[:-lag], iq[lag:]
        scale = np.linalg.norm(x) * np.linalg.norm(y)
        corr.append(abs(np.vdot(x, y)) / scale if scale > 0 else 0.0)
    peaks, _ = find_peaks(corr, height=0.95)
    if len(peaks) != 1:
        raise ValueError("Expected one unambiguous return within half the record")
    lag = int(peaks[0]) + 1
    return dict(lag=lag, coherence=float(corr[lag - 1]), hz=fs / lag)


def _stft(iq, p):
    n, hop = p["window"], p["window"] - p["overlap"]
    frames = np.lib.stride_tricks.sliding_window_view(iq, n)[::hop]
    w = np.sin(np.pi * np.arange(n) / n) ** 2
    z = np.fft.fft(frames * w, n=p["nfft"], axis=-1) / w.sum()
    return np.fft.fftshift(z, axes=-1).T


def _error(a, b):
    if a.shape != b.shape or not np.all(np.isfinite(a)) or not np.linalg.norm(b):
        raise ValueError("invalid result or reference")
    return float(np.linalg.norm(a - b) / np.linalg.norm(b))


def rain_reference(distance_m, height_m, rate_mm_h):
    """ITU-R P.838-3, Table 5 at 28 GHz. Use the rounded table, independent of SDK fits."""
    horizontal_weight = 0.5 * (height_m / distance_m) ** 2  # V polarization, equations (4)-(5)
    kh = horizontal_weight * 0.2051
    kv = (1 - horizontal_weight) * 0.1964
    beta = (kh * 0.9679 + kv * 0.9277) / (kh + kv)
    return (kh + kv) * rate_mm_h**beta * distance_m / 1000


def inspect(folder, pin):
    checked = verify(folder, pin)
    record = json.loads((folder / "run.json").read_bytes())
    p = record["nodes"]["flight"]["params"]
    refs = record["outputs"]
    env = record["environment"]
    if (
        env["device"] != "cpu"
        or env["dependencies"]["sionna-rt"] != "2.2.1"
        or refs["flight"]["one_way"]["attrs"]["backend"] != "Sionna RT"
        or record["physicalValidation"] != "unvalidated"
        or record["cached"]
    ):
        raise ValueError("Unexpected backend, validation level or cached calculation")

    def tensor(node, port):
        ref = refs[node][port]["ref"]
        return np.load(folder / (ref.removeprefix("sha256:") + ".npy"), allow_pickle=False)

    h, xyz, w = (tensor("flight", k) for k in ("one_way", "xyz", "weight"))
    fs, fc = p["sample_rate_hz"], p["frequency_hz"]
    iq, tip = tensor("echo", "iq"), tensor("tip", "iq")
    # Neither estimator can see the rotation speed, pitch, target count or geometry.
    spacing = comb_spacing(iq, fs)
    isolated = single_tip_rate(tip, fs)
    expected = p["rotor_rpm"] / 60
    predicted = p["blades"] * expected
    # Independent free-space field with the continuous (pre-RT rounding) coordinates.
    d = np.linalg.norm(xyz - p["station_m"], axis=-1)
    rain = record["nodes"]["rain"]["params"]
    if (
        fc != 28e9
        or rain["gas_enabled"]
        or rain["fog_enabled"]
        or not rain["rain_rate_mm_h"]
        or rain["elevation_mode"] != "auto"
    ):
        raise ValueError(
            "The independent rain control requires vertical 28 GHz rays with automatic elevation"
        )
    loss = tensor("rain", "loss")
    expected_loss = rain_reference(d, xyz[:, :, 2] - p["station_m"][2], rain["rain_rate_mm_h"])
    wet_h = tensor("rain", "one_way")
    wet_iq, wet_tip = tensor("wet", "iq"), tensor("wet_tip", "iq")
    wet_spacing = comb_spacing(wet_iq, fs)
    wet_ratio = wet_tip / tip
    wavelength = 299_792_458.0 / fc
    gain = wavelength / (4 * np.pi * d) * np.exp(-2j * np.pi * d / wavelength)
    t = np.arange(p["samples"]) / fs
    body = np.array(p["trajectory"]["points_m"][0]) + t[:, None] * [10, 0, 0]
    radius = np.linalg.norm(xyz[:, 1:] - xyz[:, 0:1], axis=-1)
    field_ref = np.r_[p["body_weight"], np.full(24, p["blade_weight"] / 3)]
    if h.shape != (len(t), 25) or w.shape != (25,) or xyz.shape != (*h.shape, 3):
        raise ValueError("Expected body and 24 rotor points")
    # Check independently chosen thresholds against raw signal and full complex STFT.
    errors = {
        "flight_max_m": (float(np.max(abs(xyz[:, 0] - body))), 1e-9),
        "weights_max": (float(np.max(abs(w - field_ref))), 1e-12),
        "one_way_relative_l2": (_error(h, gain), 0.015),
        "one_way_max_phase_rad": (float(np.max(abs(np.angle(h / gain)))), 0.03),
        "echo_vs_friis_relative_l2": (_error(iq, (gain**2) @ w), 0.04),
        "echo_relative_l2": (_error(iq, (h**2) @ w), 1e-11),
        "tip_relative_l2": (_error(tip, h[:, 3] ** 2 * w[3]), 1e-11),
        "full_stft_relative_l2": (_error(tensor("echo", "stft"), _stft(iq, p)), 1e-11),
        "tip_stft_relative_l2": (_error(tensor("tip", "stft"), _stft(tip, p)), 1e-11),
        "tip_rate_hz": (abs(isolated["hz"] - expected), 0.5),
        "comb_spacing_hz": (abs(spacing - predicted), 1.0),
        "ratio": (abs(spacing / isolated["hz"] - p["blades"]), 0.05),
        "rain_vs_rounded_itu_table_db": (float(np.max(abs(loss - expected_loss))), 0.002),
        "rain_one_way_factor": (_error(wet_h, h * 10 ** (-loss / 20)), 1e-11),
        "rain_reciprocal_factor": (_error(wet_iq, (h**2 * 10 ** (-loss / 10)) @ w), 1e-11),
        "rain_tip_round_trip_db": (
            float(np.max(abs(20 * np.log10(abs(wet_ratio)) + 2 * loss[:, 3]))),
            1e-10,
        ),
        "rain_tip_phase_rad": (float(np.max(abs(np.angle(wet_ratio)))), 1e-11),
        "wet_spacing_hz": (abs(wet_spacing - predicted), 1.0),
    }
    return dict(
        verified=checked,
        environment=env,
        run_id=folder.name,
        receipt_sha256=pin,
        elapsed_s=record["elapsed"],
        pitch_deg=p["pitch_deg"],
        rpm=p["rotor_rpm"],
        one_way_links=h.size,
        frames=len(t),
        fs_hz=fs,
        maximum_rotor_extent_m=float(radius.max()),
        span_s=float(t[-1]),
        unpadded_bin_hz=fs / len(t),
        isolated_tip=isolated,
        signal_spacing_hz=spacing,
        predicted_hz=predicted,
        rain=dict(
            rate_mm_h=rain["rain_rate_mm_h"],
            wet_spacing_hz=wet_spacing,
            one_way_db=float(loss[:, 3].mean()),
            two_way_db=float(np.mean(-20 * np.log10(abs(wet_ratio)))),
        ),
        checks={name: dict(error=value, tolerance=tol) for name, (value, tol) in errors.items()},
        passed=all(value <= tol for value, tol in errors.values()),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=False)
    ws = Workspace(args.out)
    report = dict(
        scope="Independent periodicity check, controlled line-of-sight simulation",
        source="https://arxiv.org/html/2610.14545v1#S9.SS2",
        rain_reference="https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.838-3-200503-I!!PDF-E.pdf",
        source_project_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        checker_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        physical_validation="unvalidated",
        figure_6_reproduced=False,
        missing=[
            "original geometry and station IDs",
            "initial phase and jitter draws",
            "scatterer weights",
            "coherence measurement",
            "exact sample IDs",
        ],
        assumptions=[
            "Straight 10 m/s cubic Bezier. Empty LOS scene with fixed monostatic site.",
            "Identical synchronized rotor speeds and radii within each run. Sweep uses the nominal speed and both endpoints of the reported interval.",
            "Slow-time sampling 5120 Hz for 512 samples. Stable direct path over the observation window is assumed.",
            "No noise or calibrated RCS. The isolated tip is a branch of the moving flight.",
            "25 mm/h is a test assumption. Compare clear and rain-only fields on identical rays. The phase check applies per point, not to the sum of unequal paths.",
            "Full-record Blackman spectrum for spacing. Padding interpolates peaks without improving resolution. Short STFT is verified separately.",
        ],
        runs={},
    )
    for name in args.cases:
        pitch, rpm = CASES[name]
        project = Project.load(SOURCE.read_bytes())
        project.id = "rotor-" + name
        project.experiment().node("flight").params.update(pitch_deg=pitch, rotor_rpm=rpm)
        revision = ws.save(project, 0)
        print("Running", name, flush=True)
        result = ws.dispatch(dict(action="run", projectId=project.id, revision=revision))
        folder = ws.directory(project.id) / "runs" / result["runId"]
        entry = inspect(folder, result["sha256"])
        report["runs"][name] = entry
        with (args.out / (name + ".json")).open("x", encoding="utf8") as f:
            json.dump(entry, f, indent=2, allow_nan=False)
        print(name, entry["passed"], entry["signal_spacing_hz"], flush=True)
    report["full_sweep"] = set(report["runs"]) == set(CASES)
    report["passed"] = all(r["passed"] for r in report["runs"].values())
    with (args.out / "acceptance.json").open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
