"""Discrete decisions with separate action, observation, payoff and evaluation times."""

from __future__ import annotations

from typing import Literal

import numpy as np
from pydantic import Field

from .contracts import Definition, Params, Port, Spec


class Policy(Params):
    choices: int = Field(ge=2, le=4096, default=4)
    strategy: Literal["fixed", "greedy", "smoothed", "explore"] = "greedy"
    initial: int = Field(default=0, ge=0)
    margin: float = Field(
        0, ge=0, description="Minimum strict improvement before switching (utility units)"
    )
    smoothing: float = Field(0.5, gt=0, le=1, description="Weight of the latest observation")
    epsilon: float = Field(
        0.1, ge=0, le=1, description="Exploration probability after the first feedback"
    )


class Payoff(Params):
    switch_cost: float = Field(
        default=0, ge=0, description="Penalty per change after the first action"
    )
    sigma: float = Field(
        default=0, ge=0, description="Independent feedback noise standard deviation, utility units"
    )


ACTION = Port("Action", "index", (), "prediction")
FEEDBACK = Port("Observation", "1", ("choice",))
VALUES = Port("State", "1", ("choice",), "ground_truth")
METRIC = Port("Metrics", "1", ())
STAMP = Port("Time", "s", ())


def _spec(p, shape=(), dtype="float64"):
    return Spec(p.kind, p.unit, p.axes, shape, dtype, p.role)


def _observation(p):
    return {"observation": _spec(FEEDBACK, (p.choices,))}


def _decision_specs(p, x):
    if p.initial >= p.choices or x["observation"].shape != (p.choices,):
        raise ValueError("initial action and feedback must fit the codebook")
    return {
        "action": _spec(ACTION, dtype="int64"),
        "observed_at": _spec(STAMP),
        "ready": _spec(METRIC, dtype="bool"),
    }


def _decide(p, x, ctx):
    acquired = ctx.observed_at["observation"]
    chosen = ctx.state.get("action", p.initial)
    if p.strategy != "fixed" and acquired is not None:
        estimate = x["observation"]
        if p.strategy == "smoothed" and "previous" in ctx.state:
            estimate = p.smoothing * estimate + (1 - p.smoothing) * ctx.state["previous"]
        ctx.state["previous"] = estimate
        best = int(np.argmax(estimate))
        if p.strategy == "explore" and ctx.rng.random() < p.epsilon:
            chosen = int(ctx.rng.integers(p.choices))
        elif estimate[best] - estimate[chosen] > p.margin:
            chosen = best
    ctx.state["action"] = chosen
    return dict(
        action=np.asarray(chosen, dtype="int64"),
        observed_at=np.asarray(-1.0 if acquired is None else acquired),
        ready=np.asarray(acquired is not None),
    )


def _payoff_specs(p, x):
    scores = x["values"]
    if not 2 <= scores.shape[0] <= 4096 or scores.dtype != "float64":
        raise ValueError("provide one finite float64 utility per action")
    if x["action"].dtype != "int64":
        raise ValueError("use a scalar int64 action")
    return dict(
        observation=_spec(FEEDBACK, scores.shape),
        gross=_spec(METRIC),
        cost=_spec(METRIC),
        switched=_spec(METRIC, dtype="bool"),
        net=_spec(METRIC),
        cumulative=_spec(METRIC),
        action_at=_spec(STAMP),
    )


def _payoff(p, x, ctx):
    action = int(x["action"])
    if not 0 <= action < len(x["values"]) or ctx.observed_at["action"] is None:
        raise ValueError("a valid action is required before utility settlement")
    changed = action != ctx.state.get("action", action)
    cost = float(changed) * p.switch_cost
    gross = x["values"][action]
    net = gross - cost
    total = ctx.state.get("total", 0.0) + net
    ctx.state.update(action=action, total=total)
    return dict(
        observation=x["values"] + ctx.rng.normal(0, p.sigma, x["values"].shape),
        gross=np.asarray(gross),
        cost=np.asarray(cost),
        net=np.asarray(net),
        switched=np.asarray(changed),
        cumulative=np.asarray(total),
        action_at=np.asarray(ctx.observed_at["action"]),
    )


def definitions():
    causal = dict(causal=True, cacheable=False, stateful=True)
    return [
        Definition(
            "control.select",
            "Discrete action selection",
            "Control",
            Policy,
            dict(observation=FEEDBACK),
            dict(action=ACTION, observed_at=STAMP, ready=METRIC),
            _decision_specs,
            _decide,
            purpose="controller",
            feedback=_observation(Policy()),
            bind_feedback=_observation,
            assumptions=(
                "Keep the initial action until feedback arrives. observed_at = -1 marks no observation.",
                "First maximizer, strict improvement above margin. Smoothed mode uses exponential averaging.",
            ),
            **causal,
        ),
        Definition(
            "network.payoff",
            "Settle control utility",
            "Network",
            Payoff,
            dict(values=VALUES, action=ACTION),
            dict(
                observation=FEEDBACK,
                gross=METRIC,
                cost=METRIC,
                switched=METRIC,
                net=METRIC,
                cumulative=METRIC,
                action_at=STAMP,
            ),
            _payoff_specs,
            _payoff,
            purpose="simulator",
            assumptions=(
                "Settle the current action before emitting a full, optionally noisy observation.",
                "One dimensionless utility per action. No initial switch cost. Totals start at zero for every run.",
            ),
            **causal,
        ),
    ]
