"""Archive explicit preflight requests without creating a run or accepting a substitute model."""

from __future__ import annotations

from pydantic import ValidationError

from .engine import environment, source_digest
from .project import Project
from .storage import canonical, checked_id, digest, local, now, read, store, uid


def _brief(exc):
    if isinstance(exc, ValidationError):
        first = exc.errors(include_input=False, include_url=False)[0]
        return ".".join(map(str, first["loc"])) + ": " + first["msg"]
    if isinstance(exc, OSError):
        return type(exc).__name__ + ": check the local dependency and asset paths"
    return str(exc)[:768]


def candidate(ws, args):
    """Resolve the draft or saved revision once so preview and preflight see the same input."""
    revision = None
    raw = args.get("project")
    if "project" not in args:
        saved, revision = ws.load(args.get("projectId", "main"))
        raw = saved.model_dump(mode="json")
    if len(canonical(raw)) > 1_400_000:
        raise ValueError("use references for large arrays")
    return raw, revision


def resolve(args, raw, revision):
    project = Project.load(raw)
    if "projectId" in args and project.id != args["projectId"]:
        raise ValueError("project id mismatch")
    if "revision" in args:
        from .workspace import _revision

        if revision is None:
            raise ValueError("draft projects are unversioned")
        if _revision(args["revision"]) != revision:
            raise ValueError(f"stale project revision, reload revision {revision}")
    return project


def request(ws, args):
    """Pin a draft or a saved revision, then use exactly the run compiler."""
    eid = args.get("experimentId", "main")
    requested = args.get("projectId", "main")
    raw, revision = candidate(ws, args)
    document = dict(
        version=1,
        checkId=uid(),
        created=now(),
        projectId=requested if revision is not None else None,
        revision=revision,
        requestedRevision=args.get("revision"),
        projectSha256=digest(raw),
        experimentId=eid,
        targets=args.get("targets"),
        sourceSha256=source_digest(),
        physicalValidation="unvalidated",
        executed=False,
    )
    try:
        p = resolve(args, raw, revision)
        document["projectId"] = p.id
        e = p.experiment(eid)
        document.update(
            seed=e.seed,
            budget=e.budget.model_dump(),
            nodes={n.id: n.kind for n in e.nodes},
        )
        plan = ws.prepare(p, eid, args.get("targets"))
        document.update(
            status="ready",
            estimates=plan.estimates,
            environment=environment(plan),
            order=[s.node.id for s in plan.steps],
        )
    except (ValueError, ImportError, OSError, RuntimeError) as exc:
        document.update(status="blocked", reason=_brief(exc))
    # Never expose the archived draft to agent readers via this action.
    folder = local(ws.root, "checks", document["checkId"])
    folder.mkdir(exist_ok=False, parents=True)
    store(local(folder, "project.json"), raw)
    store(local(folder, "check.json"), document)
    return {**document, "sha256": digest(document)}


def verify(ws, check_id, expected):
    folder = local(ws.root, "checks", checked_id(check_id))
    result = read(local(folder, "check.json"))
    if (
        not isinstance(expected, str)
        or digest(result) != expected
        or result.get("checkId") != check_id
        or result.get("projectSha256") != digest(read(local(folder, "project.json")))
    ):
        raise ValueError("preflight checksum or identity mismatch")
    return {**result, "sha256": expected}
