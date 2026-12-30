"""Local command-line adapter. Only this trusted boundary accepts user-chosen file paths."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ..serialization import parse_json
from .project import Project, diff
from .registry import builtin_registry, example
from .storage import query, verify
from .workspace import Workspace


def register(sub):
    p = sub.add_parser("experiment", help="Design and run versioned experiment graphs")
    ops = p.add_subparsers(dest="command", required=True)
    catalog = ops.add_parser("catalog")
    catalog.add_argument("--kind")
    cmd = ops.add_parser("examples")
    cmd.add_argument("--id")
    cmd.add_argument("--out", type=Path)
    cmd = ops.add_parser("pack", help="Transfer a project, approved algorithms and opted-in data")
    cmd.add_argument("--workspace", type=Path, required=True)
    cmd.add_argument("--project-id", default="main")
    cmd.add_argument("--revision", type=int, required=True)
    cmd.add_argument("--include-data", action="store_true")
    cmd.add_argument("--out", type=Path, required=True)
    for name in ("inspect-package", "unpack"):
        cmd = ops.add_parser(name)
        cmd.add_argument("archive", type=Path)
        if name == "unpack":
            cmd.add_argument("--workspace", type=Path, required=True)
            cmd.add_argument("--authorize-sha256", required=True)
    for name in ("approve", "reject", "proposals", "import-dataset", "import-tensor"):
        cmd = ops.add_parser(name)
        cmd.add_argument("--workspace", type=Path, required=True)
        cmd.add_argument("--project-id", default="main")
        if name != "proposals":
            cmd.add_argument("--revision", type=int, required=True)
        if name in {"approve", "reject"}:
            cmd.add_argument("--sha256", required=True)
        if name == "import-tensor":
            cmd.add_argument("path", type=Path, help="One authorized numeric NPY file")
            cmd.add_argument("--asset-id", required=True)
            cmd.add_argument("--origin", required=True)
            cmd.add_argument("--version", default="1")
            cmd.add_argument("--contract", type=Path, required=True)
        if name == "import-dataset":
            cmd.add_argument("path", type=Path)
            for key in ("asset-id", "origin", "role"):
                cmd.add_argument("--" + key, required=True)
            cmd.add_argument("--version", default="1")
            cmd.add_argument("--key")
            cmd.add_argument("--cohort", default="main")
            cmd.add_argument("--partition", choices=("train", "test"))
            cmd.add_argument("--column", dest="columns", action="append")
            cmd.add_argument("--fs", type=float)
            cmd.add_argument("--fc", type=float)
            cmd.add_argument("--quantity", type=parse_json)
            cmd.add_argument("--t0", type=float, default=0.0)
            cmd.add_argument("--frame", default="local")
            cmd.add_argument("--time-reference", default="project_start")
    for name in ("inspect-algorithm", "register"):
        cmd = ops.add_parser(name)
        cmd.add_argument("algorithm", type=Path)
        cmd.add_argument("--interface", default="waveform")
        cmd.add_argument("--contract", type=Path, help="Tensor function contract JSON")
        if name == "register":
            cmd.add_argument("--workspace", type=Path, required=True)
            cmd.add_argument("--project-id", default="main")
            cmd.add_argument("--revision", type=int, required=True)
            cmd.add_argument("--authorize-sha256", required=True)
    for name in ("example", "schema"):
        cmd = ops.add_parser(name)
        cmd.add_argument("--out", type=Path)
        if name == "schema":
            cmd.add_argument(
                "--type",
                choices=("project", "scene", "tensor", "program", "language"),
                default="project",
            )
    cmd = ops.add_parser(
        "preflight", help="Archive a draft and a verified ready or blocked receipt"
    )
    cmd.add_argument("project", type=Path)
    cmd.add_argument("--workspace", type=Path, required=True)
    cmd.add_argument("--experiment", default="main")
    cmd.add_argument("--target", dest="targets", action="append")
    for name in ("run", "validate", "group", "estimate-group", "migrate"):
        cmd = ops.add_parser(name)
        cmd.add_argument("project", type=Path)
        cmd.add_argument("--out", type=Path, required=name in {"run", "group", "migrate"})
        if name in {"run", "validate"}:
            cmd.add_argument("--experiment", default="main")
            cmd.add_argument(
                "--workspace", type=Path, help="Project assets and approved extensions"
            )
            cmd.add_argument("--target", dest="targets", action="append")
        if name == "run":
            cmd.add_argument("--force", action="store_true")
        if "group" in name:
            cmd.add_argument("--group", required=True)
        if name == "group":
            cmd.add_argument("--force", action="store_true")
            cmd.add_argument("--resume", help="Group run identifier")
            cmd.add_argument("--batch-size", type=int)
    cmd = ops.add_parser("verify-group")
    cmd.add_argument("--workspace", type=Path, required=True)
    cmd.add_argument("--project-id", default="main")
    cmd.add_argument("--group-run-id", required=True)
    cmd.add_argument("--sha256")
    compare = ops.add_parser("diff")
    compare.add_argument("before", type=Path)
    compare.add_argument("after", type=Path)
    for name in ("verify", "query", "report", "export", "reproduce"):
        cmd = ops.add_parser(name)
        cmd.add_argument("folder", type=Path, help="run directory printed by experiment run")
        if name == "query":
            cmd.add_argument("output", help="node.port")
            cmd.add_argument("--offset", type=int, default=0)
            cmd.add_argument("--limit", type=int, default=64)
        if name == "verify":
            cmd.add_argument("--sha256")
        if name == "reproduce":
            cmd.add_argument("--out", type=Path, required=True)
            cmd.add_argument(
                "--workspace",
                type=Path,
                help="Locally authorized project for assets and algorithms",
            )
            cmd.add_argument("--atol", type=float, default=1e-12)
            cmd.add_argument("--rtol", type=float, default=1e-9)
    cmd = ops.add_parser("request", help="Read one Studio experiment action from stdin")
    cmd.add_argument("--workspace", type=Path, required=True)


def _load(path):
    if path.stat().st_size > 1_400_000:
        raise ValueError("use data references for large arrays")
    return Project.load(path.read_bytes())


def _write(file, data):
    if file is None:
        return data
    with file.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    return dict(file=str(file))


def handle(args):
    op = args.command
    if op == "examples":
        from .gallery import examples

        response = examples(args.id)
        return _write(args.out, response["project"] if args.id else response)
    if op == "pack":
        from .portable import pack

        return pack(
            Workspace(args.workspace),
            args.project_id,
            args.revision,
            args.out,
            include_data=args.include_data,
        )
    if op in {"inspect-package", "unpack"}:
        from .portable import transfer

        if op == "inspect-package":
            return transfer(args.archive)
        return transfer(
            args.archive, ws=Workspace(args.workspace), authorize_sha256=args.authorize_sha256
        )
    if op == "verify-group":
        from .checkpoints import verify_group

        return verify_group(
            Workspace(args.workspace).directory(args.project_id),
            args.group_run_id,
            project_id=args.project_id,
            expected_sha256=args.sha256,
        )
    if op in {"approve", "reject", "proposals"}:
        from .algorithms import proposals, review

        ws = Workspace(args.workspace)
        if op == "proposals":
            return dict(
                proposals=proposals(ws, args.project_id), revision=ws.load(args.project_id)[1]
            )
        return review(ws, args.project_id, args.revision, args.sha256, approve=op == "approve")
    if op == "import-tensor":
        import numpy as np

        from .tensors import MAX_BYTES, attach_tensor

        ws = Workspace(args.workspace)
        project, revision = ws.load(args.project_id)
        if revision != args.revision:
            raise ValueError("stale project revision")
        if (
            args.path.suffix != ".npy"
            or args.path.stat().st_size > MAX_BYTES + 16384
            or args.contract.stat().st_size > 65536
        ):
            raise ValueError("expected a 32 MiB or smaller NPY plus a tensor contract")
        values = np.load(args.path, allow_pickle=False, mmap_mode="r")
        if not isinstance(values, np.ndarray):
            raise ValueError("expected one NPY array")
        asset = attach_tensor(
            project,
            ws.directory(project.id),
            args.asset_id,
            values,
            parse_json(args.contract.read_bytes()),
            origin=args.origin,
            version=args.version,
        )
        return dict(revision=ws.save(project, revision), asset=asset.model_dump(mode="json"))
    if op == "import-dataset":
        from .learning import import_dataset

        ws = Workspace(args.workspace)
        project, revision = ws.load(args.project_id)
        if revision != args.revision:
            raise ValueError("stale project revision")
        fields = "asset_id origin role version key cohort partition columns fs fc quantity t0 frame time_reference"
        asset = import_dataset(
            project,
            ws.directory(project.id),
            args.path,
            **{k: getattr(args, k) for k in fields.split()},
        )
        return dict(revision=ws.save(project, revision), asset=asset.model_dump(mode="json"))
    if op in {"inspect-algorithm", "register"}:
        from .algorithms import inspect_algorithm, register_algorithm

        contract = None
        if args.contract is not None:
            if args.contract.stat().st_size > 24576:
                raise ValueError("contract exceeds 24 KiB")
            contract = parse_json(args.contract.read_bytes())
        if op == "inspect-algorithm":
            return inspect_algorithm(args.algorithm, interface=args.interface, contract=contract)
        return register_algorithm(
            Workspace(args.workspace),
            args.project_id,
            args.revision,
            args.algorithm,
            authorize_sha256=args.authorize_sha256,
            interface=args.interface,
            contract=contract,
        )
    if op == "catalog":
        registry = builtin_registry()
        return registry.describe(args.kind) if args.kind else registry.catalog()
    if op == "example":
        return _write(args.out, example().model_dump(mode="json"))
    if op == "schema":
        from .registry import schema

        return _write(args.out, schema(args.type))
    if op == "preflight":
        if args.project.stat().st_size > 1_400_000:
            raise ValueError("use data references for large arrays")
        msg = dict(
            action="preflight",
            project=parse_json(args.project.read_bytes()),
            experimentId=args.experiment,
        )
        if args.targets:
            msg["targets"] = args.targets
        result = Workspace(args.workspace).dispatch(msg)
        if result["status"] == "blocked":
            print(json.dumps(result, ensure_ascii=False))
            raise SystemExit(2)
        return result
    if op == "diff":
        return diff(_load(args.before).model_dump(), _load(args.after).model_dump())
    if op == "query":
        node, port = args.output.split(".")
        return query(args.folder, node, port, offset=args.offset, limit=args.limit)
    if op == "report":
        from .report import report

        return report(args.folder.resolve())
    if op == "verify":
        return verify(args.folder, args.sha256)
    if op == "export":
        from .report import export

        folder = args.folder.resolve()
        result = export(folder)
        result["archive"] = str(folder.parent.parent / "exports" / result["filename"])
        return result
    if op == "reproduce":
        from .reproduce import reproduce

        result = reproduce(
            args.folder, args.out, atol=args.atol, rtol=args.rtol, workspace=args.workspace
        )
        if result["status"] != "PASS":
            print(json.dumps(result, ensure_ascii=False))
            raise SystemExit(2)
        return result
    if op == "request":
        msg = parse_json(sys.stdin.read())
        if msg.get("action") in {"submit", "submit_group", "pause", "resume", "cancel"}:
            raise ValueError("background controls require a persistent Studio owner")
        return Workspace(args.workspace).dispatch(msg)
    project = _load(args.project)
    if op == "migrate":
        return _write(args.out, project.model_dump(mode="json"))
    ws = Workspace(getattr(args, "workspace", None) or args.out or args.project.parent)
    if op == "validate":
        return ws.prepare(project, args.experiment, args.targets).describe()
    if op == "estimate-group":
        from .studies import study

        return study(ws, project, 0, args.group, preview=True)
    if op == "run":
        from .engine import execute

        plan = ws.prepare(project, args.experiment, args.targets)
        result = execute(
            plan,
            args.out,
            project_id=project.id,
            project=project.model_dump(mode="json"),
            force=args.force,
        )
        result["folder"] = str(args.out / "runs" / result["runId"])
        return result
    from .studies import study

    return study(
        ws, project, 0, args.group, force=args.force, resume=args.resume, batch_size=args.batch_size
    )
