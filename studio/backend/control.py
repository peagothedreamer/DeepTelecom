"""Per-turn authorization over the existing Studio queue. No second solver or task pool."""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field

from . import catalog
from . import control_evidence as evidence
from . import control_native as native
from . import control_protocol as wire
from .cache import environment, key_digest
from .job import put_json, read_json
from .receipts import run_state, verified_manifest


@dataclass
class Turn:
    control: wire.Start
    native_command: str | None = None
    created: float = field(default_factory=time.monotonic)
    stopped: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    simulations: int = 0
    tools: int = 0
    output: int = 0
    planned: tuple | None = None
    active: str | None = None
    timer: threading.Timer | None = None

    @property
    def budget(self):
        return self.control.budget

    @property
    def remaining(self):
        return self.created + self.budget.seconds - time.monotonic()

    def check(self):
        if self.stopped.is_set() or self.remaining <= 0:
            raise ValueError("Studio turn cancelled or timed out")
        if self.output >= self.budget.bytes:
            raise ValueError("Studio output budget exhausted")

    def settle(self):
        if self.active:
            path = catalog.job_path(self.active)
            state = run_state(path)
            if state["status"] in ("running", "queued"):
                raise ValueError("Wait for the previous experiment in this turn")
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if state["status"] == "done":
                self.output += payload_bytes(verified_manifest(path))
            self.active = None
        self.check()


_TURNS: dict[str, Turn] = {}
_LOCK = threading.Lock()


def payload_bytes(manifest):
    return sum(item["bytes"] for item in manifest["files"].values())


def start(data):
    control = wire.parse(wire.Start, data)
    command = native.check_session(control)
    with _LOCK:
        for ticket, turn in list(_TURNS.items()):
            if turn.stopped.is_set() or turn.remaining <= 0:
                turn.stopped.set()
                del _TURNS[ticket]
        if len(_TURNS) >= 64:
            raise ValueError("Too many simultaneous Studio turns")
        ticket = secrets.token_hex(32)
        _TURNS[ticket] = Turn(control, native_command=command)
    return dict(ticket=ticket)


def get(ticket):
    with _LOCK:
        turn = _TURNS.get(ticket)
    if turn is None:
        raise ValueError("Unknown or expired Studio ticket")
    turn.check()
    return turn


def _cancel(rid):
    from .server import cancel

    try:
        cancel(rid)
    except (OSError, ValueError):
        # A terminal receipt wins the atomic cancel/commit decision.
        pass


def end(data):
    msg = wire.parse(wire.End, data)
    with _LOCK:
        turn = _TURNS.pop(msg.ticket, None)
    if turn is not None:
        turn.stopped.set()
        with turn.lock:
            if turn.active and msg.cancel:
                _cancel(turn.active)
            # A disconnected client must not lift the job deadline.
            if turn.timer and (
                msg.cancel
                or run_state(catalog.job_path(turn.active))["status"] not in {"running", "queued"}
            ):
                turn.timer.cancel()
    return {"closed": True}


def _required_simulations(request):
    """Count submitted variants, including standalone corpus, replay and paired controls."""
    if "scene" in request:
        return 1
    module = request["module"]
    if module == "dataset":
        return request["params"]["flights"] * 3
    # Three splits × two conditions, two batch outputs, one independent replay.
    return {"reproduce": 9, "weather": 2}.get(module, 1)


def _review(turn, msg, previous=None):
    request, force = catalog.submission(msg.request)
    module = request["module"]
    settings = request["params"]
    scene = request.get("scene", settings if module == "scene" else {})
    simulation = scene.get("simulation", {})
    device = simulation.get("device", "cpu")
    if device not in turn.budget.devices:
        raise ValueError("Compute device is outside this turn's budget")
    if simulation.get("backend") == "sionna":
        from .solver import capabilities

        status = capabilities()
        if not status["sionna"]:
            raise ValueError(status["sionnaReason"])
    prior = None
    parent_pin = msg.parentPin
    if msg.parentId:
        prior, _, _, parent_pin = evidence.validated_archive(catalog.RUNS, msg.parentId, parent_pin)
        if prior["module"] != module or ("scene" in prior) != ("scene" in request):
            raise ValueError("Parent module or scope mismatch")
    elif parent_pin is not None:
        raise ValueError("Parent manifest pin requires a parent run ID")
    amount = _required_simulations(request)
    remaining = turn.budget.bytes - turn.output
    if turn.control.mode == "agent" and turn.simulations + amount > turn.budget.simulations:
        raise ValueError("Simulation budget exceeded")
    changes, fixed = evidence.differences(prior, request) if prior else ([], [])
    if remaining is not None and len(wire.encoded(request)) >= remaining:
        raise ValueError("Output budget cannot hold the submitted configuration")
    # The nonce binds approval to this specific preview. Recompilation reuses only it and its deadline.
    data = dict(
        schema="studio-control-plan-v1",
        nonce=previous["nonce"] if previous else secrets.token_hex(16),
        expires=previous["expires"] if previous else time.time() + turn.remaining,
        mode=turn.control.mode,
        source=turn.control.source,
        sessionSha256=key_digest(turn.control.session),
        module=module,
        device=device,
        runtimeKey=key_digest(environment()),
        forceRecompute=force,
        requestSha256=key_digest(request),
        parentId=msg.parentId,
        parentPin=parent_pin,
        budget=turn.budget.model_dump(),
        remainingBytes=remaining,
        simulations=amount,
        requiresApproval=(
            amount + turn.simulations > 1
            or device == "gpu"
            or module == "signal"
            and settings.get("waveform", "MATLAB LTE") == "MATLAB LTE"
        ),
        changes=changes,
        fixed=fixed,
        physicalValidation="unvalidated",
        networkActions=[],
        uploads=[],
    )
    turn.check()
    return request, {**data, "pin": key_digest(data)}


def plan(data):
    msg = wire.parse(wire.Plan, data)
    turn = get(msg.ticket)
    with turn.lock:
        turn.settle()
        turn.planned = None
        if turn.tools >= turn.budget.tools:
            raise ValueError("Studio tool budget exhausted")
        turn.tools += 1
        _, proposal = _review(turn, msg)
        turn.planned = msg, proposal
        return proposal


def submit(data):
    from .server import submit as enqueue

    msg = wire.parse(wire.Submit, data)
    turn = get(msg.ticket)
    with turn.lock:
        turn.settle()
        if turn.control.mode != "agent":
            raise ValueError("Only Agent mode can start an experiment")
        native.require_command(turn.control, turn.native_command)
        if not turn.planned or turn.planned[1]["pin"] != msg.pin:
            raise ValueError("Review the current proposal before starting this experiment")
        preview, proposal = turn.planned
        if proposal["requiresApproval"] and not msg.approved:
            raise ValueError("Explicit approval required for this experiment")
        turn.planned = None
        request, current = _review(turn, preview, proposal)
        if proposal != current:
            raise ValueError("Configuration, parent, or software changed since review")
        if current["device"] == "gpu":
            from .device_gate import require_gpu

            try:
                require_gpu()
            except RuntimeError as exc:
                raise ValueError("GPU preflight failed") from exc
        turn.check()
        job = enqueue(
            {**request, "forceRecompute": current["forceRecompute"]},
            before_queue=lambda path, normalized: attach(path, normalized, current),
        )
        turn.simulations += current["simulations"]
        turn.active = job["id"]
        turn.timer = threading.Timer(max(0, turn.remaining), _cancel, (job["id"],))
        turn.timer.daemon = True
        turn.timer.start()
        return job


def attach(path, request, record):
    """Bind the already-normalized job to the controller decision before queue publication."""
    if key_digest(request) != record["requestSha256"]:
        raise ValueError("Submitted request changed after approval")
    put_json(path / "control-plan.json", record)
    state = read_json(path / "state.json")
    put_json(path / "state.json", {**state, "controlPlan": record["pin"]})


def validate_publication(job, manifest):
    """Final worker-side guard before the existing atomic success decision."""
    record = evidence.read_plan(job.path, read_json(job.path / "request.json"), manifest)
    if record["pin"] != job.state.get("controlPlan") or record["runtimeKey"] != job.runtime_key:
        raise ValueError("Studio plan or worker runtime changed")
    if record["source"] != "native" or record["device"] not in record["budget"]["devices"]:
        raise ValueError("Invalid local Studio approval")
    if payload_bytes(manifest) > record["remainingBytes"]:
        raise ValueError("Experiment output budget exceeded")
    if time.time() > record["expires"]:
        raise ValueError("Studio experiment timed out during execution")
    if record["parentId"]:
        evidence.validated_archive(job.path.parent, record["parentId"], record["parentPin"])


def verify(data):
    return evidence.verify(catalog.RUNS, wire.parse(wire.Verify, data))


def post(handler, path, raw):
    from .server import ClientDenied

    action = path.removeprefix("/api/control/")
    if action == "cli":
        if handler.headers.get("Origin") or not native.authorized(
            handler.headers.get("X-Studio-Native")
        ):
            raise ClientDenied("Local CLI authorization required")
        return handler.respond(native.cli(wire.decode(raw)))
    routes = {
        "connect": native.connect,
        "poll": native.poll,
        "reply": native.reply,
        "start": start,
        "plan": plan,
        "submit": submit,
        "verify": verify,
        "end": end,
    }
    if action not in routes or not native.mode():
        raise FileNotFoundError()
    if not handler.headers.get("Origin"):
        raise ClientDenied("Use a same-origin Studio tab")
    return handler.respond(routes[action](wire.decode(raw)), 202 if action == "submit" else 200)
