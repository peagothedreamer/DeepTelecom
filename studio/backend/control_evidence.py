"""Request lineage, pinned Studio archives and SDK ancestry. No solver starts here."""

from __future__ import annotations

import re

from .cache import key_digest
from .catalog import ID
from .job import digest, read_json
from .lineage import differences as differences
from .receipts import verified_run


def _check_cache_hits(path, manifest):
    """Validate provenance recorded at solve time. No dependency on live cache folders."""
    # Older archives without a pinned hit list remain readable. Never infer
    # provenance from the mutable progress record alone.
    if "cacheHits" not in manifest:
        return
    hits = manifest["cacheHits"]
    if not isinstance(hits, list) or (hits and manifest.get("forceRecompute")):
        raise ValueError("Invalid manifest cache hits")
    state = read_json(path / "state.json")
    if "cacheHits" in state and state["cacheHits"] != hits:
        raise ValueError("Cache hits differ from the verified manifest")
    if "cacheEvents" in manifest:
        events = manifest["cacheEvents"]
        if (
            not isinstance(events, list)
            or not all(isinstance(e, dict) for e in events)
            or [e for e in events if e.get("outcome") == "hit"] != hits
        ):
            raise ValueError("Cache events differ from the verified hit list")
    pins = {}
    for hit in hits:
        if (
            not isinstance(hit, dict)
            or hit.get("outcome", "hit") != "hit"
            or not isinstance(hit.get("sourceId"), str)
            or not ID.fullmatch(hit["sourceId"])
            or hit["sourceId"] == path.name
            or not isinstance(hit.get("namespace"), str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", hit["namespace"])
            or not isinstance(hit.get("key"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", hit["key"])
        ):
            raise ValueError("Invalid cache source record")
        if "manifestSha256" in hit:
            pin = hit["manifestSha256"]
            if (
                not isinstance(pin, str)
                or not re.fullmatch(r"[a-f0-9]{64}", pin)
                or pins.setdefault(hit["sourceId"], pin) != pin
            ):
                raise ValueError("Invalid or conflicting cache source receipt")


def validated_archive(root, run_id, pin=None):
    if not ID.fullmatch(run_id):
        raise ValueError("Invalid parent experiment ID")
    path = root / run_id
    if path.is_symlink() or path.resolve() != root.resolve() / run_id or not path.is_dir():
        raise ValueError("Parent experiment not found in the local archive")
    request, manifest = verified_run(path, verify_all=True)
    actual = digest(path / "manifest.json")
    if pin is not None and actual != pin:
        raise ValueError("Experiment manifest pin mismatch")
    if manifest.get("physicalValidation") != "unvalidated":
        raise ValueError("Invalid physical-validation claim")
    _check_cache_hits(path, manifest)
    checks = read_json(path / "checks.json")
    if not checks or not all(item.get("passed") is True for item in checks):
        raise ValueError("Missing or failed experiment checks")
    result = read_json(path / "result.json")
    if result.get("id") != run_id or result.get("physicalValidation") != "unvalidated":
        raise ValueError("Result provenance mismatch")
    if request["module"] != "scene" and result.get("module") != request["module"]:
        raise ValueError("Result module mismatch")
    plan = {}
    if "control-plan.json" in manifest["files"]:
        plan = read_plan(path, request, manifest)
    return request, manifest, plan, actual


def read_plan(path, request, manifest=None):
    record = read_json(path / "control-plan.json")
    pin = record.pop("pin")
    if (
        key_digest(record) != pin
        or read_json(path / "state.json").get("controlPlan") != pin
        or key_digest(request) != record["requestSha256"]
        or record["mode"] != "agent"
        or record["physicalValidation"] != "unvalidated"
        or record["networkActions"]
        or record["uploads"]
    ):
        raise ValueError("Studio approval or frozen inputs changed")
    if manifest is not None and (
        manifest.get("forceRecompute") != record["forceRecompute"]
        or manifest.get("device") != record["device"]
        or "control-plan.json" not in manifest["files"]
    ):
        raise ValueError("Run differs from its approved device or controls")
    return {**record, "pin": pin}


def verify(root, query):
    _, manifest, plan, actual = validated_archive(root, query.runId, query.pin)
    if plan.get("parentId"):
        validated_archive(root, plan["parentId"], plan["parentPin"])
    return dict(
        runId=query.runId,
        manifestSha256=actual,
        bytes=sum(item["bytes"] for item in manifest["files"].values()),
        files=len(manifest["files"]),
        checks=len(read_json(root / query.runId / "checks.json")),
        cacheHits=[
            {
                key: hit[key]
                for key in ("namespace", "key", "sourceId", "manifestSha256")
                if key in hit
            }
            for hit in manifest.get("cacheHits", [])
        ],
        physicalValidation="unvalidated",
        parentId=plan.get("parentId"),
        parentPin=plan.get("parentPin"),
        changes=plan.get("changes", []),
        fixed=plan.get("fixed", []),
        planPin=plan.get("pin"),
    )
