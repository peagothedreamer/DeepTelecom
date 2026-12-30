"""Exercise digest-bound approvals and frequency analysis via the same service as the editor."""

import json

import numpy as np
import pytest

from deeptelecom.experiments import Workspace
from deeptelecom.experiments.algorithms import proposals, review
from deeptelecom.experiments.storage import read_array
from studio.backend import desktop_session, experiments


@pytest.mark.parametrize(
    "interface,source,src,dst",
    [
        ("symbols", "def scale(x, a=2): return a*x", "mapper.symbols", "symbols"),
        ("metric", "def power(x): return abs(x)*abs(x)", "prefix.waveform", "metrics"),
    ],
)
def test_review(tmp_path, monkeypatch, interface, source, src, dst):
    ws = Workspace(tmp_path)
    monkeypatch.setattr(experiments, "workspace", lambda: ws)
    identity = dict(projectId="main", revision=0)
    proposal = ws.dispatch(
        dict(action="propose_algorithm", interface=interface, source=source, **identity)
    )
    message = dict(action="approve", sha256=proposal["sha256"], **identity)
    assert proposal["status"] == "pending_local_review"
    view = experiments.review({"action": "list", "projectId": "main"}, trusted=False)
    assert not view["canApprove"] and view["proposals"][0]["source"] == source
    with pytest.raises(ValueError, match="unavailable"):
        ws.dispatch(dict(action="catalog", projectId="main", kind=proposal["kind"]))
    with pytest.raises(ValueError, match="unauthorized"):
        ws.dispatch(message)
    with pytest.raises(ValueError, match="local review"):
        experiments.review(message, trusted=False)
    with pytest.raises(ValueError, match="stale"):
        experiments.review(message | {"revision": 1}, trusted=True)
    result = experiments.review(message, trusted=True)
    assert result["revision"] == 1 and not proposals(ws, "main")
    assert (
        ws.dispatch(dict(action="catalog", projectId="main", kind=proposal["kind"]))[
            "implementation"
        ]
        == message["sha256"]
    )
    node, port = src.split(".")
    edits = [
        dict(op="add", kind=proposal["kind"], id="custom"),
        dict(op="connect", source=src, target=f"custom.{port}"),
    ]
    ws.dispatch(dict(action="edit", revision=1, edits=edits))
    r = ws.dispatch(dict(action="run", revision=2, targets=["custom"]))
    folder = ws.directory("main") / "runs" / r["runId"]
    x = read_array(folder, r["outputs"][node][port])
    y = read_array(folder, r["outputs"]["custom"][dst])
    np.testing.assert_allclose(
        y, 2 * x if interface == "symbols" else [np.mean(abs(x) ** 2)], rtol=1e-14
    )


def test_proposal_integrity(tmp_path):
    ws = Workspace(tmp_path)
    req = dict(action="propose_algorithm", revision=0, source="def scale(x): return 2*x")
    a = ws.dispatch(req)
    b = ws.dispatch(req | {"interface": "symbols"})
    assert a["sha256"] != b["sha256"]
    review(ws, "main", 0, a["sha256"], approve=False)
    assert ws.load("main")[1] == 0
    file = ws.directory("main") / "proposals" / (b["sha256"] + ".json")
    data = json.loads(file.read_bytes())
    file.write_text(json.dumps(data | {"source": "def scale(x): return 3*x"}))
    with pytest.raises(ValueError, match="checksum"):
        review(ws, "main", 0, b["sha256"], approve=True)
    for bad in ("def z(x): return 1 # \u202e", "def z(x):\r return 1"):
        with pytest.raises(ValueError):
            ws.dispatch(req | {"source": bad})


def test_capability_is_scoped(monkeypatch):
    token = "1" * 64
    monkeypatch.setattr(experiments.environment, "token", lambda: token)
    monkeypatch.setenv("DT_STUDIO_DESKTOP_PORT", "12345")
    assert not experiments.trusted_window(token)
    assert not experiments.trusted_window(None)
    assert not experiments.trusted_window("你好")
    assert experiments.trusted_window(desktop_session.review_key(token)) == (
        experiments.os.name == "nt"
    )
    monkeypatch.delenv("DT_STUDIO_DESKTOP_PORT")
    assert not experiments.trusted_window(desktop_session.review_key(token))


def test_spectrum_conserves_power(tmp_path):
    ws = Workspace(tmp_path)
    r = ws.dispatch(dict(action="run", revision=0))
    req = dict(action="spectrum", runId=r["runId"], output="prefix.waveform", offset=3, limit=127)
    f = ws.dispatch(req, mode="ask")
    x = read_array(ws.directory("main") / "runs" / r["runId"], r["outputs"]["prefix"]["waveform"])[
        3:130
    ]
    w = np.hanning(127)
    assert f["frequencyHz"][63] == 0 and f["frequencyHz"][64] == pytest.approx(
        f["sampleRateHz"] / 127
    )
    assert np.sum(10 ** (np.array(f["powerDb"]) / 10)) == pytest.approx(
        np.sum(abs(w * x) ** 2) / np.sum(w * w)
    )
    for bad in (
        {"limit": 4097},
        {"output": "bits.bits"},
        {"offset": 999999},
        {"output": "ifft.blocks"},
    ):
        with pytest.raises(ValueError):
            ws.dispatch(req | bad)
