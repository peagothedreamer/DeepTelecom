"""Composable, reproducible experiments with no Studio, browser or MCP dependency."""

from .checkpoints import load_group, verify_group
from .contracts import Context, Definition, Params, Port, Spec
from .engine import execute, run
from .graph import compile_graph, validate
from .project import (
    Asset,
    Budget,
    Clocks,
    Edge,
    Experiment,
    Node,
    Project,
    Scene,
    Schedule,
    Study,
    diff,
)
from .registry import Registry, builtin_registry, example
from .storage import query, spectrum, verify
from .studies import study
from .tensors import attach_tensor
from .workspace import Workspace

__all__ = [
    "Asset",
    "Budget",
    "Clocks",
    "Context",
    "Definition",
    "Edge",
    "Experiment",
    "Node",
    "Params",
    "Port",
    "Project",
    "Registry",
    "Scene",
    "Schedule",
    "Spec",
    "Study",
    "builtin_registry",
    "compile_graph",
    "diff",
    "example",
    "execute",
    "query",
    "load_group",
    "verify_group",
    "study",
    "attach_tensor",
    "spectrum",
    "run",
    "validate",
    "verify",
    "Workspace",
]


def pack(*args, **kwargs):
    """Export an authorized project package in the local Python runtime."""
    from .portable import pack as write

    return write(*args, **kwargs)


def transfer(*args, **kwargs):
    """Inspect, or import after exact package authorization."""
    from .portable import transfer as read

    return read(*args, **kwargs)


__all__ += ["pack", "transfer"]
