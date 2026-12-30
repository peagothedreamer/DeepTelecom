"""LTE A3-2 waveform-to-PUSCH symbol extraction for the SDK and Studio.

A synchronized SISO prefix starts at the first normal-CP sample. The transmitter
uses zero window overlap. Only the transmitter prefix RMS calibrates amplitude.
The grid reference is an independent check and is never used for equalization.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

_RATE = 1_920_000
_NFFT = 128
_WIDTH = 72
_CP = [10, 9, 9, 9, 9, 9, 9] * 2
_ENDS = np.cumsum(np.tile(np.asarray(_CP, dtype=np.intp), 10) + _NFFT)
_DATA = np.arange(140 * _WIDTH).reshape(140, _WIDTH)[np.arange(140) % 7 != 3].ravel()


def allocation(samples: int) -> tuple[int, int]:
    """Protocol-only allocation. No transmitted symbols or known receiver gains required."""
    if not 0 < samples <= _ENDS[-1]:
        raise ValueError("Expected an IQ prefix from a single A3-2 frame.")
    blocks = int(np.searchsorted(_ENDS, samples, side="right"))
    if blocks == 0:
        raise ValueError("No complete SC-FDMA symbol in this prefix.")
    return blocks, int(np.searchsorted(_DATA, blocks * _WIDTH))


@dataclass(frozen=True, slots=True)
class Plan:
    """One verified 10 ms A3-2 uplink. Make a separate plan for each transmitter."""

    _ends: np.ndarray
    _indices: np.ndarray
    _grid_symbols: np.ndarray
    _sample_power: np.ndarray
    sample_rate_hz: int = _RATE
    nfft: int = _NFFT
    modulation: str = "QPSK"

    def _prefix(self, samples):
        if not isinstance(samples, (int, np.integer)) or not 0 < samples <= self._ends[-1]:
            raise ValueError("Expected an IQ prefix from a single A3-2 frame.")
        blocks, count = allocation(samples)
        rms = float(np.sqrt(np.mean(self._sample_power[:samples])))
        return blocks, count, rms

    def reference(self, samples: int) -> np.ndarray:
        """Transmitter's independently deprecoded MATLAB grid for complete PUSCH columns."""
        _, count, _ = self._prefix(samples)
        return self._grid_symbols[:count].copy()

    def metadata(self, samples: int) -> dict:
        """Record both the time-domain cutoff and the selected resource allocation."""
        blocks, count, rms = self._prefix(samples)
        return {
            "profile": "LTE A3-2",
            "modulation": self.modulation,
            "sampleRateHz": self.sample_rate_hz,
            "nfft": self.nfft,
            "subcarrierSpacingHz": self.sample_rate_hz // self.nfft,
            "cyclicPrefixSamplesPerSubframe": _CP.copy(),
            "halfSubcarrierCorrectionHz": -self.sample_rate_hz / (2 * self.nfft),
            "allocatedSubcarriers": _WIDTH,
            "iqSamples": int(samples),
            "completeScfdmaSymbols": blocks,
            "excludedDmrsSymbols": blocks - count // _WIDTH,
            "puschColumns": count // _WIDTH,
            "symbolCount": count,
            "discardedSamples": int(samples - self._ends[blocks - 1]),
            "sourcePrefixRms": rms,
            "reference": "MATLAB lteRMCULTool grid, ltePUSCHIndices and lteULDeprecode",
            "method": "CP removal, half-subcarrier correction, FFT, PUSCH RE selection, unitary IDFT",
        }


def extract_raw(raw):
    """Process an aligned, unnormalised A3-2 prefix using only fixed framing information."""
    blocks, count = allocation(len(raw))
    # Symbol-local n=0 is the first sample after CP. With windowing disabled
    # the FFT starts at that boundary, so no CP-fraction phase rotation is needed.
    n = np.arange(_NFFT)
    indices = _ENDS[:blocks, None] - _NFFT + n
    useful = raw[indices] * np.exp(-1j * np.pi * n / _NFFT)
    spectrum = np.fft.fftshift(np.fft.fft(useful, axis=1), axes=1)
    start = (_NFFT - _WIDTH) // 2
    grid = spectrum[:, start : start + _WIDTH]
    # A row here is a column in MATLAB's [subcarrier, symbol] resource grid.
    allocated = grid.ravel()[_DATA[:count]].reshape(-1, _WIDTH)
    return np.fft.ifft(allocated, axis=1, norm="ortho").ravel()


def demodulate(plan: Plan, iq: np.ndarray) -> np.ndarray:
    """Demodulate any synchronized, TX-normalized prefix, including a recovered estimate.

    No gain/phase fitting or hard decisions are applied. Receiver errors survive
    this fixed linear transform. A trailing incomplete symbol contributes nothing.
    """
    if not isinstance(plan, Plan):
        raise ValueError("A verified LTE PUSCH plan is required.")
    samples = np.asarray(iq)
    if samples.ndim != 1 or not np.iscomplexobj(samples) or not np.isfinite(samples).all():
        raise ValueError("Expected one finite complex IQ vector.")
    _, _, rms = plan._prefix(len(samples))
    symbols = extract_raw(samples.astype(complex) * rms)
    if not np.isfinite(symbols).all():
        raise ValueError("Nonfinite demodulated PUSCH symbols.")
    return symbols


def load_plan(mat_path: Path | str, *, required: bool = False) -> Plan | None:
    """Verify the generated frame, allocation and grid reference before prefix analysis.

    Old IQ-only fixtures have neither marker. Set required=True for newly generated
    production files. A partial or inconsistent export is always an error.
    """
    from scipy.io import loadmat

    marker, field = "studioLTEVersion", "puschPlan"
    mat = loadmat(
        mat_path,
        variable_names=["y", "Fs", "rmc", marker, field],
        simplify_cells=True,
    )
    if marker not in mat and field not in mat and not required and {"y", "Fs"} <= mat.keys():
        return None
    if not np.array_equal(mat.get(marker), 1) or not isinstance(mat.get(field), dict):
        raise ValueError("Incomplete or unsupported MATLAB LTE PUSCH export.")
    p = mat[field]
    rmc = mat.get("rmc")
    if (
        not isinstance(rmc, dict)
        or not isinstance(rmc.get("PUSCH"), dict)
        or not all(
            np.array_equal(rmc.get(k), value)
            for k, value in {
                "RC": "A3-2",
                "NULRB": 6,
                "NTxAnts": 1,
                "Windowing": 0,
                "CyclicPrefixUL": "Normal",
                "TotSubframes": 10,
                "NSubframe": 0,
                "Shortened": 0,
            }.items()
        )
        or not np.array_equal(rmc["PUSCH"].get("Modulation"), "QPSK")
        or not np.array_equal(rmc["PUSCH"].get("NLayers"), 1)
        or not np.array_equal(rmc["PUSCH"].get("PRBSet"), np.arange(6))
        or not np.array_equal(mat.get("Fs"), _RATE)
        or not np.array_equal(p.get("nfft"), _NFFT)
        or not np.array_equal(p.get("modulation"), "QPSK")
        or not np.array_equal(p.get("cp"), _CP)
        or not np.array_equal(p.get("gridSize"), [_WIDTH, 140])
    ):
        raise ValueError("Expected a full-band single-layer LTE A3-2 QPSK frame.")
    # The fourth SC-FDMA symbol of each normal-CP slot carries DM-RS.
    if not np.array_equal(p.get("re0"), _DATA):
        raise ValueError("Invalid A3-2 PUSCH indices or DM-RS exclusion.")
    indices = np.asarray(p["re0"], dtype=np.intp)
    ends = np.cumsum(np.tile(np.asarray(p["cp"], dtype=np.intp), 10) + _NFFT)
    source = np.asarray(mat.get("y"))
    reference = np.asarray(p.get("reference"))
    if (
        source.shape != (ends[-1],)
        or not np.iscomplexobj(source)
        or not np.isfinite(source).all()
        or reference.shape != indices.shape
        or not np.iscomplexobj(reference)
        or not np.isfinite(reference).all()
    ):
        raise ValueError("Invalid LTE IQ or transmitter-grid reference.")
    if not all(
        np.allclose(np.abs(axis), 1 / np.sqrt(2), rtol=0, atol=1e-12)
        for axis in (reference.real, reference.imag)
    ):
        raise ValueError("The transmitter grid does not contain A3-2 QPSK symbols.")
    # Both Studio signal workflows first cast the MAT prefix to complex64,
    # then evaluate its RMS in double precision before normalizing the payload.
    power = np.abs(source.astype(np.complex64).astype(complex)) ** 2
    if not np.isfinite(power).all() or not np.any(power[: ends[0]]):
        raise ValueError("Invalid source prefix power.")
    for array in (ends, indices, reference, power):
        array.setflags(write=False)
    plan = Plan(ends, indices, reference, power)
    measured = extract_raw(source)
    if not np.allclose(measured, reference, rtol=0, atol=1e-12):
        raise ValueError("The IQ waveform and MATLAB PUSCH grid disagree.")
    return plan
