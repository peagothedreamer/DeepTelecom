import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.new_workflow import ROOT, create


def test_generated_module(tmp_path):
    for folder in ("deeptelecom", "studio/backend", "signal_channel", "examples", "configs"):
        shutil.copytree(
            ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__")
        )
    shutil.copyfile(ROOT / "studio/__init__.py", tmp_path / "studio/__init__.py")
    name = "contract_test_margin"
    for key in ("scene", "../demo", "native", "2nd"):
        with pytest.raises(ValueError):
            create(tmp_path, key, key, key)
    path = create(tmp_path, name, "Link margin", "链路余量")
    assert path.relative_to(tmp_path) == Path("studio/backend/workflows/contract_test_margin.py")
    with pytest.raises(FileExistsError):
        create(tmp_path, name, "Duplicate", "重复")
    subprocess.run([sys.executable, "-c", _RUN], cwd=tmp_path, check=True, timeout=180)


_RUN = """
from pathlib import Path
from studio.backend import catalog, job, receipts, worker
from studio.backend.test_solver import scene
assert Path(catalog.__file__).resolve().is_relative_to(Path.cwd())
for shared in (False, True):
    entries = {i["id"]: i for i in catalog.catalog(shared=shared)}
    assert entries["contract_test_margin"]["zh"] == "链路余量"
    assert "contract_test_margin" not in [i["id"] for i in catalog.catalog(shared=shared, browser=True)]
    spec = dict(module="contract_test_margin", params={"target": 10.0})
    if shared:
        spec["scene"] = scene()
    request = catalog.normalize(spec)
    path = job.new_job(request, force_recompute=True)
    assert worker.execute(path) == 0
    receipts.verified_run(path, verify_all=True)
    report = job.read_json(path / "result.json")
    assert report["physicalValidation"] == "unvalidated"
    margin = report["series"][0]["y"]
    if shared:
        channel = job.read_json(path / "linked-channel.json")
        assert margin == [s - 10 for s in channel["sinrDb"]]
    else:
        assert margin == [4.0]
"""
