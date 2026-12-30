import json
from copy import deepcopy

import pytest

from studio import browser

from . import catalog, linked, modules
from .test_solver import scene


def web(request):
    return json.loads(browser.prepare(json.dumps(request), validate=True))


def fields(entry):
    return {f["key"]: f for f in entry["fields"]}


def test_browser_projection_cannot_edit_desktop_choices():
    desktop = deepcopy(catalog.fields("signal"))
    local = deepcopy(linked.fields("signal"))
    status = json.loads(browser.status())
    assert not status["sionna"] and status["analytic"]
    examples = {m["id"]: m for m in status["workflows"]}
    shared = {m["id"]: m for m in status["sceneWorkflows"]}
    assert set(examples) == {"ris", "uav", "isac"}
    assert set(shared) == {k for k, m in modules.MODULES.items() if m.shared_in_browser}
    assert shared["city"]["engine"] == "Analytic"
    assert fields(examples["isac"])["profile"]["options"] == ["joint_isac"]
    assert fields(shared["signal"])["samples"]["options"] == [1024, 2048]
    assert fields(shared["signal"])["pilot"]["options"] == [128, 256]
    assert catalog.fields("signal") == desktop and linked.fields("signal") == local
    projected = linked.fields("signal", browser=True)
    next(f for f in projected if f["key"] == "samples")["options"].clear()
    assert linked.fields("signal", browser=True) == shared["signal"]["fields"]
    assert linked.fields("signal") == local
    assert next(f for f in desktop if f["key"] == "samples")["options"][-1] == 8192


def test_browser_defaults_round_trip_through_local_worker():
    data = scene(frames=8)
    data["stations"].append(dict(id="c", position=[2, 4, 5], powerDbm=10))
    data["receivers"][0]["kind"] = "uav"
    data["panels"] = [
        dict(id="p", position=[0, 5, 2], rows=4, columns=4, yaw=0, bits=2, enabled=True)
    ]
    status = json.loads(browser.status())
    for shared, section in [(False, "workflows"), (True, "sceneWorkflows")]:
        for item in status[section]:
            module = item["id"]
            assert "unavailable" not in item, module
            assert item["runtime"] == "browser"
            assert item["scope"] == ("scene" if shared else "example")
            assert item["group"] in {"research", "simulation"}
            controls = fields(item)
            assert len(controls) == len(item["fields"])
            for f in controls.values():
                if type(f["default"]) in (int, float):
                    assert type(f["integer"]) is bool
                if "options" in f:
                    assert f["default"] in f["options"]
            params = {k: f["default"] for k, f in controls.items()}
            if module == "calibration":
                params["observations"] = "0,-44\n1,-43\n2,-45"
            request = dict(module=module, params=params)
            if shared:
                request["scene"] = data
            else:
                assert item["coverage"] == "independent" and item["products"] == ["report"]
            normalized = web(request)
            assert normalized["params"] == params
            assert catalog.normalize(normalized) == normalized


def test_step_and_integral_type_are_independent():
    for shared in (True, False):
        for module in catalog.catalog(shared=shared):
            for f in module["fields"]:
                if type(f["default"]) not in (int, float):
                    continue
                assert modules.integer_field(dict(f, step=0.25)) == f["integer"]
                assert modules.integer_field(dict(f, step=1)) == f["integer"]
    assert not modules.integer_field(dict(key="rain", default=1, step=1))
    assert modules.integer_field(dict(key="rpm", default=1.0, step=0.01))
    with pytest.raises(ValueError, match="numeric type"):
        modules.integer_field(dict(key="unspecified", default=1.0, step=1))
    entries = {m["id"]: fields(m) for m in catalog.catalog(browser=True)}
    rain = entries["uav"]["rain"]
    assert rain["step"] == 1 and not rain["integer"]
    assert web(dict(module="uav", params={"rain": 12.5}))["params"]["rain"] == 12.5
    assert entries["uav"]["rpm"]["integer"] and entries["uav"]["rpm"]["step"] == 50
    with pytest.raises(ValueError, match="integer"):
        web(dict(module="uav", params={"rpm": 1500.5}))
    assert web(dict(module="uav", params={"rpm": 1501}))["params"]["rpm"] == 1501


def test_browser_rejects_desktop_only_requests():
    local = catalog.normalize(dict(module="isac"))
    assert local["params"]["profile"] == "persistent_multimodal_joint"
    assert web(dict(module="isac"))["params"]["profile"] == "joint_isac"
    with pytest.raises(ValueError, match="profile"):
        web(local)
    for request in (
        dict(module="city"),
        dict(module="native"),
        dict(module="scene", params=scene(backend="sionna")),
        dict(module="weather", scene=scene(backend="sionna")),
    ):
        with pytest.raises(ValueError, match="local edition"):
            web(request)


@pytest.mark.parametrize("normalize", [catalog.normalize, web])
def test_product_selection_is_canonical_and_strict(normalize):
    directory = {m["id"]: m for m in linked.catalog(browser=normalize is web)}
    assert {k for k, m in directory.items() if m["coverage"] == "required"} == {"city"}
    for name in ("city",):
        mandatory = dict(module=name, scene=scene())
        assert directory[name]["products"] == ["channel", "coverage"]
        assert normalize(mandatory) == normalize(dict(mandatory, includeCoverage=True))
        with pytest.raises(ValueError, match="requires coverage"):
            normalize(dict(mandatory, includeCoverage=False))
    optional = dict(module="weather", scene=scene())
    assert directory["weather"]["coverage"] == "optional"
    assert directory["weather"]["products"] == ["channel"]
    base = normalize(optional)
    assert "includeCoverage" not in base
    assert normalize(dict(optional, includeCoverage=False)) == base
    with_grid = normalize(dict(optional, includeCoverage=True))
    assert with_grid == dict(base, includeCoverage=True)
    assert normalize(with_grid) == with_grid
    for invalid in [0, 1, "false", None, {}, []]:
        with pytest.raises(ValueError, match="includeCoverage"):
            normalize(dict(optional, includeCoverage=invalid))
    direct = dict(module="scene", params=scene())
    canonical = normalize(direct)
    assert "includeCoverage" not in canonical
    assert normalize(dict(direct, includeCoverage=True)) == canonical
    assert normalize(dict(direct, includeCoverage=False)) == dict(canonical, includeCoverage=False)
    for invalid in [0, 1, "false", None, {}, []]:
        with pytest.raises(ValueError, match="includeCoverage"):
            normalize(dict(direct, includeCoverage=invalid))
    for option in [True, False]:
        with pytest.raises(ValueError, match="includeCoverage"):
            normalize(dict(module="ris", includeCoverage=option))
