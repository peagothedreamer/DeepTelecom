"""Keep evaluation partitions, objective units and restart order reproducible."""

import numpy as np
import pytest

from deeptelecom.experiments import Experiment, Project, Study, Workspace, example, study
from deeptelecom.experiments.learning import import_dataset


def _attach(ws, p, src, name, key, role="observation", partition=None):
    return import_dataset(
        p,
        ws.directory(p.id),
        src,
        asset_id=name,
        key=key,
        origin="fixture",
        role=role,
        partition=partition,
    )


@pytest.mark.parametrize("first", ["test", "train"])
def test_same_member_may_have_aliases_but_cannot_cross_partitions(tmp_path, first):
    ws = Workspace(tmp_path)
    e = Experiment().add("x", "dataset.features", asset="x")
    p = Project(experiments=[e])
    src = tmp_path / "data.npz"
    np.savez(src, one=np.arange(8), two=np.arange(8, 16))
    copy = tmp_path / "copy.npz"
    copy.write_bytes(src.read_bytes())
    other = "test" if first == "train" else "train"
    _attach(ws, p, src, "x", "one", partition=first)
    _attach(ws, p, copy, "alias", "one", partition=first)
    _attach(ws, p, src, "held", "two", partition=other)
    with pytest.raises(ValueError, match="train and test"):
        _attach(ws, p, copy, "wrong", "one", partition=other)
    with pytest.raises(ValueError, match="conflicting roles"):
        _attach(ws, p, src, "wrong", "one", role=first + "_label")
    rev = ws.save(p, 0)
    assert ws.dispatch(dict(action="run", revision=rev))["status"] == "completed"

    # A project created by an older importer can already contain contradictory references.
    old = Project()
    p.datasets.append(_attach(ws, old, copy, "other", "one", partition=other))
    with pytest.raises(ValueError, match="train and test"):
        ws.prepare(p, "main")


def test_saving_same_test_label_under_another_id_does_not_authorize_training(tmp_path):
    ws = Workspace(tmp_path)
    p = Project()
    path = tmp_path / "values.npy"
    np.save(path, np.arange(6, dtype=np.float64))
    _attach(ws, p, path, "testing", None, "test_label")
    with pytest.raises(ValueError, match="train and test"):
        _attach(ws, p, path, "training", None, "train_label")
    with pytest.raises(ValueError, match="conflicting roles"):
        _attach(ws, p, path, "observable", None, "observation")
    assert [a.id for a in p.datasets] == ["testing"]


def _group(**flags):
    return Study(
        id="scan",
        name="Scan",
        experimentId="main",
        metric="ber.metrics",
        variables={"noise.snr_db": [5.0, 10.0], "grid.fs": [960000.0, 1920000.0]},
        **flags,
    )


@pytest.mark.parametrize("span", [[0, 3], [1, 3]])
def test_region_cannot_mix_named_metrics_even_when_units_match(tmp_path, span):
    p = example()
    p.groups = [_group(region=span)]
    ws = Workspace(tmp_path)
    rev = ws.save(p, 0)
    for action in ("estimate_group", "group"):
        with pytest.raises(ValueError, match="mixes distinct"):
            ws.dispatch(dict(action=action, revision=rev, groupId="scan"))
    assert not (ws.directory(p.id) / "runs").exists()


@pytest.mark.parametrize("explicit", [None, ["noise.snr_db", "grid.fs"]])
def test_resume_saved_sdk_study_and_preserve_single_field_unit(tmp_path, explicit):
    p = example()
    p.groups = [_group(axis_order=explicit, region=[1, 2])]
    ws = Workspace(tmp_path)
    rev = ws.save(p, 0)
    before = study(ws, p, rev, "scan", batch_size=2)
    assert before["axisOrder"] == (explicit or ["grid.fs", "noise.snr_db"])
    assert before["status"] == "paused"
    cold = Workspace(tmp_path)
    after = cold.dispatch(
        dict(action="resume_group", revision=rev, groupRunId=before["groupRunId"])
    )
    assert after["status"] == "completed" and len(after["rows"]) == 4
    assert after["rows"][:2] == before["rows"]
    for row in after["rows"]:
        errors = cold.dispatch(
            dict(action="query", runId=row["runId"], node="ber", port="metrics", offset=1, limit=1)
        )
        assert row["unit"] == "bit" and row["value"] == errors["values"][0]
