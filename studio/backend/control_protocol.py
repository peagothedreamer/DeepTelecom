"""Strict, bounded messages for the local Studio controller. Never evaluate a tool name."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from deeptelecom import studio as sdk

from .environment import token

Mode = Literal["ask", "edit", "agent"]
Pin = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
RunId = Annotated[str, Field(pattern=r"^[0-9]{8}T[0-9]{6}-[a-f0-9]{10}$")]
ToolId = Annotated[str, Field(pattern=sdk._OPERATOR_ID.pattern)]
_PERMISSIONS = {
    "ask": {"read"},
    "edit": {"read", "edit", "replace"},
    "agent": {"read", "edit", "run", "export", "replace"},
}
_SENSITIVE = re.compile(
    r"(?:\b(?:bearer|authorization\s*:\s*basic)\s+[a-z0-9+_./=-]{6,}|\bsk-[a-z0-9_-]{8,}|(?:api[ _-]?key|password|secret|access[ _-]?token|密钥|密码)\s*['\"]?\s*[=:：])",
    re.I,
)


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Budget(Message):
    tools: int = Field(ge=1, le=200)
    simulations: int = Field(ge=0, le=32)
    seconds: int = Field(ge=1, le=3600)
    bytes: int = Field(ge=1, le=2**31)
    devices: list[Literal["cpu", "gpu"]] = Field(min_length=1, max_length=2)
    modelCalls: int = Field(ge=0, le=0)

    @field_validator("devices")
    @classmethod
    def distinct(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("duplicate device")
        return value


class Start(Message):
    mode: Mode
    source: Literal["native"]
    session: str = Field(min_length=1, max_length=128)
    budget: Budget


class Ticket(Message):
    ticket: Pin


class Plan(Ticket):
    request: dict
    parentId: RunId | None = None
    parentPin: Pin | None = None


class Submit(Ticket):
    pin: Pin
    approved: bool


class End(Ticket):
    cancel: bool = False


class Verify(Message):
    runId: RunId
    pin: Pin | None = None


class Call(Message):
    id: ToolId
    args: dict = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def canonical_id(cls, value):
        if not sdk._canonical_separators(value):
            raise ValueError("Expected a canonical Studio operator ID")
        return value


class Result(Message):
    success: bool
    status: str = Field(min_length=1, max_length=64)
    data: object
    warnings: list[str]
    error: str | None
    affectedObjects: list[str]
    sceneRevision: int = Field(ge=0)
    runId: str | None
    artifactReferences: list[str]


encoded = sdk._encoded


def protect(value):
    """Keep credential-like input and object-prototype keys out of messages and artifacts."""
    secrets = (token(),)

    def inspect(item, depth=0):
        if depth > 32:
            raise ValueError("Studio message nesting limit exceeded")
        if isinstance(item, dict):
            for key, child in item.items():
                if key in ("__proto__", "constructor", "prototype"):
                    raise ValueError("Unexpected object property")
                if re.sub("[ _-]", "", key.lower()) in (
                    "apikey",
                    "dtstudioapikey",
                    "password",
                    "accesstoken",
                    "authorization",
                    "密钥",
                    "密码",
                ):
                    raise ValueError("Credential fields are not permitted in Studio messages")
                inspect(key, depth + 1)
                inspect(child, depth + 1)
        elif isinstance(item, list):
            for child in item:
                inspect(child, depth + 1)
        elif isinstance(item, str):
            clean = unicodedata.normalize("NFKC", item)
            if _SENSITIVE.search(clean) or any(s and s in clean for s in secrets):
                raise ValueError("Sensitive input is not permitted in Studio messages")

    inspect(value)


def decode(data):
    def unique(pairs):
        output = {}
        for key, val in pairs:
            if key in output:
                raise ValueError("Duplicate key in Studio message")
            output[key] = val
        return output

    try:
        obj = json.loads(data, object_pairs_hook=unique)
        encoded(obj)  # Reject non-finite numbers and invalid Unicode, also inside arbitrary args.
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise ValueError("Invalid or duplicate fields in Studio JSON") from None
    protect(obj)
    return obj


def parse(schema, data):
    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        # Do not log, reflect or persist the client's input on failure.
        first = exc.errors(include_input=False, include_url=False)[0]
        field = str(first["loc"][0]) if first["loc"] else "message"
        label = field if field in schema.model_fields else "message"
        raise ValueError(f"Invalid Studio {schema.__name__} {label} ({first['type']})") from None


def allows_mode(ceiling: Mode, requested: Mode) -> bool:
    """A narrower session may only use permissions available under its ceiling."""
    return _PERMISSIONS[requested] <= _PERMISSIONS[ceiling]


def permitted(tool, mode):
    """Intersect the live registry with the independently selected controller mode."""
    permissions = tool.get("permissions")
    return (
        tool.get("agent") is True
        and isinstance(permissions, list)
        and bool(permissions)
        and set(permissions) <= _PERMISSIONS[mode]
    )
