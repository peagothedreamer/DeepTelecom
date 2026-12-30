"""One loopback-only rendezvous between an authorized project and a local CLI."""

from __future__ import annotations

import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Literal, get_args

from pydantic import Field

from deeptelecom.studio import _NATIVE_TOKEN

from . import control_protocol as wire
from .cache import key_digest
from .environment import token as native_token

_DEFAULT = wire.Budget(
    tools=24, simulations=8, seconds=600, bytes=268435456, devices=["cpu"], modelCalls=0
)


class Connect(wire.Message):
    tools: list[dict] = Field(min_length=1, max_length=256)


class ChannelKey(wire.Message):
    channel: str
    secret: wire.Pin


class Reply(ChannelKey):
    id: str
    result: wire.Result


class Command(wire.Message):
    action: Literal[
        "channels", "context", "tools", "read", "plan", "execute", "import_map", "experiment"
    ]
    experiment: dict | None = None
    channel: str | None = None
    call: wire.Call | None = None
    budget: wire.Budget | None = None
    pin: wire.Pin | None = None
    filename: str | None = None


def mode():
    setting = os.getenv("DT_STUDIO_NATIVE")
    token = native_token()
    if setting in get_args(wire.Mode) and _NATIVE_TOKEN.fullmatch(token):
        return setting
    return None


def authorized(header):
    return (
        bool(mode())
        and isinstance(header, str)
        and header.isascii()
        and secrets.compare_digest(native_token(), header)
    )


@dataclass
class Channel:
    tools: dict
    mode: str
    channel: str = field(default_factory=lambda: secrets.token_hex(12))
    secret: str = field(default_factory=lambda: secrets.token_hex(32))
    seen: float = field(default_factory=time.monotonic)
    command: dict | None = None
    taken: bool = False
    ticket_issued: bool = False
    result: dict | None = None
    proposal: dict | None = None
    ready: threading.Condition = field(default_factory=threading.Condition)

    def dispatch(self, call, *, preview=False, budget=None, revision=None, read_only=False):
        """Exactly one outstanding command; an interrupted poll never replays a mutation."""
        tool = self.tools.get(call["id"])
        if not tool or not wire.permitted(tool, self.mode):
            raise ValueError("Operator unavailable in this Native mode")
        read = tool["permissions"] == ["read"]
        if read_only and not read:
            raise ValueError("Native read requires a read-only operator")
        started = time.monotonic()
        limit = budget or _DEFAULT.model_dump()
        item = dict(
            id=secrets.token_hex(12),
            call=call,
            # Metadata lookup must describe all operations this connection may call.
            # Other reads always run at the minimum privilege.
            mode="ask"
            if read and call["id"] not in {"tool_search", "tool_describe"}
            else self.mode,
            approved=revision is not None and not preview and not read,
            revision=revision,
            preview=preview,
            budget=limit,
        )
        with self.ready:
            if self.command:
                raise ValueError("Studio project is busy with another Native command")
            self.command = item
            self.result = None
            self.taken = False
            self.ticket_issued = False
            self.ready.notify_all()
            try:
                while self.result is None:
                    timeout = (limit["seconds"] + 15) if self.taken and not preview else 15
                    left = started + timeout - time.monotonic()
                    if left <= 0:
                        raise ValueError("Studio project did not acknowledge the command in time")
                    self.ready.wait(min(1, left))
                return self.result
            finally:
                self.command = None
                self.result = None
                self.ready.notify_all()

    def plan(self, call, budget):
        preview = self.dispatch(call, preview=True, budget=budget)
        if not preview["success"]:
            return {"status": "BLOCKED", "preview": preview, "channel": self.channel}
        proposal = {
            "channel": self.channel,
            "mode": self.mode,
            "call": call,
            "budget": budget,
            "revision": preview["sceneRevision"],
            "preview": preview,
            "expires": time.time() + 300,
            "nonce": secrets.token_hex(16),
        }
        with self.ready:
            self.proposal = proposal
        return {"status": "PLANNED", "pin": key_digest(proposal), **proposal}

    def execute(self, pin):
        with self.ready:
            record = self.proposal
            if not record or key_digest(record) != pin or time.time() > record["expires"]:
                raise ValueError("Missing, changed, expired or already consumed Native plan")
            if self.command:
                raise ValueError("Studio tab is busy with another Native command")
            self.proposal = None
            # Reserve the command under the same condition as consuming the proposal.
            result = self.dispatch(
                record["call"], budget=record["budget"], revision=record["revision"]
            )
        return self.receipt(pin, result)

    def read(self, call, budget):
        """Inspect without acquiring approval or replacing a pending write proposal."""
        result = self.dispatch(call, budget=budget, read_only=True)
        if len(wire.encoded(result)) > budget["bytes"]:
            raise ValueError("Native read output exceeds the request budget")
        # A receipt identifier only. It is never stored as an executable proposal.
        return self.receipt(secrets.token_hex(32), result)

    def receipt(self, pin, result):
        receipt = {"pin": pin, "channel": self.channel, "result": result}
        return {
            **receipt,
            "status": "COMPLETED" if result["success"] else "BLOCKED",
            "receiptSha256": key_digest(receipt),
        }


_CHANNELS: dict[str, Channel] = {}
_LOCK = threading.Lock()


def _live():
    setting = mode()
    if setting is None:
        raise ValueError("Native access is disabled on the Studio server")
    with _LOCK:
        for key, row in list(_CHANNELS.items()):
            if row.mode != setting or (row.command is None and time.monotonic() - row.seen > 15):
                del _CHANNELS[key]
        return dict(_CHANNELS)


def connect(obj):
    live = _live()
    if len(live) >= 16 or len(wire.encoded(obj)) > 1_500_000:
        raise ValueError("Native registration limit exceeded")
    tools = {}
    for row in wire.parse(Connect, obj).tools:
        identifier = wire.parse(wire.Call, {"id": row.get("id")}).id
        if (
            identifier in tools
            or not isinstance(row.get("inputSchema"), dict)
            or not isinstance(row.get("outputSchema"), dict)
            or not isinstance(row.get("permissions"), list)
            or not all(isinstance(item, str) for item in row["permissions"])
        ):
            raise ValueError("Invalid operator descriptor")
        # Poll status is live. The tab re-evaluates availability on preview and execution.
        tools[identifier] = {k: v for k, v in row.items() if k != "reason"}
    current = mode()
    context = tools.get("project_get_state", {})
    if not wire.permitted(context, "ask") or context["permissions"] != ["read"]:
        raise ValueError("Register the read-only context operator first")
    entry = Channel(tools, current)
    with _LOCK:
        _CHANNELS[entry.channel] = entry
    return dict(channel=entry.channel, secret=entry.secret, mode=entry.mode)


def check_session(control):
    entry = _live().get(control.session.removeprefix("native-"))
    if (
        not entry
        or control.session != "native-" + entry.channel
        or not wire.allows_mode(entry.mode, control.mode)
    ):
        raise ValueError("Unregistered Native session or mode escalation")
    with entry.ready:
        if (
            not entry.command
            or not entry.taken
            or entry.ticket_issued
            or not wire.allows_mode(entry.command["mode"], control.mode)
            or control.budget.model_dump() != entry.command["budget"]
        ):
            raise ValueError("Native session has no matching active command")
        entry.ticket_issued = True
        return entry.command["id"]


def require_command(control, command_id):
    """An inspection, preview or stale tab must never authorize an experiment."""
    entry = _live().get(control.session.removeprefix("native-"))
    if entry is not None:
        with entry.ready:
            cmd = entry.command
            if (
                cmd
                and cmd["id"] == command_id
                and entry.taken
                and entry.ticket_issued
                and entry.result is None
                and cmd["approved"]
                and not cmd["preview"]
                and "run" in entry.tools[cmd["call"]["id"]]["permissions"]
            ):
                return
    raise ValueError("A current, reviewed Native run operator is required")


def _browser(msg):
    entry = _live().get(msg.channel)
    if not entry or not secrets.compare_digest(msg.secret, entry.secret):
        raise ValueError("Unknown Native browser channel")
    entry.seen = time.monotonic()
    return entry


def poll(obj):
    entry = _browser(wire.parse(ChannelKey, obj))
    with entry.ready:
        if not entry.ready.wait_for(lambda: entry.command and not entry.taken, timeout=2):
            return {}
        entry.taken = True
        entry.ready.notify_all()
        return entry.command


def reply(obj):
    msg = wire.parse(Reply, obj)
    entry = _browser(msg)
    with entry.ready:
        if (
            not entry.command
            or not entry.taken
            or entry.result is not None
            or entry.command["id"] != msg.id
        ):
            raise ValueError("No matching Native call")
        entry.result = msg.result.model_dump()
        entry.ready.notify_all()
        return {"accepted": True}


def cli(obj):
    req = wire.parse(Command, obj)
    allowed = {
        "channels": set(),
        "import_map": {"channel", "filename"},
        "tools": {"channel"},
        "context": {"channel"},
        "read": {"channel", "call", "budget"},
        "plan": {"channel", "call", "budget"},
        "execute": {"channel", "pin"},
        "experiment": {"channel", "experiment"},
    }
    if set(obj) - {"action"} - allowed[req.action]:
        raise ValueError("Unexpected arguments for this Native action")
    live = _live()
    if req.action == "channels":
        return {"channels": [dict(channel=key, mode=row.mode) for key, row in live.items()]}
    if not req.channel and len(live) != 1:
        raise ValueError("Connect one Studio project or select --channel explicitly")
    entry = live.get(req.channel) if req.channel else next(iter(live.values()))
    if not entry:
        raise ValueError("Studio channel expired. List the active channels again.")
    if req.action == "experiment" and req.experiment is not None:
        from deeptelecom.experiments.disclosure import agent_request

        from .experiments import request

        def call(action, **arguments):
            return request({"action": action, **arguments}, mode=entry.mode)

        args = dict(req.experiment)
        action = args.pop("action", None)
        if not isinstance(action, str):
            raise ValueError("Expected an experiment action")
        return agent_request(call, action, args)
    if req.action == "import_map" and req.filename:
        from .geography import import_map

        if entry.mode not in {"edit", "agent"}:
            raise ValueError("Map registration requires edit permission")
        return import_map(req.filename)
    if req.action == "tools":
        return {
            "channel": entry.channel,
            "mode": entry.mode,
            "tools": [row for row in entry.tools.values() if wire.permitted(row, entry.mode)],
        }
    if req.action == "context":
        return entry.dispatch({"id": "project_get_state", "args": {}}, read_only=True)
    if req.action == "read" and req.call is not None:
        return entry.read(req.call.model_dump(), (req.budget or _DEFAULT).model_dump())
    if req.action == "plan" and req.call is not None:
        return entry.plan(req.call.model_dump(), (req.budget or _DEFAULT).model_dump())
    if req.action == "execute" and req.pin is not None:
        return entry.execute(req.pin)
    raise ValueError("Specify a Native call to read or plan, or the reviewed pin for execution")
