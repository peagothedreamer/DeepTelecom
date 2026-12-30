"""Bounded, deterministic resampling. A repeat is the unit of inference."""

import numpy as np


def statistics(values, seed, *, draws=2000):
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or not len(x) or not np.isfinite(x).all():
        raise ValueError("statistics require a nonempty finite vector")
    rng = np.random.default_rng(seed)
    data = dict(
        count=len(x),
        mean=x.mean().item(),
        min=x.min().item(),
        max=x.max().item(),
        median=np.median(x).item(),
        p90=np.quantile(x, 0.9).item(),
    )
    if len(x) > 1:
        means = np.empty(draws)
        for i in range(0, draws, 64):
            size = min(64, draws - i)
            means[i : i + size] = rng.choice(x, (size, len(x))).mean(axis=1)
        lo, hi = np.quantile(means, [0.025, 0.975])
        data.update(std=x.std(ddof=1).item(), ci_low=lo.item(), ci_high=hi.item())
    return data


def distribution(values):
    x, counts = np.unique(values, return_counts=True)
    return {"x": x.tolist(), "cdf": (np.cumsum(counts) / len(values)).tolist()}


def paired(reference, candidate, seed):
    shared = sorted(reference.keys() & candidate.keys())
    if not shared:
        return None
    return statistics([candidate[s] - reference[s] for s in shared], seed)
