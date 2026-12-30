import json

import pytest

from studio.backend import catalog, job, linked, modules, receipts, worker
from studio.backend.test_solver import scene


@pytest.mark.parametrize("name", modules.MODULES)
def test_module_contract(name):
    workflow = catalog.workflow(name)
    assert callable(workflow.run)
    if modules.MODULES[name].scene_handler:
        assert callable(workflow.run_scene)
    for fields in (catalog.fields(name), linked.fields(name)):
        assert len({f["key"] for f in fields}) == len(fields)
        for field in fields:
            assert field["zh"] and field["label"]
            if type(field["default"]) in (int, float):
                assert isinstance(field["integer"], bool)
    with pytest.raises(ValueError, match="Unexpected parameter"):
        catalog.validate_params(name, {"__unknown__": 1})


def test_registry_disallows_reserved_duplicate_and_path_ids():
    row = vars(modules.MODULES["weather"])
    for name in ("scene", "native", "bad.name", "../weather", "", "a" * 33):
        with pytest.raises(ValueError, match="module ID"):
            modules._register([(name, row)])
    with pytest.raises(ValueError, match="duplicate"):
        modules._register([("demo", row), ("demo", row)])


def test_scene_weather_receipt(tmp_path, monkeypatch):
    monkeypatch.setattr(job, "RUNS", tmp_path)
    attenuation = []
    for rate in (0, 25):
        request = catalog.normalize(
            dict(module="weather", scene=scene(frequencyGHz=28, rainRate=rate))
        )
        path = job.new_job(request, force_recompute=True)
        assert worker.execute(path) == 0
        receipts.verified_manifest(path)
        report = json.loads((path / "result.json").read_text("utf8"))
        assert report["physicalValidation"] == "unvalidated"
        assert report["context"]["serving"] == "a"
        metrics = {m["label"]: m["value"] for m in report["metrics"]}
        assert metrics["Rain rate"] == rate
        attenuation.append(metrics["Peak attenuation"])
    assert attenuation[0] == 0 < attenuation[1]
