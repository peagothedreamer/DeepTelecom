"""Bounded, cooperative job control for the long-lived local Studio owner."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Literal

from .engine import execute
from .storage import checked_id, uid

READ = {
    "schema": "type",
    "verify_preflight": "checkId sha256",
    "catalog": "kind projectId experimentId compact template",
    "examples": "id",
    "list": "",
    "get": "projectId revision",
    "validate": "projectId experimentId revision project targets",
    "query": "projectId runId node port offset limit",
    "spectrum": "projectId runId output offset limit",
    "result": "projectId runId sha256",
    "verify": "projectId runId sha256",
    "report": "projectId runId",
    "status": "projectId runId",
    "diff": "projectId revision fromRevision",
    "estimate_group": "projectId revision groupId",
    "list_groups": "projectId",
    "group_result": "projectId groupRunId sha256",
    "verify_group": "projectId groupRunId sha256",
}
EDIT = {
    "save": "projectId revision project",
    "edit": "projectId experimentId revision edits",
    "propose_algorithm": "projectId revision source interface contract",
}
RUN = {
    "preflight": "projectId experimentId revision project targets",
    "run": "projectId experimentId revision targets force",
    "submit": "projectId experimentId revision targets force",
    "replay": "projectId runId sha256",
    "group": "projectId revision groupId force batchSize",
    "resume_group": "projectId revision groupRunId batchSize",
    "submit_group": "projectId revision groupId groupRunId force",
    "pause": "projectId runId",
    "resume": "projectId runId",
    "cancel": "projectId runId",
    "export": "projectId runId",
}
WEB = frozenset({"catalog", "list", "get", "save", "validate", "run", "result", "verify", "query"})
Action = Literal[*tuple(READ | EDIT | RUN)]
JOBS = {}
LOCK = threading.RLock()
SLOTS = threading.BoundedSemaphore(1)


@dataclass
class Control:
    folder: object
    run_id: str
    experiment_id: str
    revision: int
    group_id: str | None = None
    state: str = "queued"
    error: str = ""
    paused: bool = False
    cancelled: bool = False
    condition: threading.Condition = field(default_factory=threading.Condition)

    def view(self):
        return {
            **({"groupId": self.group_id} if self.group_id else {}),
            "runId": self.run_id,
            "status": self.state,
            "error": self.error,
            "experimentId": self.experiment_id,
            "revision": self.revision,
        }

    def check(self):
        with self.condition:
            while self.paused and not self.cancelled:
                self.state = "paused"
                self.condition.wait()
            if self.cancelled:
                raise InterruptedError("cancelled at a node checkpoint")
            self.state = "running"

    def action(self, action):
        with self.condition:
            if action == "status":
                return self.view()
            if self.state in {"completed", "failed", "cancelled"}:
                raise ValueError("job has ended")
            if action == "cancel":
                self.cancelled = True
                self.state = "cancelling"
            elif not self.cancelled:
                self.paused = action == "pause"
                self.state = "pausing" if self.paused else "resuming"
            self.condition.notify_all()
            return self.view()


def active_jobs(folder):
    with LOCK:
        return [
            job.view()
            for job in JOBS.values()
            if job.folder == folder and job.state not in {"completed", "failed", "cancelled"}
        ]


def submit(folder, plan, opts):
    job = Control(folder, uid(), plan.experiment.id, opts["revision"])
    return _enqueue(job, lambda: execute(plan, folder, run_id=job.run_id, check=job.check, **opts))


def submit_group(ws, project, revision, group_id, *, resume=None, force=False):
    from .studies import study

    group = next((g for g in project.groups if g.id == group_id), None)
    if not group:
        raise ValueError("unknown study")
    if resume is not None and force:
        raise ValueError("force requires a new study")
    job = Control(ws.directory(project.id), resume or uid(), group.experimentId, revision, group.id)
    return _enqueue(
        job,
        lambda: study(
            ws,
            project,
            revision,
            group.id,
            group_run_id=job.run_id,
            resume=resume,
            force=force,
            check=job.check,
        ),
    )


def _enqueue(job, run):
    with LOCK:
        active = [j for j in JOBS.values() if j.state not in {"completed", "failed", "cancelled"}]
        if len(active) >= 8:
            raise ValueError("experiment queue is full")
        if any(j.run_id == job.run_id for j in active):
            raise ValueError("job is already active")
        if len(JOBS) >= 128:
            oldest = next(
                k for k, v in JOBS.items() if v.state in {"completed", "failed", "cancelled"}
            )
            JOBS.pop(oldest)
        JOBS[job.run_id] = job

    def worker():
        try:
            with SLOTS:
                run()
            job.state = "completed"
        except InterruptedError:
            job.state = "cancelled"
        except Exception as exc:
            job.error = (
                str(exc)[:300]
                if isinstance(exc, (ValueError, TimeoutError))
                else type(exc).__name__
            )
            job.state = "failed"

    threading.Thread(target=worker, daemon=True, name="Experiment " + job.run_id[:8]).start()
    return job.view()


def dispatch(workspace, msg, mode):
    if not isinstance(msg, dict) or not isinstance(msg.get("action"), str):
        raise ValueError("expected an experiment action")
    action = msg["action"]
    allowed = READ.copy()
    if not workspace.web:
        allowed["raster"] = "projectId runId output mask"
        allowed["frame"] = "projectId runId output frame"
    if mode in {"edit", "agent"}:
        allowed.update(EDIT)
    if mode == "agent":
        allowed.update(RUN)
    if (
        mode not in {"ask", "edit", "agent"}
        or action not in allowed
        or workspace.web
        and action not in WEB
    ):
        raise ValueError("unknown or unauthorized experiment action")
    args = {k: v for k, v in msg.items() if k != "action"}
    if set(args) - set(allowed[action].split()):
        raise ValueError(f"unexpected fields for {action}")
    if "targets" in args and (
        not isinstance(args["targets"], list)
        or not all(isinstance(t, str) for t in args["targets"])
    ):
        raise ValueError("expected target node ids")
    if "force" in args and type(args["force"]) is not bool:
        raise ValueError("expected boolean force")
    if action in {"pause", "resume", "cancel", "status"}:
        with LOCK:
            job = JOBS.get(checked_id(args["runId"]))
        if not job or job.folder != workspace.directory(args.get("projectId", "main")):
            if action == "status":
                from .storage import local

                folder = workspace.directory(args.get("projectId", "main"))
                if local(folder, "studies", args["runId"] + ".json").is_file():
                    result = workspace.perform(
                        "group_result",
                        {"projectId": args.get("projectId", "main"), "groupRunId": args["runId"]},
                    )
                    return {
                        "runId": args["runId"],
                        "groupId": result["group"]["id"],
                        "status": result["status"],
                    }
                result = workspace.perform("result", args)
                return {"runId": result["runId"], "status": result["status"]}
            raise ValueError("unknown or inactive job")
        return job.action(action)
    if action in {"run", "group", "resume_group", "replay"} and not workspace.web:
        if not SLOTS.acquire(blocking=False):
            raise ValueError(
                "experiment runner busy, use submit to queue or retry after completion"
            )
        try:
            return workspace.perform(action, args)
        finally:
            SLOTS.release()
    return workspace.perform(action, args)
