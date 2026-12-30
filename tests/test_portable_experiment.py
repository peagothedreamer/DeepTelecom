import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from deeptelecom.experiments import Experiment, Project, Workspace, attach_tensor
from deeptelecom.experiments.algorithms import inspect_algorithm, register_algorithm
from deeptelecom.experiments.learning import import_dataset
from deeptelecom.experiments.portable import pack, transfer
from deeptelecom.experiments.reproduce import reproduce
from deeptelecom.experiments.storage import canonical, digest


def test_transfer_reauthorizes_code_and_carries_only_named_assets(tmp_path):
    ws = Workspace(tmp_path / "source")
    e = Experiment()
    p = Project(id="lab", experiments=[e])
    root = ws.directory(p.id)
    inputs = np.linspace(0, 2, 16).astype(complex)
    attach_tensor(
        p,
        root,
        "capture",
        inputs,
        dict(kind="Waveform", dtype="complex128", axes=["sample"], shape=[16], unit="1", fs=8000),
        origin="calibration-test",
        version="1.1",
    )
    np.save(tmp_path / "train.npy", inputs.real, allow_pickle=False)
    import_dataset(
        p, root, tmp_path / "train.npy", asset_id="measurements", origin="test", role="observation"
    )
    file = Path(__file__).parents[1] / "examples" / "iq_limiter.py"
    info = inspect_algorithm(file)
    e.add("input", "asset.capture").add("limit", "project." + info["id"])
    e.connect("input.value", "limit.waveform")
    result = register_algorithm(ws, p.id, ws.save(p, 0), file, authorize_sha256=info["sha256"])
    rev = result["revision"]
    run = ws.dispatch(dict(action="run", projectId=p.id, revision=rev))
    (root / "unrelated.txt").write_text("keep local")
    out = tmp_path / "lab.zip"
    with pytest.raises(ValueError, match="rights"):
        pack(ws, p.id, rev, out)
    bundle = pack(ws, p.id, rev, out, include_data=True)
    with ZipFile(out) as zipfile:
        assert not any("unrelated" in k or "runs/" in k for k in zipfile.namelist())
    assert not (tmp_path / "imported").exists()
    view = transfer(out)
    assert view["sha256"] == bundle["sha256"] and view["algorithms"][0]["source"] == info["source"]
    other = Workspace(tmp_path / "imported")
    with pytest.raises(ValueError, match="exact"):
        transfer(out, ws=other, authorize_sha256="1" * 64)
    assert other.list()["projects"] == []
    saved = transfer(out, ws=other, authorize_sha256=view["sha256"])
    assert saved["revision"] == 1 and saved["sourceRevision"] == rev
    assert other.load(p.id)[0].model_dump(mode="json") == view["project"]
    result = reproduce(root / "runs" / run["runId"], tmp_path / "rerun", workspace=other.root)
    assert result["status"] == "PASS" and all(
        o["sha256Matches"] for o in result["outputs"].values()
    )
    with pytest.raises(ValueError, match="new project"):
        transfer(out, ws=other, authorize_sha256=view["sha256"])


def test_rejects_extra_members_and_tampering(tmp_path):
    ws = Workspace(tmp_path)
    p = Project(id="simple")
    out = tmp_path / "one.zip"
    pack(ws, p.id, ws.save(p, 0), out)
    with ZipFile(out, "a") as z:
        z.writestr("../unexpected", "a")
    with pytest.raises(ValueError, match="layout"):
        transfer(out)
    assert not (tmp_path / "unexpected").exists()
    valid = tmp_path / "valid.zip"
    pack(ws, p.id, 1, valid)
    bad = tmp_path / "invalid.zip"
    with ZipFile(valid) as a, ZipFile(bad, "w") as b:
        b.writestr("manifest.json", a.read("manifest.json"))
        b.writestr("project.json", b"{}")
    with pytest.raises(ValueError, match="checksum"):
        transfer(bad)


@pytest.mark.parametrize(
    "case", ["revision", "duplicate", "role", "unit", "size", "summary", "tail", "nan"]
)
def test_verified_transport_is_not_enough_for_an_invalid_tensor(tmp_path, case):
    ws = Workspace(tmp_path / "from")
    p = Project(id="portable")
    values = np.array([0.2, -4.0, 1.0])
    model = dict(kind="Model", shape=[3], axes=["weight"], unit="1", role="prediction")
    attach_tensor(p, ws.directory(p.id), "weights", values, model, origin="fixture")
    rev = ws.save(p, 0)
    archive = tmp_path / "model.zip"
    pack(ws, p.id, rev, archive, include_data=True)
    with ZipFile(archive) as zipfile:
        files = {k: zipfile.read(k) for k in zipfile.namelist()}
    meta = json.loads(files.pop("manifest.json"))
    project = json.loads(files["project.json"])
    entry = project["models"][0]
    descriptor = json.loads(files.pop("tensors/" + entry["sha256"] + ".json"))
    item = descriptor["output"]
    if case == "revision":
        meta["revision"] = "1"
    if case == "role":
        project["datasets"].append(project["models"].pop())
    if case == "unit":
        descriptor["contract"]["unit"] = "V"
    if case == "size":
        item["bytes"] = 1
    if case == "summary":
        item["stats"]["mean"] = 1257.0
    if case in {"tail", "nan"}:
        original = files.pop("tensors/" + item["ref"][7:] + ".npy")
        if case == "nan":
            values[1] = np.nan
            data = io.BytesIO()
            np.save(data, values, allow_pickle=False)
            original = data.getvalue()
        else:
            original += b"trailing payload"
        key = hashlib.sha256(original).hexdigest()
        item.update(ref="sha256:" + key, bytes=len(original))
        files["tensors/" + key + ".npy"] = original
    entry["sha256"] = digest(descriptor)
    files["tensors/" + entry["sha256"] + ".json"] = canonical(descriptor)
    payload = canonical(project)
    files["project.json"] = b'{"id":"duplicate",' + payload[1:] if case == "duplicate" else payload
    meta["files"] = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    bad = tmp_path / "changed.zip"
    with ZipFile(bad, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
        z.writestr("manifest.json", canonical(meta))
    to = Workspace(tmp_path / "to")
    with pytest.raises(ValueError):
        transfer(bad)
    with pytest.raises(ValueError):
        transfer(bad, ws=to, authorize_sha256=hashlib.sha256(bad.read_bytes()).hexdigest())
    assert to.list()["projects"] == []
