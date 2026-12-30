"""One registry for the SDK, the local service, MCP discovery and the static configurator."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from .contracts import PURPOSES, TYPES, Definition
from .project import Experiment, Project


def schema(kind="project"):
    """Return the same versioned models and numeric vocabulary used by registration."""
    if kind == "project":
        return Project.model_json_schema()
    if kind == "scene":
        from .world import World

        return World.model_json_schema()
    from . import _numeric_worker as worker
    from . import numerical

    if kind == "tensor":
        return numerical.Tensor.model_json_schema()
    if kind == "program":
        return numerical.Program.model_json_schema()
    if kind == "language":
        return dict(
            language=numerical.ORIGIN,
            functions=sorted(worker.CALLS),
            random=sorted(worker.RANDOM),
            context=sorted(worker.CONTEXT),
            keywords=sorted(worker.KEYWORDS),
            fields=sorted(worker.FIELDS),
            stringOptions=sorted(worker.STRINGS),
            maxElements=worker.MAX_ELEMENTS,
            maxSteps=worker.MAX_STEPS,
            maxIoBytes=numerical.MAX_IO,
            maxSourceBytes=numerical.MAX_SOURCE,
            maxContractBytes=numerical.MAX_CONTRACT,
            localApprovalRequired=True,
        )
    raise ValueError("expected project, scene, tensor, program or language")


class Registry:
    def __init__(self, definitions: Iterable[Definition] = ()):
        self.nodes: dict[str, Definition] = {}
        for node in definitions:
            self.register(node)

    def register(self, node: Definition) -> None:
        if node.kind in self.nodes:
            raise ValueError(f"duplicate definition {node.kind}")
        if node.purpose not in PURPOSES or not node.outputs:
            raise ValueError(f"{node.kind}: missing purpose or output")
        self.nodes[node.kind] = node

    def copy(self) -> Registry:
        return Registry(self.nodes.values())

    def resolve(self, kind: str, version: int = 1) -> Definition:
        d = self.nodes.get(kind)
        if d is None or version != d.version:
            raise ValueError(f"unavailable node {kind} v{version}")
        return d

    def describe(self, kind):
        if not isinstance(kind, str) or kind not in self.nodes:
            raise ValueError(f"unavailable node {kind}")
        d = self.nodes[kind]
        missing = missing_packages(d)
        reason = "Missing: " + ", ".join(missing) if missing else None
        if not reason and d.probe:
            try:
                d.probe()
            except (ImportError, ValueError, RuntimeError, OSError) as exc:
                reason = (
                    str(exc)[:300]
                    if not isinstance(exc, OSError)
                    else "Required local runtime unavailable"
                )
        return {
            **d.describe(),
            "missing": missing,
            "available": reason is None,
            "unavailable": reason,
            "requires_preflight": d.preflight is not None,
        }

    def catalog(self, *, compact=False) -> dict[str, Any]:
        items = []
        kinds = set(TYPES)
        for d in self.nodes.values():
            info = self.describe(d.kind)
            if compact:
                info = {
                    key: info[key]
                    for key in (
                        "kind",
                        "version",
                        "category",
                        "label",
                        "available",
                        "modes",
                        "requires_preflight",
                    )
                }
            items.append(info)
            kinds.update(p.kind for p in (*d.inputs.values(), *d.outputs.values()))
        scene = {}
        if "scene.channel" in self.nodes:
            from .templates import traffic, uav_ris

            scene = {
                "templates": [
                    dict(id=p.id, name=p.name) if compact else p.model_dump(mode="json")
                    for p in (traffic(), uav_ris())
                ]
            }
            if not compact:
                scene["scene_schema"] = schema("scene")
        return dict(
            **scene,
            nodes=items,
            **({} if compact else {"project_schema": Project.model_json_schema()}),
            types=sorted(kinds),
            example=example().model_dump(mode="json"),
            web_kinds=sorted(WEB_KINDS & self.nodes.keys()),
            version=1,
        )


def missing_packages(definition: Definition) -> list[str]:
    missing = []
    for package in definition.dependencies:
        try:
            version(package)
        except PackageNotFoundError:
            missing.append(package)
    return missing


def example() -> Project:
    pipeline = [
        ("bits", "bits.source", "bits", {"count": 1024}),
        ("mapper", "mod.qam", "symbols", {"order": 4}),
        ("grid", "ofdm.grid", "grid", {"nfft": 64, "fs": 960000.0, "fc": 3500000000.0}),
        ("ifft", "ofdm.modulate", "blocks", {}),
        ("prefix", "ofdm.prefix", "waveform", {"cp": 16}),
        ("noise", "noise.awgn", "waveform", {"snr_db": 12.0}),
        ("fft", "ofdm.demodulate", "grid", {}),
        ("data", "ofdm.extract", "symbols", {}),
        ("decide", "mod.decision", "bits", {"order": 4}),
        ("ber", "metrics.ber", "metrics", {}),
    ]
    e = Experiment(name="OFDM · QPSK", seed=42)
    previous = None
    for index, (node, kind, output, params) in enumerate(pipeline):
        e.add(node, kind, **params)
        e.node(node).position = [36 + 236 * (index % 5), 48 + 244 * (index // 5)]
        if previous:
            port = "estimate" if node == "ber" else previous.split(".")[1]
            e.connect(previous, f"{node}.{port}")
        previous = f"{node}.{output}"
    e.connect("bits.bits", "ber.reference")
    e.add("evm", "metrics.evm").connect("mapper.symbols", "evm.reference").connect(
        "data.symbols", "evm.estimate"
    )
    e.node("evm").position = [744, 534]
    return Project(name="OFDM", experiments=[e])


WEB_KINDS = frozenset(n.kind for n in example().experiment().nodes) | {
    "scene.channel",
    "scene.sensors",
    "scene.taps",
    "channel.apply",
    "noise.power",
}


def builtin_registry(*, web: bool = False) -> Registry:
    from . import links
    from .radio import definitions

    nodes = definitions() + links.definitions()
    if web:
        nodes = [d for d in nodes if d.kind in WEB_KINDS]
    else:
        from . import blocks, decisions, echoes, feedback, learning, network, optics, rotor

        nodes = [blocks.enable(d) for d in nodes]

        nodes.extend(learning.definitions())
        nodes.extend(feedback.definitions())
        nodes.extend(decisions.definitions())
        nodes.extend(network.definitions())
        nodes.extend((optics.camera(), optics.features(), echoes.echo()))
        nodes.extend(rotor.definitions())
    return Registry(
        replace(d, implementation="builtin") if d.implementation == "unversioned" else d
        for d in nodes
    )
