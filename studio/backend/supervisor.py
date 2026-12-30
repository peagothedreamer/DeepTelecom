from __future__ import annotations

import atexit
import multiprocessing as mp
import os
import signal
import threading
import time

from .cache import environment, key_digest
from .job import Job, JobCancelled, configure_cpu, now
from .worker import resident


def _windows_tree(process):
    """Close one handle to stop just this worker and its child processes, including hung LLVM."""
    import ctypes as ct
    from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR

    class Basic(ct.Structure):
        _fields_ = [
            ("user_time", ct.c_longlong),
            ("job_time", ct.c_longlong),
            ("flags", DWORD),
            ("min_ws", ct.c_size_t),
            ("max_ws", ct.c_size_t),
            ("active", DWORD),
            ("affinity", ct.c_size_t),
            ("priority", DWORD),
            ("scheduling", DWORD),
        ]

    class Extended(ct.Structure):
        _fields_ = [("basic", Basic), ("io", ct.c_ulonglong * 6), ("memory", ct.c_size_t * 4)]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    make = kernel.CreateJobObjectW
    make.argtypes, make.restype = [ct.c_void_p, LPCWSTR], HANDLE
    configure = kernel.SetInformationJobObject
    configure.argtypes, configure.restype = [HANDLE, ct.c_int, ct.c_void_p, DWORD], BOOL
    assign = kernel.AssignProcessToJobObject
    assign.argtypes, assign.restype = [HANDLE, HANDLE], BOOL
    close = kernel.CloseHandle
    close.argtypes, close.restype = [HANDLE], BOOL
    handle = make(None, None)
    if not handle:
        raise ct.WinError(ct.get_last_error())
    limits = Extended()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not configure(handle, 9, ct.byref(limits), ct.sizeof(limits)) or not assign(
        handle, process.sentinel
    ):
        error = ct.WinError(ct.get_last_error())
        close(handle)
        raise error
    return lambda: close(handle)


class Process:
    def __init__(self):
        ctx = mp.get_context("spawn")
        self.conn, child = ctx.Pipe()
        self.proc = ctx.Process(target=resident, args=(child,), name="Studio SDK")
        self.close_tree = None
        self.pid = None
        self.runtime = None
        self.device_identity = None
        try:
            self.proc.start()
            self.pid = self.proc.pid
            if os.name == "nt":
                self.close_tree = _windows_tree(self.proc)
        except BaseException:
            self.close(kill=True)
            raise
        finally:
            child.close()

    def read(self, job, pulse, timeout):
        deadline = time.monotonic() + timeout if timeout is not None else None
        while deadline is None or time.monotonic() < deadline:
            if job:
                job.check_cancelled()
            if self.conn.poll(0.15):
                try:
                    return self.conn.recv()
                except (EOFError, OSError):
                    break
            if not self.proc.is_alive():
                break
            pulse()
        else:
            raise TimeoutError(f"Worker {self.pid} did not respond within {timeout:g} s")
        self.proc.join(timeout=2)
        raise RuntimeError(
            f"Worker {self.pid} exited unexpectedly with code {self.proc.exitcode}. See worker.log."
        )

    def close(self, *, kill=False):
        if self.pid is None:
            self.conn.close()
            return
        if not kill and self.proc.is_alive():
            try:
                self.conn.send(None)
            except (OSError, EOFError):
                pass
            self.proc.join(timeout=6)
        if self.close_tree:
            self.close_tree()
            self.close_tree = None
        elif os.name != "nt":
            # The resident creates a new session before accepting any work.
            try:
                os.killpg(self.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if self.proc.is_alive():
            self.proc.kill()
        self.proc.join(timeout=5)
        self.conn.close()
        self.proc.close()
        self.pid = None


class Supervisor:
    """Two resident SDK slots. City and GPU never share native device state.

    The Windows CPU slot can own one separate native process for a tail batch.
    """

    def __init__(self):
        self.workers = {}
        self.lock = threading.RLock()
        self.active = None
        self.heartbeat = None
        self.registered = False

    def _pulse(self):
        self.heartbeat = now()

    def _remove(self, slot, *, kill=False):
        proc = self.workers.pop(slot, None)
        if proc:
            proc.close(kill=kill)

    def _ready(self, slot, job=None):
        configure_cpu()
        runtime = key_digest(environment())
        if slot != "cpu":
            for key in list(self.workers):
                if key not in {"cpu", slot}:
                    self._remove(key)
        proc = self.workers.get(slot)
        identity = job.state.get("deviceIdentity", "cpu") if job else "cpu"
        if proc and (
            proc.runtime != runtime or proc.device_identity != identity or not proc.proc.is_alive()
        ):
            self._remove(slot)
            proc = None
        if proc is None:
            proc = Process()
            self.workers[slot] = proc
            if not self.registered:
                atexit.register(self.close)
                self.registered = True
            try:
                hello = proc.read(job, self._pulse, 120)
                if hello[0] != "ready" or hello[1] != proc.pid or hello[3] != runtime:
                    raise RuntimeError("Worker SDK or source identity differs from the server")
                proc.runtime = runtime
                proc.device_identity = identity
            except BaseException:
                self._remove(slot, kill=True)
                raise
        return proc

    def warmup(self):
        with self.lock:
            worker = self._ready("cpu")
            if not getattr(worker, "preloaded", False):
                worker.conn.send("preload")
                info = worker.read(None, self._pulse, 120)
                if info[0] != "presets":
                    raise RuntimeError("Missing Studio preset receipt")
                worker.preloaded = True
                print(f"Prepared {info[1]} project mesh presets", flush=True)
            return worker.pid

    def run(self, path):
        with self.lock:
            self.active = path.name
            self._pulse()
            job = Job(path)
            module = job.state["module"]
            slot = (
                job.state["device"]
                if module == "scene" or job.state.get("linked")
                else ("city" if module == "city" else "isolated")
            )
            keep = slot != "isolated"
            try:
                if slot == "gpu":
                    from .device_gate import require_gpu

                    job.progress(None, "Checking GPU availability")

                    def tick():
                        job.check_cancelled()
                        self._pulse()

                    info = require_gpu(check=tick)
                    job.update(deviceIdentity=info["identity"])
                job.progress(None, "Initializing worker")
                proc = self._ready(slot, job)
                job.update(
                    workerPid=proc.pid,
                    executionMode="resident" if keep else "isolated",
                    runtimeKey=proc.runtime,
                )
                job.log(f"SDK worker {proc.pid} · {slot}")
                job.check_cancelled()
                proc.conn.send((str(path), keep))
                reply = proc.read(job, self._pulse, None)
                if reply[:2] != ("finished", path.name):
                    raise RuntimeError("Unmatched worker reply")
                code, retire = reply[2:]
                if retire:
                    proc.proc.join(timeout=20)
                    if proc.proc.exitcode != 0:
                        raise RuntimeError(
                            f"Worker {proc.pid} exited with code {proc.proc.exitcode}"
                        )
                    self._remove(slot)
                elif not proc.proc.is_alive():
                    raise RuntimeError(f"Worker {proc.pid} stopped before publication")
                if code == 0:
                    Job(path).publish()
                elif code == 2:
                    Job(path).cancel()
                elif Job(path).state["status"] != "failed":
                    raise RuntimeError(f"Worker failed with code {code}")
            except JobCancelled:
                self._remove(slot, kill=True)
                Job(path).cancel()
            except BaseException as exc:
                self._remove(slot, kill=True)
                Job(path).fail(exc)
            finally:
                self.active = None

    def close(self):
        with self.lock:
            for slot in list(self.workers):
                self._remove(slot)
