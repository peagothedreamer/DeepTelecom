"""Local CUDA readiness is an execution check, never a statement of numerical equivalence."""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version

from deeptelecom.channels import CUDA_CONTROL_FLOW, CUDA_VARIANT

from .environment import child_environment
from .job import ROOT, configure_cpu, public_message

_LOCK = threading.Lock()
_GOOD = {}
_TAG = "STUDIO_GPU_CHECK "
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _hardware():
    executable = shutil.which("nvidia-smi")
    if executable is None:
        raise RuntimeError("No local NVIDIA driver utility (nvidia-smi).")
    rows = subprocess.run(
        [executable, "--query-gpu=index,name,driver_version,uuid", "--format=csv,noheader,nounits"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
        env=child_environment(),
        creationflags=_FLAGS,
    )
    entries = [
        r for r in csv.reader(rows.stdout.splitlines(), skipinitialspace=True) if len(r) == 4
    ]
    visible = os.environ.get("CUDA_VISIBLE_DEVICES", "0").split(",")[0].strip()
    if visible in ("", "-1"):
        raise RuntimeError("CUDA_VISIBLE_DEVICES does not expose a GPU to this process.")
    selected = [
        r
        for r in entries
        if r[0] == visible or (visible.startswith("GPU-") and r[3].startswith(visible))
    ]
    if len(selected) != 1:
        raise RuntimeError("No unique local CUDA adapter matches the active device selection.")
    index, name, driver, uuid = selected[0]
    packages = {key: version(key) for key in ("sionna-rt", "drjit", "mitsuba")}
    signature = [
        CUDA_CONTROL_FLOW,
        index,
        uuid,
        name,
        driver,
        packages,
        os.environ.get("CUDA_VISIBLE_DEVICES"),
        os.environ.get("CUDA_DEVICE_ORDER"),
    ]
    return dict(
        name=name,
        driver=driver,
        variant=CUDA_VARIANT,
        controlFlow=CUDA_CONTROL_FLOW,
        identity=sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest(),
    )


def _run_test():
    """Exercise an actual small LOS + reflection solve in an expendable CUDA process."""
    configure_cpu()
    import numpy as np

    import deeptelecom as dt
    from deeptelecom.channels import response

    from .solver_adapter import solve

    cfg = dt.load_config(ROOT / "configs/reflector.yaml")
    cfg.solver.device = "gpu"
    cfg.solver.samples = 4096
    cfg.solver.max_depth = 2
    cfg.propagation.specular = True
    cfg.solver.deterministic = True
    report = dt.preflight(cfg, device="gpu", execution=True)
    if report["backend"] != "sionna":
        raise RuntimeError("GPU check requires Sionna RT")
    raw, _ = solve(cfg, None, resident_key=None, verified=False)
    data = response(cfg, raw)
    import drjit as dr
    import mitsuba as mi

    valid = raw["valid"]
    reflected = valid & (raw["interactions"] != 0).any(axis=0)
    if mi.variant() != CUDA_VARIANT or dr.backend_v(mi.Float) != dr.JitBackend.CUDA:
        raise RuntimeError("The active solver is not the requested CUDA variant.")
    if (
        not reflected.any()
        or not np.isfinite(data["cir"]).all()
        or not np.isfinite(data["cfr"]).all()
    ):
        raise RuntimeError("CUDA reflector check did not return a finite reflected channel.")
    print(
        _TAG
        + json.dumps(
            {
                "testedPaths": int(valid.sum()),
                "testedReflections": int(reflected.sum()),
                "depth": cfg.solver.max_depth,
                "controlFlow": CUDA_CONTROL_FLOW,
                "variant": mi.variant(),
                "samples": cfg.solver.samples,
            }
        ),
        flush=True,
    )


@contextmanager
def _gate(check):
    while not _LOCK.acquire(timeout=0.2):
        if check:
            check()
    try:
        if check:
            check()
        yield
    finally:
        _LOCK.release()


def _isolated_test(check=None):
    cmd = [sys.executable, "-B", "-m", "studio.backend.device_gate", "--check"]
    opts = dict(
        cwd=ROOT,
        text=True,
        encoding="utf8",
        errors="replace",
        env=dict(child_environment(), PYTHONUTF8="1"),
        creationflags=_FLAGS,
    )
    if check is None:
        p = subprocess.run(cmd, capture_output=True, timeout=135, **opts)
    else:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **opts) as proc:
            deadline = time.monotonic() + 135
            try:
                while True:
                    check()
                    try:
                        out, err = proc.communicate(timeout=0.2)
                        p = subprocess.CompletedProcess(cmd, proc.returncode, out, err)
                        break
                    except subprocess.TimeoutExpired:
                        if time.monotonic() >= deadline:
                            raise subprocess.TimeoutExpired(cmd, 135) from None
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate()
    entries = [line[len(_TAG) :] for line in p.stdout.splitlines() if line.startswith(_TAG)]
    if p.returncode or len(entries) != 1:
        why = (p.stderr or p.stdout).strip().splitlines()
        cause = next((line for line in why if "PTX intrinsic " in line), None)
        message = public_message(cause or why[-1])[:300] if why else "No successful CUDA receipt."
        raise RuntimeError(f"CUDA preflight exited {p.returncode}. {message}")
    result = json.loads(entries[0])
    if (
        result.get("variant") != CUDA_VARIANT
        or result.get("testedPaths", 0) < 1
        or result.get("testedReflections", 0) < 1
        or result.get("depth") != 2
        or result.get("controlFlow") != CUDA_CONTROL_FLOW
    ):
        raise RuntimeError("Invalid physical GPU preflight result.")
    return result


def probe(*, refresh=False, check=None):
    """Return only public model and driver information. Never change devices on error."""
    with _gate(check):
        hardware = {}
        try:
            hardware = _hardware()
            key = hardware["identity"]
            entry = _GOOD.get(key)
            if refresh or not entry or time.monotonic() - entry[0] > 600:
                _GOOD.pop(key, None)
                outcome = _isolated_test(check) if check else _isolated_test()
                if hardware != _hardware():
                    raise RuntimeError("Local GPU changed during preflight.")
                if check:
                    check()
                _GOOD.clear()
                _GOOD[key] = (time.monotonic(), outcome)
            return {
                **hardware,
                **_GOOD[key][1],
                "available": True,
                "equivalent": False,
                "reason": "",
            }
        except (OSError, ValueError, RuntimeError, ImportError, subprocess.SubprocessError) as exc:
            _GOOD.clear()
            return {
                **hardware,
                "available": False,
                "equivalent": False,
                "reason": public_message(exc)[:400],
            }


def require_gpu(*, check=None):
    result = probe(check=check)
    if not result["available"]:
        raise RuntimeError("GPU unavailable. " + result["reason"])
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        _run_test()
    elif sys.argv[1:] == ["--probe"]:
        outcome = probe(refresh=True)
        print(json.dumps(outcome, ensure_ascii=False, indent=2))
        sys.exit(0 if outcome["available"] else 1)
    else:
        raise SystemExit("Choose --probe to test the local GPU.")
