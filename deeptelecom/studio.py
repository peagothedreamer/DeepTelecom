"""Model-independent Python bindings for a local Studio project.

No solver, browser, MCP or LLM package is needed by this client. Permission is
capped by the Studio process. A failed/unknown delivery is never auto-retried.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from functools import cache
from http.client import HTTPConnection, HTTPException
from importlib.resources import files
from typing import Any

Message = dict[str, Any]

# Shared wire syntax. The controller never invokes the SDK's input migration.
_NATIVE_TOKEN = re.compile(r"[A-Za-z0-9_+/=-]{32,256}")
_OPERATOR_ID = re.compile(r"^[a-z][a-z0-9]{0,22}_[a-z][a-z0-9_]{0,35}$")


def _canonical_separators(value: str) -> bool:
    return "__" not in value and not value.endswith("_")


def _encoded(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


class StudioError(ValueError):
    """A denied action, failed operator, inconsistent receipt or lost connection."""

    def __init__(self, message: str, receipt: Message | None = None):
        self.receipt = receipt
        super().__init__(message)


@cache
def _migration():
    """Load the frozen browser/SDK input vocabulary only for SDK calls."""
    v1 = json.loads(files("deeptelecom").joinpath("studio_legacy.json").read_bytes())
    names = {
        **v1["renamed"],
        **dict.fromkeys(v1["config"], "simulation_set_config"),
        **dict.fromkeys(v1["layers"], "viewport_set_overlay"),
    }
    retired = {key.replace(".", "_") for key in names}
    for group, actions in v1["actions"].items():
        names.update({f"{group}.{a}": f"{group}_{a}" for a in actions.split()})
    return names, retired, v1


def _operator(value: str) -> str:
    if isinstance(value, str):
        names, retired, _ = _migration()
        if value in names:
            return names[value]
        if value not in retired and _canonical_separators(value) and _OPERATOR_ID.fullmatch(value):
            return value
    raise StudioError("Invalid Studio operator ID")


def _legacy_field(field: str, value: Any) -> bool:
    if field == "duration":
        return type(value) in (int, float) and 0 < value <= 86400
    if field == "frames":
        return type(value) is int and 2 <= value <= 256
    allowed = {
        "backend": ("analytic", "sionna"),
        "quality": ("standard", "high"),
        "device": ("cpu", "gpu"),
    }
    return value in allowed[field]


def _normalize(call: Message, *, child: bool = False) -> Message:
    """Translate only unsigned operator references, never IDs of objects or receipts."""
    if not isinstance(call, dict) or call.keys() - {"id", "args"}:
        raise StudioError("Invalid Studio call")
    name = call.get("id")
    ident = _operator(name)
    args = call.get("args", {})
    if not isinstance(args, dict):
        raise StudioError("Expected Studio arguments")
    names, _, v1 = _migration()
    if name in v1["config"]:
        field = v1["config"][name]
        if args.keys() != {field} or not _legacy_field(field, args[field]):
            raise StudioError(f"Expected a single valid {field} argument")
    elif name in v1["layers"]:
        visible = args.get("visible", True)
        if args.keys() - {"visible"} or type(visible) is not bool:
            raise StudioError("Expected only an optional boolean visible")
        args = {"key": v1["layers"][name], "visible": visible}
    elif name in ("skill.list", "viewport.frame_all"):
        if args:
            raise StudioError("Expected an empty request")
        if name == "viewport.frame_all":
            args = {"view": "home"}
    elif ident == "tool_describe" and isinstance(args.get("id"), str) and "." in args["id"]:
        args = {**args, "id": names.get(args["id"], args["id"])}
    elif ident == "history_apply_transaction":
        if child or not isinstance(args.get("calls"), list) or not 1 <= len(args["calls"]) <= 128:
            raise StudioError("Expected 1–128 non-nested transaction calls")
        args = {**args, "calls": [_normalize(c, child=True) for c in args["calls"]]}
    result = {**call, "id": ident}
    if args or "args" in call:
        result["args"] = args
    return result


def _digest(value: Message) -> str:
    data = json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def request(port: int, payload: Message) -> Message:
    """One call on loopback. Never follow redirects or read keys from a URL."""
    token = os.environ.get("DT_STUDIO_NATIVE_TOKEN", "")
    if not _NATIVE_TOKEN.fullmatch(token) or type(port) is not int or not 1 <= port <= 65535:
        raise StudioError("Set DT_STUDIO_NATIVE_TOKEN and a valid local Studio port")
    body = _encoded(payload)
    if len(body) > 1_500_000:
        raise StudioError("Studio message exceeds 1.5 MB")
    conn = HTTPConnection("127.0.0.1", port, timeout=3650)
    try:
        conn.request(
            "POST",
            "/api/control/cli",
            body,
            {
                "X-Studio": "1",
                "Content-Type": "application/json",
                "X-Studio-Native": token,
            },
        )
        response = conn.getresponse()
        if response.status == 403:
            raise StudioError("Native access disabled or invalid credentials")
        if response.getheader("Content-Type", "").split(";")[0] != "application/json":
            raise StudioError("Expected a Studio JSON receipt")
        raw = response.read(4_100_001)
        if len(raw) > 4_100_000 or token.encode() in raw:
            raise StudioError("Invalid Studio receipt")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise StudioError("Missing Studio response")
        if response.status != 200:
            raise StudioError(str(value.get("error", "Studio request rejected")))
        return value
    except (HTTPException, OSError, json.JSONDecodeError, UnicodeDecodeError):
        raise StudioError(
            "Cannot confirm delivery. Check the project or run history before retrying."
        ) from None
    finally:
        conn.close()


@dataclass(frozen=True)
class StudioClient:
    """One local endpoint. Use channels() to select a project when several are connected."""

    port: int = 8765
    channel: str | None = None

    def _send(self, action: str, **params) -> Message:
        if self.channel is not None:
            params["channel"] = self.channel
        return request(self.port, {"action": action, **params})

    def channels(self) -> list[Message]:
        return request(self.port, {"action": "channels"})["channels"]

    def import_map(self, filename: str) -> Message:
        """Register a named ZIP in the server's local inbox, preserving the active scene."""
        return self._send("import_map", filename=filename)

    def experiment(self, action: str, **arguments) -> Message:
        """Operate on the shared experiment store. Writes use optimistic revisions."""
        return self._send("experiment", experiment={"action": action, **arguments})

    def context(self) -> Message:
        """Read the editable project and displayed experiment as separate identities."""
        result = self._send("context")
        if not result.get("success"):
            raise StudioError(result.get("error") or "Context unavailable", result)
        return result["data"]

    def tools(self, category: str | None = None) -> list[Message]:
        rows = self._send("tools")["tools"]
        if any(_operator(tool["id"]) != tool["id"] for tool in rows):
            raise StudioError("Update Studio to use canonical operator IDs")
        return [tool for tool in rows if not category or tool["id"].split("_", 1)[0] == category]

    def describe(self, operator: str) -> Message:
        operator = _operator(operator)
        for tool in self.tools():
            if tool["id"] == operator:
                return tool
        raise StudioError("No such operator in this session")

    def plan(
        self, operator: str, args: Message | None = None, *, budget: Message | None = None
    ) -> Message:
        """Preflight the request. A proposal expires after five minutes or the next plan."""
        call = _normalize({"id": operator, "args": {} if args is None else args})
        proposal = self._send(
            "plan", call=call, **({"budget": budget} if budget is not None else {})
        )
        if proposal.get("status") == "BLOCKED":
            raise StudioError(proposal.get("preview", {}).get("error") or "Review failed", proposal)
        if (
            proposal.get("status") != "PLANNED"
            or proposal.get("call") != call
            or self.channel is not None
            and proposal.get("channel") != self.channel
            or budget is not None
            and proposal.get("budget") != budget
        ):
            raise StudioError("Unexpected Studio proposal")
        self._check_proposal(proposal)
        return proposal

    @staticmethod
    def _check_proposal(proposal: Message):
        unsigned = {k: v for k, v in proposal.items() if k not in {"pin", "status"}}
        if proposal.get("pin") != _digest(unsigned) or proposal.get("status") != "PLANNED":
            raise StudioError("Changed Studio proposal")
        preview = proposal.get("preview", {})
        if not preview.get("success") or preview.get("sceneRevision") != proposal.get("revision"):
            raise StudioError("Missing or inconsistent preview")

    def execute(self, proposal: Message, *, approved: bool = False) -> Message:
        """Consume a specific preview exactly once and verify the complete transport receipt."""
        self._check_proposal(proposal)
        if self.channel is not None and self.channel != proposal["channel"]:
            raise StudioError("Wrong Studio channel")
        if approved is not True and proposal["preview"]["data"].get("permissions") != ["read"]:
            raise StudioError("Explicit approval required for this operation", proposal)
        receipt = request(
            self.port, {"action": "execute", "channel": proposal["channel"], "pin": proposal["pin"]}
        )
        return self._check_receipt(receipt, proposal["channel"], proposal["pin"])

    @staticmethod
    def _check_receipt(receipt: Message, channel: str | None, pin: str | None = None) -> Message:
        content = {k: receipt.get(k) for k in ("channel", "pin", "result")}
        if (
            receipt.get("receiptSha256") != _digest(content)
            or not isinstance(content["pin"], str)
            or not re.fullmatch("[a-f0-9]{64}", content["pin"])
            or not isinstance(content["channel"], str)
            or not re.fullmatch("[a-f0-9]{24}", content["channel"])
            or channel is not None
            and content["channel"] != channel
            or pin is not None
            and content["pin"] != pin
            or not isinstance(content["result"], dict)
        ):
            raise StudioError("Studio receipt mismatch")
        result = content["result"]
        if receipt.get("status") != "COMPLETED" or not result.get("success"):
            raise StudioError(result.get("error") or "Operation failed", receipt)
        return receipt

    def read(
        self, operator: str, args: Message | None = None, *, budget: Message | None = None
    ) -> Message:
        """Ask-only inspection. Leaves a pending write approval intact."""
        call = _normalize({"id": operator, "args": {} if args is None else args})
        reply = self._send("read", call=call, **({"budget": budget} if budget is not None else {}))
        return self._check_receipt(reply, self.channel)["result"]

    def call(
        self,
        operator: str,
        args: Message | None = None,
        *,
        approved: bool = False,
        budget: Message | None = None,
    ) -> Message:
        """Read one result or, with explicit approval, submit an operation."""
        if approved is not True:
            return self.read(operator, args, budget=budget)
        plan = self.plan(operator, args, budget=budget)
        return self.execute(plan, approved=approved)["result"]

    def batch(
        self, calls: list[Message], *, approved: bool = False, budget: Message | None = None
    ) -> Message:
        """Apply reversible edits as one undo step with rollback on failure."""
        return self.call(
            "history_apply_transaction", {"calls": calls}, approved=approved, budget=budget
        )

    def skills(self, skill: str | None = None) -> Message:
        """Read the compact RF skill catalog or one contract with its input schema."""
        if skill is None:
            return self.call("skill_search")["data"]
        return self.call("skill_inspect", {"id": skill})["data"]

    def query_skill(self, skill: str, inputs: Message, *, budget: Message | None = None) -> Message:
        """Run a read-only diagnostic, comparison or coverage query in Ask mode."""
        return self.call("skill_query", {"id": skill, "inputs": inputs}, budget=budget)

    def run_skill(
        self, skill: str, inputs: Message, *, approved: bool = False, budget: Message | None = None
    ) -> Message:
        """Run an approved, structured Studio workflow."""
        return self.call(
            "skill_execute", {"id": skill, "inputs": inputs}, approved=approved, budget=budget
        )
