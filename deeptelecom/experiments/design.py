"""Finite, declared design spaces. All adaptive proposals are evaluated by the graph engine."""

from __future__ import annotations

import math
from itertools import product

import numpy as np

from .storage import digest


def domain(group, experiment, registry):
    if not group.variables and group.method != "monte_carlo":
        raise ValueError("declare at least one scan variable")
    if set(group.initial) - group.variables.keys():
        raise ValueError("initial values must belong to the design")
    if group.method == "pareto" and not group.secondary:
        raise ValueError("Pareto search needs a second objective")
    for key, values in group.variables.items():
        node, field = key.split(".")
        n = experiment.node(node)
        if key in experiment.bindings:
            raise ValueError(f"scan the source of the bound parameter {key}")
        if field not in registry.resolve(n.kind, n.version).scans():
            raise ValueError(f"not a scannable parameter: {key}")
        if not values or len({digest(x) for x in values}) != len(values):
            raise ValueError("scan values must be nonempty and distinct")
        if group.method in {"gradient", "bayesian"}:
            if len(values) < 2 or any(type(x) not in (int, float) for x in values):
                raise ValueError("ordered numeric axes required")
            if any(a >= b for a, b in zip(values, values[1:], strict=False)):
                raise ValueError("strictly increasing numeric axes required")
        if key in group.initial and group.initial[key] not in values:
            raise ValueError("initial point outside search space")
    # Canonical JSON sorts keys on disk. An implicit order must survive an SDK to Studio restart.
    keys = group.axis_order if group.axis_order is not None else sorted(group.variables)
    if len(keys) != len(group.variables) or set(keys) != group.variables.keys():
        raise ValueError("axis_order must list every variable exactly once")
    axes = [group.variables[k] for k in keys]
    initial = {k: group.initial.get(k, group.variables[k][0]) for k in keys}
    if group.method in {"ablation", "sensitivity"}:
        choices = [initial] + [
            {**initial, k: value}
            for k in keys
            for value in group.variables[k]
            if value != initial[k]
        ]
    else:
        if math.prod(map(len, axes)) > 4096:
            raise ValueError("more than 4096 candidate combinations, split the search space")
        choices = [dict(zip(keys, row, strict=True)) for row in product(*axes)]
        choices.remove(initial)
        choices.insert(0, initial)
    count = (group.budget - group.validation_repeats) // group.repeats
    if count < 1:
        raise ValueError("group budget cannot cover a single candidate")
    if group.method == "random":
        rng = np.random.default_rng(group.seed)
        indices = rng.permutation(len(choices)).tolist()
        if group.initial:
            indices.remove(0)
            indices.insert(0, 0)
        choices = [choices[i] for i in indices[:count]]
    adaptive = group.method in {"bayesian", "gradient"}
    if not adaptive and len(choices) > count:
        raise ValueError("factorial design exceeds the run budget")
    if adaptive and count > 128:
        raise ValueError("adaptive search supports at most 128 evaluated candidates")
    return choices, min(count, len(choices))


def bayesian(points, observed):
    """Unit-box RBF Gaussian process and expected improvement on a finite grid."""
    from scipy.special import ndtr

    x = np.array([list(row.values()) for row in points], dtype=float)
    x = (x - x.min(axis=0)) / np.ptp(x, axis=0)
    idx = list(observed)
    y = np.asarray(list(observed.values()))
    if not idx:
        return 0
    train = x[idx]

    def kernel(a, b):
        d2 = np.sum((a[:, None, :] - b[None, :, :]) ** 2, axis=2)
        return np.exp(-d2 / (2 * 0.35**2))

    k = kernel(train, train) + np.eye(len(train)) * 1e-7
    kx = kernel(train, x)
    factor = np.linalg.cholesky(k)
    v = np.linalg.solve(factor, kx)
    scaled = (y - y.mean()) / max(1e-8, y.std())
    pred = np.linalg.solve(factor, scaled) @ v
    sigma = np.sqrt(np.maximum(1e-12, 1 - np.sum(v * v, axis=0)))
    gain = scaled.min() - pred - 0.01
    z = gain / sigma
    acquisition = gain * ndtr(z) + sigma * np.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    acquisition[idx] = -np.inf
    return int(np.argmax(acquisition))


def gradient(points, observed, group):
    """Evaluate neighbouring finite differences, then project the descent step onto the grid."""
    if not observed:
        return 0
    best = min(observed, key=observed.get)
    current = points[best]
    lookup = {tuple(p.values()): i for i, p in enumerate(points)}
    slope = []
    for k in current:
        axis = group.variables[k]
        pos = axis.index(current[k])
        lower = axis[max(0, pos - 1)]
        upper = axis[min(len(axis) - 1, pos + 1)]
        neighbours = [lookup[tuple((current | {k: v}).values())] for v in (lower, upper)]
        for i in neighbours:
            if i not in observed:
                return i
        slope.append(
            (observed[neighbours[1]] - observed[neighbours[0]])
            * (axis[-1] - axis[0])
            / (upper - lower)
        )
    grad = np.asarray(slope)
    if np.linalg.norm(grad) <= group.tolerance:
        return None
    axes = [group.variables[k] for k in current]
    span = np.array([a[-1] - a[0] for a in axes])
    x = np.array([list(p.values()) for p in points]) / span
    for scale in (0.5, 0.25, 0.125, 0.0625):
        dest = x[best] - scale * grad / np.linalg.norm(grad)
        i = int(np.argmin(np.sum((x - dest) ** 2, axis=1)))
        if i not in observed:
            return i
    return None


def frontier(items, group):
    a = 1 if group.goal == "min" else -1
    b = 1 if group.secondary_goal == "min" else -1
    costs = [(a * x["value"], b * x["secondary"]) for x in items]
    return [
        item
        for item, (x, y) in zip(items, costs, strict=True)
        if not any(u <= x and v <= y and (u < x or v < y) for u, v in costs)
    ]
