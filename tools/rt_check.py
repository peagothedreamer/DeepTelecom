"""Frozen analytical tolerances for real RT, usable without pytest."""

import argparse
import json
import time
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path

import numpy as np

from deeptelecom import load_config, validate
from deeptelecom.channels import C, SionnaBackend, response
from deeptelecom.scenes import asset_record


def run(device="cpu"):
    records = {}
    for name in ("indoor", "blocked", "reflector", "city", "outdoor"):
        start = time.perf_counter()
        c = load_config(files("deeptelecom").joinpath("presets", name + ".yaml"))
        c.solver.device = device
        validate(c, execution=True)
        scene = asset_record(c.scene)
        raw = SionnaBackend().solve(c)
        from mitsuba import variant

        result = response(c, raw)
        mask = raw["valid"]
        delays = raw["tau_s"][mask] * 1e9
        gain = result["path_gain_db"]
        records[name] = dict(
            scene=scene["geometry"],
            device=variant(),
            seconds=time.perf_counter() - start,
            count=int(mask.sum()),
            tau_ns=delays.tolist(),
            gain_db=gain[np.isfinite(gain)].tolist(),
        )
        if name == "indoor":
            np.testing.assert_allclose(delays, [33.3564], rtol=0, atol=0.01)
            np.testing.assert_allclose(gain, -63.3291, rtol=0, atol=0.01)
        if name == "blocked":
            assert not mask.any() and np.all(np.isneginf(gain)) and not np.any(result["cfr"])
        if name == "reflector":
            length = np.hypot(10, 3)
            idx = delays.argmax()
            np.testing.assert_allclose(
                sorted(delays), np.array([10, length]) * 1e9 / C, rtol=0, atol=0.01
            )
            e = 4 - 1j * 0.5 / (2 * np.pi * 3.5e9 * 8.8541878128e-12)
            z = np.sqrt(e - (10 / length) ** 2)
            gamma = (3 / length - z) / (3 / length + z)
            expected = 20 * np.log10(abs(gamma) * C / (4 * np.pi * 3.5e9 * length))
            measured = 20 * np.log10(abs(result["cir"].ravel()[idx]))
            records[name].update(fresnel_db=expected, measured_db=measured)
            np.testing.assert_allclose(measured, expected, rtol=0, atol=0.01)
        if name == "city":
            assert mask.any(axis=-1).all()
    return dict(
        versions={k: version(k) for k in ["sionna-rt", "mitsuba", "drjit", "numpy"]}, runs=records
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", choices=["cpu", "gpu"], default="cpu")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    text = json.dumps(run(args.device), indent=2, allow_nan=False)
    print(text)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf8")
