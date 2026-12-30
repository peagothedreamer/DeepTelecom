"""Approved LTE template only. No MATLAB source text or paths come from a project."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params
from .contracts import IQ, METRICS, SYMBOLS, metrics, spec
from .lte_symbols import _RATE, allocation, extract_raw, load_plan

REFERENCE = replace(SYMBOLS, role="evaluation_label")
TEMPLATE = "LTE A3-2"


class LTE(Params):
    samples: int = Field(
        2048, ge=138, le=19200, description="Prefix length within a 10 ms A3-2 frame"
    )
    fc: float = Field(3.5e9, ge=1.0e9, le=100.0e9, description="Assigned centre frequency (Hz)")


def _program():
    script = Path(__file__).with_name("lte_pair.ps1")
    if not script.with_suffix(".m").is_file():
        raise FileNotFoundError("The packaged LTE template is missing")
    override = os.environ.get("DEEPTELECOM_MATLAB")
    if os.name == "nt" and not override:
        import winreg

        app = os.environ.get("DEEPTELECOM_MATLAB_COM") or "Matlab.Application.Single"
        if not re.fullmatch(r"Matlab\.Application\.Single(?:\.\d+\.\d+)?", app):
            raise ValueError("A dedicated MATLAB COM instance is required")
        if not script.is_file() or not shutil.which("powershell.exe"):
            raise FileNotFoundError("Windows PowerShell and the packaged LTE launcher are required")
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, app + r"\CLSID"):
                pass
        except OSError as exc:
            raise RuntimeError("Register MATLAB COM or configure DEEPTELECOM_MATLAB") from exc
        return script, None
    exe = shutil.which(override or "matlab")
    if not exe:
        raise FileNotFoundError("MATLAB + LTE Toolbox required. Configure DEEPTELECOM_MATLAB.")
    return script, exe


def _probe():
    _, exe = _program()
    located = exe or shutil.which("matlab")
    if located:
        toolbox = Path(located).resolve().parent.parent / "toolbox"
        if toolbox.is_dir() and not (toolbox / "lte").is_dir():
            raise RuntimeError("MATLAB LTE Toolbox is missing; no substitute waveform is used")


def _command(argv, *, cwd, timeout):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().endswith(("_API_KEY", "_TOKEN", "_SECRET"))
    }
    try:
        result = subprocess.run(
            [str(v) for v in argv],
            check=False,
            timeout=timeout,
            cwd=cwd,
            env=env,
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("Dedicated MATLAB template timed out") from exc
    if result.returncode:
        raise RuntimeError(
            "MATLAB LTE Toolbox failed to generate A3-2. Check the local license and installation."
        )


def generate_pair(folder: Path, seed: int, *, command=_command):
    """Legacy workflow and graph both invoke the same checked, dedicated template."""
    if type(seed) is not int or not 0 <= seed <= 2**31 - 3:
        raise ValueError("Invalid LTE waveform seed")
    script, exe = _program()
    dest = folder.resolve()
    if dest.exists() or any(c in str(dest) for c in "\r\n"):
        raise ValueError("Use a fresh LTE output directory")
    if exe is None:
        argv = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-File",
            script,
            "-Destination",
            dest,
            "-Seed",
            seed,
        ]
    else:
        target = dest.as_posix().replace("'", "''")
        argv = [exe, "-batch", f"lte_pair('{target}', {seed})"]
    command(argv, cwd=script.parent, timeout=240)
    pair = [dest / f"uplink{k}.mat" for k in (1, 2)]
    if any(not path.is_file() or not path.stat().st_size for path in pair):
        raise ValueError("MATLAB must produce two nonempty A3-2 MAT files")
    return pair


def _pair_specs(p, x):
    _, n = allocation(p.samples)
    specs = {}
    for i in (1, 2):
        specs[f"waveform{i}"] = spec(
            IQ,
            (p.samples,),
            fs=float(_RATE),
            fc=p.fc,
            normalization="raw LTE Toolbox complex envelope",
            attrs={"template": TEMPLATE, "version": 1, "stream": i, "bandwidth_hz": 1.4e6},
        )
        specs[f"reference{i}"] = spec(
            REFERENCE,
            (n,),
            fs=float(_RATE),
            fc=p.fc,
            normalization="unit QPSK energy",
            attrs={"template": TEMPLATE, "stream": i},
        )
    specs["metrics"] = metrics(
        ("template_seed", "1"),
        ("matlab_major", "1"),
        ("matlab_minor", "1"),
        ("lte_major", "1"),
        ("lte_minor", "1"),
        ("rms1", "1"),
        ("rms2", "1"),
    )
    return specs


def _version(v):
    match = re.match(r"^(\d+)\.(\d+)", str(v))
    if not match:
        raise ValueError("Missing MATLAB or LTE version")
    return tuple(map(int, match.groups()))


def _pair(p, x, ctx):
    from scipy.io import loadmat

    from ...signal_channel.waveforms import load_waveform

    seed = int(ctx.seed % (2**31 - 2))
    output = {}
    rms = []
    versions = []
    ctx.check()
    with tempfile.TemporaryDirectory(prefix="dt-lte-") as folder:
        pair = generate_pair(Path(folder) / "signals", seed)
        ctx.check()
        for i, path in enumerate(pair, 1):
            plan = load_plan(path, required=True)
            wave = load_waveform(
                path, key="y", sample_rate_hz=float(_RATE), center_frequency_hz=p.fc
            )
            z = wave.as_1d()[: p.samples].astype(complex)
            ref = plan.reference(p.samples)
            if not np.allclose(extract_raw(z), ref, rtol=0, atol=1.0e-6):
                raise ValueError("Transmitter grid and MAT waveform disagree after IQ conversion")
            m = loadmat(path, variable_names=["matlabVersion", "lteVersion"], simplify_cells=True)
            versions.append((*_version(m.get("matlabVersion")), *_version(m.get("lteVersion"))))
            rms.append(float(np.sqrt(np.mean(abs(z) ** 2))))
            output[f"waveform{i}"] = z
            output[f"reference{i}"] = ref.astype(complex)
    if versions[0] != versions[1] or np.array_equal(output["waveform1"], output["waveform2"]):
        raise ValueError("Expected independent LTE uplinks from the same toolbox")
    output["metrics"] = np.array([seed, *versions[0], *rms], dtype=float)
    return output


def _pusch_spec(p, x):
    src = x["waveform"]
    if src.fs != _RATE or src.attrs.get("template") != TEMPLATE:
        raise ValueError("Requires aligned A3-2 IQ at 1.92 MHz")
    _, n = allocation(src.shape[0])
    return {
        "symbols": spec(
            SYMBOLS,
            (n,),
            source=src,
            normalization="PUSCH symbols",
            attrs={"template": TEMPLATE, "modulation": "QPSK"},
        )
    }


def definitions():
    return [
        Definition(
            "matlab.lte",
            "MATLAB LTE A3-2 pair",
            "Transmitter",
            LTE,
            {},
            {
                "waveform1": IQ,
                "waveform2": IQ,
                "reference1": REFERENCE,
                "reference2": REFERENCE,
                "metrics": METRICS,
            },
            _pair_specs,
            _pair,
            purpose="source",
            probe=_probe,
            preflight=lambda p: _probe(),
            cacheable=False,
            dependencies=("numpy", "scipy"),
            assumptions=(
                "Local MATLAB and licensed LTE Toolbox required. Dedicated instance. One 10 ms uplink per source. Raw MAT IQ converted via complex64; no gain fit. Native MATLAB memory is separate from tensor workspace.",
            ),
        ),
        Definition(
            "lte.pusch",
            "Extract LTE PUSCH",
            "Receiver",
            Params,
            {"waveform": IQ},
            {"symbols": SYMBOLS},
            _pusch_spec,
            lambda p, x, c: {"symbols": extract_raw(x["waveform"])},
            purpose="estimator",
            assumptions=(
                "Aligned raw A3-2 IQ. Complete data columns only. No channel fit, transport-block decoding or transmitter labels.",
            ),
        ),
    ]
