from pathlib import Path

import numpy as np
import pytest

from deeptelecom.experiments import Project, run, validate
from deeptelecom.experiments.project import Schedule
from deeptelecom.experiments.storage import manifest_at, read_array, verify


def loop():
    return Project.load(
        (Path(__file__).parents[1] / "examples/feedback.json").read_bytes()
    ).experiment()


def read(folder, result, output):
    node, key = output.split(".")
    return read_array(folder, result["outputs"][node][key]).reshape(-1)


@pytest.mark.parametrize("delay", [1, 2, 5])
def test_delayed_control_and_conservation(tmp_path, delay):
    e = loop()
    e.edges[1].delay = delay
    plan = validate(e)
    assert plan["estimates"]["events"] == 276
    assert plan["outputs"]["link"]["power"]["shape"] == (201, 1)
    result = run(e, tmp_path)
    folder = tmp_path / "runs" / result["runId"]
    assert verify(folder, result["sha256"])["arrays"] == 12
    m = manifest_at(folder)
    assert m["nodes"]["power"]["events"] == 67

    def data(port):
        return read(folder, result, port)

    measured = data("link.snr")
    actions = data("power.action")
    np.testing.assert_allclose(data("power.time_s"), np.arange(0, 201, 3) * 0.01, atol=1e-15)
    # Update from the measurement taken at this tick only. The actuator waits N channel ticks.
    expected = 0
    for i, snr in enumerate(measured[::3]):
        expected = np.clip(expected + 0.5 * (12 - snr), -20, 20)
        assert actions[i] == pytest.approx(expected)
    np.testing.assert_allclose(
        data("link.power"), np.r_[np.zeros(delay), np.repeat(actions, 3)[:-delay]]
    )
    t = data("queue.time_s")
    q = data("queue.backlog")
    sent = data("queue.sent")
    dropped = data("queue.dropped")
    rate = data("queue.rate")
    np.testing.assert_allclose(q + np.cumsum(sent + dropped), 54e6 * t, atol=1e-7)
    np.testing.assert_allclose(
        sent[1:], np.minimum(q[:-1] + 54e6 * np.diff(t), rate[:-1] * np.diff(t))
    )
    log = {v["node"]: v for v in m["access"]}
    assert log["link"]["initial_zeros"] == delay
    assert log["power"]["role"] == "observation" and log["power"]["max_age_s"] == 0
    assert not result["cached"]


def test_differing_clocks_never_round_up_to_future(tmp_path):
    e = loop()
    e.schedule = Schedule(mode="stream", steps=9, interval_s=0.01)
    e.clocks.sensor = 0.013
    e.clocks.channel = 0.023
    result = run(e, tmp_path, targets=["power"])
    folder = tmp_path / "runs" / result["runId"]
    assert "queue" not in result["outputs"]
    t = read(folder, result, "power.time_s")
    snr = read(folder, result, "link.snr")
    action = read(folder, result, "power.action")
    assert len(snr) == 4 and len(t) == 7
    for i, stamp in enumerate(t):
        current = snr[int(stamp / 0.023)]
        prev = action[i - 1] if i else 0
        assert action[i] == pytest.approx(np.clip(prev + 0.5 * (12 - current), -20, 20))
    other = run(e, tmp_path, targets=["power"])
    assert other["outputs"] == result["outputs"] and not other["cached"]


@pytest.mark.parametrize(
    "case,match",
    [
        ("loop", "zero-delay"),
        ("batch", "causal"),
        ("future", "horizon"),
        ("clock", "missing channel clock"),
        ("protected", "incompatible delayed"),
        ("unknown", "unknown node"),
        ("large", "budget"),
        ("history", "undeclared feedback"),
        ("explicit", "conflict"),
        ("events", "event mode"),
    ],
)
def test_schedule_preflight(case, match):
    e = loop()
    match case:
        case "loop":
            e.edges[1].delay = 0
        case "batch":
            e.schedule = Schedule()
        case "future":
            e.schedule.events["queue"].append(2.5)
        case "clock":
            e.clocks.channel = None
        case "protected":
            e.edges[1].source = "link.true_snr"
        case "unknown":
            e.schedule.events["other"] = [0]
        case "large":
            e.clocks.channel = 1e-12
        case "history":
            e.edges[0].delay = 1
        case "explicit":
            e.node("queue").clock = "network"
        case "events":
            e.schedule.events = {}
    with pytest.raises(ValueError, match=match):
        validate(e)


def test_cancellation_closes_arrays_and_preserves_failure(tmp_path):
    from deeptelecom.experiments.engine import execute
    from deeptelecom.experiments.graph import compile_graph

    ticks = 0

    def check():
        nonlocal ticks
        ticks += 1
        if ticks > 22:
            raise InterruptedError("cancelled by test")

    with pytest.raises(InterruptedError):
        execute(compile_graph(loop()), tmp_path, check=check)
    (folder,) = (tmp_path / "runs").iterdir()
    assert manifest_at(folder)["status"] == "cancelled"
    assert not list(folder.glob("*.npy"))


def test_remove_keeps_schedule_consistent():
    e = loop()
    e.replace("power", "control.power", gain=0.3)
    assert e.node("power").clock == "sensor"
    e.remove("queue")
    assert not e.schedule.events
