"""Immutable local arrays with small, self-describing references."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import numpy as np

from ..serialization import parse_json
from .contracts import Spec


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def uid():
    return uuid4().hex


def canonical(data):
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def local(root: Path, *names: str) -> Path:
    root = Path(os.path.abspath(root))
    path = root.joinpath(*names)
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError("expected a regular local path")
    return path


def store(path: Path, data):
    raw = canonical(data)
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(raw)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read(path):
    return parse_json(path.read_bytes())


def checked_id(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{32}", value):
        raise ValueError("invalid run id")
    return value


def array_path(folder, ref):
    if not re.fullmatch("sha256:[a-f0-9]{64}", ref):
        raise ValueError("invalid tensor reference")
    return local(folder, ref[7:] + ".npy")


def read_array(folder, item, *, verify=True, materialize=False):
    path = array_path(folder, item["ref"])
    if verify and checksum(path) != item["ref"][7:]:
        raise ValueError("tensor checksum mismatch")
    x = np.load(path, mmap_mode=None if sys.platform == "emscripten" else "r", allow_pickle=False)
    try:
        if (
            not isinstance(x, np.ndarray)
            or x.shape != tuple(item["shape"])
            or x.dtype != np.dtype(item["dtype"])
        ):
            raise ValueError("tensor header differs from output contract")
        if materialize and isinstance(x, np.memmap):
            if x.offset + x.nbytes != path.stat().st_size:
                raise ValueError("trailing bytes after array payload")
            # Avoid retaining the Windows file mapping in a rejected transfer traceback.
            x = np.array(x)
        x.setflags(write=False)
        return x
    finally:
        del x


def stats(x):
    if not x.size:
        return {}
    a = x.reshape(-1)
    low, high, total = float("inf"), -float("inf"), 0.0
    for i in range(0, a.size, 65536):
        v = a[i : i + 65536]
        if np.iscomplexobj(v):
            v = np.abs(v)
        if not np.isfinite(v).all():
            raise ValueError("non-finite tensor output")
        low = min(low, float(np.min(v)))
        high = max(high, float(np.max(v)))
        total += float(np.sum(v, dtype=np.float64))
    return {
        "min": low,
        "max": high,
        "mean": total / a.size,
        "quantity": "magnitude" if np.iscomplexobj(x) else "value",
    }


def save_array(folder: Path, x: np.ndarray, spec: Spec):
    if not isinstance(x, np.ndarray) or x.shape != spec.shape or x.dtype != np.dtype(spec.dtype):
        raise ValueError(
            f"kernel returned incompatible value, expected {spec.shape} {spec.dtype}, got {getattr(x, 'shape', None)} {getattr(x, 'dtype', None)}"
        )
    summary = stats(x)
    tmp = local(folder, uid() + ".npy")
    np.save(tmp, x, allow_pickle=False)
    return finish_array(folder, tmp, spec, summary)


def finish_array(folder, tmp, spec, summary):
    ref = "sha256:" + checksum(tmp)
    target = array_path(folder, ref)
    if target.exists():
        tmp.unlink()
    else:
        tmp.rename(target)
    return json.loads(
        canonical(dict(ref=ref, stats=summary, bytes=target.stat().st_size, **spec.metadata()))
    )


def complete(folder, manifest):
    store(local(folder, "run.json"), manifest)
    store(local(folder, "receipt.json"), {"sha256": digest(manifest), "runId": manifest["runId"]})


def manifest_at(folder: Path, expected_sha256=None):
    receipt = read(local(folder, "receipt.json"))
    data = read(local(folder, "run.json"))
    actual = digest(data)
    if receipt.get("sha256") != actual or (expected_sha256 and expected_sha256 != actual):
        raise ValueError("run checksum mismatch")
    if data["runId"] != receipt["runId"] or data["runId"] != folder.name:
        raise ValueError("run identity mismatch")
    return data


def verify(folder: Path, expected_sha256=None):
    folder = Path(folder).absolute()
    m = manifest_at(folder, expected_sha256)
    count = 0
    for ports in m["outputs"].values():
        for record in ports.values():
            read_array(folder, record)
            count += 1
    if m["status"] != "completed":
        raise ValueError("run did not complete")
    bundle = local(folder, "manifest.json")
    if bundle.exists():
        archive = read(bundle)
        expected = {
            "run.json",
            "receipt.json",
            "project.json",
            "report.json",
            "events.json",
            "plots.svg",
        }
        expected.update(
            array_path(folder, i["ref"]).name
            for group in m["outputs"].values()
            for i in group.values()
        )
        if (
            archive.get("runId") != m["runId"]
            or archive.get("version") != 1
            or set(archive.get("files", {})) != expected
        ):
            raise ValueError("invalid export manifest")
        for name in expected:
            if checksum(local(folder, name)) != archive["files"][name]:
                raise ValueError("export checksum mismatch")
        project = m["project"] or dict(id=m["projectId"], experiments=[m["config"]])
        if digest(read(local(folder, "project.json"))) != digest(project):
            raise ValueError("project differs from the execution record")
    return dict(
        runId=m["runId"],
        sha256=digest(m),
        integrity="PASS",
        arrays=count,
        physicalValidation="unvalidated",
    )


def spectrum(folder: Path, output: str, *, offset=0, limit=1024):
    """Windowed, two-sided power per bin referenced to unit mean square amplitude."""
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 16 <= limit <= 4096:
        raise ValueError("spectrum requires nonnegative offset and a 16..4096 sample window")
    if not isinstance(output, str) or output.count(".") != 1:
        raise ValueError("expected node.port")
    node, port = output.split(".")
    folder = Path(folder).absolute()
    m = manifest_at(folder)
    item = m["outputs"].get(node, {}).get(port)
    if m["status"] != "completed" or not item or item["role"] not in ("observation", "prediction"):
        raise ValueError("spectrum requires an available observation or prediction")
    if item["kind"] != "Waveform" or len(item["shape"]) != 1 or not item["fs"]:
        raise ValueError("spectrum requires a sampled one-dimensional waveform")
    x = read_array(folder, item)[offset : offset + limit]
    n = len(x)
    if n < 16:
        raise ValueError("spectrum requires at least 16 remaining samples")
    w = np.hanning(n)
    y = np.fft.fftshift(np.fft.fft(x * w))
    power = np.square(np.abs(y)) / (n * np.dot(w, w))
    if not np.isfinite(power).all():
        raise ValueError("power outside display range")
    return dict(
        frequencyHz=np.fft.fftshift(np.fft.fftfreq(n, 1 / item["fs"])).tolist(),
        powerDb=(10 * np.log10(np.maximum(power, 1e-30))).tolist(),
        offset=offset,
        limit=n,
        sampleRateHz=item["fs"],
        window="hann",
        normalization="Power per bin (dB re 1), sum = Hann-weighted mean square, floor -300 dB",
    )


def query(folder: Path, node: str, port: str, *, offset=0, limit=64):
    if type(limit) is not int or not 1 <= limit <= 256 or type(offset) is not int or offset < 0:
        raise ValueError("offset must be nonnegative and limit must be 1..256")
    folder = Path(folder).absolute()
    m = manifest_at(folder)
    if m["status"] != "completed":
        raise ValueError("not a completed experiment")
    item = m["outputs"].get(node, {}).get(port)
    if not item:
        raise ValueError("unknown run output")
    x = read_array(folder, item)
    if offset > x.size:
        raise ValueError("offset past end of tensor")
    value = x.reshape(-1)[offset : offset + limit]
    values = (
        np.stack((value.real, value.imag), axis=-1).tolist()
        if np.iscomplexobj(value)
        else value.tolist()
    )
    return {
        "values": values,
        "offset": offset,
        "total": x.size,
        "shape": list(x.shape),
        "ref": item["ref"],
        "encoding": "real_imag" if np.iscomplexobj(value) else "real",
    }
