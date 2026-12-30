"""Revisioned project storage shared by local API clients and the Studio owner."""

from __future__ import annotations

import os
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

from .engine import execute, summary
from .graph import compile_graph
from .project import Node, Project, Ref, diff
from .registry import builtin_registry, example
from .storage import canonical, checked_id, digest, local, manifest_at, query, read, store, verify

_LOCK = threading.RLock()


@contextmanager
def exclusive(folder):
    """Serialize compare-and-swap across the desktop process and local CLI clients."""
    with _LOCK:
        folder.mkdir(exist_ok=True, parents=True)
        if sys.platform == "emscripten":
            yield
            return
        with local(folder, "project.lock").open("a+b") as lock:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX)
            yield


def _revision(revision):
    if type(revision) is not int or revision < 0:
        raise ValueError("provide the current revision from get")
    return revision


def apply_edits(project, experiment_id, edits):
    if not isinstance(edits, list) or not 1 <= len(edits) <= 256:
        raise ValueError("expected 1..256 graph edits")
    copy = project.model_copy(deep=True)
    e = copy.experiment(experiment_id)
    for change in edits:
        if not isinstance(change, dict):
            raise ValueError("invalid edit")
        op = change.get("op")
        fields = {k: v for k, v in change.items() if k != "op"}
        if op == "add":
            node = Node.model_validate(fields)
            if any(n.id == node.id for n in e.nodes):
                raise ValueError("duplicate node id")
            e.nodes.append(node)
        elif op == "remove":
            e.remove(fields["id"])
        elif op == "replace":
            e.replace(fields["id"], fields["kind"], **fields.get("params", {}))
        elif op == "configure":
            e.node(fields["id"]).params.update(fields["params"])
        elif op == "connect":
            e.connect(**fields)
        elif op == "disconnect":
            target = fields["target"]
            if not any(edge.target == target for edge in e.edges):
                raise ValueError("no such connection")
            e.edges = [edge for edge in e.edges if edge.target != target]
        elif op == "bind":
            e.bindings[fields["target"]] = fields["source"]
        elif op == "unbind":
            del e.bindings[fields["target"]]
        else:
            raise ValueError("unknown graph edit")
    return Project.load(copy.model_dump(mode="json"))


class Workspace:
    def __init__(self, root, *, web=False):
        self.root = local(Path(root))
        self.web = web
        self.registry = builtin_registry(web=web)

    def directory(self, pid):
        return local(self.root, "projects", digest(Ref.validate_python(pid)))

    def list(self):
        entries = []
        root = local(self.root, "projects")
        for entry in root.glob("*/head.json"):
            item = read(local(root, entry.parent.name, "head.json"))
            if self.directory(item["id"]) != entry.parent:
                raise ValueError("project identity mismatch")
            entries.append((entry.stat().st_mtime_ns, item))
        entries.sort(key=lambda entry: entry[0], reverse=True)
        return {"projects": [item for _, item in entries]}

    def load(self, pid, revision=None):
        folder = self.directory(pid)
        head = local(folder, "head.json")
        if not head.exists():
            if pid == "main" and revision in (None, 0):
                return example(), 0
            raise ValueError("unknown project")
        latest = read(head)
        rev = latest["revision"] if revision is None else _revision(revision)
        if not 1 <= rev <= latest["revision"]:
            raise ValueError("unknown project revision")
        record = read(local(folder, f"v{rev}.json"))
        if digest(record["project"]) != record["sha256"] or record["project"]["id"] != pid:
            raise ValueError("project checksum or identity mismatch")
        return Project.load(record["project"]), rev

    def save(self, project: Project, revision: int):
        document = project.model_dump(mode="json")
        Project.load(document)
        if len(canonical(document)) > 1_400_000:
            raise ValueError("project too large, store tensors as dataset references")
        if self.web:
            self._web_check(project)
        folder = self.directory(project.id)
        if not self.web and (project.algorithms or project.datasets or project.models):
            from .portable import verify_assets

            verify_assets(project, folder)
        head = local(folder, "head.json")
        with exclusive(folder):
            current = read(head)["revision"] if head.exists() else 0
            if current != _revision(revision):
                raise ValueError(f"stale project revision, reload revision {current}")
            new = current + 1
            store(local(folder, f"v{new}.json"), dict(project=document, sha256=digest(document)))
            store(head, dict(id=project.id, name=project.name, revision=new))
        return new

    def _web_check(self, project):
        if project.algorithms or project.datasets or project.models or project.groups:
            raise ValueError("local-only project assets or studies")
        for scene in project.scenes:
            if scene.format == "components-v1":
                continue
            raw = scene.data.get("scene", scene.data)
            if (
                scene.format != "studio-0.4"
                or not isinstance(raw, dict)
                or raw.get("map")
                or not isinstance(raw.get("simulation"), dict)
                or raw["simulation"].get("backend") != "analytic"
            ):
                raise ValueError("browser supports procedural CPU scenes only")
        for e in project.experiments:
            if e.schedule.mode != "batch":
                raise ValueError("browser supports offline batches only")
            for n in e.nodes:
                self.registry.resolve(n.kind, n.version)
            if e.budget.device != "cpu":
                raise ValueError("browser requires CPU")

    def _runs(self, pid):
        root = local(self.directory(pid), "runs")
        recent = sorted(
            root.glob("*/receipt.json"), key=lambda f: f.stat().st_mtime_ns, reverse=True
        )[:20]
        keys = ("runId", "experimentId", "status", "revision", "created")
        return [
            {k: m[k] for k in keys}
            for m in (manifest_at(local(root, checked_id(f.parent.name))) for f in recent)
        ]

    def record(self, project, revision):
        from .service import active_jobs

        return dict(
            project=project.model_dump(mode="json"),
            revision=revision,
            runs=self._runs(project.id),
            activeJobs=active_jobs(self.directory(project.id)),
        )

    def registry_for(self, project, experiment):
        if self.web:
            self._web_check(project)
        registry = self.registry.copy()
        if experiment and experiment.scene:
            from . import links

            scene = next(s for s in project.scenes if s.id == experiment.scene)
            registry.nodes["scene.channel"] = links.channel(scene, experiment.clocks)
            registry.nodes["scene.sensors"] = links.sensors(scene, experiment.clocks)
            if "scene.camera" in registry.nodes:
                from . import optics

                registry.nodes["scene.camera"] = optics.camera(scene, experiment.clocks)
            if "scene.echo" in registry.nodes:
                from . import echoes

                registry.nodes["scene.echo"] = echoes.echo(scene, experiment.clocks)
            if "scene.observe" in registry.nodes:
                from . import network

                registry.nodes["scene.observe"] = network.monitor(scene, experiment.clocks)
        if project.datasets or project.models:
            from . import learning, tensors

            for asset in (*project.datasets, *project.models):
                if asset.origin.startswith(tensors.PREFIX):
                    for d in tensors.definitions(self.directory(project.id), asset):
                        registry.register(d)

            for d in learning.definitions(project, self.directory(project.id)):
                if d.kind not in registry.nodes:
                    raise ValueError("unregistered dataset reader")
                if d.implementation != "unversioned" or d.purpose == "source":
                    registry.nodes[d.kind] = d
        if project.algorithms:
            from .algorithms import definition

            for asset in project.algorithms:
                registry.register(definition(self.directory(project.id), asset))
        return registry

    def prepare(self, project, eid, targets=None):
        e = project.experiment(eid)
        plan = compile_graph(e, self.registry_for(project, e), targets=targets)
        if self.web and (
            plan.estimates["memory_bytes"] > 64 << 20
            or plan.estimates["disk_bytes"] > 32 << 20
            or sum(
                step.outputs["cfr"].nbytes // 16 * step.params.path_slots
                for step in plan.steps
                if step.definition.kind == "scene.channel"
            )
            > 16_000_000
        ):
            raise ValueError("browser resource budget exceeded, use the local runner")
        return plan

    def dispatch(self, msg: dict, *, mode="agent"):
        from .service import dispatch

        return dispatch(self, msg, mode)

    def perform(self, action, args):
        if action == "schema":
            from .registry import schema

            return schema(args.get("type", "project"))
        if action in {"preflight", "verify_preflight"}:
            from . import preflight

            if action == "preflight":
                return preflight.request(self, args)
            return preflight.verify(self, args["checkId"], args["sha256"])
        if action == "examples":
            from .gallery import examples

            return examples(args.get("id"))
        if action == "list":
            return self.list()
        pid = args.get("projectId", "main")
        eid = args.get("experimentId", "main")
        rev = args.get("revision")
        folder = self.directory(pid)
        if action == "catalog":
            registry = self.registry
            if "projectId" in args:
                project, _ = self.load(pid)
                registry = self.registry_for(
                    project, project.experiment(eid) if "experimentId" in args else None
                )
            if "template" in args:
                from .templates import traffic, uav_ris

                for p in (example(), traffic(), uav_ris()):
                    if args["template"] == p.id:
                        return p.model_dump(mode="json")
                raise ValueError("unknown template")
            if "kind" in args:
                return registry.describe(args["kind"])
            compact = args.get("compact", False)
            if type(compact) is not bool:
                raise ValueError("catalog compact must be boolean")
            return registry.catalog(compact=compact)
        if action == "get":
            return self.record(*self.load(pid, rev))
        if action == "frame":
            from .preview import camera_frame

            return camera_frame(
                local(folder, "runs", checked_id(args["runId"])),
                args["output"],
                args.get("frame", 0),
            )
        if action == "raster":
            from .preview import raster

            return raster(
                local(folder, "runs", checked_id(args["runId"])), args["output"], args.get("mask")
            )
        if action in {"list_groups", "group_result", "verify_group"}:
            from .checkpoints import list_groups, load_group, verify_group

            if action == "list_groups":
                return list_groups(folder, pid)
            lookup = load_group if action == "group_result" else verify_group
            return lookup(
                folder, args["groupRunId"], project_id=pid, expected_sha256=args.get("sha256")
            )
        if action == "save":
            project = Project.load(args["project"])
            if pid != project.id and "projectId" in args:
                raise ValueError("project id mismatch")
            return self.record(project, self.save(project, rev))
        if action == "diff":
            before, _ = self.load(pid, _revision(args["fromRevision"]))
            after, _ = self.load(pid, rev)
            return {"changes": diff(before.model_dump(), after.model_dump())}
        if action in {"result", "verify", "query", "spectrum", "replay", "report", "export"}:
            directory = local(folder, "runs", checked_id(args["runId"]))
            if action == "spectrum":
                from .storage import spectrum

                return spectrum(
                    directory,
                    args["output"],
                    offset=args.get("offset", 0),
                    limit=args.get("limit", 1024),
                )
            if action == "verify":
                return verify(directory, args.get("sha256"))
            if action == "query":
                return query(
                    directory,
                    args["node"],
                    args["port"],
                    offset=args.get("offset", 0),
                    limit=args.get("limit", 64),
                )
            m = manifest_at(directory, args.get("sha256"))
            if action == "result":
                return summary(m)
            if action in {"report", "export"}:
                from .report import export, report

                return report(directory) if action == "report" else export(directory)
            verify(directory)
            project = Project.load(m["project"])
            e = project.experiment(m["experimentId"])
            plan = compile_graph(e, self.registry_for(project, e), targets=m["targets"])
            result = execute(
                plan,
                folder,
                project_id=pid,
                revision=m["revision"],
                force=True,
                project=m["project"],
                parent=m["runId"],
            )
            result["identical"] = digest(result["outputs"]) == digest(m["outputs"])
            return result
        if action == "validate":
            from .preflight import candidate, resolve

            project = resolve(args, *candidate(self, args))
            return self.prepare(project, eid, args.get("targets")).describe()
        project, current = self.load(pid)
        if current != _revision(rev):
            raise ValueError(f"stale project revision, reload revision {current}")
        if action == "propose_algorithm":
            from .algorithms import propose

            return propose(
                self,
                project,
                args["source"],
                args.get("interface", "waveform"),
                args.get("contract"),
            )
        if action == "edit":
            edited = apply_edits(project, eid, args["edits"])
            return self.record(edited, self.save(edited, rev))
        if action in {"group", "estimate_group", "submit_group", "resume_group"}:
            from .checkpoints import load_group
            from .studies import study

            if ("groupRunId" in args) == ("groupId" in args):
                raise ValueError("provide a groupId or groupRunId")
            resume = None
            if "groupRunId" in args:
                resume = checked_id(args["groupRunId"])
                doc = load_group(folder, resume, project_id=pid)
                if doc["revision"] != current or doc["status"] not in {
                    "running",
                    "cancelled",
                    "interrupted",
                    "paused",
                }:
                    raise ValueError("study is not resumable at the current revision")
                gid = doc["group"]["id"]
            else:
                gid = args["groupId"]
            if action == "submit_group":
                from .service import submit_group

                return submit_group(
                    self, project, current, gid, resume=resume, force=args.get("force", False)
                )
            return study(
                self,
                project,
                current,
                gid,
                preview=action == "estimate_group",
                force=args.get("force", False),
                resume=resume,
                batch_size=args.get("batchSize"),
            )
        plan = self.prepare(project, eid, args.get("targets"))
        opts = dict(
            project_id=pid,
            revision=current,
            project=project.model_dump(mode="json"),
            force=args.get("force", False),
        )
        if action == "submit":
            from .service import submit

            return submit(folder, plan, opts)
        if action == "run":
            return execute(plan, folder, **opts)
        raise ValueError("unknown experiment action")
