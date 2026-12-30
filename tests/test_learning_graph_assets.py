import hashlib
import json
import zipfile

import numpy as np
import pytest

from deeptelecom.experiments import Experiment, Project, Workspace, query, validate
from deeptelecom.experiments.learning import import_dataset
from deeptelecom.experiments.learning.datasets import verify_dataset_contract
from deeptelecom.experiments.storage import digest


def register(project, root, path, **options):
    return import_dataset(
        project, root, path, asset_id="obs", origin="controlled test", role="observation", **options
    )


def test_authorized_npz_bound_to_workspace_without_source_path(tmp_path):
    ws = Workspace(tmp_path / "work")
    e = Experiment().add("data", "dataset.features", asset="obs")
    p = Project(experiments=[e])
    path = tmp_path / "input.npz"
    values = np.array([[1, 2], [3, 4]], dtype=np.int16)
    np.savez_compressed(path, obs=values, unused=values + 1)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    folder = ws.directory(p.id)
    asset = register(p, folder, path, key="obs", columns=["amplitude", "intensity"], version="3.1")
    assert ws.save(p, 0) == 1
    with pytest.raises(ValueError, match="workspace"):
        validate(e)
    with pytest.raises(ValueError):
        Workspace(tmp_path / "web", web=True).prepare(p, "main")
    with pytest.raises(ValueError, match="manifest"):
        Workspace(tmp_path / "elsewhere").prepare(p, "main")
    np.savez(path, obs=values * 10)
    r = ws.dispatch(dict(action="run", revision=1))
    metadata = r["outputs"]["data"]["features"]["attrs"]
    assert (metadata["sha256"], metadata["source_sha256"], metadata["version"]) == (
        asset.sha256,
        sha,
        "3.1",
    )
    assert (
        query(folder / "runs" / r["runId"], "data", "features")["values"] == values.ravel().tolist()
    )
    assert "input.npz" not in json.dumps(r)
    for bad in ({"asset": "../obs"}, {"asset": "obs", "path": "input.npz"}):
        e.node("data").params = bad
        with pytest.raises(ValueError):
            ws.prepare(p, "main")
    assert ws.dispatch(dict(action="run", revision=1))["cached"] == ["data"]
    tensor = next((folder / "datasets").glob("*.npy"))
    raw = tensor.read_bytes()
    tensor.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    with pytest.raises(ValueError, match="checksum"):
        ws.dispatch(dict(action="run", revision=1))


@pytest.mark.parametrize(
    "values",
    [
        np.array([None], dtype=object),
        np.array([np.nan]),
        np.array([1 + 2j]),
        np.empty(0),
        np.ones((1, 2, 3)),
        np.ones((2, 129)),
        np.array([2**53 + 1]),
    ],
)
def test_import_rejects_unsupported_arrays_before_registration(tmp_path, values):
    p = Project()
    path = tmp_path / "sample.npy"
    np.save(path, values)
    with pytest.raises(ValueError):
        register(p, tmp_path / "assets", path)
    assert p.datasets == []


def test_big_header_and_unexpected_zip_members_rejected(tmp_path):
    p = Project()
    path = tmp_path / "invalid.npy"
    with path.open("wb") as f:
        np.lib.format.write_array_header_1_0(
            f, dict(descr="<f8", shape=(10**9, 8), fortran_order=False)
        )
    with pytest.raises(ValueError, match="bounded"):
        register(p, tmp_path / "assets", path)
    other = tmp_path / "invalid.npz"
    with zipfile.ZipFile(other, "w") as z:
        z.writestr("../obs.npy", path.read_bytes())
    with pytest.raises(ValueError, match="plain NPY"):
        register(p, tmp_path / "assets", other, key="obs")
    assert not p.datasets and not (tmp_path / "assets").exists()


@pytest.mark.parametrize(
    "field, value",
    [
        ("role", "observation"),
        ("unit", "dBm"),
        ("dtype", "float32"),
        ("attrs.partition", "train"),
        ("attrs.origin", "unknown"),
        ("attrs.source_sha256", "blank"),
        ("attrs.columns", ["target", "target"]),
        ("attrs.key", "../test"),
        ("shape", [3, 1]),
    ],
)
def test_metadata_rehash_cannot_relabel_dataset(tmp_path, field, value):
    folder = tmp_path / "assets"
    path = tmp_path / "test.npy"
    np.save(path, np.ones((3, 2)))
    asset = import_dataset(
        Project(), folder, path, asset_id="truth", origin="test", role="test_label"
    )
    record = json.loads((folder / "datasets" / (asset.sha256 + ".json")).read_bytes())
    assert verify_dataset_contract(record, asset).role == "test_label"
    target = record["tensor"]
    *prefix, key = field.split(".")
    for step in prefix:
        target = target[step]
    target[key] = value
    with pytest.raises(ValueError):
        verify_dataset_contract(record, asset.model_copy(update={"sha256": digest(record)}))


@pytest.mark.parametrize("origin", ["tensor-v1/model", "../private", "https://example.invalid"])
def test_dataset_origin_is_an_identifier(tmp_path, origin):
    path = tmp_path / "obs.npy"
    np.save(path, np.ones(3))
    with pytest.raises(ValueError, match="source identifier"):
        import_dataset(Project(), tmp_path, path, asset_id="obs", origin=origin, role="observation")
