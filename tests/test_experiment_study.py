import pytest

from deeptelecom.experiments import Study, Workspace, example
from deeptelecom.experiments.storage import manifest_at


def project(method="grid", **kwargs):
    p = example()
    group = dict(
        id="compare",
        name="Link",
        experimentId="main",
        metric="evm.metrics",
        variables={"noise.snr_db": [-3.0, 1.0, 5.0, 9.0]},
        method=method,
        budget=12,
        repeats=2,
        seed=5,
    )
    p.groups = [Study(**(group | kwargs))]
    return p


def test_factorial_paired(tmp_path):
    ws = Workspace(tmp_path)
    p = project(validation_repeats=2)
    assert ws.save(p, 0) == 1
    req = dict(groupId="compare", revision=1)
    assert ws.dispatch(dict(action="estimate_group", **req))["runs"] == 10
    assert not (ws.directory("main") / "runs").exists()
    report = ws.dispatch(dict(action="group", **req))
    assert report["status"] == "completed"
    assert len(report["rows"]) == 10
    assert report["best"]["params"] == {"noise.snr_db": 9.0}
    assert report["best"]["paired_delta"]["ci_high"] < 0
    assert len({x["seed"] for x in report["rows"]}) == 4
    folders = [ws.directory("main") / "runs" / row["runId"] for row in report["rows"]]
    bits = [manifest_at(path)["outputs"]["bits"]["bits"]["ref"] for path in folders]
    assert len(set(bits[:8])) == 2 and len(set(bits)) == 4


@pytest.mark.parametrize(
    "method", ["random", "gradient", "bayesian", "ablation", "sensitivity", "monte_carlo", "pareto"]
)
def test_designs(tmp_path, method):
    ws = Workspace(tmp_path)
    p = project(method, repeats=1, secondary="ber.metrics" if method == "pareto" else None)
    ws.save(p, 0)
    out = ws.dispatch(dict(action="group", groupId="compare", revision=1))
    assert out["best"]["params"]["noise.snr_db"] == 9 and not out["failures"]
    if method == "pareto":
        assert out["pareto"] == [out["best"]]


def test_no_overbudget_or_unscannable(tmp_path):
    ws = Workspace(tmp_path)
    for i, change in enumerate(
        [
            dict(budget=1),
            dict(variables={"ber.reference": [1]}),
            dict(variables={"noise.snr_db": [1.0, 1.0]}),
            dict(index=99),
        ]
    ):
        ws.save(project(**change), i)
        with pytest.raises(ValueError):
            ws.dispatch(dict(action="group", groupId="compare", revision=i + 1))
    assert not (ws.directory("main") / "runs").exists()
