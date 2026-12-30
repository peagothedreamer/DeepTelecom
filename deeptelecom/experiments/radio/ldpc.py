"""Systematic sparse binary codes with a unit lower triangular parity section.

TS 38.212 LDPC base graphs, puncturing and rate matching are outside this model.
Normalized min-sum: https://www.mathworks.com/help/comm/ref/ldpcdecode.html
"""

from typing import Annotated

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params, Port
from .baseband import LLR
from .contracts import BITS, METRICS, metrics, spec

CODE = Port("Model", "1", ("edge", "endpoint"), "prior")
_STATUS = Port("Metrics", "1", ("block", "field"), "prediction")
_Row = Annotated[list[Annotated[int, Field(ge=0)]], Field(min_length=2, max_length=32)]


class Design(Params):
    information_bits: int = Field(
        128, ge=1, le=8192, description="Information bits in one systematic codeword"
    )
    checks: list[_Row] | None = Field(
        None,
        min_length=1,
        max_length=8192,
        description="Zero-based variable indices for each parity equation, ending with k + row. Omit to generate a rate-half repeat-accumulate graph.",
    )


class Decode(Params):
    iterations: int = Field(24, ge=1, le=256, description="Maximum full check and variable sweeps")
    scale: float = Field(0.8, gt=0, le=1, description="Normalized min-sum check multiplier")
    clip: float = Field(
        48.0,
        gt=0,
        le=1e5,
        description="Absolute bound on incoming and extrinsic log-likelihood ratios",
    )


def _design(p, x):
    k = p.information_bits
    if p.checks is None:
        if k < 8:
            raise ValueError("Provide a custom sparse graph or at least eight information bits")
        m = k
        edges = 5 * k - 1
        family = "seeded repeat-accumulate"
    else:
        m = len(p.checks)
        edges = sum(map(len, p.checks))
        family = "explicit systematic checks"
        if any(
            row[-1] != k + i or max(row[:-1]) >= k + i or len(set(row)) != len(row)
            for i, row in enumerate(p.checks)
        ):
            raise ValueError(
                "Check rows must be distinct indices ending in their own parity bit k + i"
            )
        if len(set().union(*p.checks)) != k + m:
            raise ValueError("Every information bit must occur in a parity check")
    return {
        "code": spec(
            CODE,
            (edges, 2),
            "int32",
            attrs={"k": k, "n": k + m, "columns": ["check", "variable"], "family": family},
            normalization="binary parity-check incidence",
        )
    }


def _build(p, x, ctx):
    k = p.information_bits
    if p.checks is None:
        # Independently permute check and variable indices of a 3-regular circulant.
        # Each information bit is repeated three times, then parity is accumulated.
        shifts = ctx.rng.choice(k, 3, replace=False)
        edges = ctx.rng.permutation(k)[(ctx.rng.permutation(k)[:, None] + shifts) % k]
        rows = [[*row, *([k + i - 1] if i else []), k + i] for i, row in enumerate(edges)]
    else:
        rows = p.checks
    return {"code": np.asarray([(i, j) for i, row in enumerate(rows) for j in row], np.int32)}


def _sizes(code):
    k, n = code.attrs.get("k"), code.attrs.get("n")
    if not (
        isinstance(k, int)
        and isinstance(n, int)
        and 0 < k < n
        and code.shape[1] == 2
        and code.attrs.get("columns") == ["check", "variable"]
        and 2 * (n - k) <= code.shape[0] <= 32 * (n - k)
    ):
        raise ValueError("Expected systematic binary parity-check incidence")
    return k, n


def _graph(code, meta):
    k, n = _sizes(meta)
    row, col = code.T
    if (
        np.any(row < 0)
        or np.any(row >= n - k)
        or np.any(np.diff(row) < 0)
        or np.any(col < 0)
        or np.any(col > row + k)
        or len(np.unique(col)) != n
    ):
        raise ValueError("Invalid parity-check indices")
    count = np.bincount(row, minlength=n - k)
    ptr = np.r_[0, count.cumsum()]
    if (
        np.any(count < 2)
        or np.any(count > 32)
        or np.any(col[ptr[1:] - 1] != np.arange(k, n))
        or np.unique(row.astype(np.int64) * n + col).size != len(col)
    ):
        raise ValueError("Parity section must be unit lower triangular without duplicate edges")
    return row, col, ptr


def _infer(p, x, decoding):
    code = x["code"]
    k, n = _sizes(code)
    stream = x["llr" if decoding else "bits"]
    count, tail = divmod(stream.shape[0], n if decoding else k)
    if tail or count < 1:
        raise ValueError("The input must hold complete code blocks")
    if count * code.shape[0] * (p.iterations if decoding else 1) > 256_000_000:
        raise ValueError("LDPC edge update budget exceeded. Reduce iterations or split blocks.")
    result = {"bits": spec(BITS, (count * (k if decoding else n),), "uint8", source=stream)}
    if decoding:
        if stream.attrs.get("sign") != "positive_zero":
            raise ValueError("Expected log likelihood ratios favoring zero when positive")
        result.update(
            status=spec(
                _STATUS,
                (count, 2),
                "int32",
                attrs={"names": ["iterations", "unsatisfied_checks"], "units": ["1", "1"]},
            ),
            metrics=metrics(
                ("failure_rate", "1"),
                ("failed", "block"),
                ("checked", "block"),
                ("mean_iterations", "1"),
            ),
        )
    return result


def _batch_size(edges):
    return min(2048, max(1, 262144 // edges))


def _workspace(p, x, y):
    k, n = _sizes(x["code"])
    edges = x["code"].shape[0]
    batch = min(
        _batch_size(edges), x["llr"].shape[0] // n if "llr" in x else x["bits"].shape[0] // k
    )
    return 192 * (batch + 1) * edges


def _encode(p, x, ctx):
    meta = ctx.inputs["code"]
    k, n = _sizes(meta)
    _, col, ptr = _graph(x["code"], meta)
    src = x["bits"].reshape(-1, k)
    if src.dtype.kind not in "bu" or (src > 1).any():
        raise ValueError("LDPC input must be binary")
    result = np.empty((len(src), n), np.uint8)
    batch = _batch_size(len(col))
    for start in range(0, len(src), batch):
        ctx.check()
        out = result[start : start + batch]
        out[:, :k] = src[start : start + batch]
        for i, (left, right) in enumerate(zip(ptr[:-1], ptr[1:], strict=True)):
            out[:, k + i] = np.bitwise_xor.reduce(out[:, col[left : right - 1]], axis=1)
    return {"bits": result.ravel()}


def _check_update(q, row, ptr, scale):
    """Exclude the current edge from each check, including ties and zero inputs."""
    signs = q < 0
    negative = signs ^ np.logical_xor.reduceat(signs, ptr[:-1], axis=1)[:, row]
    magnitude = abs(q)
    first = np.minimum.reduceat(magnitude, ptr[:-1], axis=1)
    smallest = magnitude == first[:, row]
    unique = np.add.reduceat(smallest, ptr[:-1], axis=1) == 1
    second = np.minimum.reduceat(np.where(smallest, np.inf, magnitude), ptr[:-1], axis=1)
    selected = np.where(smallest & unique[:, row], second[:, row], first[:, row])
    return np.where(negative, -scale, scale) * selected


def _decode(p, x, ctx):
    meta = ctx.inputs["code"]
    k, n = _sizes(meta)
    row, col, ptr = _graph(x["code"], meta)
    order = np.argsort(col, kind="stable")
    variables = np.r_[0, np.bincount(col, minlength=n).cumsum()[:-1]]
    src = x["llr"].reshape(-1, n)
    result = np.empty((len(src), k), np.uint8)
    status = np.zeros((len(src), 2), np.int32)
    batch = _batch_size(len(row))
    for start in range(0, len(src), batch):
        prior = np.clip(src[start : start + batch], -p.clip, p.clip)
        posterior = prior
        indices = np.arange(len(prior)) + start
        q = prior[:, col]
        for i in range(p.iterations + 1):
            ctx.check()
            bits = posterior < 0
            bad = np.count_nonzero(np.logical_xor.reduceat(bits[:, col], ptr[:-1], axis=1), axis=1)
            done = (bad == 0) | (i == p.iterations)
            result[indices[done]] = bits[done, :k]
            status[indices[done], 0] = i
            status[indices[done], 1] = bad[done]
            if done.all():
                break
            if done.any():
                indices, prior, q = indices[~done], prior[~done], q[~done]
            r = _check_update(q, row, ptr, p.scale)
            posterior = prior + np.add.reduceat(r[:, order], variables, axis=1)
            q = np.clip(posterior[:, col] - r, -p.clip, p.clip)
    failures = np.count_nonzero(status[:, 1])
    return {
        "bits": result.ravel(),
        "status": status,
        "metrics": np.array([failures / len(src), failures, len(src), status[:, 0].mean()]),
    }


def definitions():
    return [
        Definition(
            "ldpc.design",
            "Sparse parity checks",
            "Coding",
            Design,
            {},
            {"code": CODE},
            _design,
            _build,
            purpose="source",
            workspace_bytes=lambda p, x, y: y["code"].shape[0] * 192,
            assumptions=(
                "Binary parity checks with an invertible unit lower triangular parity section. Default is a seeded rate-half repeat-accumulate construction. NR base graphs require a separate implementation.",
            ),
        ),
        Definition(
            "ldpc.encode",
            "Systematic LDPC encoder",
            "Transmitter",
            Params,
            {"code": CODE, "bits": BITS},
            {"bits": BITS},
            lambda p, x: _infer(p, x, False),
            _encode,
            workspace_bytes=_workspace,
            assumptions=(
                "Systematic information bits first. Independent blocks. No interleaving, puncturing or rate matching.",
            ),
        ),
        Definition(
            "ldpc.decode",
            "Normalized min-sum",
            "Receiver",
            Decode,
            {"code": CODE, "llr": LLR},
            {"bits": BITS, "status": _STATUS, "metrics": METRICS},
            lambda p, x: _infer(p, x, True),
            _decode,
            purpose="detector",
            workspace_bytes=_workspace,
            assumptions=(
                "Flooding schedule, clipped variable messages and scaled check updates. Stop separately at zero syndrome or iteration limit. A valid codeword may differ from the transmitted word.",
            ),
        ),
    ]
