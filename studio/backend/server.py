"""Local-only Studio server. Static UI and a bounded, allowlisted CPU queue."""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import shutil
import tempfile
import threading
import time
import traceback
import webbrowser
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import control, shared_core
from .cache import environment
from .catalog import ID, catalog, job_path, normalize, submission
from .geography import coordinates, register_city
from .job import (
    ROOT,
    RUNS,
    SOURCE_PIN,
    Job,
    cancellation_requested,
    configure_cpu,
    decide,
    digest,
    new_job,
    now,
    publish_once,
    read_json,
    seconds_since,
)
from .receipts import _verified_file, run_state, safe_file, verified_manifest, verified_run
from .supervisor import Supervisor

DIST = ROOT / "studio" / "dist"
POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="studio")
SLOTS = threading.BoundedSemaphore(10)
OPENS = threading.Lock()
TASK_LOCK = threading.RLock()
TASKS = {}
WORKERS = Supervisor()


class ClientDenied(PermissionError):
    """Request is outside the local application boundary."""


def status(path):
    item = run_state(path)
    if item["status"] in {"running", "queued"}:
        with TASK_LOCK:
            if path.name in TASKS:
                item.update(
                    stageElapsed=seconds_since(item["stageStarted"]),
                    elapsed=seconds_since(item["created"]),
                    cancelRequested=cancellation_requested(path),
                )
                if item["status"] == "queued":
                    waiting = [key for key, future in TASKS.items() if not future.running()]
                    if path.name in waiting:
                        item["queuePosition"] = waiting.index(path.name) + 1
                    item["heartbeat"] = now()
                elif WORKERS.active == path.name and WORKERS.heartbeat:
                    item["heartbeat"] = max(item["heartbeat"], WORKERS.heartbeat)
    return item


def jobs():
    result = []
    if RUNS.exists():
        for path in sorted(RUNS.iterdir(), reverse=True):
            if not ID.fullmatch(path.name) or path.is_symlink() or not path.is_dir():
                continue
            try:
                item = status(path)
                json.dumps(item, allow_nan=False)
                result.append(item)
            except (OSError, ValueError):
                continue
    return sorted(result, key=lambda s: s["created"], reverse=True)


def warmup():
    """Wait for a preloaded CPU SDK worker. Benchmarks call this before timing."""
    return WORKERS.warmup()


def preload():
    """Start CPU preloading in the queue and expose its PID through the returned future."""

    def start():
        try:
            pid = warmup()
            print(f"Studio SDK worker ready · PID {pid}", flush=True)
            return pid
        except Exception:
            traceback.print_exc()
            raise

    return POOL.submit(start)


def shutdown_workers():
    """Drain the queue and release all resident processes without closing the shared executor."""
    POOL.submit(WORKERS.close).result()


def work(path):
    try:
        WORKERS.run(path)
    except Exception as exc:
        Job(path).fail(exc)
    finally:
        with TASK_LOCK:
            TASKS.pop(path.name, None)
        SLOTS.release()


def cancel(key):
    path = job_path(key)
    with TASK_LOCK:
        state = status(path)
        if state["status"] == "cancelled":
            return state
        future = TASKS.get(key)
        if not future or state["status"] not in {"running", "queued"}:
            raise ValueError("No active task in this local queue")
        if decide(path, "cancelled") != "cancelled":
            raise ValueError("Task already committed")
        if future.cancel():
            Job(path).cancel()
            TASKS.pop(key, None)
            SLOTS.release()
        return snapshot(path)


def submit(data, *, opening=False, before_queue=None):
    request, force = submission(data)
    if opening and request["module"] != "scene":
        raise ValueError("Only scene previews may restore a matching result")
    identity = "cpu"
    if opening and not force and request["params"]["simulation"].get("device") == "gpu":
        # A slow device probe must not block unrelated queue submissions.
        from .device_gate import require_gpu

        try:
            identity = require_gpu()["identity"]
        except RuntimeError as exc:
            raise ValueError(str(exc)) from exc
    with OPENS:
        if opening and not force:
            runtime = environment()
            for item in jobs():
                if (
                    item["module"] != "scene"
                    or item["status"] != "done"
                    or item["name"] != request["name"]
                ):
                    continue
                try:
                    path = job_path(item["id"])
                    verified_run(path, match=request, runtime=runtime, device=identity)
                    return {**item, "restored": True}
                except (OSError, KeyError, ValueError, TypeError):
                    continue
        if not SLOTS.acquire(blocking=False):
            raise ValueError("Local queue is full. Wait for another run to finish.")
        try:
            path = new_job(request, force_recompute=force)
            if before_queue is not None:
                before_queue(path, request)
            with TASK_LOCK:
                future = POOL.submit(work, path)
                if future is not None:
                    TASKS[path.name] = future
        except Exception:
            SLOTS.release()
            raise
        return status(path)


def artifact(path, name):
    if name in {"state.json", "worker.log"} or (
        name in {"log.txt", "request.json", "checks.json"} and status(path)["status"] != "done"
    ):
        return safe_file(path, name)
    manifest = verified_manifest(path)
    if name == "manifest.json":
        return path / name
    return _verified_file(path, name, manifest)


def write_archive(path, target):
    manifest = verified_manifest(path)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=2) as bundle:
        for name in manifest["files"]:
            bundle.write(_verified_file(path, name, manifest), name)
        for name in ["state.json", "manifest.json"]:
            bundle.write(path / name, name)


def save_archive(path):
    """Write a verified project copy, without taking a destination from the browser."""
    parent = path.parent.parent
    directory = parent / "exports"
    directory.mkdir(exist_ok=True)
    if directory.resolve().parent != parent or directory.is_symlink():
        raise ValueError("Invalid export directory")
    manifest = verified_manifest(path)
    target = directory / f"{path.name}.zip"
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        with temp.open("wb") as stream:
            write_archive(path, stream)
        with zipfile.ZipFile(temp) as archive:
            for name, record in manifest["files"].items():
                with archive.open(name) as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != record["sha256"]:
                        raise ValueError("Export verification failed")
            if json.loads(archive.read("manifest.json")) != manifest:
                raise ValueError("Archive manifest changed")
            if json.loads(archive.read("state.json")) != status(path):
                raise ValueError("Archive state changed")
        checksum = digest(temp)
        try:
            publish_once(temp, target)
        except FileExistsError:
            if target.is_symlink() or not target.is_file() or digest(target) != checksum:
                raise ValueError(
                    "A different archive already exists. Existing copy preserved."
                ) from None
        return {
            "file": f"outputs/studio/exports/{target.name}",
            "bytes": target.stat().st_size,
            "sha256": checksum,
            "files": len(manifest["files"]),
        }
    finally:
        temp.unlink(missing_ok=True)


def last_log(path):
    file = path / "log.txt"
    if not file.is_file():
        return ""
    with file.open("rb") as stream:
        stream.seek(max(0, file.stat().st_size - 12_000))
        return stream.read().decode("utf8", errors="replace")


def snapshot(folder):
    """Poll the state without holding up the process logging progress."""
    for delay in (0.025, 0.075, 0.2):
        try:
            return {**status(folder), "log": last_log(folder)}
        except PermissionError:
            time.sleep(delay)
    return {**status(folder), "log": last_log(folder)}


class Handler(BaseHTTPRequestHandler):
    server_version = "DeepTelecom-Studio"
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        if os.getenv("STUDIO_VERBOSE"):
            super().log_message(*args)

    def handle(self):
        try:
            super().handle()
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            # A cancelled download or a browser closing its keep-alive socket.
            self.close_connection = True

    def headers_for(self, mime, size, *, name=None, code=200):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        if size is None:
            self.close_connection = True
            self.send_header("Connection", "close")
        else:
            self.send_header("Content-Length", str(size))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Cache-Control",
            "no-store"
            if not self.path.startswith("/assets/")
            else "public, max-age=86400, immutable",
        )
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        if name:
            name = re.sub(r"[^a-zA-Z0-9._-]", "_", name)
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()

    def respond(self, payload, code=200):
        data = json.dumps(payload, allow_nan=False, ensure_ascii=False).encode()
        self.headers_for("application/json; charset=utf-8", len(data), code=code)
        self.wfile.write(data)

    def file(self, path, *, mime=None, name=None):
        mime = mime or {
            ".js": "text/javascript",
            ".css": "text/css",
            ".svg": "image/svg+xml",
            ".json": "application/json",
            ".woff2": "font/woff2",
        }.get(path.suffix)
        with path.open("rb") as stream:
            self.headers_for(
                mime or mimetypes.guess_type(path)[0] or "application/octet-stream",
                os.fstat(stream.fileno()).st_size,
                name=name,
            )
            shutil.copyfileobj(stream, self.wfile)

    def route(self):
        location = urlsplit(self.path)
        path = unquote(location.path)
        host = self.headers.get("Host", "")
        if not re.fullmatch(r"(localhost|127\.0\.0\.1)(:\d+)?", host):
            raise ClientDenied("Local requests only")
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{host}":
            raise ClientDenied("Same-origin requests only")
        if self.command == "POST":
            if self.headers.get("X-Studio") != "1":
                raise ClientDenied("Use the Studio client")
            upload = path in {"/api/import", "/api/maps/import"}
            expected = "application/zip" if upload else "application/json"
            if self.headers.get_content_type() != expected:
                raise ValueError("Wrong request content type")
            n = int(self.headers.get("Content-Length", "0"))
            # A full Bridge campus can have several thousand face assignments.
            # Keep the JSON budget bounded independently of ZIP asset uploads.
            if not 0 < n <= (150_000_000 if upload else 4_000_000):
                raise ValueError("Invalid request size")
            if (
                path.endswith("/connect")
                and hasattr(self.server, "project")
                and not self.server.project.can_register(self.headers.get("X-Studio-Owner"))
            ):
                raise ClientDenied("Only the project owner can register a command channel")
            raw = self.rfile.read(n)
            if upload:
                return self.respond(
                    register_city(raw, allow_single=path == "/api/maps/import"), 201
                )
            if path.startswith("/api/control/"):
                return control.post(self, path, raw)
            if path == "/api/experiments/algorithms":
                from . import control_protocol, experiments

                message = control_protocol.decode(raw)
                trusted = experiments.trusted_window(self.headers.get("X-Studio-Review"))
                if not origin or (message.get("action") != "list" and not trusted):
                    raise ClientDenied("Use the attached Studio desktop window for authorization")
                return self.respond(experiments.review(message, trusted=trusted))
            if path == "/api/experiments":
                from . import control_protocol, experiments

                return self.respond(experiments.request(control_protocol.decode(raw)))
            obj = json.loads(raw)
            if path == "/api/project/sync" and hasattr(self.server, "project"):
                if not origin:
                    raise ClientDenied("Use the attached local Studio window")
                return self.respond(self.server.project.exchange(obj))
            if path == "/api/maps/prepare":
                if not isinstance(obj, dict) or set(obj) != {"source", "material"}:
                    raise ValueError("Specify a registered map source and material")
                from .maps import prepare_map

                return self.respond(prepare_map(obj["source"], obj["material"]))
            if path == "/api/gpu/preflight":
                if obj != {}:
                    raise ValueError("The GPU preflight does not accept parameters")
                from .device_gate import probe

                return self.respond(probe())
            stop = re.fullmatch(r"/api/jobs/([^/]+)/cancel", path)
            if stop:
                if obj != {}:
                    raise ValueError("Cancellation does not accept parameters")
                return self.respond(cancel(stop[1]))
            save = re.fullmatch(r"/api/jobs/([^/]+)/save", path)
            if save:
                if obj != {}:
                    raise ValueError("The project determines the local archive path")
                return self.respond(save_archive(job_path(save[1])), 201)
            if path in {"/api/jobs", "/api/open"}:
                return self.respond(submit(obj, opening=path == "/api/open"), 202)
            if path == "/api/validate":
                return self.respond(normalize(obj))
            raise FileNotFoundError()
        if path == "/api/maps":
            from .maps import list_maps

            return self.respond(list_maps())
        layer = re.fullmatch(r"/api/maps/([0-9a-f]{64})/mesh/(0|[1-9][0-9]{0,3})", path)
        if layer:
            from .maps import mesh_path

            return self.file(mesh_path(layer[1], int(layer[2])), mime="application/octet-stream")
        if path == "/api/control/status" and shared_core.enabled():
            enabled = bool(control.native.mode())
            return self.respond(
                dict(enabled=enabled, connected=len(control.native._live()) if enabled else 0)
            )
        if path == "/api/status":
            from . import linked
            from .solver import capabilities

            return self.respond(
                dict(
                    **capabilities(),
                    device="CPU",
                    workflows=catalog(),
                    sceneWorkflows=linked.catalog(),
                    **({"native": True} if control.native.mode() else {}),
                    **({"sharedCore": True} if hasattr(self.server, "project") else {}),
                )
            )
        if path == "/api/templates":
            from .native import templates

            return self.respond(templates())
        if path == "/api/jobs":
            return self.respond(jobs())
        if path == "/api/coordinates":
            source = parse_qs(location.query).get("source", [""])[0]
            tx, rx = coordinates(source, "Scene defaults")
            return self.respond(dict(tx_m=tx, rx_m=rx))
        parts = path.strip("/").split("/")
        if parts[:2] == ["api", "jobs"] and len(parts) >= 3:
            folder = job_path(parts[2])
            operation = "/".join(parts[3:])
            if not operation:
                return self.respond(snapshot(folder))
            if operation in {"result", "request", "manifest", "checks", "linked-channel"}:
                return self.file(artifact(folder, operation + ".json"), mime="application/json")
            if operation == "file":
                name = parse_qs(location.query).get("name", [""])[0]
                mime = "application/zip" if name.endswith(".zip") else "application/octet-stream"
                binary = mime == "application/zip" and parse_qs(location.query).get("inline") == [
                    "1"
                ]
                return self.file(
                    artifact(folder, name), mime=mime, name=None if binary else Path(name).name
                )
            if operation == "archive":
                with tempfile.TemporaryFile() as out:
                    write_archive(folder, out)
                    # JS requests a binary representation for validation. Only
                    # navigation to the ordinary URL should start an attachment.
                    binary = parse_qs(location.query).get("inline") == ["1"]
                    self.headers_for(
                        "application/zip", out.tell(), name=None if binary else folder.name + ".zip"
                    )
                    out.seek(0)
                    return shutil.copyfileobj(out, self.wfile)
            if re.fullmatch(r"mesh/\d{1,4}", operation):
                index = int(parts[4])
                data = read_json(artifact(folder, "result.json"))
                items = data.get("city", {}).get("meshes", [])
                if index >= len(items):
                    raise FileNotFoundError()
                ply = safe_file(folder, f"_private/view/{index}.ply")
                if digest(ply) != items[index]["sha256"]:
                    raise ValueError("Scene mesh changed")
                return self.file(ply, mime="application/octet-stream")
            raise FileNotFoundError()
        if path.startswith("/api/"):
            raise FileNotFoundError()
        return self.file(safe_file(DIST, "index.html" if path == "/" else path.lstrip("/")))

    def do_GET(self):
        try:
            self.route()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as exc:
            self.close_connection = True
            if isinstance(exc, FileNotFoundError):
                self.respond({"error": "File, run or endpoint not found"}, 404)
            elif isinstance(exc, ClientDenied):
                self.respond({"error": "Request denied"}, 403)
            elif isinstance(exc, PermissionError):
                self.respond(
                    {"error": "Cannot access the local file. Check file locks or permissions."}, 503
                )
            elif isinstance(
                exc, (ValueError, KeyError, TypeError, zipfile.BadZipFile, SyntaxError)
            ):
                self.respond({"error": str(exc)[:1200]}, 400)
            else:
                traceback.print_exc()
                self.respond({"error": "Local processing failed. Check the server log."}, 500)

    do_POST = do_GET


def serve(port, open_browser):
    from . import runtime_snapshot
    from .cache import sources
    from .environment import seal

    configure_cpu()
    os.chdir(ROOT)
    if not SOURCE_PIN:
        runtime_snapshot.launch(port, open_browser)
        return
    from .desktop_session import desktop_session

    sources()
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server, desktop_session(port):
        seal()
        address = f"http://127.0.0.1:{server.server_port}/"
        print(
            f"DeepTelecom Studio  {address}\nBackend {SOURCE_PIN[:12]} · Restart to load backend changes. Press Ctrl+C to stop.",
            flush=True,
        )
        runtime_snapshot.monitor_launcher(server)
        if open_browser:
            webbrowser.open(address)
        try:
            preload()
            with shared_core.attached(server):
                server.serve_forever()
        except KeyboardInterrupt:
            print("Finishing queued experiments.")
        finally:
            shutdown_workers()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args()
    serve(args.port, args.open)


if __name__ == "__main__":
    main()
