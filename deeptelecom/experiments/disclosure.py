"""Project the local experiment archive onto the agent-facing contract."""

from __future__ import annotations

from collections.abc import Callable

from .contracts import ROLES

# Ground truth and labels belong to evaluators. Training labels are local to the trainer.
READABLE = frozenset({"observation", "prediction", "prior"})
RESTRICTED = ROLES - READABLE
CONTRACT = frozenset(
    {
        "kind",
        "unit",
        "axes",
        "shape",
        "dtype",
        "role",
        "fs",
        "fc",
        "t0",
        "frame",
        "version",
        "time_reference",
        "normalization",
        "ref",
        "bytes",
    }
)
ASSET = frozenset({"id", "name", "origin", "role", "version", "sha256"})


def public_result(result: dict) -> dict:
    """Keep identities and physical contracts. Never project restricted tensor attributes."""

    def filtered(value):
        if isinstance(value, (list, tuple)):
            return [filtered(item) for item in value]
        if not isinstance(value, dict):
            return value
        role = value.get("role")
        if isinstance(role, str) and role in RESTRICTED:
            # A registered asset descriptor has no tensor payload. Keep it round-trippable.
            allowed = ASSET if value.keys() == ASSET else CONTRACT
            return {k: filtered(v) for k, v in value.items() if k in allowed}
        return {k: filtered(v) for k, v in value.items()}

    return filtered(result)


def agent_request(call: Callable[..., dict], action: str, arguments: dict) -> dict:
    """Check a query against the same pinned local run before reading any values."""
    if action in {"raster", "frame"}:
        raise ValueError("two-dimensional previews require the local desktop")
    if action != "query":
        return public_result(call(action, **arguments))
    run_id = arguments.get("runId")
    pid = arguments.get("projectId", "main")
    node, port = arguments.get("node"), arguments.get("port")
    if not all(isinstance(key, str) and key for key in (run_id, pid, node, port)):
        raise ValueError("Expected project, run, node and port identifiers")
    run = call("result", projectId=pid, runId=run_id)
    item = run["outputs"].get(node, {}).get(port)
    if (
        run.get("status") != "completed"
        or run.get("runId") != run_id
        or run.get("projectId") != pid
        or not item
        or item.get("role") not in READABLE
        or not item.get("ref")
    ):
        raise ValueError("Agent query requires an observable, prediction or declared prior")
    page = call(action, **arguments)
    if page.get("ref") != item["ref"]:
        raise ValueError("Tensor reference changed during query")
    return public_result(page)
