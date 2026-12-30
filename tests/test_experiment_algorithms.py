from pathlib import Path

import numpy as np
import pytest

from deeptelecom.experiments import Workspace
from deeptelecom.experiments.algorithms import inspect_algorithm, register_algorithm
from deeptelecom.experiments.storage import read_array


def test_registration_requires_source_approval_and_survives_restart(tmp_path):
    file = Path(__file__).parents[1] / "examples/iq_limiter.py"
    ws = Workspace(tmp_path)
    info = inspect_algorithm(file)
    with pytest.raises(ValueError, match="digest"):
        register_algorithm(ws, "main", 0, file, authorize_sha256="0" * 64)
    registered = register_algorithm(ws, "main", 0, file, authorize_sha256=info["sha256"])
    ws = Workspace(tmp_path)
    schema = ws.dispatch(dict(action="catalog", projectId="main", kind=registered["kind"]))
    assert schema["implementation"] == info["sha256"]
    assert set(schema["scannable"]) == {"gain", "compression"}
    ws.dispatch(
        dict(
            action="edit",
            revision=1,
            edits=[
                dict(op="add", kind=registered["kind"], id="amp", params={"gain": 1.2}),
                dict(op="connect", source="prefix.waveform", target="amp.waveform"),
            ],
        )
    )
    result = ws.dispatch(dict(action="run", revision=2, targets=["amp"]))
    folder = ws.directory("main") / "runs" / result["runId"]
    x, y = [read_array(folder, result["outputs"][node]["waveform"]) for node in ("prefix", "amp")]
    np.testing.assert_allclose(y, 1.2 * x / (1 + 0.1 * np.abs(x)), rtol=1e-14)
    assert ws.dispatch(dict(action="replay", runId=result["runId"]))["identical"]
    for bad in ("register", "inspect-algorithm"):
        with pytest.raises(ValueError, match="unauthorized"):
            ws.dispatch(dict(action=bad))
    asset = next((ws.directory("main") / "algorithms").glob("*.json"))
    asset.write_text(asset.read_text("utf8").replace("0.1", "0.2"), encoding="utf8")
    with pytest.raises(ValueError, match="checksum"):
        ws.dispatch(dict(action="validate"))


@pytest.mark.parametrize(
    "code",
    [
        "import os",
        "def f(x): return x.__class__",
        "def f(x): return open('missing')",
        "def f(x): return sum(x for x in [])",
        "def f(x): return x ** 2",
        "@unknown\ndef f(x): return x",
        "def f(x): return f(x)",
        "def f(x,alpha=f()): return x",
        "def f(x): return " + "x+" * 70 + "x",
    ],
)
def test_language_is_closed(tmp_path, code):
    path = tmp_path / "untrusted.py"
    path.write_text(code, encoding="utf8")
    with pytest.raises(ValueError):
        inspect_algorithm(path)
