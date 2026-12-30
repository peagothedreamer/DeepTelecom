"""Shared editable scene object contracts. All positions are in ENU metres."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from ..base import Strict
from ..config import Power, Vec3

_Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class _Node(Strict):
    id: _Id
    position: Vec3


class _Station(_Node):
    powerDbm: Power


class _Receiver(_Node):
    kind: Literal["ue", "uav"]
    waypoints: list[Vec3] = Field(max_length=1024)
    sampling: Literal["anchors"] | None = None


class _Building(_Node):
    size: Vec3


class PanelSpec(Strict):
    yaw: float = Field(ge=-3600, le=3600)
    rows: int = Field(ge=1, le=64)
    columns: int = Field(ge=1, le=64)
    bits: int = Field(ge=0, le=8)
    enabled: bool
    phaseDeg: float = Field(default=0.0, ge=-360, le=360)


class _Panel(_Node, PanelSpec):
    """Studio 0.4 panel with its own id and position."""
