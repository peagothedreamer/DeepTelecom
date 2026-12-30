"""Causal feature alignment and a train-only ridge baseline for held-out data."""

from __future__ import annotations

import math
from dataclasses import replace
from fractions import Fraction

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params, Port
from ..radio.contracts import IQ, METRICS, metrics, spec
from ..storage import digest
from .datasets import FEATURES, MAX_COLUMNS, TEST, TRAIN, TRUTH, import_dataset, readers

__all__ = ["definitions", "import_dataset"]

MODEL = Port("Model", "1", ("feature_plus_bias", "target"))
PREDICTION = replace(TRUTH, role="prediction")


class Align(Params):
    max_age_s: float = Field(
        ge=0, description="Maximum permitted age of an auxiliary observation (s)"
    )


class Split(Params):
    test_rows: int = Field(gt=0, description="Number of rows reserved at the end of the capture")
    group_rows: int = Field(1, gt=0, description="Number of consecutive rows per indivisible group")
    gap_rows: int = Field(0, ge=0, description="Rows discarded between train and test")


class Ridge(Params):
    penalty: float = Field(1e-4, ge=1e-10, le=1e6, description="L2 penalty for standardized slopes")


def _iq(port):
    def infer(p, x):
        w = x["waveform"]
        return {
            "data": spec(
                port,
                (w.shape[0], 2),
                "float64",
                source=w,
                time_reference=w.time_reference,
                normalization=w.normalization,
                attrs=dict(cohort="IQ", partition="full", columns=["I", "Q"]),
            )
        }

    return infer


def _iq_values(p, x, ctx):
    wave = x["waveform"]
    return {"data": np.column_stack((wave.real, wave.imag)).astype(np.float64, copy=False)}


def _paired(a, b, partition):
    if a.attrs["partition"] != partition or b.attrs["partition"] != partition:
        raise ValueError(f"requires {partition} rows")
    if (
        a.shape[0] != b.shape[0]
        or any(getattr(a, k) != getattr(b, k) for k in ("fs", "t0", "frame", "time_reference"))
        or (a.fc is not None and b.fc is not None and a.fc != b.fc)
        or any(a.attrs.get(k) != b.attrs.get(k) for k in ("cohort", "split_id", "start_row"))
    ):
        raise ValueError("row count, clock, cohort or partition mismatch")


def _indices(p, a, b):
    if a.fs is None or b.fs is None:
        raise ValueError("alignment requires two timed datasets")
    if a.frame != b.frame or a.time_reference != b.time_reference:
        raise ValueError("alignment requires a shared coordinate and time reference")
    if (a.fc is not None and b.fc is not None and a.fc != b.fc) or any(
        a.attrs.get(k) != b.attrs.get(k) for k in ("cohort", "partition", "split_id")
    ):
        raise ValueError("incompatible carrier, cohort or partition")
    # Decimal clocks are converted to exact integer ticks. No rounding into a future sample.
    rate = Fraction(str(b.fs))
    offset = (Fraction(str(a.t0)) - Fraction(str(b.t0))) * rate
    step = rate / Fraction(str(a.fs))
    den = math.lcm(offset.denominator, step.denominator)
    start, stride = int(offset * den), int(step * den)
    end = start + (a.shape[0] - 1) * stride
    if start < 0 or max(den, stride, end) > 2**63 - 1:
        raise ValueError("auxiliary clock starts too late or needs finer than int64 ticks")
    # Upper bound over all phases of the rational grid and any hold past the final sample.
    phase = math.gcd(den, stride)
    age = max(start % phase + den - phase, end - (b.shape[0] - 1) * den)
    if Fraction(age, den) / rate > Fraction(str(p.max_age_s)):
        raise ValueError("auxiliary freshness bound exceeds max_age_s")
    return start, stride, den


def _align(p, x):
    a, b = x["primary"], x["auxiliary"]
    _indices(p, a, b)
    cols = [f"{name}.{v}" for name in ("primary", "auxiliary") for v in x[name].attrs["columns"]]
    if len(cols) > MAX_COLUMNS:
        raise ValueError("too many aligned feature columns")
    attrs = dict(
        cohort=a.attrs["cohort"],
        partition=a.attrs["partition"],
        columns=cols,
        method="causal zero-order hold",
        auxiliary_fs=b.fs,
        auxiliary_t0=b.t0,
        max_age_s=p.max_age_s,
        quantity={name: value.attrs.get("quantity", {}) for name, value in x.items()},
    )
    for key in ("split_id", "start_row"):
        if key in a.attrs:
            attrs[key] = a.attrs[key]
    return {
        "features": replace(
            a,
            shape=(a.shape[0], len(cols)),
            fc=a.fc if a.fc is not None else b.fc,
            attrs=attrs,
            normalization="horizontal concatenation without scaling",
        )
    }


def _hold(p, x, ctx):
    a, b = x["primary"], x["auxiliary"]
    start, stride, den = _indices(p, ctx.inputs["primary"], ctx.inputs["auxiliary"])
    idx = (start + np.arange(a.shape[0], dtype=np.int64) * stride) // den
    return {"features": np.column_stack((a, b[np.minimum(idx, b.shape[0] - 1)]))}


def _split(p, x):
    features, truth = x["features"], x["truth"]
    _paired(features, truth, "full")
    n = features.shape[0]
    first_test = n - p.test_rows
    ntrain = first_test - p.gap_rows
    if ntrain < 2 or any(rows % p.group_rows for rows in (n, p.test_rows, p.gap_rows)):
        raise ValueError("need two training rows and whole groups in every partition")
    split_id = digest([n, p.model_dump(), features.attrs["cohort"], features.fs, features.t0])
    result = {}
    for name, start, length, role in (
        ("train", 0, ntrain, TRAIN.role),
        ("test", first_test, p.test_rows, TEST.role),
    ):
        for suffix, src, outrole in (("x", features, FEATURES.role), ("y", truth, role)):
            attrs = dict(
                cohort=src.attrs["cohort"],
                columns=src.attrs["columns"],
                quantity=src.attrs.get("quantity", {}),
                partition=name,
                start_row=start,
                split_id=split_id,
                group_rows=p.group_rows,
            )
            result[name + "_" + suffix] = replace(
                src,
                attrs=attrs,
                role=outrole,
                shape=(length, src.shape[1]),
                t0=src.t0 + start / src.fs if src.fs else src.t0,
            )
    return result


def _slice(p, x, ctx):
    count = ctx.outputs["train_x"].shape[0]
    return {
        "train_x": x["features"][:count],
        "train_y": x["truth"][:count],
        "test_x": x["features"][-p.test_rows :],
        "test_y": x["truth"][-p.test_rows :],
    }


def _model(p, x):
    a, b = x["features"], x["labels"]
    _paired(a, b, "train")
    if a.shape[0] < 2 or max(a.shape[1], b.shape[1]) > MAX_COLUMNS:
        raise ValueError("invalid training matrix dimensions")
    return {
        "model": spec(
            MODEL,
            (a.shape[1] + 1, b.shape[1]),
            "float64",
            frame=a.frame,
            time_reference=a.time_reference,
            normalization="raw feature slopes followed by intercept",
            attrs=dict(
                features=a.attrs["columns"],
                targets=b.attrs["columns"],
                feature_quantity=a.attrs.get("quantity", {}),
                target_quantity=b.attrs.get("quantity", {}),
                target_fc=b.fc,
                target_normalization=b.normalization,
                training_rows=a.shape[0],
                fs=a.fs,
                fc=a.fc,
                normalization=a.normalization,
                split_id=a.attrs.get("split_id"),
            ),
        )
    }


def _fit(p, x, ctx):
    a, b = x["features"], x["labels"]
    mu, mean = a.mean(axis=0), b.mean(axis=0)
    scale = a.std(axis=0)
    scale[scale == 0] = 1.0
    z = (a - mu) / scale
    gram = z.T @ z / a.shape[0] + p.penalty * np.eye(a.shape[1])
    slopes = np.linalg.solve(gram, z.T @ (b - mean) / a.shape[0]) / scale[:, None]
    return {"model": np.vstack((slopes, mean - mu @ slopes))}


def _prediction(p, x):
    m, a = x["model"], x["features"]
    if (
        a.attrs["columns"] != m.attrs["features"]
        or a.attrs.get("quantity", {}) != m.attrs["feature_quantity"]
        or a.shape[1] + 1 != m.shape[0]
        or a.frame != m.frame
        or a.time_reference != m.time_reference
        or any(getattr(a, k) != m.attrs[k] for k in ("fs", "fc", "normalization"))
    ):
        raise ValueError("feature semantics differ from training")
    if a.attrs["partition"] == "train":
        raise ValueError("inference requires held-out or new features")
    if a.attrs.get("split_id") != m.attrs["split_id"] and a.attrs["partition"] == "test":
        raise ValueError("test data must use the fitted partition")
    return {
        "prediction": spec(
            PREDICTION,
            (a.shape[0], m.shape[1]),
            "float64",
            source=a,
            fc=m.attrs["target_fc"],
            normalization=m.attrs["target_normalization"],
            time_reference=a.time_reference,
            attrs=a.attrs | dict(columns=m.attrs["targets"], quantity=m.attrs["target_quantity"]),
        )
    }


def _predict(p, x, ctx):
    w = x["model"]
    return {"prediction": x["features"] @ w[:-1] + w[-1]}


def _score(p, x):
    a, b = x["prediction"], x["labels"]
    _paired(a, b, "test")
    if (
        a.shape != b.shape
        or a.attrs["columns"] != b.attrs["columns"]
        or a.fc != b.fc
        or a.normalization != b.normalization
        or a.attrs.get("quantity", {}) != b.attrs.get("quantity", {})
    ):
        raise ValueError("prediction and label dimensions, names or physical conventions differ")
    result = metrics(("mse", "1"), ("rmse", "1"), ("nmse", "1"), ("test_rows", "row"))
    return {"metrics": replace(result, attrs=result.attrs | dict(partition="test"))}


def _evaluate(p, x, ctx):
    truth = x["labels"]
    energy = np.mean(truth**2)
    if not energy:
        raise ValueError("held-out NMSE is undefined for zero-energy labels")
    mse = np.mean((x["prediction"] - truth) ** 2)
    return {
        "metrics": np.array([mse, math.sqrt(mse), mse / energy, truth.shape[0]], dtype=np.float64)
    }


def definitions(project=None, root=None) -> list[Definition]:
    def node(name, title, params, inputs, outputs, infer, compute, **options):
        return Definition(
            "learning." + name,
            title,
            "Learning",
            params,
            inputs,
            outputs,
            infer,
            compute,
            implementation="builtin",
            **options,
        )

    return readers(project, root) + [
        node(
            "iq_features",
            "I/Q observations",
            Params,
            {"waveform": IQ},
            {"data": FEATURES},
            _iq(FEATURES),
            _iq_values,
        ),
        node(
            "iq_targets",
            "I/Q simulation targets",
            Params,
            {"waveform": IQ},
            {"data": TRUTH},
            _iq(TRUTH),
            _iq_values,
            purpose="simulator",
            assumptions=("The reference waveform is the simulated signal before propagation.",),
        ),
        node(
            "align",
            "Synchronize observations",
            Align,
            {"primary": FEATURES, "auxiliary": FEATURES},
            {"features": FEATURES},
            _align,
            _hold,
            alignment="Latest available auxiliary row at or before each primary timestamp. No lookahead.",
        ),
        node(
            "split",
            "Chronological holdout",
            Split,
            {"features": FEATURES, "truth": TRUTH},
            {"train_x": FEATURES, "train_y": TRAIN, "test_x": FEATURES, "test_y": TEST},
            _split,
            _slice,
            purpose="simulator",
            alignment="Partition paired rows into nonoverlapping groups, preserving absolute time.",
        ),
        node(
            "ridge",
            "Train ridge regression",
            Ridge,
            {"features": FEATURES, "labels": TRAIN},
            {"model": MODEL},
            _model,
            _fit,
            purpose="trainer",
            assumptions=(
                "Mean squared loss plus L2 penalty on train-standardized features. Intercept unpenalized.",
            ),
        ),
        node(
            "predict",
            "Predict from ridge model",
            Params,
            {"features": FEATURES, "model": MODEL},
            {"prediction": PREDICTION},
            _prediction,
            _predict,
            purpose="estimator",
            alignment="Static model applied independently to each feature row at its own timestamp.",
        ),
        node(
            "score",
            "Held-out regression metrics",
            Params,
            {"prediction": PREDICTION, "labels": TEST},
            {"metrics": METRICS},
            _score,
            _evaluate,
            purpose="evaluator",
            assumptions=("For externally partitioned data the importer declares the split.",),
        ),
    ]
