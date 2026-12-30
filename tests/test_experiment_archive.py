import json
import zipfile
from xml.etree import ElementTree

import pytest

from deeptelecom.experiments import Workspace, example
from deeptelecom.experiments.reproduce import reproduce
from deeptelecom.experiments.storage import verify
from deeptelecom.experiments.templates import traffic, uav_ris


@pytest.mark.parametrize("template", [example, traffic, uav_ris])
def test_portable_generation_archive_and_numerical_reproduction(template, tmp_path):
    from deeptelecom.experiments.report import export

    p = template()
    ws = Workspace(tmp_path / "web", web=True)
    result = ws.dispatch(dict(action="run", projectId=p.id, revision=ws.save(p, 0)))
    folder = ws.directory(p.id) / "runs" / result["runId"]
    info = export(folder)
    assert export(folder) == info
    target = ws.directory(p.id) / "exports" / info["filename"]
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        z.extractall(tmp_path / "unpacked")
    run = tmp_path / "unpacked" / result["runId"]
    assert verify(run, result["sha256"])["integrity"] == "PASS"
    assert json.loads((run / "project.json").read_bytes()) == p.model_dump(mode="json")
    report = json.loads((run / "report.json").read_bytes())
    assert report["physicalValidation"] == "unvalidated"
    assert 1 <= len(report["plots"]) <= 8
    assert all(len(x["values"]) <= 128 for x in report["plots"])
    assert ElementTree.parse(run / "plots.svg").getroot().tag.endswith("svg")
    comparison = reproduce(run, tmp_path / "local")
    assert comparison["status"] == "PASS" and comparison["sameConfiguration"]
    assert all(row["sha256Matches"] for row in comparison["outputs"].values())
    (run / "project.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="checksum"):
        reproduce(run, tmp_path / "blocked")
    assert not (tmp_path / "blocked").exists()


def test_web_rejects_local_backends_before_run(tmp_path):
    ws = Workspace(tmp_path, web=True)
    p = traffic()
    p.scenes[0].format = "studio-0.4"
    p.scenes[0].data = {"map": {"source": "city"}, "simulation": {"backend": "analytic"}}
    with pytest.raises(ValueError, match="procedural"):
        ws.prepare(p, "main")
    p = traffic()
    p.experiment().node("link").params.update(path_slots=512)
    with pytest.raises(ValueError, match="budget"):
        ws.prepare(p, "main")


def test_catalog_exposes_only_supported_web_nodes_and_schemas(tmp_path):
    ws = Workspace(tmp_path, web=True)
    c = ws.dispatch({"action": "catalog"})
    assert {n["kind"] for n in c["nodes"]} == set(c["web_kinds"])
    assert "scene_schema" in c
    assert {"traffic", "uavris"} == {p["id"] for p in c["templates"]}
    assert not any(n["requires_preflight"] for n in c["nodes"])
    assert all(n["modes"] == ["batch"] for n in c["nodes"])
