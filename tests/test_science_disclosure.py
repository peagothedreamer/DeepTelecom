import json
from pathlib import Path

import pytest

from deeptelecom.experiments import Project, Workspace
from deeptelecom.experiments.disclosure import agent_request, public_result


@pytest.mark.parametrize(
    "role", ["ground_truth", "train_label", "test_label", "evaluation_label", "future_state"]
)
def test_role_projection_covers_nested_jobs_and_restricts_raw_queries(role):
    secret = dict(
        role=role,
        kind="Labels",
        shape=[2, 1],
        unit="1",
        ref="sha256:" + "a" * 64,
        attrs={"columns": ["secret"]},
        stats={"min": "secret"},
        values=["secret"],
        preview="secret",
    )
    run = dict(
        status="completed", projectId="main", runId="a" * 32, outputs={"split": {"target": secret}}
    )
    packet = {"jobs": [dict(details=[run])], "runs": (run,)}
    projected = public_result(packet)
    assert "secret" not in json.dumps(projected)
    assert "secret" in json.dumps(packet)
    assert projected["runs"][0]["outputs"]["split"]["target"] == {
        k: secret[k] for k in ("role", "kind", "shape", "unit", "ref")
    }
    assert public_result(projected) == projected
    calls = []

    def call(action, **args):
        calls.append(action)
        return run

    with pytest.raises(ValueError, match="Agent query"):
        agent_request(call, "query", dict(node="split", port="target", runId=run["runId"]))
    assert calls == ["result"]


def test_agent_rejects_changed_reference_before_returning_raw_samples():
    run_id = "a" * 32

    def call(action, **args):
        if action == "result":
            return dict(
                status="completed",
                projectId="main",
                runId=run_id,
                outputs={"signal": {"iq": {"role": "observation", "ref": "sha256:" + "a" * 64}}},
            )
        return dict(values=[42], ref="sha256:" + "b" * 64)

    with pytest.raises(ValueError, match="reference changed"):
        agent_request(call, "query", dict(node="signal", port="iq", runId=run_id))


def test_local_researcher_retains_archive_and_agent_receives_evaluation_only(tmp_path):
    ws = Workspace(tmp_path)
    p = Project.load((Path(__file__).parents[1] / "examples/learning_iq.json").read_bytes())
    rev = ws.save(p, 0)

    def call(action, **args):
        return ws.dispatch(dict(action=action, **args))

    first = agent_request(call, "run", dict(projectId=p.id, revision=rev))
    key = dict(projectId=p.id, runId=first["runId"])
    view = agent_request(call, "result", key)
    assert first == view
    assert "stats" not in view["outputs"]["reference"]["data"]
    assert "stats" in view["outputs"]["observed"]["data"]
    assert "stats" in call("result", **key)["outputs"]["split"]["test_y"]
    for target in ("train_y", "test_y"):
        args = dict(**key, node="split", port=target, limit=1)
        assert len(call("query", **args)["values"]) == 1
        with pytest.raises(ValueError, match="Agent query"):
            agent_request(call, "query", args)
    result = agent_request(call, "query", dict(**key, node="score", port="metrics"))
    assert len(result["values"]) == 4
    assert "score.metrics" in agent_request(call, "report", key)["metrics"]
    replay = agent_request(call, "replay", key)
    assert replay["identical"] and "stats" not in replay["outputs"]["split"]["test_y"]
