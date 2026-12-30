"""Small JSON boundary for the in-tab Python worker. No HTTP or local file access."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

import deeptelecom as dt

from .backend.cache import key_digest
from .backend.catalog import ID, catalog, job_path, submission
from .backend.job import digest, new_job, put_json, read_json
from .backend.lineage import differences
from .backend.modules import available
from .backend.worker import execute

MODULES = available(shared=False, browser=True)


def experiment(payload):
    """Same graph runner in the page's temporary filesystem, with a closed node set."""
    if sys.platform != "emscripten":
        raise RuntimeError("Expected the browser filesystem")
    from deeptelecom.experiments.workspace import Workspace

    workspace = Workspace(Path("graph-projects"), web=True)
    try:
        return json.dumps(workspace.dispatch(json.loads(payload)), allow_nan=False)
    except (ValueError, TimeoutError) as exc:
        return json.dumps({"error": str(exc)[:512]})


def experiment_archive(payload):
    """Return a verified, bounded ZIP from this tab only. No file path is accepted."""
    if sys.platform != "emscripten":
        raise RuntimeError("Expected the browser filesystem")
    from deeptelecom.experiments.report import export
    from deeptelecom.experiments.storage import checked_id, local
    from deeptelecom.experiments.workspace import Workspace

    args = json.loads(payload)
    if not isinstance(args, dict) or set(args) != {"projectId", "runId"}:
        raise ValueError("expected projectId and runId")
    root = Workspace(Path("graph-projects"), web=True).directory(args["projectId"])
    folder = local(root, "runs", checked_id(args["runId"]))
    result = export(folder)
    target = local(root, "exports", result["filename"])
    try:
        if result["bytes"] > 40 << 20:
            raise ValueError("download the project and generate locally")
        return target.read_bytes()
    finally:
        target.unlink(missing_ok=True)


def maps_info():
    from .backend.maps import list_maps

    return json.dumps(list_maps())


def import_map():
    from .backend.geography import register_city

    if sys.platform != "emscripten":
        raise RuntimeError("Expected the browser filesystem")
    path = Path("bridge.zip")
    try:
        return json.dumps(register_city(path.read_bytes(), allow_single=True))
    finally:
        path.unlink(missing_ok=True)


def prepare_map(payload):
    from .backend import maps

    if sys.platform != "emscripten":
        raise RuntimeError("Expected the browser filesystem")
    args = json.loads(payload)
    asset = maps.prepare_map(args["source"], args["material"])
    for i, layer in enumerate(asset["meshes"]):
        key = layer["url"].split("/")[3]
        layer["url"] = str(maps.mesh_path(key, i))
    return json.dumps(asset)


def status():
    return json.dumps(
        dict(
            analytic=True,
            sdkVersion=dt.__version__,
            device="WebAssembly",
            sionna=False,
            sionnaVersion="—",
            sionnaReason="",
            workflows=catalog(browser=True),
            sceneWorkflows=catalog(shared=True, browser=True),
        )
    )


def _lineage(source: str, child: dict):
    """Recheck the worker-owned ZIP slices. Neither request can supply its own diff."""
    proof = json.loads(source)
    names = {"id", "pin", "manifest.json", "request.json", "checks.json"}
    if (
        not isinstance(proof, dict)
        or set(proof) != names
        or not all(isinstance(v, str) for v in proof.values())
    ):
        raise ValueError("Invalid browser parent evidence")
    manifest_raw = proof["manifest.json"].encode("utf8")
    if not ID.fullmatch(proof["id"]) or hashlib.sha256(manifest_raw).hexdigest() != proof["pin"]:
        raise ValueError("Parent experiment ID or manifest pin mismatch")
    manifest = json.loads(manifest_raw)
    if not isinstance(manifest, dict) or (
        manifest.get("id") != proof["id"]
        or manifest.get("module") != child["module"]
        or manifest.get("physicalValidation") != "unvalidated"
        or manifest.get("executionMode") != "browser"
        or not isinstance(manifest.get("files"), dict)
    ):
        raise ValueError("Parent experiment provenance or module mismatch")
    for name in ("request.json", "checks.json"):
        raw = proof[name].encode("utf8")
        entry = manifest["files"].get(name)
        if (
            not isinstance(entry, dict)
            or len(raw) != entry.get("bytes")
            or hashlib.sha256(raw).hexdigest() != entry.get("sha256")
        ):
            raise ValueError(f"Invalid browser parent digest for {name}")
    checks = json.loads(proof["checks.json"])
    if (
        not isinstance(checks, list)
        or not checks
        or not all(isinstance(c, dict) and c.get("passed") is True for c in checks)
    ):
        raise ValueError("Missing or failed browser parent checks")
    parent = json.loads(proof["request.json"])
    if not isinstance(parent, dict) or (
        manifest.get("requestKey") != key_digest(parent)
        or parent.get("module") != child["module"]
        or ("scene" in parent) != ("scene" in child)
    ):
        raise ValueError("Parent request or shared-scene scope mismatch")
    changes, fixed = differences(parent, child)
    return {
        "schema": "studio-browser-lineage-v1",
        "parentId": proof["id"],
        "parentPin": proof["pin"],
        "parentRequestSha256": manifest["files"]["request.json"]["sha256"],
        "module": child["module"],
        "linked": "scene" in child,
        "changes": changes,
        "fixed": fixed,
        "physicalValidation": "unvalidated",
    }


def prepare(payload: str, *, validate=False, parent=""):
    raw = json.loads(payload)
    request, _ = submission(raw, browser=True)
    lineage = _lineage(parent, request) if parent else None
    if validate:
        return json.dumps(request)
    if sys.platform != "emscripten":
        raise RuntimeError("Browser jobs require the in-memory WebAssembly filesystem.")
    # This edition never reads a disk cache or restores an earlier result.
    path = new_job(request, force_recompute=True)
    state = read_json(path / "state.json")
    if lineage:
        lineage.update(runId=path.name, requestSha256=state["requestSha256"])
        state["lineageSha256"] = digest(put_json(path / "lineage.json", lineage))
        put_json(path / "state.json", state)
    return json.dumps({"job": state, "request": request})


def _archive(path, state):
    """Byte ranges let the UI download individual files from a single immutable ZIP blob."""
    if digest(path / "manifest.json") != state["manifestSha256"]:
        raise ValueError("Invalid manifest digest")
    manifest = read_json(path / "manifest.json")
    if manifest["files"].get("lineage.json", {}).get("sha256") != state.get("lineageSha256"):
        raise ValueError("Parent evidence changed during execution")
    ranges = {}
    with Path("run.zip").open("wb") as target, ZipFile(target, "w", ZIP_STORED) as bundle:
        for name in [*manifest["files"], "manifest.json", "state.json"]:
            source = path / name
            if not source.resolve().is_relative_to(path.resolve()):
                raise ValueError("Unexpected artifact path")
            entry = manifest["files"].get(name)
            if entry and (
                source.stat().st_size != entry["bytes"] or digest(source) != entry["sha256"]
            ):
                raise ValueError(f"Invalid artifact digest for {name}")
            bundle.write(source, name)
            end = target.tell()
            ranges[name] = [end - source.stat().st_size, end]
    return ranges


def run(identifier: str, notify):
    if sys.platform != "emscripten":
        raise RuntimeError("Browser jobs require the in-memory WebAssembly filesystem.")
    path = job_path(identifier)

    def update(state):
        if state["status"] == "running":
            notify(json.dumps(state))

    try:
        code = execute(path, on_update=update)
        state = read_json(path / "state.json")
        ranges = _archive(path, state) if code == 0 else None
        state["log"] = (path / "log.txt").read_text("utf8")
        return json.dumps(dict(job=state, ranges=ranges))
    finally:
        # This directory only exists in the isolated WebAssembly memory filesystem.
        shutil.rmtree(path)
