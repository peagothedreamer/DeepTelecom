from pathlib import Path

import numpy as np
import pytest

from deeptelecom.experiments import Project, Workspace, execute
from deeptelecom.experiments.storage import manifest_at, read_array

EXAMPLE = Path(__file__).parents[1] / "examples/handover.json"


def _run(p, root):
    ws = Workspace(root)
    result = execute(ws.prepare(p, "main"), root)
    folder = root / "runs" / result["runId"]

    def data(key):
        node, port = key.split(".")
        return read_array(folder, result["outputs"][node][port])

    return data, manifest_at(folder)


def test_power_timer_eligibility_and_traffic(tmp_path):
    p = Project.load(EXAMPLE.read_bytes())
    data, m = _run(p, tmp_path)
    t = np.arange(201) / 100
    delta = -40 + 40 * t[:, None] - np.array([-45.0, 45.0])
    distance = np.sqrt(delta**2 + 10**2 + 8.5**2)
    power = 24 + 20 * np.log10(299792458 / (4 * np.pi * 3.5e9 * distance))
    np.testing.assert_allclose(data("radio.power")[:, 0, :], power, atol=2e-12)
    starts = np.flatnonzero(power[:, 1] - power[:, 0] > 3)[0]
    crossing = starts + 8
    assert data("attach.switched").sum() == 1
    assert data("attach.switched")[crossing, 0] == 1
    np.testing.assert_array_equal(data("attach.cell")[:, 0], t >= t[crossing])
    allocations = data("service.grant")
    cells = data("attach.cell")[::2, :]
    for cell in [0, 1]:
        assert np.all(((cells == cell) * allocations).sum(axis=1) == 1)
    # Backlog, dropped and sent bits reconcile per user at every network event.
    observed = data("service.backlog") + np.cumsum(
        data("service.sent") + data("service.dropped"), axis=0
    )
    np.testing.assert_allclose(
        observed, np.broadcast_to(t[::2, None] * 35e6, observed.shape), atol=1e-7
    )
    assert all(e["role"] in {"prediction", "observation"} for e in m["access"])
    assert not any("truth" in k for k in m["outputs"]["radio"])


def test_causal_radio_matches_batch_and_future_activity_is_unobservable(tmp_path):
    p = Project.load(EXAMPLE.read_bytes())
    e = p.experiment()
    e.schedule.steps = 21
    data, _ = _run(p, tmp_path)
    e.schedule.steps = 11
    early, _ = _run(p, tmp_path)
    for name in ("radio.sinr", "radio.power", "attach.cell", "service.sent"):
        np.testing.assert_array_equal(data(name)[: len(early(name))], early(name))
    e.schedule = type(e.schedule)()
    e.edges.clear()
    e.nodes.clear()
    e.add("full", "scene.channel", frames=201, tones=33, path_slots=1)
    batch, _ = _run(p, tmp_path)
    np.testing.assert_allclose(data("radio.sinr"), batch("full.sinr")[:21], rtol=0, atol=1e-11)


def test_refuse_out_of_horizon_clock_and_mismatched_initial_cell(tmp_path):
    p = Project.load(EXAMPLE.read_bytes())
    ws = Workspace(tmp_path)
    e = p.experiment()
    e.schedule.steps += 1
    with pytest.raises(ValueError, match="duration"):
        ws.prepare(p, "main")
    e.schedule.steps -= 1
    e.node("radio").clock = None
    with pytest.raises(ValueError, match="channel clock"):
        ws.prepare(p, "main")
    e.node("radio").clock = "channel"
    e.node("attach").params["initial_station"] = 2
    with pytest.raises(ValueError, match="initial station"):
        ws.prepare(p, "main")
