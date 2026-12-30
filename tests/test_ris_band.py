import itertools

import numpy as np
import pytest

import deeptelecom as dt
from deeptelecom.bundle import read, write
from deeptelecom.cli import main
from deeptelecom.ris_band import _coordinate
from deeptelecom.ris_program import verify_program


def score(c, factor=1):
    q = dt.refine_ris(c, factor) if factor > 1 else c
    d = dt.RISBackend().solve(q)
    i, _, j, _ = d["reference"]
    return np.linalg.norm(d["mimo_cfr"][i, :, j])


@pytest.mark.parametrize("bits", [0, 1, 2, 4])
def test_mean_gain_preserves_initial_objective(bits):
    c = dt.preset("ris_mimo")
    c.ris.bits = bits
    c.ris.amplitude_scale = np.linspace(0, 1, 80).reshape(8, 10).tolist()
    initial = dt.optimize_ris(c)
    improved = dt.optimize_ris_band(c)
    assert score(improved) >= score(initial) * (1 - 1e-12)
    assert c.ris.mode == "focus"
    assert improved.ris.mode == "fixed"
    assert improved.ris.bits == bits


@pytest.mark.parametrize("factor", [1, 2])
def test_lookup_table_voltage_and_refinement(factor):
    c = dt.preset("ris_table")
    c.ris.response_table.voltage_v = [1.0, 2.0]
    q = dt.optimize_ris_band(c, integration_factor=factor, sweeps=8)
    assert q.ris.mode == "states"
    d = dt.RISBackend().solve(q)
    assert np.array_equal(d["command_voltage_v"], np.asarray(q.ris.state_index) + 1.0)
    # Exhaust this specific six-actuator example. Do not assume general global optimality.
    power = []
    for choice in itertools.product(range(2), repeat=6):
        c.ris.state_index = np.reshape(choice, (2, 3)).tolist()
        power.append(score(c, factor))
    assert score(q, factor) == pytest.approx(max(power), rel=1e-12, abs=0)


def test_discrete_coordinate_update_uses_the_frequency_dependent_alphabet():
    rng = np.random.default_rng(27)

    def random_phase(shape):
        return np.exp(1j * rng.uniform(-np.pi, np.pi, shape))

    background = random_phase((4, 3))
    element = random_phase((1, 4, 3))
    alphabet = random_phase((3, 8)) * rng.random((3, 8))
    optimum = max(range(8), key=lambda i: np.linalg.norm(background + element[0] * alphabet[:, i]))
    for i in range(8):
        actual = _coordinate(background, element, np.array([i]), alphabet, sweeps=1)
        assert actual.tolist() == [optimum]


def test_continuous_one_actuator_exact_matched_filter():
    base = np.array([[1j, 2], [7, -3j]], complex)
    x = np.array([[[1, 2j], [2j, 4]]], complex)
    result = _coordinate(base, x, np.array([0.0]), None, sweeps=1)
    z = np.vdot(x[0], base)
    np.testing.assert_allclose(np.exp(1j * result[0]), z / abs(z), rtol=1e-14)


def test_band_motion_follows_the_same_rule(tmp_path):
    c = dt.joint_preset()
    c.motion.control = "band_power"
    c.motion.frames = 2
    c.motion.rate_hz /= 4
    c.motion.latency_frames = 1
    out = tmp_path / "joint"
    dt.run(c, out)
    d = dt.load_data(out)
    np.testing.assert_array_equal(d["control_from_frame"], [[0, 0]])
    np.testing.assert_array_equal(d["phase_rad"][0, 0], d["phase_rad"][0, 1])
    c = dt.joint_preset("joint_isac")
    c.motion.control = "band_power"
    with pytest.raises(ValueError, match="coupled"):
        dt.preflight(c)


def test_cli_receipt_checked_and_no_fake_improvement(tmp_path):
    folder = tmp_path / "band"
    assert (
        main(
            [
                "ris",
                "optimize",
                "configs/ris_mimo.yaml",
                "--objective",
                "band-power",
                "--out",
                str(folder),
            ]
        )
        == 0
    )
    report = read(folder / "comparison.json")
    assert report["before_band_dbm"] < report["optimized_band_dbm"]
    assert report["optimized_carrier_dbm"] < report["before_carrier_dbm"]
    assert verify_program(folder)["optimized_band_dbm"] == report["optimized_band_dbm"]
    write(folder / "comparison.json", dict(report, optimized_band_dbm=99.0))
    with pytest.raises(ValueError, match="band power"):
        verify_program(folder)


@pytest.mark.parametrize(
    "options",
    [
        dict(integration_factor=False),
        dict(sweeps=0),
        dict(sweeps=True),
        dict(carrier_background=1j),
        dict(band_background=np.inf),
        dict(band_background=np.array([0])),
    ],
)
def test_invalid_inputs(options):
    with pytest.raises(ValueError):
        dt.optimize_ris_band(dt.preset("ris_mimo"), **options)
