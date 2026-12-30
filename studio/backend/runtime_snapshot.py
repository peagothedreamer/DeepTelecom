"""Isolate a local Studio process from edits to the working tree until restart."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from .cache import inventory, key_digest
from .job import ROOT


def stage(source: Path, destination: Path):
    """Copy only versioned inputs. Neither mutable outputs nor local settings belong here."""
    before = inventory(source)
    if (
        not {
            "studio/__init__.py",
            "studio/launch.py",
            "studio/backend/server.py",
            "deeptelecom/__init__.py",
        }
        <= before.keys()
    ):
        raise RuntimeError("Incomplete Studio source tree")
    for name in before:
        original = source / name
        if original.resolve(strict=True) != original:
            raise ValueError("A local Studio runtime cannot include linked source files")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, target)
    if inventory(destination) != before or inventory(source) != before:
        raise RuntimeError("Studio source changed while starting. Restart the local application.")
    return key_digest(before)


@contextmanager
def frozen(root):
    private = root / "outputs" / "studio" / "runtime"
    if private.resolve() != private:
        raise ValueError("The Studio runtime directory must be local to the project")
    private.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="session-", dir=private) as tmp:
        tree = Path(tmp)
        pin = stage(root, tree)
        # -P applies to the service. The matching environment also covers spawn,
        # Device Gate and SDK CLI children launched from the original data root.
        env = dict(
            os.environ,
            PYTHONPATH=str(tree),
            PYTHONSAFEPATH="1",
            PYTHONDONTWRITEBYTECODE="1",
            DT_STUDIO_SOURCE_PIN=pin,
        )
        yield tree, env


def service_command(port, open_browser):
    command = [sys.executable, "-B", "-P", "-m", "studio.launch", "--port", str(port)]
    if not open_browser:
        command.append("--no-open")
    return command


def launch(port, open_browser):
    with frozen(ROOT) as (_, env):
        with subprocess.Popen(
            service_command(port, open_browser), env=env, cwd=ROOT, stdin=subprocess.PIPE
        ) as child:
            try:
                status = child.wait()
            except KeyboardInterrupt:
                # A console interrupt normally reaches both processes. A closed
                # pipe also lets a hidden service drain its own worker queue.
                child.stdin.close()
                status = child.wait()
        if status:
            raise SystemExit(status)


def _wait_for_owner():
    if os.name != "nt":
        os.read(0, 1)
        return
    # A pending synchronous read on stdin can block numerical DLL initialization
    # on Windows. Observe closure without holding a pending read on that handle.
    import ctypes as ct
    import msvcrt
    import time
    from ctypes.wintypes import BOOL, DWORD, HANDLE

    peek = ct.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
    peek.argtypes = [HANDLE, ct.c_void_p, DWORD, ct.c_void_p, ct.c_void_p, ct.c_void_p]
    peek.restype = BOOL
    pipe = msvcrt.get_osfhandle(0)
    while peek(pipe, None, 0, None, None, None):
        time.sleep(0.5)


def monitor_launcher(service):
    """A terminated launcher must not leave a privileged local server running."""

    def listen():
        try:
            _wait_for_owner()
        except OSError:
            pass
        service.shutdown()

    threading.Thread(target=listen, name="Studio launcher", daemon=True).start()
