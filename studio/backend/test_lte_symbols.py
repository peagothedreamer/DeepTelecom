"""Numerical A3-2 tests, including an optional read-only MATLAB pair cross-check."""

import json
import os
from pathlib import Path

import numpy as np
import pytest
from scipy.io import loadmat, savemat

from .lte_symbols import demodulate, load_plan

PREFIXES = [(1024, 432, 64), (2048, 864, 128), (4096, 1800, 118), (8192, 3672, 100)]


def _frame(seed=18):
    """Independent Fourier synthesis directly at the half-integer carrier frequencies."""
    rng = np.random.default_rng(seed)
    real, imag = rng.choice([-1, 1], (2, 120, 72))
    qpsk = (real + 1j * imag) / np.sqrt(2)
    active = np.arange(140) % 7 != 3
    cp = np.array([10, 9, 9, 9, 9, 9, 9] * 2)
    # Non-data columns carry a deterministic test signal, never treated as PUSCH.
    grid = np.ones((140, 72), complex)
    grid[active] = np.fft.fft(qpsk, axis=1, norm="ortho")
    k = np.arange(-36, 36) + 0.5
    t = np.arange(-10, 128)
    samples = grid @ np.exp(2j * np.pi * k[:, None] * t / 128) / 128
    y = np.concatenate([s[-(128 + c) :] for s, c in zip(samples, np.tile(cp, 10), strict=True)])
    return dict(
        y=y,
        Fs=1_920_000,
        rmc=dict(
            RC="A3-2",
            NULRB=6,
            NTxAnts=1,
            Windowing=0,
            CyclicPrefixUL="Normal",
            TotSubframes=10,
            NSubframe=0,
            Shortened=0,
            PUSCH=dict(Modulation="QPSK", NLayers=1, PRBSet=np.arange(6)),
        ),
        studioLTEVersion=1,
        puschPlan=dict(
            nfft=128,
            modulation="QPSK",
            cp=cp,
            gridSize=[72, 140],
            re0=np.flatnonzero(np.repeat(active, 72)),
            reference=qpsk.ravel(),
        ),
    )


def _payload(x):
    raw = x.astype(np.complex64)
    rms = np.sqrt(np.mean(abs(raw.astype(complex)) ** 2))
    return (raw / rms).astype(np.complex64), rms


@pytest.fixture(scope="module")
def vector(tmp_path_factory):
    file = tmp_path_factory.mktemp("synth") / "frame.mat"
    frame = _frame()
    savemat(file, frame)
    return load_plan(file, required=True), frame["y"], frame["puschPlan"]["reference"]


@pytest.mark.parametrize("length,count,tail", PREFIXES)
def test_prefix_against_known_symbols(vector, length, count, tail):
    plan, source, expected = vector
    tx, rms = _payload(source[:length])
    metadata = plan.metadata(length)
    assert metadata["sourcePrefixRms"] == rms
    assert metadata["discardedSamples"] == tail
    assert metadata["symbolCount"] == count
    assert metadata["excludedDmrsSymbols"] + count // 72 == metadata["completeScfdmaSymbols"]
    assert metadata["halfSubcarrierCorrectionHz"] == -7500
    json.dumps(metadata, allow_nan=False)
    np.testing.assert_array_equal(plan.reference(length), expected[:count])
    np.testing.assert_allclose(demodulate(plan, tx), expected[:count], rtol=0, atol=3e-7)


def test_no_fitting_or_hard_decisions(vector):
    plan, source, _ = vector
    tx, _ = _payload(source[:2048])
    tx = tx.astype(complex)
    before = demodulate(plan, tx)
    gain = 0.42 - 0.19j
    np.testing.assert_allclose(demodulate(plan, gain * tx), gain * before, rtol=0, atol=2e-15)
    np.testing.assert_array_equal(demodulate(plan, tx * 0), np.zeros_like(before))
    # A single residual IQ error spreads over one allocation's full IDFT.
    tx[11] += 0.04j
    difference = abs(demodulate(plan, tx) - before)
    assert np.all(difference[:72] > 0)
    assert not difference[72:].any()


def test_cp_dmrs_and_partial_column_do_not_leak(vector):
    plan, source, _ = vector
    tx, _ = _payload(source[:2048])
    clean = demodulate(plan, tx)
    tx[:10] = 1e4
    tx[412:549] = -700j
    tx[1920:] = 1e3
    np.testing.assert_array_equal(demodulate(plan, tx), clean)
    assert len(plan.reference(138)) == 72
    assert len(plan.reference(137 + 138)) == 144
    with pytest.raises(ValueError, match="complete"):
        plan.reference(137)
    for invalid in (tx[:, None], tx.real, np.full(1024, np.nan + 1j), np.zeros(19201, complex)):
        with pytest.raises(ValueError):
            demodulate(plan, invalid)


def test_legacy_requires_explicit_production_check(tmp_path):
    path = tmp_path / "old.mat"
    savemat(path, {"y": np.ones(2048, complex), "Fs": 1_920_000})
    assert load_plan(path) is None
    with pytest.raises(ValueError, match="Incomplete"):
        load_plan(path, required=True)


@pytest.mark.parametrize(
    "fault", ["version", "plan", "index", "grid", "clock", "prefix", "iq", "qpsk"]
)
def test_inconsistent_export_never_silently_downgrades(tmp_path, fault):
    data = _frame()
    p = data["puschPlan"]
    if fault == "version":
        del data["studioLTEVersion"]
    elif fault == "plan":
        del data["puschPlan"]
    elif fault == "index":
        p["re0"][0] = 216  # first DM-RS RE
    elif fault == "grid":
        p["reference"][42] *= -1
    elif fault == "clock":
        data["Fs"] += 1
    elif fault == "prefix":
        p["cp"][0] -= 1
    elif fault == "iq":
        data["y"][78] *= -1
    elif fault == "qpsk":
        p["reference"][0] = np.nan
    path = tmp_path / "invalid.mat"
    savemat(path, data)
    with pytest.raises(ValueError):
        load_plan(path)


@pytest.mark.skipif(not os.getenv("STUDIO_LTE_PAIR"), reason="Requires a fresh MATLAB pair")
def test_matlab_pair(tmp_path):
    pair = Path(os.environ["STUDIO_LTE_PAIR"])
    report = []
    for i in (1, 2):
        path = pair / f"uplink{i}.mat"
        frame = loadmat(path, simplify_cells=True)
        plan = load_plan(path, required=True)
        y = frame["y"]
        ref = frame["puschPlan"]["reference"]
        for n, count, tail in [*PREFIXES, (19200, 8640, 0)]:
            payload, rms = _payload(y[:n])
            symbols = demodulate(plan, payload)
            # Raw doubles restored with the exact same prefix RMS as the production path.
            double = demodulate(plan, y[:n] / rms)
            assert plan.metadata(n)["discardedSamples"] == tail
            np.testing.assert_array_equal(plan.reference(n), ref[:count])
            delta = symbols - ref[:count]
            record = {
                "tx": i,
                **plan.metadata(n),
                "matlabGridMaxAbsError": float(np.max(abs(delta))),
                "doubleMaxAbsError": float(np.max(abs(double - ref[:count]))),
                "complex64RmsError": float(np.sqrt(np.mean(abs(delta) ** 2))),
            }
            report.append(record)
            (tmp_path / "grid-check.json").write_text(
                json.dumps(report, indent=2, allow_nan=False), encoding="utf8"
            )
            assert record["doubleMaxAbsError"] < 1e-12
            assert record["matlabGridMaxAbsError"] < 3e-7
