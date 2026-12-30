"""Own a local experiment service while a Studio window or an MCP client is using it."""

from __future__ import annotations

import ctypes
import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from ctypes import wintypes
from http.client import HTTPConnection, HTTPException

from studio.backend import desktop_session
from studio.backend.job import ROOT


def _kernel(name, result, *args):
    fn = getattr(ctypes.WinDLL("kernel32", use_last_error=True), name)
    fn.restype = result
    fn.argtypes = list(args)
    return fn


def _close(handle):
    if not _kernel("CloseHandle", wintypes.BOOL, wintypes.HANDLE)(handle):
        raise ctypes.WinError(ctypes.get_last_error())


@contextmanager
def _gate():
    """Serialize cold starts and the last owner's shutdown, including process crashes."""
    mutex = _kernel(
        "CreateMutexW", wintypes.HANDLE, ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR
    )(None, False, desktop_session.endpoint_name() + ".gate")
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        wait = _kernel("WaitForSingleObject", wintypes.DWORD, wintypes.HANDLE, wintypes.DWORD)
        if wait(mutex, 160000) not in (0, 0x80):  # WAIT_OBJECT_0 or WAIT_ABANDONED
            raise TimeoutError("Studio is still starting or closing. Retry after it finishes.")
        try:
            yield
        finally:
            _kernel("ReleaseMutex", wintypes.BOOL, wintypes.HANDLE)(mutex)
    finally:
        _close(mutex)


def _owner():
    # This event disappears automatically when the last client closes or crashes.
    event = _kernel(
        "CreateEventW",
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    )(None, True, False, desktop_session.endpoint_name() + ".owners")
    if not event:
        raise ctypes.WinError(ctypes.get_last_error())
    return event


def _in_use():
    event = _kernel("OpenEventW", wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)(
        0x00100000, False, desktop_session.endpoint_name() + ".owners"
    )
    if event:
        _close(event)
        return True
    if ctypes.get_last_error() != 2:  # ERROR_FILE_NOT_FOUND
        raise ctypes.WinError(ctypes.get_last_error())
    return False


def _ready(port):
    conn = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET", "/api/control/status", headers={"X-Studio": "1"})
        reply = conn.getresponse()
        if reply.status == 200:
            status = json.load(reply)
            return status.get("enabled") is True and status.get("connected") == 1
    except (HTTPException, OSError, ValueError):
        pass
    finally:
        conn.close()
    return False


def _start():
    folder = ROOT / "outputs"
    folder.mkdir(exist_ok=True)
    if folder.resolve() != folder:
        raise ValueError("Studio outputs must stay within this project")
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("PYTHON", "DT_STUDIO_", "NODE_"))
        and not k.upper().endswith(("_API_KEY", "_TOKEN", "_SECRET"))
    }
    for key in ("DT_STUDIO_TEST_SESSION", "DT_STUDIO_PROFILE"):
        if key in os.environ:
            env[key] = os.environ[key]
    env.update(PYTHONUTF8="1", PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")
    with (folder / "service.log").open("ab") as log:
        return subprocess.Popen(
            [sys.executable, "-B", "-s", "-X", "utf8", "studio_desktop.py", "host"],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )


class Lease:
    """Acquire on first use so initialize and tools/list never wait on numerical startup."""

    def __init__(self):
        self.handle = None
        self.port = None

    def connect(self):
        if self.handle:
            current = desktop_session.endpoint()
            if current and current[0] == self.port:
                return current
        with _gate():
            if not self.handle:
                self.handle = _owner()
            service = None if desktop_session.endpoint() else _start()
            deadline = time.monotonic() + 140
            while time.monotonic() < deadline:
                if service and service.poll() is not None:
                    break
                current = desktop_session.endpoint()
                if current and _ready(current[0]):
                    self.port = current[0]
                    return current
                time.sleep(0.15)
        self.close()
        raise RuntimeError("Cannot start the Studio core. Check outputs/service.log.")

    def close(self):
        if self.handle:
            _close(self.handle)
            self.handle = self.port = None


def host():
    from studio.backend.job import configure_cpu
    from studio.backend.runtime_snapshot import frozen, service_command

    configure_cpu()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    os.environ["DT_STUDIO_DESKTOP_PORT"] = str(port)
    with (
        frozen(ROOT) as (_, env),
        subprocess.Popen(
            service_command(port, False), cwd=ROOT, env=env, stdin=subprocess.PIPE
        ) as service,
    ):
        # The worker supervisor drains jobs on pipe EOF, even if this owner crashes.
        while service.poll() is None:
            time.sleep(0.4)
            if _in_use():
                continue
            with _gate():
                if not _in_use():
                    service.stdin.close()
                    return service.wait()
        return service.returncode


def attach(*, window=False):
    lease = Lease()
    try:
        port, key = lease.connect()
        print(port, flush=True)
        if window:
            print(desktop_session.review_key(key), flush=True)
        sys.stdin.buffer.read(1)
    finally:
        lease.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["host"]:
        raise SystemExit(host())
    if sys.argv[1:] in (["attach"], ["attach", "--window"]):
        raise SystemExit(attach(window="--window" in sys.argv))
    raise SystemExit("Usage: studio_desktop.py attach")
