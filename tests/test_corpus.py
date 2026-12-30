import shutil
from argparse import ArgumentParser

import numpy as np
import pytest

from deeptelecom import corpus_cli
from deeptelecom.bundle import hash_file, read, write
from deeptelecom.corpus import CorpusPlan, generate_corpus, iter_corpus, make_plan, verify_corpus


def tiny():
    plan = make_plan(counts=(1, 1, 1), carriers_hz=[3.5e9], rain_mm_h=[0.0, 25.0])
    for flight in plan.flights:
        u = flight.request["uav"]
        u.update(samples=128, nfft=64)
        path = u["trajectory"]["points_m"]
        path[1] = (np.asarray(path[0]) + [0.03, 0.0, 0.0]).tolist()
    return plan


def cli(*args):
    parser = ArgumentParser()
    corpus_cli.register(parser.add_subparsers(dest="op", required=True))
    return corpus_cli.run(parser.parse_args(["corpus", *map(str, args)]))


@pytest.fixture(scope="module")
def product(tmp_path_factory):
    path = tmp_path_factory.mktemp("flights")
    plan = tiny()
    plan.save(path / "plan.json")
    out = path / "source"
    first = cli("generate", path / "plan.json", "--out", out, "--max-new", 2)
    assert first["created"] == first["verified"] == 2
    assert not first["complete"] and not (out / "manifest.json").exists()
    original = hash_file(out / "000-0-0" / "receipt.json")
    with pytest.raises(FileExistsError):
        generate_corpus(plan, out)
    changed = tiny()
    changed.seed += 1
    with pytest.raises(ValueError, match="changed"):
        generate_corpus(changed, out, resume=True)
    final = cli("generate", path / "plan.json", "--out", out, "--resume")
    assert final["created"] == 4 and final["verified"] == 6 and final["complete"]
    assert hash_file(out / "000-0-0" / "receipt.json") == original
    assert cli("verify", out, "--expect-sha256", final["manifest_sha256"])["series"] == 12
    return out


def test_round_trip_and_preflight(tmp_path):
    plan = tiny()
    plan.save(tmp_path / "plan.json")
    assert CorpusPlan.load(tmp_path / "plan.json") == plan
    assert cli("validate", tmp_path / "plan.json")["shards"] == 6
    with pytest.raises(FileExistsError):
        plan.save(tmp_path / "plan.json")
    bad = tmp_path / "bad"
    plan.flights[-1].request["uav"]["trajectory"]["points_m"][1] = [100.0, 100.0, 100.0]
    with pytest.raises(ValueError):
        generate_corpus(plan, bad)
    assert not bad.exists()
    with pytest.raises(ValueError, match="duplicate carrier"):
        make_plan(carriers_hz=[3.5e9, 3.5e9])
    with pytest.raises(ValueError, match="duplicate weather"):
        make_plan(rain_mm_h=[5.0, 5.0])
    with pytest.raises(ValueError, match="counts"):
        make_plan(counts=(1, 1, 0))


@pytest.mark.parametrize("same", ["source", "trajectory", "layout", "seed", "clock"])
def test_groups(same):
    p = tiny()
    x, y = p.flights[:2]
    if same == "source":
        x.source = y.source
    elif same == "trajectory":
        x.request["uav"]["trajectory"] = y.request["uav"]["trajectory"].copy()
        x.request["uav"]["trajectory"]["max_speed_m_s"] = 40.0
    elif same == "layout":
        x.request["transmitters"] = y.request["transmitters"][::-1]
    elif same == "seed":
        x.request["seed"] = y.request["seed"]
    elif same == "clock":
        x.request["radio"]["sample_rate_hz"] = 21e3
    with pytest.raises(ValueError, match=same):
        p.jobs()


def test_weather_and_native_axes(product):
    samples = list(iter_corpus(product, split="test"))
    assert len(samples) == 2
    a, b = samples
    assert a.source == b.source and a.split == b.split == "test"
    np.testing.assert_array_equal(a.time_s, b.time_s)
    assert a.echo.shape == b.echo.shape == (1, 2, 128)
    assert np.linalg.norm(a.echo - b.echo) > 0
    assert (a.native / "data/sample.npz").is_file()
    with pytest.raises(ValueError, match="digest"):
        verify_corpus(product, expected_sha256="0" * 64)
    assert generate_corpus(tiny(), product, resume=True)["created"] == 0


@pytest.mark.parametrize("target", ["index", "group", "native", "receipt", "claim", "missing"])
def test_tampering(product, tmp_path, target):
    out = tmp_path / "data"
    shutil.copytree(product, out)
    shard = out / "000-0-0"
    if target == "index":
        (out / "index.csv").write_text("modified", encoding="utf8")
    elif target in ("group", "claim"):
        manifest = read(out / "manifest.json")
        if target == "group":
            manifest["shards"][0]["split"] = "invalid"
        else:
            manifest["physical_validation"] = "calibrated"
        write(out / "manifest.json", manifest)
    elif target == "native":
        p = shard / "native/data/sample.npz"
        p.write_bytes(p.read_bytes() + b"changed")
    elif target == "receipt":
        write(shard / "receipt.json", {})
    else:
        (shard / "receipt.json").unlink()
    with pytest.raises((ValueError, AssertionError)):
        verify_corpus(out)
    with pytest.raises((ValueError, AssertionError)):
        generate_corpus(tiny(), out, resume=True)


def test_joint_native_and_weather_on_shared_clock(tmp_path):
    """Real joint solver with two carriers and paired native channel/echo arrays."""
    from deeptelecom.joint import load_joint_data

    plan = make_plan("joint", counts=(1, 1, 1), carriers_hz=[3.5e9, 28e9], rain_mm_h=[0.0])
    for flight in plan.flights:
        u = flight.request["uav"]
        u.update(samples=128, nfft=64)
        path = u["trajectory"]["points_m"]
        path[1] = (np.asarray(path[0]) + [0.03, 0.0, 0.0]).tolist()
        flight.request["motion"].update(frames=2, rate_hz=312.5)
    source = tmp_path / "joint"
    result = generate_corpus(plan, source)
    assert result["series"] == 6 and result["split_counts"] == {
        "train": 1,
        "validation": 1,
        "test": 1,
    }
    assert verify_corpus(source, expected_sha256=result["manifest_sha256"])["shards"] == 3
    (sample,) = iter_corpus(source, split="test")
    assert sample.echo.shape == (2, 1, 128)
    d = load_joint_data(sample.native)
    np.testing.assert_array_equal(d["echo"], sample.echo)
    np.testing.assert_array_equal(d["carrier_hz"], [3.5e9, 28e9])
    np.testing.assert_array_equal(sample.time_s[d["frame_sample"]], d["time_s"])
    assert d["cfr"].shape[:2] == (2, 2)
    assert np.any(d["cfr"]) and np.any(d["echo"])
