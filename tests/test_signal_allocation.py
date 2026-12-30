"""Independent policy controls and an on-disk Sionna RT reservation round trip."""

import math

import pytest

import deeptelecom as dt
from deeptelecom.bundle import hash_file
from deeptelecom.signal_allocation import TaskRequest, _reserve, _stations, _tasks


def _task(key, **kwargs):
    return dict(task_id=key, task_type="recover_iq", receiver_id="r", **kwargs)


def _example():
    return dict(
        run_id="unit",
        signal_manifest_sha256="0" * 64,
        metrics={"r": dict(status="ok", sources={"a": dict(evm_rms=0.01), "b": dict(evm_rms=0.1)})},
    )


def test_priority_capacity_and_exact_undo():
    receipt = _example()
    stations = _stations(
        ["a", "b"],
        ["r"],
        {
            "a": dict(cpu_load=0.7, queue_depth=3, max_queue_depth=5),
            "b": dict(available=False),
        },
    )
    initial = {tx: s.model_dump() for tx, s in stations.items()}
    tasks = [
        _task("exclusive"),
        _task("over", priority=1, exclusive=False),
        _task("second", priority=2, exclusive=False, estimated_cost=0.2),
        TaskRequest(**_task("first", priority=3, exclusive=False, estimated_cost=0.1)),
    ]
    planned, sources = _reserve(receipt, stations, _tasks(tasks, ["r"]))
    assert sources["a"]["r"] == "evm_rms_proxy_db"
    assert [item["task_id"] for item in planned["assignments"]] == ["first", "second"]
    first, second = planned["assignments"]
    assert first["quality_db"] == pytest.approx(40)
    assert first["score"] == pytest.approx(2 + 0.4995 - 0.55 * 0.7 - 0.05 * 3 - 0.1)
    assert first["cpu_load_after"] == second["cpu_load_before"] == 0.8
    assert second["cpu_load_after"] == 1 and second["queue_depth_after"] == 5
    over, exclusive = planned["rejected"]
    assert over["by_station"]["a"] == ["cpu_capacity", "queue_capacity"]
    assert "exclusive_conflict" in exclusive["by_station"]["a"]
    assert exclusive["by_station"]["b"] == ["station_unavailable"]
    assert planned["state_sha256"] != planned["next_state_sha256"]
    assert {tx: s.model_dump() for tx, s in stations.items()} == initial
    assert _reserve(receipt, stations, _tasks(tasks[::-1], ["r"]))[0] == planned


def test_quality_provenance_and_missing_receivers():
    receipt = _example()
    receipt["metrics"]["r"]["sources"]["b"] = {"sinr_db": 3}
    stations = _stations(["a", "b"], ["r"], {})
    tasks = [
        _task("need-sinr", allow_evm_proxy=False),
        _task("priority", priority=1, exclusive=False),
    ]
    result, _ = _reserve(receipt, stations, _tasks(tasks, ["r"]))
    assert result["assignments"][0]["base_station_id"] == "b"
    assert result["assignments"][0]["quality_source"] == "reported_sinr_db"
    assert result["rejected"][0]["by_station"]["a"] == ["proxy_disallowed"]
    receipt["metrics"]["r"] = {"status": "unavailable", "sources": {}}
    result, _ = _reserve(receipt, stations, _tasks(None, ["r"]))
    assert result["rejected"][0]["by_station"]["a"] == ["missing_quality"]
    assert result["state_sha256"] == result["next_state_sha256"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"unknown": {}},
        {"a": {"quality_db": {"r": 30}}},
        {"a": {"available": 1}},
        {"a": {"estimated_latency_ms": {"other": 0}}},
        {"a": {"cpu_load": math.nan}},
        {"a": {"queue_depth": 1, "max_queue_depth": 0}},
        {"a": {"capabilities": ["iq", "iq"]}},
    ],
)
def test_station_boundaries(overrides):
    with pytest.raises(ValueError):
        _stations(["a"], ["r"], overrides)


def test_invalid_reservations_rejected_before_planning(tmp_path):
    with pytest.raises(ValueError, match="digest"):
        dt.allocate_signal(tmp_path, expected_sha256=None)
    with pytest.raises(ValueError, match="duplicate"):
        _tasks([_task("x")] * 2, ["r"])
    for invalid in [
        dict(priority=True),
        dict(exclusive=1),
        dict(estimated_cost=-1),
        dict(min_sinr_db=math.inf),
    ]:
        with pytest.raises(ValueError):
            _tasks([_task("x", **invalid)], ["r"])


@pytest.mark.rt
def test_reserve_verified_qpsk_without_dispatch(tmp_path):
    config = dt.preset("signal")
    config.payload_samples = 32
    folder = tmp_path / "qpsk"
    receipt = dt.run(config, folder)
    pin = hash_file(folder / "signal.json")
    with pytest.raises(ValueError, match="independent MAT"):
        dt.allocate_signal(folder, expected_sha256=pin, require_mat=True)
    tx, other = [t.name for t in config.channel.transmitters]
    rx = config.channel.receivers[0].name
    overrides = {other: {"battery_fraction": 0}, tx: {"estimated_latency_ms": {rx: 4}}}
    tasks = [
        dict(_task("run"), receiver_id=rx),
        dict(_task("no-proxy"), receiver_id=rx, allow_evm_proxy=False, priority=2),
    ]
    allocation = dt.allocate_signal(
        folder, expected_sha256=pin, tasks=tasks, station_overrides=overrides
    )
    assert allocation["rollback_verified"] and allocation["physical_validation"] == "unvalidated"
    plan = allocation["reservation"]
    assert plan["rejected"][0]["by_station"][tx] == ["proxy_disallowed"]
    assert "battery_empty" in plan["rejected"][0]["by_station"][other]
    (item,) = plan["assignments"]
    assert item["base_station_id"] == tx and item["estimated_latency_ms"] == 4
    evm = receipt["metrics"][rx]["sources"][tx]["evm_rms"]
    assert item["quality_db"] == pytest.approx(-20 * math.log10(evm))
    assert item["quality_source"] == "evm_rms_proxy_db"
    assert receipt == dt.verify_signal(folder, expected_sha256=pin)
