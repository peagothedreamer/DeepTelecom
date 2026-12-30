import json

import pytest

from deeptelecom.experiments import Project, Workspace, example
from deeptelecom.experiments.disclosure import agent_request
from deeptelecom.experiments.numerical import Program, Tensor
from deeptelecom.experiments.storage import digest, read
from deeptelecom.experiments.world import World


def test_machine_readable_contracts_share_models(tmp_path):
    ws = Workspace(tmp_path)
    for name, model in [
        ("project", Project),
        ("scene", World),
        ("tensor", Tensor),
        ("program", Program),
    ]:
        assert (
            ws.dispatch(dict(action="schema", type=name), mode="ask") == model.model_json_schema()
        )
    assert ws.dispatch(dict(action="catalog", compact=False))["scene_schema"] == ws.dispatch(
        dict(action="schema", type="scene")
    )
    data = ws.dispatch(dict(action="schema", type="language"))
    assert {"np.fft.ifft", "np.linalg.lstsq"} <= set(data["functions"])
    assert "np.save" not in data["functions"]
    assert data["localApprovalRequired"]
    with pytest.raises(ValueError, match="type|project"):
        ws.dispatch(dict(action="schema", type="unregistered"))


def test_receipt_matches_preview_and_execution_without_exposing_inputs(tmp_path):
    ws = Workspace(tmp_path)
    p = example()
    rev = ws.save(p, 0)
    args = dict(projectId=p.id, revision=rev, targets=["bits"])
    preview = ws.dispatch(dict(action="validate", **args), mode="ask")

    def call(action, **kw):
        return ws.dispatch(dict(action=action, **kw))

    check = agent_request(call, "preflight", args)
    assert not check["executed"] and check["status"] == "ready"
    assert check["order"] == ["bits"]
    assert not (ws.directory(p.id) / "runs").exists()
    assert preview["estimates"] == check["estimates"]
    assert "project" not in check
    assert check["projectSha256"] == digest(p.model_dump(mode="json"))
    verify = dict(action="verify_preflight", checkId=check["checkId"], sha256=check["sha256"])
    assert Workspace(tmp_path).dispatch(verify, mode="ask") == check
    run = ws.dispatch(dict(action="run", force=True, **args))
    manifest = read(ws.directory(p.id) / "runs" / run["runId"] / "run.json")
    assert run["forceRecompute"] and manifest["forceRecompute"] and not run["cached"]
    assert manifest["environment"] == check["environment"]
    assert manifest["estimates"] == check["estimates"]
    assert list(manifest["nodes"]) == check["order"]
    path = tmp_path / "checks" / check["checkId"] / "project.json"
    path.write_text("{}")
    with pytest.raises(ValueError, match="checksum"):
        ws.dispatch(verify)


@pytest.mark.parametrize(
    "defect", ["node", "device", "budget", "params", "version", "stale", "wiring"]
)
def test_preflight_rejects_same_request_as_real_run(tmp_path, defect):
    ws = Workspace(tmp_path)
    p = example()
    e = p.experiment()
    args = dict(projectId=p.id)
    if defect == "node":
        e.node("bits").kind = "source.unavailable"
    elif defect == "device":
        e.budget.device = "gpu"
    elif defect == "budget":
        e.budget.memory_bytes = 1
    elif defect == "version":
        e.node("bits").version = 17
    elif defect == "params":
        e.node("bits").params["count"] = -1
    elif defect == "wiring":
        e.edges.pop()
    rev = ws.save(p, 0)
    args["revision"] = rev + int(defect == "stale")
    blocked = ws.dispatch(dict(action="preflight", **args))
    assert blocked["status"] == "blocked" and not blocked["executed"]
    if defect == "stale":
        assert blocked["requestedRevision"] == rev + 1 and blocked["revision"] == rev
        assert "nodes" not in blocked
    else:
        assert blocked["nodes"]["bits"] == e.node("bits").kind
    for action in ("run", "validate"):
        with pytest.raises(ValueError) as error:
            ws.dispatch(dict(action=action, **args))
        assert str(error.value) == blocked["reason"]
    assert not (ws.directory(p.id) / "runs").exists()
    assert (
        Workspace(tmp_path).dispatch(
            dict(action="verify_preflight", checkId=blocked["checkId"], sha256=blocked["sha256"])
        )
        == blocked
    )


def test_draft_block_does_not_change_head(tmp_path):
    ws = Workspace(tmp_path)
    draft = example().model_dump(mode="json")
    draft["experiments"][0]["nodes"][0]["kind"] = "unknown!wrong"
    result = ws.dispatch(dict(action="preflight", project=draft))
    assert result["status"] == "blocked" and "kind" in result["reason"]
    assert result["projectSha256"] == digest(draft)
    assert ws.list()["projects"] == []
    check = tmp_path / "checks" / result["checkId"] / "check.json"
    check.write_text(json.dumps(read(check) | {"status": "ready"}))
    with pytest.raises(ValueError, match="checksum"):
        ws.dispatch(
            dict(action="verify_preflight", checkId=result["checkId"], sha256=result["sha256"])
        )
    with pytest.raises(ValueError, match="unauthorized"):
        ws.dispatch(dict(action="preflight", project=draft), mode="ask")
