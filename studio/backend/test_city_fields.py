from types import SimpleNamespace

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom import bundle

from .job import ROOT


def test_field_identity():
    c = dt.load_config(ROOT / "configs/reflector.yaml")
    old = SimpleNamespace(
        config=c, manifest={"scene": {"sha256": "abc"}, "environment": {"version": 123}}
    )

    def matches(candidate, sha="abc", version=123):
        return bundle._same_fields(old, candidate, {"sha256": sha}, {"version": version})

    p = c.model_copy(deep=True)
    p.radio.power_dbm += 3
    p.transmitters[0].power_dbm = 40
    p.weather.enabled = True
    p.weather.rain_rate_mm_h = 25
    assert matches(p)
    assert not matches(p, sha="changed")
    assert not matches(p, version=456)
    for edit in [
        lambda x: setattr(x, "seed", x.seed + 1),
        lambda x: setattr(x.transmitters[0], "position_m", [2, 1, 3]),
        lambda x: setattr(x.receivers[0], "velocity_m_s", [1, 0, 0]),
        lambda x: setattr(x.radio, "frequency_hz", 6e9),
        lambda x: setattr(x.solver, "samples", 2 * x.solver.samples),
        lambda x: setattr(x.solver, "max_depth", 2),
        lambda x: setattr(x.antenna, "rows", 4),
    ]:
        variant = p.model_copy(deep=True)
        edit(variant)
        if variant != p:
            assert not matches(variant)


@pytest.mark.skipif(
    dt.capabilities()["sionna_rt"] != dt.capabilities()["required_rt"],
    reason="Sionna RT not installed",
)
def test_real_indoor_power_delta_and_source_receipt(tmp_path):
    c = dt.load_config(ROOT / "configs/indoor.yaml")
    c.solver.deterministic = True
    c.solver.samples = 4096
    c.solver.device = "cpu"
    dt.preflight(c, execution=True)
    baseline = dt.generate(c)
    baseline.export(tmp_path / "before")
    c.radio.power_dbm += 3
    cached = dt.generate(c, ray_source=tmp_path / "before")
    forced = dt.generate(c)
    assert cached.manifest["cache"]["run_id"] == baseline.manifest["run_id"]
    assert cached.manifest["ray_key"] != baseline.manifest["ray_key"]
    assert forced.manifest["cache"] is None and cached.data.keys() == forced.data.keys()
    for key, value in cached.data.items():
        np.testing.assert_array_equal(value, forced.data[key], err_msg=key)
    np.testing.assert_allclose(
        cached.data["power_dbm"], baseline.data["power_dbm"] + 3, atol=1e-12, rtol=0
    )
    cached.export(tmp_path / "changed")
    assert dt.verify_run(tmp_path / "changed")["integrity"] == "PASS"
