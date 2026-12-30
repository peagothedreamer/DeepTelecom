from __future__ import annotations

import math
import os
from datetime import datetime

from .cache import compatible, environment, key_digest
from .catalog import CATALOG, ID
from .job import digest, read_json


def run_state(path):
    item = read_json(path / "state.json")
    if (
        not isinstance(item, dict)
        or item.get("id") != path.name
        or item.get("module") not in ("scene", "native", *CATALOG)
        or item.get("status") not in ("queued", "running", "done", "failed", "cancelled")
        or any(
            not isinstance(item.get(k), str) or not item[k] for k in ("created", "name", "stage")
        )
        or any(type(item.get(k)) not in (int, float) for k in ("elapsed", "progress"))
        or not 0 <= item["progress"] <= 1
        or not 0 <= item["elapsed"] < math.inf
        or not isinstance(item.get("error", ""), str)
    ):
        raise ValueError("Invalid run state")
    datetime.fromisoformat(item["created"])
    return item


def verified_manifest(path):
    file = path / "manifest.json"
    item = run_state(path)
    if item["status"] != "done" or item.get("manifestSha256") != digest(file):
        raise ValueError("Run manifest digest does not match the recorded receipt")
    manifest = read_json(file)
    if (
        not isinstance(manifest, dict)
        or manifest.get("id") != path.name
        or manifest.get("module") != item["module"]
        or not isinstance(manifest.get("source"), dict)
        or not isinstance(manifest.get("files"), dict)
    ):
        raise ValueError("Run manifest does not match this experiment")
    return manifest


def verified_run(path, *, match=None, runtime=None, device=None, verify_all=False, versions=None):
    """Check the receipt and its required files before restoring a preview or replaying."""
    if versions is not None:
        versions.update(_versions(path, ("state.json", "manifest.json")))
    manifest = verified_manifest(path)
    if versions is not None:
        versions.update(_versions(path, manifest["files"]))
    request = read_json(_verified_file(path, "request.json", manifest))
    if not isinstance(request, dict) or request.get("module") != manifest["module"]:
        raise ValueError("Run request does not match the experiment")
    if manifest.get("cacheSchema") and manifest.get("requestKey") != key_digest(request):
        raise ValueError("Run request key mismatch")
    if match is not None:
        if request != match or manifest.get("requestKey") != key_digest(match):
            raise ValueError("Different preview inputs")
        if device is None:
            device = "cpu"
            if match["params"].get("simulation", {}).get("device") == "gpu":
                from .device_gate import require_gpu

                device = require_gpu()["identity"]
        if not compatible(manifest, runtime or environment(), device):
            raise ValueError("Different runtime, source code or device")
    required = {"result.json", "checks.json", "log.txt"}
    if "scene" in request:
        required.update({"linked-channel.json", "scene-channel.npz", "scene-context.json"})
    elif request["module"] == "city":
        required.update({"scene.json", "station-layout.json"})
    if match is not None or verify_all:
        required.update(manifest["files"])
    required.discard("request.json")  # Already verified above.
    for name in required:
        _verified_file(path, name, manifest)
    return request, manifest


def _verified_file(path, name, manifest):
    info = manifest["files"].get(name)
    if info is None:
        raise FileNotFoundError()
    f = safe_file(path, name)
    if f.stat().st_size != info["bytes"] or digest(f) != info["sha256"]:
        raise ValueError(f"File integrity check failed: {name}")
    return f


def safe_file(folder, name):
    if not name or "\\" in name or ":" in name:
        raise FileNotFoundError()
    file = (folder / name).resolve(strict=True)
    if not file.is_relative_to(folder.resolve()) or not file.is_file():
        raise FileNotFoundError()
    return file


def _version(file):
    stat = file.stat()
    changed = stat.st_ctime_ns
    if os.name == "nt":
        # Windows st_ctime is creation time. Use FILE_BASIC_INFO.ChangeTime
        # to catch writes that preserve length and restore LastWriteTime.
        import ctypes
        import msvcrt

        basic = (ctypes.c_longlong * 5)()
        with file.open("rb") as stream:
            handle = ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
            if not ctypes.windll.kernel32.GetFileInformationByHandleEx(
                handle, 0, ctypes.byref(basic), ctypes.sizeof(basic)
            ):
                raise ctypes.WinError()
        changed = basic[3]
    return file, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, changed


def _versions(path, names):
    return {name: _version(safe_file(path, name)) for name in names}


class RunSources:
    """One job's candidate list and verified public files. Private layers are checked per read."""

    def __init__(self, current):
        self.paths = sorted(
            (p for p in current.parent.iterdir() if p != current and ID.fullmatch(p.name)),
            reverse=True,
        )
        self.checked = {}

    def verify(self, path):
        if path not in self.checked:
            versions = {}
            _, manifest = verified_run(path, verify_all=True, versions=versions)
            self.checked[path] = manifest, digest(path / "manifest.json"), versions
        manifest, receipt, versions = self.checked[path]
        if _versions(path, versions) != versions:
            raise ValueError("Cache source changed during this job")
        return manifest, receipt
