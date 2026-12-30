import json
from pathlib import Path

import numpy as np
import pytest

from deeptelecom.experiments import (
    Definition,
    Experiment,
    Params,
    Project,
    Study,
    Workspace,
    builtin_registry,
    query,
    run,
    validate,
    verify,
)
from deeptelecom.experiments.learning import import_dataset


def example():
    return Project.load((Path(__file__).parents[1] / "examples" / "learning_iq.json").read_bytes())


def array(folder, result, node, port):
    return np.load(folder / (result["outputs"][node][port]["ref"][7:] + ".npy"), allow_pickle=False)


def test_iq_holdout_matches_independent_augmented_least_squares(tmp_path):
    e = example().experiment()
    r = run(e, tmp_path)
    folder = tmp_path / "runs" / r["runId"]
    assert verify(folder, r["sha256"])["physicalValidation"] == "unvalidated"
    accesses = json.loads((folder / "run.json").read_bytes())["access"]
    assert {a["source"] for a in accesses if a["purpose"] == "trainer"} == {
        "split.train_x",
        "split.train_y",
    }
    assert [a["node"] for a in accesses if a["role"] == "test_label"] == ["score"]
    x, y, z, t = [
        array(folder, r, "split", port) for port in ("train_x", "train_y", "test_x", "test_y")
    ]
    meta = r["outputs"]["split"]
    assert len(x) + len(t) == e.node("bits").params["count"] // 2
    assert meta["test_x"]["t0"] == meta["test_y"]["t0"] == len(x) / meta["train_x"]["fs"]
    assert meta["test_x"]["attrs"]["start_row"] == len(x)
    scale = np.sqrt(e.node("fit").params["penalty"] * len(x))
    design = np.vstack([(x - x.mean(0)) / x.std(0), scale * np.eye(2)])
    target = np.vstack([y - y.mean(0), np.zeros((2, 2))])
    slopes = np.linalg.lstsq(design, target, rcond=None)[0]
    predicted = ((z - x.mean(0)) / x.std(0)) @ slopes + y.mean(0)
    np.testing.assert_allclose(predicted, array(folder, r, "infer", "prediction"), atol=2e-14)
    mse = np.mean((t - predicted) ** 2)
    nmse = np.linalg.norm(t - predicted) ** 2 / np.linalg.norm(t) ** 2
    assert query(folder, "score", "metrics")["values"] == pytest.approx(
        [mse, mse**0.5, nmse, len(t)]
    )
    gain = e.node("path").params["paths"][0]
    power = gain["gain_real"] ** 2 + gain["gain_imag"] ** 2
    noise = e.node("noise").params["variance"]
    assert nmse == pytest.approx(noise / (noise + power), rel=0.2)
    assert nmse < np.mean((z - t) ** 2) / np.mean(t**2)


def test_holdout_roles_and_whole_groups_rejected_before_execution():
    e = example().experiment()
    e.node("split").params["test_rows"] = 1025
    with pytest.raises(ValueError, match="whole groups"):
        validate(e)
    e.node("split").params.update(test_rows=1024, gap_rows=64)
    info = validate(e)["outputs"]["split"]
    assert info["test_x"]["attrs"]["start_row"] == info["train_x"]["shape"][0] + 64
    next(a for a in e.edges if a.target == "fit.labels").source = "split.test_y"
    with pytest.raises(ValueError, match="trainer cannot read test_label"):
        validate(e)


@pytest.mark.parametrize(
    "selection",
    [
        dict(metric="score.metrics"),
        dict(metric="bits.bits", secondary="score.metrics", method="pareto"),
        dict(metric="bits.bits", constraints={"score.metrics": [0.0, 1.0]}),
    ],
)
def test_heldout_score_cannot_select_an_optimizer_candidate(tmp_path, selection):
    p = example()
    p.groups = [
        Study(
            id="search",
            name="Selection",
            experimentId="main",
            variables={"fit.penalty": [0.001, 0.01]},
            **selection,
        )
    ]
    ws = Workspace(tmp_path)
    revision = ws.save(p, 0)
    for action in ("estimate_group", "group"):
        with pytest.raises(ValueError, match="test|held.out"):
            ws.dispatch(dict(action=action, groupId="search", projectId=p.id, revision=revision))
    assert not (ws.directory(p.id) / "runs").exists()


@pytest.mark.parametrize("purpose", ["trainer", "controller"])
def test_intermediate_metric_cannot_leak_heldout_labels(purpose):
    e = example().experiment()
    registry = builtin_registry()
    ports = registry.resolve("learning.score").outputs
    for name, role in (("copy", "evaluator"), ("consumer", purpose)):
        kind = "fixture." + name
        registry.register(
            Definition(
                kind,
                name,
                "Test",
                Params,
                ports,
                ports,
                lambda p, x: x,
                lambda p, x, ctx: x,
                purpose=role,
            )
        )
        e.add(name, kind)
    e.connect("score.metrics", "copy.metrics").connect("copy.metrics", "consumer.metrics")
    with pytest.raises(ValueError, match="access|test|held.out"):
        validate(e, registry)


def attach(ws, p, tmp_path, name, value, role="observation", **options):
    path = tmp_path / (name + ".npy")
    np.save(path, value, allow_pickle=False)
    return import_dataset(
        p, ws.directory(p.id), path, asset_id=name, origin="unit-test", role=role, **options
    )


def model_graph(e, train_x, train_y, test_x, test_y):
    return (
        e.add("fit", "learning.ridge", penalty=0.001)
        .add("predict", "learning.predict")
        .add("score", "learning.score")
        .connect(train_x, "fit.features")
        .connect(train_y, "fit.labels")
        .connect("fit.model", "predict.model")
        .connect(test_x, "predict.features")
        .connect("predict.prediction", "score.prediction")
        .connect(test_y, "score.labels")
    )


def test_static_assets_replay_and_swapping_heldout_labels_does_not_change_training(tmp_path):
    ws = Workspace(tmp_path / "work")
    e = (
        Experiment()
        .add("x", "dataset.features", asset="x")
        .add("y", "dataset.train_labels", asset="y")
        .add("z", "dataset.features", asset="z")
        .add("t", "dataset.test_labels", asset="t")
    )
    model_graph(e, "x.features", "y.labels", "z.features", "t.labels")
    p = Project(experiments=[e])
    x, z = np.arange(1, 21), np.arange(21, 26)
    attach(ws, p, tmp_path, "x", x, partition="train")
    attach(ws, p, tmp_path, "y", x * 3 + 2, role="train_label")
    attach(ws, p, tmp_path, "z", z, partition="test")
    attach(ws, p, tmp_path, "t", z * 3 + 2, role="test_label")
    attach(ws, p, tmp_path, "changed", z * 2 - 1, role="test_label")
    assert ws.save(p, 0) == 1
    assert str(tmp_path) not in p.model_dump_json()
    ws = Workspace(tmp_path / "work")
    first = ws.dispatch(dict(action="run", revision=1))
    assert ws.dispatch(dict(action="replay", runId=first["runId"]))["identical"]
    ws.dispatch(
        dict(
            action="edit",
            revision=1,
            edits=[dict(op="configure", id="t", params=dict(asset="changed"))],
        )
    )
    second = ws.dispatch(dict(action="run", revision=2))
    assert {"fit", "predict"} <= set(second["cached"])
    assert json.loads(json.dumps(first["outputs"]["predict"])) == json.loads(
        json.dumps(second["outputs"]["predict"])
    )
    assert (
        first["outputs"]["score"]["metrics"]["ref"] != second["outputs"]["score"]["metrics"]["ref"]
    )
    p, _ = ws.load("main")
    p.experiment().node("y").params["asset"] = "changed"
    with pytest.raises(ValueError, match="train_label"):
        ws.prepare(p, "main")
    p.datasets[-1].role = "train_label"
    with pytest.raises(ValueError, match="checksum"):
        ws.prepare(p, "main", targets=["y"])


def test_two_sensor_clocks_no_future_samples_or_silent_staleness(tmp_path):
    ws = Workspace(tmp_path / "work")
    e = (
        Experiment()
        .add("a", "dataset.features", asset="a")
        .add("b", "dataset.features", asset="b")
        .add("sync", "learning.align", max_age_s=0.2)
        .connect("a.features", "sync.primary")
        .connect("b.features", "sync.auxiliary")
    )
    p = Project(experiments=[e])
    attach(ws, p, tmp_path, "a", np.arange(11), fs=10.0)
    attach(ws, p, tmp_path, "b", np.arange(4) * 30, fs=4.0)
    with pytest.raises(ValueError, match="freshness"):
        ws.prepare(p, "main")
    e.node("sync").params["max_age_s"] = 0.25
    r = run(e, ws.directory(p.id), registry=ws.registry_for(p, e))
    data = array(ws.directory(p.id) / "runs" / r["runId"], r, "sync", "features")
    expected = [0, 0, 0, 30, 30, 60, 60, 60, 90, 90, 90]
    np.testing.assert_array_equal(data[:, 1], expected)
    assert r["outputs"]["sync"]["features"]["attrs"]["method"] == "causal zero-order hold"
    for name, options in [
        ("static", {}),
        ("late", dict(fs=4.0, t0=0.1)),
        ("frame", dict(fs=4.0, frame="map")),
    ]:
        attach(ws, p, tmp_path, name, np.arange(5), **options)
        e.node("b").params["asset"] = name
        with pytest.raises(ValueError, match="sync"):
            ws.prepare(p, "main")


def test_split_rejects_unpaired_labels_even_with_identical_row_count(tmp_path):
    ws = Workspace(tmp_path / "work")
    e = (
        Experiment()
        .add("a", "dataset.features", asset="a")
        .add("y", "dataset.targets", asset="y")
        .add("split", "learning.split", test_rows=4)
        .connect("a.features", "split.features")
        .connect("y.labels", "split.truth")
    )
    p = Project(experiments=[e])
    attach(ws, p, tmp_path, "a", np.arange(20), fs=4.0)
    for name, options in [
        ("static", {}),
        ("offset", dict(fs=4.0, t0=0.1)),
        ("cohort", dict(fs=4.0, cohort="other")),
    ]:
        attach(ws, p, tmp_path, name, np.arange(20), role="ground_truth", **options)
        e.node("y").params["asset"] = name
        with pytest.raises(ValueError, match="mismatch"):
            ws.prepare(p, "main")


def test_prediction_uses_target_physics_and_rejects_changed_reference(tmp_path):
    ws = Workspace(tmp_path / "work")
    e = (
        Experiment()
        .add("a", "dataset.features", asset="a")
        .add("b", "dataset.targets", asset="b")
        .add("split", "learning.split", test_rows=4)
        .connect("a.features", "split.features")
        .connect("b.labels", "split.truth")
    )
    model_graph(e, "split.train_x", "split.train_y", "split.test_x", "split.test_y")
    p = Project(experiments=[e])
    x = np.arange(20)
    obs = {"unit": "1", "source": "simulation"}
    target = {"reference": "absolute", "tap_rate_hz": 1.92e6}
    attach(ws, p, tmp_path, "a", x, quantity=obs)
    attach(ws, p, tmp_path, "b", x**2, role="ground_truth", fc=3.5e9, quantity=target)
    r = run(e, ws.directory(p.id), registry=ws.registry_for(p, e))["outputs"]
    assert r["split"]["test_x"]["attrs"]["quantity"] == obs
    out = r["predict"]["prediction"]
    assert out["attrs"]["quantity"] == target and out["fc"] == 3.5e9
    assert r["fit"]["model"]["attrs"]["target_quantity"] == target
    score = builtin_registry().resolve("learning.score")
    plan = ws.prepare(p, "main")
    inputs = next(s for s in plan.steps if s.node.id == "score").inputs
    inputs["labels"].attrs["quantity"] = target | {"reference": "relative"}
    with pytest.raises(ValueError, match="physical"):
        score.infer(score.parameters(), inputs)
