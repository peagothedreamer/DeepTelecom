"""Algebraic corruption controls for both DTUAV contracts."""

import json

import numpy as np
import pytest
from test_dtuav import _fixture, _npz

from deeptelecom.datasets import ETOILE, FLOOR, semantic_sha256, validate_npz


@pytest.mark.parametrize("schema", [FLOOR, ETOILE])
@pytest.mark.parametrize(
    "fault, reason",
    [
        ("S_complex", "S_complex"),
        ("signal_noisy", "S_complex"),
        ("S_dB", "S_dB"),
        ("rotor_ids", "rotor index"),
        ("radii", "radius"),
        ("return_per_scatterer", "reciprocal"),
        ("weights", "reciprocal"),
        ("stft_nfft", "stft_nfft"),
        ("num_rotors", "num_rotors"),
        ("num_scatterers", "num_scatterers"),
    ],
)
def test_digest_cannot_substitute_for_physical_consistency(schema, fault, reason):
    x = _fixture(schema)
    if fault in {"stft_nfft", "num_rotors", "num_scatterers"}:
        meta = json.loads(x["metadata_json"].item())
        meta[fault] = True if fault == "num_scatterers" else 9
        x["metadata_json"] = np.asarray(json.dumps(meta))
    elif fault == "return_per_scatterer":
        # Replacing the complex square by magnitude squared also corrupts clean IQ.
        x[fault] = (np.abs(x["csi_one_way"]) ** 2).astype("<c16")
        x["signal_clean"] = x[fault].sum(1)
    elif fault == "signal_noisy":
        x[fault] = -x[fault]
    elif fault == "S_complex":
        x[fault] *= 1j
    elif fault == "radii":
        x[fault][:] = -1
    else:
        x[fault].flat[0] += 1
    with pytest.raises(ValueError, match=reason):
        validate_npz(_npz(x), schema, semantic_hash=semantic_sha256(x))


@pytest.mark.parametrize("key", ["uav_positions_m", "body_velocities", "uav_speeds_m_s"])
def test_per_aircraft_and_body_kinematics_agree(key):
    x = _fixture(ETOILE, single=False)
    x[key].flat[8] += 0.3
    with pytest.raises(ValueError, match="kinematics"):
        validate_npz(_npz(x), ETOILE)
