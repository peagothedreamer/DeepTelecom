from types import SimpleNamespace

import pytest

from . import device_gate


@pytest.fixture(autouse=True)
def clean_gate(monkeypatch):
    monkeypatch.setattr(device_gate, "_GOOD", {})


def test_optix_abort_explains_error_without_fallback(monkeypatch):
    data = SimpleNamespace(
        returncode=3221226505,
        stdout="",
        stderr=(
            "jit_optix_log(): COMPILE ERROR\n"
            "New backend is missing implementation for PTX intrinsic optix.ptx.copysign.f32\n"
            "instruction(s) : 650\n"
        ),
    )
    monkeypatch.setattr(device_gate.subprocess, "run", lambda *a, **kw: data)
    monkeypatch.setattr(device_gate, "_hardware", lambda: {"identity": "a", "driver": "546.30"})
    failed = device_gate.probe()
    assert not failed["available"] and not failed["equivalent"]
    assert "optix.ptx.copysign.f32" in failed["reason"]
    assert failed["driver"] == "546.30"
    with pytest.raises(RuntimeError, match="GPU unavailable"):
        device_gate.require_gpu()
    assert not device_gate._GOOD


def test_probe_is_scoped_and_never_promotes_equivalence(monkeypatch):
    identity = {"identity": "a"}
    probes = []

    def run():
        probes.append(True)
        return {"testedPaths": 3, "variant": device_gate.CUDA_VARIANT}

    monkeypatch.setattr(device_gate, "_hardware", lambda: dict(identity))
    monkeypatch.setattr(device_gate, "_isolated_test", run)
    assert not device_gate.require_gpu()["equivalent"]
    assert device_gate.require_gpu()["available"] and len(probes) == 1
    identity["identity"] = "b"
    assert device_gate.require_gpu()["available"] and len(probes) == 2
    assert device_gate.probe(refresh=True)["available"] and len(probes) == 3


def test_device_changes_while_probing(monkeypatch):
    identity = iter([{"identity": "a"}, {"identity": "b"}])
    monkeypatch.setattr(device_gate, "_hardware", lambda: next(identity))
    monkeypatch.setattr(device_gate, "_isolated_test", lambda: {"testedPaths": 1})
    status = device_gate.probe()
    assert not status["available"] and not device_gate._GOOD and "changed" in status["reason"]


def test_variant_receipt_rejects_cpu(monkeypatch):
    data = SimpleNamespace(
        returncode=0,
        stdout='STUDIO_GPU_CHECK {"testedPaths":2,"variant":"llvm_ad_mono_polarized"}',
        stderr="",
    )
    monkeypatch.setattr(device_gate.subprocess, "run", lambda *a, **kw: data)
    with pytest.raises(RuntimeError, match="Invalid physical GPU"):
        device_gate._isolated_test()


def test_cancel_during_gpu_probe_skips_receipt(monkeypatch):
    from .job import JobCancelled

    stopped = []

    class InFlight:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def poll(self):
            return None

        def kill(self):
            stopped.append(True)

        def communicate(self):
            return "", ""

    checks = iter([False, True])

    def cancel():
        if next(checks):
            raise JobCancelled("Cancelled during preflight")

    monkeypatch.setattr(device_gate, "_hardware", lambda: {"identity": "cancelled"})
    monkeypatch.setattr(device_gate.subprocess, "Popen", lambda *a, **kw: InFlight())
    with pytest.raises(JobCancelled):
        device_gate.require_gpu(check=cancel)
    assert stopped == [True] and not device_gate._GOOD
