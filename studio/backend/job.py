"""Evidence directory for one Studio calculation. Never overwrite a previous request."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shlex
import subprocess
import sys
import time
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path
from uuid import uuid4

SOURCE_ROOT = Path(__file__).resolve().parents[2]
SOURCE_PIN = os.environ.get("DT_STUDIO_SOURCE_PIN")
ROOT = SOURCE_ROOT
if SOURCE_PIN is not None:
    # Only a private launcher copy can redirect data access to its original project.
    if (
        SOURCE_ROOT.parent.parts[-3:] != ("outputs", "studio", "runtime")
        or not SOURCE_ROOT.name.startswith("session-")
        or not re.fullmatch("[0-9a-f]{64}", SOURCE_PIN)
    ):
        raise RuntimeError("Unexpected Studio source location. Restart the local application.")
    ROOT = SOURCE_ROOT.parents[3]


def profile_root(root: Path, name: str) -> Path:
    """Optionally separate local runs and imports. Never accept an arbitrary path."""
    base = root / "outputs" / "studio"
    if not name:
        return base
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name) or re.fullmatch(
        r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])", name
    ):
        raise ValueError("Invalid DT_STUDIO_PROFILE. Use a short lowercase profile name.")
    path = base / "profiles" / name
    if any(p.resolve() != p for p in (path, path / "runs", path / "imports")):
        raise ValueError("Studio profile must be local to this project")
    return path


PROFILE = profile_root(ROOT, os.environ.get("DT_STUDIO_PROFILE", ""))
RUNS = PROFILE / "runs"
IMPORTS = PROFILE / "imports"
RENAME_DELAYS = tuple(min(0.25, 0.01 * 2**n) for n in range(23)) if os.name == "nt" else ()


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def configure_cpu():
    llvm = Path(sys.executable).parent / "LLVM-C.dll"
    if llvm.is_file():
        os.environ.setdefault("DRJIT_LIBLLVM_PATH", str(llvm))
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path: Path):
    # Close the handle before parsing. On Windows a simultaneous os.replace
    # may briefly deny access to the previous state during the transition.
    for delay in RENAME_DELAYS[:8]:
        try:
            raw = path.read_bytes()
            break
        except PermissionError:
            if path.name not in {"state.json", "decision.json"}:
                raise
            time.sleep(delay)
    else:
        raw = path.read_bytes()
    return json.loads(raw.decode("utf-8"))


def put_json(path: Path, data):
    raw = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    tmp = path.with_suffix(".tmp-" + uuid4().hex)
    try:
        tmp.write_text(raw + "\n", encoding="utf-8")
        # Windows can deny a rename while another process is polling the old
        # state. Keep the previous valid JSON visible until the swap succeeds.
        for delay in RENAME_DELAYS:
            try:
                tmp.replace(path)
                return path
            except PermissionError:
                time.sleep(delay)
        tmp.replace(path)
        return path
    finally:
        tmp.unlink(missing_ok=True)


def public_message(message) -> str:
    text = str(message)
    for root in (SOURCE_ROOT, ROOT):
        for form in {str(root), root.as_posix(), repr(str(root))[1:-1]}:
            text = re.sub(re.escape(form), ".", text, flags=re.I)
    return text


def new_job(request: dict, *, force_recompute=False) -> Path:
    path = RUNS / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:10])
    path.mkdir(parents=True)
    put_json(path / "request.json", request)
    stamp = now()
    simulation = request.get("scene", request["params"]).get("simulation", {})
    put_json(
        path / "state.json",
        {
            "id": path.name,
            "module": request["module"],
            "linked": "scene" in request,
            "name": request["name"],
            "requestSha256": digest(path / "request.json"),
            "created": stamp,
            "status": "queued",
            "progress": 0,
            "determinate": False,
            "stage": "Queued",
            "stageStarted": stamp,
            "stageElapsed": 0,
            "stages": [],
            "elapsed": 0,
            "heartbeat": stamp,
            "etaSeconds": None,
            "stageEtaSeconds": None,
            "cancelRequested": False,
            "forceRecompute": force_recompute,
            "cacheHits": [],
            "cacheMisses": [],
            "device": simulation.get("device", "cpu"),
            "quality": simulation.get("quality", "standard"),
            "physicalValidation": "unvalidated",
        },
    )
    return path


class JobCancelled(Exception):
    """Cancellation requested by the owner of the local queue."""


def _ticket(path):
    return path / "_private" / "decision.json"


def publish_once(candidate: Path, target: Path):
    """Publish an already-complete file atomically, refusing any existing target."""
    if candidate.parent != target.parent:
        raise ValueError("Stage the file in its destination directory")
    if os.name == "nt":
        # Windows rename is create-only, including on volumes without hard links.
        # POSIX rename replaces the winner, so use link there instead.
        os.rename(candidate, target)
    else:
        os.link(candidate, target)


def decide(path, outcome):
    """Atomically arbitrate cancellation against publishing a completed receipt.

    The other process either sees that decision or wins the race itself.
    """
    ticket = _ticket(path)
    ticket.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "emscripten":
        # The browser worker exclusively owns its in-memory filesystem. MEMFS has
        # no hard links, and cancellation terminates this worker and its filesystem.
        if not ticket.exists():
            put_json(ticket, {"outcome": outcome, "time": now()})
        return read_json(ticket)["outcome"]
    candidate = ticket.with_name(uuid4().hex + ".json")
    put_json(candidate, {"outcome": outcome, "time": now()})
    try:
        publish_once(candidate, ticket)
    except FileExistsError:
        pass
    finally:
        candidate.unlink(missing_ok=True)
    return read_json(ticket)["outcome"]


def cancellation_requested(path):
    ticket = _ticket(path)
    return ticket.is_file() and read_json(ticket)["outcome"] == "cancelled"


def seconds_since(stamp):
    return round(max(0.0, (datetime.now(UTC) - datetime.fromisoformat(stamp)).total_seconds()), 3)


class Job:
    def __init__(self, path: Path, *, on_update=None):
        self.on_update = on_update
        self.path = path.resolve(strict=True)
        self.state = read_json(self.path / "state.json")
        created = self.state.setdefault("created", now())
        self.state.setdefault("stageStarted", created)
        self.state.setdefault("stages", [])
        self.state.setdefault("stage", "Queued")
        self.started = time.monotonic() - max(self.state.get("elapsed", 0), seconds_since(created))
        self.checks: list[dict] = []
        self.commands: list[list[str]] = []
        self.cache_events: list[dict] = []
        self.cache_entries: dict[str, dict] = {}
        self.force_recompute = self.state.get("forceRecompute", False)
        self.device_identity = self.state.get("deviceIdentity", "cpu")
        self.recycle = False
        self._sample = None

    @cached_property
    def runtime(self):
        from .cache import environment

        return environment()

    @cached_property
    def runtime_key(self):
        from .cache import key_digest

        return key_digest(self.runtime)

    def cancelled(self):
        return cancellation_requested(self.path)

    def check_cancelled(self):
        if self.cancelled():
            raise JobCancelled("Cancellation requested")

    def recycle_worker(self):
        self.recycle = True

    def write(self, filename: str, data) -> Path:
        path = (self.path / filename).resolve()
        if not path.is_relative_to(self.path):
            raise ValueError("File outside run folder")
        path.parent.mkdir(exist_ok=True, parents=True)
        return put_json(path, data)

    def log(self, message):
        text = public_message(message)
        with (self.path / "log.txt").open("a", encoding="utf-8") as stream:
            stream.write(f"{now()}  {text.rstrip()}\n")

    def _stage(self):
        row = {"stage": self.state["stage"], "elapsed": seconds_since(self.state["stageStarted"])}
        if self.state.get("work"):
            row["work"] = self.state["work"]
        return row

    def update(self, **updates):
        stamp = now()
        if "stage" in updates and self.state["stage"] != updates["stage"]:
            self.state["stages"].append(self._stage())
            self.state["stageStarted"] = stamp
        self.state.update(
            updates,
            heartbeat=stamp,
            elapsed=round(time.monotonic() - self.started, 3),
            stageElapsed=seconds_since(self.state["stageStarted"]),
        )
        self.write("state.json", self.state)
        if self.on_update is not None:
            self.on_update(self.state)

    def progress(
        self,
        fraction: float | None,
        message: str,
        *,
        completed=None,
        total=None,
        unit=None,
        eta=None,
        batch_size=None,
    ):
        """Only observed counters determine stage progress. Legacy stage weights are not measurements."""
        self.check_cancelled()
        if self.state["stage"] != message:
            self._sample = None
            self.log(message)
        work = None
        remaining = None
        if completed is not None:
            if (
                not isinstance(unit, str)
                or not unit
                or completed < 0
                or not math.isfinite(completed)
            ):
                raise ValueError("Expected nonnegative work and a unit")
            if total is not None and (not math.isfinite(total) or total <= 0 or completed > total):
                raise ValueError("Invalid work total")
            work = {"completed": completed, "total": total, "unit": unit}
            if batch_size is not None:
                if not isinstance(batch_size, int) or batch_size < 1 or total is None:
                    raise ValueError("A batch count requires a positive integer size and total")
                work["batches"] = math.ceil(total / batch_size)
                work["completedBatches"] = (
                    work["batches"] if completed == total else completed // batch_size
                )
            current = time.monotonic()
            if not self._sample or self._sample[2:] != (total, unit) or completed < self._sample[1]:
                self._sample = (current, completed, total, unit)
            if total and completed > self._sample[1]:
                duration = current - self._sample[0]
                remaining = round(duration * (total - completed) / (completed - self._sample[1]), 2)
        elif total is not None or batch_size is not None:
            raise ValueError("Completed work is required with a total")
        if eta is not None and (eta < 0 or not math.isfinite(eta)):
            raise ValueError("Invalid remaining time")
        self.update(
            stage=message,
            status="running",
            determinate=bool(work and total),
            work=work,
            progress=completed / total if work and total else 0,
            stageEtaSeconds=remaining,
            etaSeconds=eta,
        )

    def cache_event(self, event):
        self.check_cancelled()
        self.cache_events.append(event)
        outcome = event["outcome"]
        if outcome in {"hit", "miss"}:
            key = "cacheHits" if outcome == "hit" else "cacheMisses"
            self.state.setdefault(key, []).append(event)
            detail = event.get("sourceId") or event.get("reason")
            self.log(f"Cache {outcome} · {event['namespace']} · {event['key'][:12]} · {detail}")
            self.update()

    def check(self, label: str, ok, detail=""):
        self.check_cancelled()
        check = {"label": label, "passed": bool(ok), "detail": str(detail)}
        self.checks.append(check)
        self.write("checks.json", self.checks)
        self.log(f"{'PASS' if ok else 'FAIL'}  {label}  {detail}")
        if not ok:
            raise ValueError(f"{label} failed. {detail}")

    def preflight(self, request="configs/indoor.yaml", *, local_scene=None):
        from deeptelecom import preflight

        details = preflight(request, device="cpu", execution=True, local_scene=local_scene)
        self.log("SDK CPU execution preflight passed")
        self.write("preflight.json", details)
        return details

    def command(self, args, *, timeout=900, cwd=ROOT):
        self.check_cancelled()
        argv = [str(a) for a in args]
        public = [public_message(s) for s in argv]
        if argv[0] == sys.executable:
            public[0] = "python"
        self.commands.append(public)
        self.write("commands.json", self.commands)
        self.log("$ " + shlex.join(public))
        from .environment import child_environment

        p = subprocess.run(
            argv,
            env=child_environment(),
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.check_cancelled()
        for value in [p.stdout, p.stderr]:
            if value:
                self.log(value)
        if p.returncode:
            raise RuntimeError(f"Command failed ({p.returncode}). {(p.stderr or p.stdout)[-1200:]}")
        return p.stdout

    def python(self, *args, **kwargs):
        return self.command([sys.executable, *args], **kwargs)

    def cli(self, *args, **kwargs):
        return self.python("-m", "deeptelecom", *args, **kwargs)

    def finish(self, results: dict, *, managed=False):
        from .cache import SCHEMA, environment, key_digest

        self.progress(None, "Verifying results")
        if not self.checks or not all(item["passed"] for item in self.checks):
            raise RuntimeError("Missing or failed readback checks")
        self.write("result.json", results)
        readback = read_json(self.path / "result.json")
        if not readback or not isinstance(readback, dict):
            raise ValueError("Missing result data")
        self.log(f"Readback passed ({len(self.checks)} checks)")
        self.progress(None, "Saving artifacts")
        entries = {}
        for file in sorted(self.path.rglob("*")):
            rel = file.relative_to(self.path).as_posix()
            if rel in {"manifest.json", "state.json", "worker.log"} or rel.startswith("_private/"):
                continue
            if file.is_file() and file.resolve().is_relative_to(self.path):
                self.check_cancelled()
                entries[rel] = {"bytes": file.stat().st_size, "sha256": digest(file)}
        request = read_json(self.path / "request.json")
        if entries["request.json"]["sha256"] != self.state.get("requestSha256"):
            raise RuntimeError("Request changed after submission")
        if environment() != self.runtime:
            raise RuntimeError("Source or dependency versions changed during execution")
        manifest = {
            "schema": "deeptelecom-studio-run-v1",
            "sdk": self.runtime["dependencies"]["sdk"],
            "python": self.runtime["dependencies"]["python"],
            "id": self.path.name,
            "module": self.state["module"],
            "created": self.state["created"],
            "completed": now(),
            "physicalValidation": "unvalidated",
            **self.runtime,
            "requestKey": key_digest(request),
            "forceRecompute": self.force_recompute,
            "deviceIdentity": self.device_identity,
            "device": self.state.get("device", "cpu"),
            "quality": self.state.get("quality", "standard"),
            "cacheSchema": SCHEMA,
            "cacheEntries": self.cache_entries,
            "cacheEvents": self.cache_events,
            "cacheHits": self.state.get("cacheHits", []),
            "stages": [*self.state["stages"], self._stage()],
            "workerPid": self.state.get("workerPid"),
            "executionMode": self.state.get("executionMode", "direct"),
            "replay": f"python -m studio.backend.worker --replay {self.path.name}",
            "files": entries,
        }
        if "controlPlan" in self.state or "control-plan.json" in entries:
            from .control import validate_publication

            validate_publication(self, manifest)
        if decide(self.path, "done") != "done":
            raise JobCancelled("Cancellation requested")
        self.write("manifest.json", manifest)
        # Managed jobs stay running until the supervisor sees a clean reply/exit.
        if not managed:
            self.publish()

    def publish(self):
        manifest = read_json(self.path / "manifest.json")
        if (
            manifest["id"] != self.path.name
            or self.state["status"] != "running"
            or read_json(_ticket(self.path))["outcome"] != "done"
        ):
            raise ValueError("Run is not awaiting publication")
        self.update(
            status="done",
            stage="Completed",
            progress=1,
            determinate=True,
            work=None,
            etaSeconds=0,
            stageEtaSeconds=None,
            completed=now(),
            checks=len(read_json(self.path / "checks.json")),
            files=len(manifest["files"]),
            manifestSha256=digest(self.path / "manifest.json"),
        )

    def cancel(self):
        if self.state["status"] in {"done", "failed", "cancelled"}:
            return
        if decide(self.path, "cancelled") != "cancelled":
            return
        self.log("Cancelled")
        self.update(
            status="cancelled",
            stage="Cancelled",
            cancelRequested=True,
            determinate=False,
            etaSeconds=None,
            stageEtaSeconds=None,
            completed=now(),
        )

    def fail(self, exc):
        if self.state["status"] in {"done", "failed", "cancelled"}:
            return
        if decide(self.path, "failed") == "cancelled":
            self.cancel()
            return
        error = public_message(exc)[:1600] or type(exc).__name__
        self.log("FAILED  " + error)
        self.update(
            status="failed",
            stage="Failed",
            error=error,
            completed=now(),
            determinate=False,
            etaSeconds=None,
            stageEtaSeconds=None,
        )
