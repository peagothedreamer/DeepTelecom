"""A single project owner shared by stdio clients and attached local Studio windows."""

from __future__ import annotations

import json
import os
import queue
import secrets
import shutil
import subprocess
import threading
from contextlib import contextmanager

from .job import PROFILE, ROOT


def enabled():
    return bool(os.environ.get("DT_STUDIO_DESKTOP_PORT")) or os.getenv("DT_STUDIO_HEADLESS") == "1"


class ProjectHost:
    """The owner speaks line-delimited JSON on private pipes. Never replay a write."""

    def __init__(self, port):
        bundled = ROOT / "runtime" / "node.exe"
        node = str(bundled) if bundled.is_file() else shutil.which("node")
        script = ROOT / "studio" / "core.cjs"
        if not node or not script.is_file():
            raise RuntimeError(
                "Missing Studio core. Use the complete package or npm run build:core."
            )
        if PROFILE.resolve() != PROFILE:
            raise ValueError("The working profile must be a local directory")
        PROFILE.mkdir(parents=True, exist_ok=True)
        (PROFILE / "inbox").mkdir(exist_ok=True)
        # No parent credentials, npm settings, NODE_OPTIONS or client tokens enter the owner.
        env = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "TEMP", "TMP"}}
        self._registration = secrets.token_hex(32)
        env["DT_STUDIO_PROJECT_OWNER"] = self._registration
        self.child = subprocess.Popen(
            [node, str(script), str(port)],
            cwd=PROFILE,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.lock = threading.Lock()
        self.sequence = 0
        self.replies = queue.Queue()
        threading.Thread(target=self._receive, name="Studio project", daemon=True).start()

    def can_register(self, key):
        return (
            isinstance(key, str)
            and key.isascii()
            and secrets.compare_digest(key, self._registration)
        )

    def _receive(self):
        try:
            for line in self.child.stdout:
                self.replies.put(json.loads(line))
        finally:
            self.replies.put(None)

    def exchange(self, data):
        if not isinstance(data, dict):
            raise ValueError("Invalid project message")
        with self.lock:
            if self.child.poll() is not None:
                raise ValueError("The project owner stopped. Restart Studio.")
            self.sequence += 1
            request = json.dumps([self.sequence, data], allow_nan=False, ensure_ascii=False)
            self.child.stdin.write(request.encode() + b"\n")
            self.child.stdin.flush()
            try:
                while True:
                    response = self.replies.get(timeout=10)
                    if response is None:
                        raise ValueError("Studio stopped before acknowledging the change.")
                    serial, value = response
                    if serial == self.sequence:
                        return value
            except queue.Empty:
                raise ValueError("Project owner timeout. Refresh before retrying.") from None

    def close(self):
        try:
            self.child.stdin.close()
            self.child.wait(timeout=5)
        except (BrokenPipeError, subprocess.TimeoutExpired):
            self.child.terminate()
            self.child.wait()
        finally:
            self.child.stdout.close()


@contextmanager
def attached(server):
    if not enabled():
        yield
        return
    owner = ProjectHost(server.server_port)
    server.project = owner
    try:
        yield
    finally:
        owner.close()
