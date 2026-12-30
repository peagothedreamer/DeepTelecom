import json
import threading
import time
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from . import cache, catalog, device_gate, job, server, supervisor
from .test_solver import scene


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    for mod in (catalog, job, server):
        monkeypatch.setattr(mod, "RUNS", tmp_path / "runs")
    try:
        yield
    finally:
        server.shutdown_workers()


@pytest.fixture
def post():
    """Use the real queue through a loopback server with its own OS-assigned port."""
    with ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as httpd:
        thread = threading.Thread(target=httpd.serve_forever, args=(0.02,), daemon=True)
        thread.start()

        def send(endpoint, payload, expected=200):
            http = HTTPConnection("127.0.0.1", httpd.server_port, timeout=10)
            headers = {"X-Studio": "1", "Content-Type": "application/json"}
            try:
                http.request("POST", endpoint, json.dumps(payload).encode(), headers)
                response = http.getresponse()
                data = json.loads(response.read())
                assert response.status == expected, data
                return data
            finally:
                http.close()

        try:
            yield send
        finally:
            httpd.shutdown()
            thread.join(timeout=3)


def wait_for(key, *states):
    until = time.monotonic() + 45
    while time.monotonic() < until:
        info = server.snapshot(catalog.job_path(key))
        if info["status"] in states:
            return info
        time.sleep(0.02)
    pytest.fail(f"{key} did not enter {states}: {info}")


def submit(**kwargs):
    return server.submit({"module": "scene", "params": scene(), **kwargs})["id"]


def test_real_sdk_warmup_and_shutdown():
    pid = server.preload().result(timeout=125)
    proc = server.WORKERS.workers["cpu"]
    assert proc.proc.is_alive() and server.warmup() == pid
    server.shutdown_workers()
    assert proc.pid is None and not server.WORKERS.workers


def test_queued_and_running_cancellation(post):
    request = {"module": "scene", "params": scene()}
    assert "forceRecompute" in post("/api/jobs", {**request, "forceRecompute": 1}, 400)["error"]
    with server.WORKERS.lock:
        first = post("/api/jobs", request, 202)["id"]
        queued = post("/api/jobs", request, 202)
        assert queued["status"] == "queued" and queued["queuePosition"] >= 1
        second = queued["id"]
        cancel = f"/api/jobs/{second}/cancel"
        assert post(cancel, {"extra": True}, 400)["error"]
        assert post(cancel, {})["status"] == "cancelled"
        assert post(cancel, {})["status"] == "cancelled"
    info = wait_for(first, "running")
    assert info["stage"] and info["heartbeat"] and not info["determinate"]
    assert post(f"/api/jobs/{first}/cancel", {})["cancelRequested"]
    for key in (first, second):
        assert wait_for(key, "cancelled", "done", "failed")["status"] == "cancelled"
        assert not (catalog.job_path(key) / "manifest.json").exists()
        with pytest.raises((ValueError, FileNotFoundError)):
            server.verified_run(catalog.job_path(key))


def test_rejected_gpu_does_not_launch_a_worker(post, monkeypatch):
    denial = {"available": False, "equivalent": False, "reason": "Fixture GPU unavailable"}
    monkeypatch.setattr(device_gate, "probe", lambda *, check=None: denial)
    assert post("/api/gpu/preflight", {}) == denial
    assert post("/api/gpu/preflight", {"override": True}, 400)["error"]
    request = {"module": "scene", "params": scene(device="gpu", backend="sionna")}
    assert denial["reason"] in post("/api/open", request, 400)["error"]
    key = post("/api/jobs", request, 202)["id"]
    state = wait_for(key, "failed", "done")
    assert state["status"] == "failed" and denial["reason"] in state["error"]
    assert state["device"] == "gpu" and "workerPid" not in state
    assert not server.WORKERS.workers
    assert not (catalog.job_path(key) / "manifest.json").exists()


def test_worker_crash_is_not_retried(monkeypatch):
    old = server.warmup()
    real_read = supervisor.Process.read
    killed = []

    def crash_after_dispatch(process, task, pulse, timeout):
        if process.pid == old and task and not killed:
            killed.append(task.path.name)
            process.proc.kill()
            process.proc.join(timeout=4)
        return real_read(process, task, pulse, timeout)

    monkeypatch.setattr(supervisor.Process, "read", crash_after_dispatch)
    key = submit()
    failed = wait_for(key, "failed", "done")
    assert failed["status"] == "failed" and killed == [key] and failed["error"]
    assert "manifestSha256" not in failed
    assert server.warmup() != old


def test_abnormal_isolated_exit_cannot_publish_or_seed_cache(monkeypatch, tmp_path):
    """Inject a native teardown failure after an otherwise successful child reply."""
    request = {"module": "ris", "name": "Exit fixture", "params": {}}
    path = job.new_job(request)
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "array.bin").write_bytes(b"unpublished")
    dispatches = []
    terminated = []

    def dispatch(slot, task):
        assert slot == "isolated"

        def finish_before_crash(*_args):
            child = job.Job(task.path)
            cache.Cache(child, "layer", {}).store(payload)
            child.check("Fixture", True)
            child.finish({"fixture": True}, managed=True)
            assert server.status(path)["status"] == "running"
            return "finished", path.name, 0, True

        proc = SimpleNamespace(
            pid=123,
            runtime=task.runtime_key,
            proc=SimpleNamespace(exitcode=3221226505, join=lambda timeout: None),
            conn=SimpleNamespace(send=dispatches.append),
            read=finish_before_crash,
            close=lambda *, kill: terminated.append(kill),
        )
        server.WORKERS.workers[slot] = proc
        return proc

    monkeypatch.setattr(server.WORKERS, "_ready", dispatch)
    server.WORKERS.run(path)
    state = server.status(path)
    assert state["status"] == "failed" and "3221226505" in state["error"]
    assert dispatches == [(str(path), False)] and terminated == [True]
    assert (path / "manifest.json").is_file() and "manifestSha256" not in state
    with pytest.raises(ValueError):
        server.verified_run(path)
    new = job.Job(job.new_job(request))
    assert cache.Cache(new, "layer", {}).load() is None


def test_real_jobs_share_a_process_but_not_a_receipt():
    pid = server.warmup()
    a = wait_for(submit(), "done", "failed")
    b = wait_for(submit(forceRecompute=True), "done", "failed")
    assert a["status"] == b["status"] == "done", (a.get("error"), b.get("error"))
    assert a["workerPid"] == b["workerPid"] == pid and a["id"] != b["id"]
    assert a["stages"][0]["stage"] == "Queued"
    assert a["progress"] == 1 and a["determinate"]
    assert not a["forceRecompute"] and b["forceRecompute"] and not b["cacheHits"]
    config, receipt = server.verified_run(catalog.job_path(b["id"]))
    assert receipt["forceRecompute"] and "forceRecompute" not in config
    c = wait_for(submit(), "done", "failed")
    assert c["status"] == "done" and c["workerPid"] == pid, c.get("error")
    assert c["id"] not in {a["id"], b["id"]} and c["cacheHits"]
    for hit in c["cacheHits"]:
        assert hit["sourceId"] in {a["id"], b["id"]}
        assert hit["manifestSha256"] == job.digest(
            catalog.job_path(hit["sourceId"]) / "manifest.json"
        )
    direct = job.read_json(catalog.job_path(b["id"]) / "result.json")
    reused = job.read_json(catalog.job_path(c["id"]) / "result.json")
    for field in ("frames", "times", "sinrDb", "dopplerHz", "coverage"):
        assert direct[field] == reused[field]
    restored = server.submit(config, opening=True)
    assert restored["restored"] and restored["id"] in {a["id"], b["id"], c["id"]}
    with pytest.raises(ValueError):
        server.cancel(a["id"])
