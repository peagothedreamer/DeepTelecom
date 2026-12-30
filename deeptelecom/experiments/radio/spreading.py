"""Two synchronous payloads, separate guarded pilots and independent receive streams."""

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params, Port
from .channel import accumulate, check_fir
from .contracts import IQ, METRICS, compare_axes, metrics, spec
from .rt import MATRIX

PILOTS = Port("Pilots", "1", ("source", "chip"), "prior")
PAIR = {"waveform1": IQ, "waveform2": IQ}
TAPS = Port("CIR", "1", ("transmitter", "lag"), "prediction")
SCORES = (
    "pilot_rank",
    "payload_rank",
    "pilot_condition",
    "payload_condition",
    "pilot_fit_relative_residual",
    "mean_block_fit_relative_residual",
)


class Spread(Params):
    chips: int = Field(64, ge=2, le=8192, description="Power-of-two chips per payload sample")
    guard: int = Field(
        16, ge=0, le=8192, description="Zero guard after every coded block in samples"
    )


class Recovery(Params):
    ridge: float = Field(1.0e-8, ge=0, le=1, description="Relative Tikhonov regularization")


def _pair(x):
    a, b = x["waveform1"], x["waveform2"]
    compare_axes(a, b)
    if a.fc is None or b.fc is None or a.normalization != b.normalization:
        raise ValueError("Both transmitted waveforms need the same carrier and normalization")
    return a


def _spread_spec(p, x):
    from ...signal_channel._io import MAX_SAMPLES
    from ...signal_channel.separation import pilot_shape

    src = _pair(x)
    if p.chips & (p.chips - 1):
        raise ValueError("Expected a power-of-two code length")
    pilot_shape(2, p.chips, p.guard)
    n = src.shape[0]
    samples = (n + 1) * (p.chips + p.guard)
    if not n or samples > MAX_SAMPLES:
        raise ValueError(
            f"Guarded frame must have a payload and fit the SDK limit of {MAX_SAMPLES} samples"
        )
    out = {
        k: spec(
            IQ,
            (samples,),
            source=src,
            normalization="unscaled chip amplitude",
            attrs={"chips": p.chips, "guard": p.guard},
        )
        for k in PAIR
    }
    out["pilots"] = spec(
        PILOTS,
        (2, p.chips),
        source=src,
        normalization="unit chip energy",
        attrs={
            "samples": n,
            "guard": p.guard,
            "payload_normalization": src.normalization,
            "framing": [x[k].attrs for k in PAIR],
        },
    )
    return out


def _spread(p, x, ctx):
    from ...signal_channel import build_training_frames, orthogonal_pilots

    codes = orthogonal_pilots(2, p.chips, seed=ctx.seed)
    data = dict(zip(codes, [x[k] for k in PAIR], strict=True))
    frames, _ = build_training_frames(data, codes, guard_samples=p.guard)
    return {
        "pilots": np.stack(list(codes.values())),
        **{k: v.astype(complex) for k, v in zip(PAIR, frames.values(), strict=True)},
    }


def _mix_spec(p, x):
    src = _pair(x)
    h = x["matrix"]
    compare_axes(src, h, check_shape=False)
    check_fir(h, src, x["waveform2"])
    if h.shape[:-1] != (2, 1, 2, 1):
        raise ValueError(
            "Requires a static two-link pair with one port per station and carrier phase included"
        )
    coded = "chips" in src.attrs
    if coded and (h.shape[-1] - 1 > src.attrs["guard"] or src.attrs != x["waveform2"].attrs):
        raise ValueError("Synchronous guards must cover the declared FIR support")
    return {
        k: spec(
            IQ,
            src.shape,
            source=src,
            normalization="coherent receive amplitude",
            attrs=src.attrs.copy() if coded else {},
        )
        for k in PAIR
    }


def _mix(p, x, ctx):
    out = {}
    for i, rx in enumerate(PAIR):
        y = np.zeros(ctx.outputs[rx].shape, complex)
        for j, tx in enumerate(PAIR):
            accumulate(y, x[tx], x["matrix"][i, 0, j, 0], 0.0, ctx.inputs[tx].fs, ctx.check)
        out[rx] = y
    return out


def _recover_spec(p, x):
    src, codes = x["waveform"], x["pilots"]
    compare_axes(src, codes, check_shape=False)
    k, chip = codes.shape
    guard = codes.attrs["guard"]
    n = codes.attrs["samples"]
    if (
        k != 2
        or src.shape != ((1 + n) * (chip + guard),)
        or (src.attrs.get("chips"), src.attrs.get("guard")) != (chip, guard)
    ):
        raise ValueError("Misaligned pilot or payload frame")
    out = {
        key: spec(
            IQ, (n,), source=src, normalization=codes.attrs["payload_normalization"], attrs=frame
        )
        for key, frame in zip(PAIR, codes.attrs["framing"], strict=True)
    }
    out["metrics"] = metrics(*[(key, "1") for key in SCORES])
    out["taps"] = spec(
        TAPS,
        (2, guard + 1),
        source=src,
        normalization="complex voltage gain",
        attrs={"lag_time_s": 1 / src.fs, "carrier_phase": "included"},
    )
    return out


def _recover(p, x, ctx):
    from ...signal_channel import separate_and_recover

    meta = ctx.inputs["pilots"]
    guard = meta.attrs["guard"]
    n = meta.attrs["samples"]
    chips = meta.shape[1]
    codes = dict(zip(PAIR, x["pilots"], strict=True))
    layout = dict(
        source_ids=list(codes),
        code_len=chips,
        guard_samples=guard,
        block_len=chips + guard,
        payload_start=chips + guard,
        payload_len=n,
        payload_lengths=dict.fromkeys(codes, n),
    )
    result = separate_and_recover(
        x["waveform"], pilots=codes, layout=layout, max_delay_samples=guard, ridge=p.ridge
    )
    return {
        "metrics": np.array([result[k] for k in SCORES], dtype=float),
        "taps": np.stack(list(result["estimated_taps"].values())).astype(complex),
        **{k: row.astype(complex) for k, row in zip(PAIR, result["payloads"], strict=True)},
    }


def _workspace(p, x, out):
    k, chips = x["pilots"].shape
    guard = x["pilots"].attrs["guard"]
    return 4 * sum(s.nbytes for s in [*x.values(), *out.values()]) + 128 * (chips + guard) * k * (
        guard + 1
    )


def definitions():
    return [
        Definition(
            "signal.spread",
            "Guarded pilot spreading",
            "Transmitter",
            Spread,
            PAIR,
            PAIR | {"pilots": PILOTS},
            _spread_spec,
            _spread,
            dependencies=("numpy", "scipy"),
            assumptions=(
                "Scrambled Walsh codes. One pilot block followed by one chip block per IQ sample, complex64 SDK framing. The chip clock equals the original IQ clock, stretching on-air duration.",
            ),
        ),
        Definition(
            "signal.mix",
            "Two transmitters and two receivers",
            "Channel",
            Params,
            PAIR | {"matrix": MATRIX},
            PAIR,
            _mix_spec,
            _mix,
            purpose="simulator",
            dependencies=("numpy", "scipy"),
            assumptions=(
                "Synchronized static MIMO, one port per node. Full linear convolution. Capture stops at end of TX record. No transmit-power or receive-gain fit.",
            ),
        ),
        Definition(
            "signal.recover",
            "Recover two sources",
            "Receiver",
            Recovery,
            {"waveform": IQ, "pilots": PILOTS},
            PAIR | {"metrics": METRICS, "taps": TAPS},
            _recover_spec,
            _recover,
            purpose="estimator",
            workspace_bytes=_workspace,
            dependencies=("numpy", "scipy"),
            assumptions=(
                "Estimate static FIRs from a single pilot window and recover payloads independently at each station. Rank-deficient designs fail. SDK returns complex64 estimates.",
            ),
        ),
    ]
