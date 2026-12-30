"""Per-project, digest-authorized extensions over a closed numeric language."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import numpy as np
from pydantic import Field, create_model

from . import numerical
from .contracts import Definition, Params
from .project import Asset
from .radio.contracts import IQ, METRICS, SYMBOLS, metrics
from .storage import canonical, local, read, store

ORIGIN = "python-scalar-v1"
MAX_SAMPLES = 262144
INTERFACES = ("waveform", "symbols", "metric", "tensor")
MAX_RECORD = 96 << 10


def _worker(source, params=None, waveform=None):
    header = canonical(
        dict(action="inspect" if params is None else "process", source=source, params=params)
    )
    data = b"" if waveform is None else np.asarray(waveform, dtype="<c16").tobytes()
    if len(header) > 16000 or len(data) > MAX_SAMPLES * 16:
        raise ValueError("algorithm message exceeds limit")
    worker = Path(__file__).with_name("_algorithm_worker.py").resolve()
    with tempfile.TemporaryDirectory() as cwd:
        env = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR"}}
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(worker)],
                input=header + b"\n" + data,
                capture_output=True,
                cwd=cwd,
                env=env,
                timeout=8,
                close_fds=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise ValueError("algorithm exceeded 8 s") from None
    if proc.returncode == 3:
        raise ValueError("required algorithm resource isolation unavailable")
    if proc.returncode:
        raise ValueError("unsupported numeric expression or invalid arithmetic")
    if params is None:
        return json.loads(proc.stdout)
    if len(proc.stdout) != len(data):
        raise ValueError("invalid algorithm output")
    return np.frombuffer(proc.stdout, dtype="<c16")


def inspect_algorithm(file, *, interface="waveform", contract=None):
    path = Path(file)
    if path.suffix != ".py" or not path.is_file() or path.stat().st_size > numerical.MAX_SOURCE:
        raise ValueError("expected a local Python numeric file of at most 24 KiB")
    return inspect_source(path.read_bytes().decode("utf8"), interface, contract)


def inspect_source(source, interface, contract=None):
    if (
        interface not in INTERFACES
        or not isinstance(source, str)
        or len(source.encode()) > (numerical.MAX_SOURCE if interface == "tensor" else 4096)
        or any(unicodedata.category(ch).startswith("C") and ch not in "\n\t\r" for ch in source)
        or "\r" in source.replace("\r\n", "")
    ):
        raise ValueError("expected a bounded, readable numeric function and a supported interface")
    if interface == "tensor":
        info = numerical.inspect_source(source, contract)
        if len(canonical(info)) > MAX_RECORD:
            raise ValueError("tensor registration exceeds record limit")
        return info
    if contract is not None:
        raise ValueError("contract only allowed with the tensor interface")
    raw = (source if interface == "waveform" else interface + "\0" + source).encode()
    return dict(
        **_describe(source),
        sha256=hashlib.sha256(raw).hexdigest(),
        source=source,
        interface=interface,
    )


def register_algorithm(
    ws, pid, revision, file, *, authorize_sha256, interface="waveform", contract=None
):
    return _authorize(
        ws,
        pid,
        revision,
        inspect_algorithm(file, interface=interface, contract=contract),
        authorize_sha256,
    )


def _authorize(ws, pid, revision, info, authorize_sha256):
    if ws.web:
        raise ValueError("project extensions are local only")
    project, current = ws.load(pid)
    if current != revision:
        raise ValueError("stale project revision")
    if info["sha256"] != authorize_sha256:
        raise ValueError("authorize the exact source digest")
    origin = numerical.ORIGIN if info["interface"] == "tensor" else ORIGIN
    asset = Asset(id=info["id"], name=info["id"], origin=origin, sha256=info["sha256"], version="1")
    path = local(ws.directory(pid), "algorithms", asset.sha256 + ".json")
    store(path, info)
    project.algorithms = [a for a in project.algorithms if a.id != asset.id] + [asset]
    return dict(kind="project." + asset.id, sha256=asset.sha256, revision=ws.save(project, current))


def propose(ws, project, source, interface="waveform", contract=None):
    """Stage an inert, digest-bound proposal. Authorization is never an MCP action."""
    from .workspace import exclusive

    if ws.web:
        raise ValueError("project extensions are local only")
    info = inspect_source(source, interface, contract)
    folder = local(ws.directory(project.id), "proposals")
    with exclusive(folder):
        path = local(folder, info["sha256"] + ".json")
        if not path.exists() and sum(1 for _ in folder.glob("*.json")) >= 16:
            raise ValueError("review the 16 pending proposals before adding more")
        store(path, info)
    return dict(
        status="pending_local_review",
        kind="project." + info["id"],
        interface=interface,
        sha256=info["sha256"],
    )


def _load_proposal(folder, sha):
    if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha):
        raise ValueError("invalid proposal digest")
    path = local(folder, sha + ".json")
    if not path.is_file() or path.stat().st_size > MAX_RECORD:
        raise ValueError("unknown algorithm proposal")
    info = read(path)
    validated = inspect_source(info["source"], info["interface"], info.get("contract"))
    if canonical(validated) != canonical(info) or validated["sha256"] != sha:
        raise ValueError("proposal checksum mismatch")
    return path, validated


def proposals(ws, pid):
    folder = local(ws.directory(pid), "proposals")
    return [_load_proposal(folder, p.stem)[1] for p in sorted(folder.glob("*.json"))[:16]]


def review(ws, pid, revision, sha, *, approve):
    from .workspace import exclusive

    if ws.web or type(approve) is not bool or type(revision) is not int:
        raise ValueError("local algorithm review requires a project revision")
    folder = local(ws.directory(pid), "proposals")
    with exclusive(folder):
        path, info = _load_proposal(folder, sha)
        if ws.load(pid)[1] != revision:
            raise ValueError("stale project revision")
        if approve:
            _authorize(ws, pid, revision, info, sha)
        path.unlink()
    return ws.record(*ws.load(pid))


@lru_cache(maxsize=64)
def _describe(source):
    return _worker(source)


def definition(root, asset):
    path = local(root, "algorithms", asset.sha256 + ".json")
    if (
        not path.is_file()
        or path.stat().st_size > MAX_RECORD
        or asset.origin not in (ORIGIN, numerical.ORIGIN)
        or asset.version != "1"
        or asset.role != "observation"
    ):
        raise ValueError("algorithm unavailable or not authorized for this project")
    info = read(path)
    source = info["source"]
    interface = info.get("interface", "waveform")
    expected = inspect_source(source, interface, info.get("contract"))
    if "interface" not in info:
        expected.pop("interface")
    if (
        not isinstance(source, str)
        or (interface == "tensor") != (asset.origin == numerical.ORIGIN)
        or info["id"] != asset.id
        or expected["sha256"] != asset.sha256
        or canonical(info) != canonical(expected)
    ):
        raise ValueError("algorithm identity or source checksum mismatch")
    if interface == "tensor":
        return numerical.definition(expected, asset)
    params = create_model(
        "Algorithm_" + asset.id,
        __base__=Params,
        **{k: (float, Field(default=v, ge=-1e12, le=1e12)) for k, v in info["parameters"].items()},
    )

    key = "symbols" if interface == "symbols" else "waveform"
    port = SYMBOLS if interface == "symbols" else IQ

    def infer(p, x):
        src = x[key]
        if src.shape[0] > MAX_SAMPLES:
            raise ValueError("algorithm vector exceeds 262144 samples")
        if not src.shape[0]:
            raise ValueError("algorithm input must be nonempty")
        if interface == "metric":
            return {"metrics": metrics(("mean", "1"))}
        return {
            key: replace(
                src,
                dtype="complex128",
                role="observation",
                normalization="project algorithm, no automatic rescaling",
            )
        }

    def compute(p, x, ctx):
        ctx.check()
        values = _worker(source, p.model_dump(), x[key])
        if interface == "metric":
            if np.any(values.imag):
                raise ValueError("metric function must return real values")
            return {"metrics": np.asarray([np.mean(values.real)])}
        return {key: values}

    return Definition(
        "project." + asset.id,
        asset.name,
        "Project",
        params,
        {key: port},
        {"metrics": METRICS} if interface == "metric" else {key: port},
        infer,
        compute,
        implementation=asset.sha256,
        assumptions=(
            "Project interface "
            + interface
            + (". Arithmetic mean of real sample scores." if interface == "metric" else "."),
            "Scalar Python expression subset. No import, file, network or process instructions.",
            "Isolated interpreter. Standard library only, 8 second timeout, bounded input and output.",
            "128 MiB Windows process limit or 256 MiB POSIX address space. No untrusted Python execution.",
        ),
        workspace_bytes=lambda p, x, y: (32 << 20) + 6 * x[key].nbytes,
    )
