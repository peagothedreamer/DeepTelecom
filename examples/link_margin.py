"""Sample workflow. All quantities use dB, not linear power ratios."""

import numpy as np

SCENE_FIELDS = [
    dict(
        key="target",
        label="Required SINR",
        zh="目标 SINR",
        default=10.0,
        min=-50,
        max=100,
        step=0.5,
        unit="dB",
        integer=False,
    )
]
FIELDS = [
    *SCENE_FIELDS,
    dict(
        key="sinr",
        label="Reference SINR",
        zh="参考 SINR",
        default=14.0,
        min=-100,
        max=150,
        step=0.5,
        unit="dB",
        integer=False,
    ),
]


def summarize(job, sinr, time, target):
    margin = np.asarray(sinr, dtype=float) - target
    job.check(
        "Finite, aligned samples",
        margin.size > 0 and margin.shape == np.shape(time) and np.isfinite(margin).all(),
    )
    return {
        "metrics": [
            dict(label="Minimum margin", value=float(margin.min()), unit="dB"),
            dict(label="Frames below target", value=int((margin < 0).sum()), unit=""),
        ],
        "series": [
            dict(
                label="Margin",
                xLabel="Time (s)",
                yLabel="Margin (dB)",
                x=list(map(float, time)),
                y=margin.tolist(),
            )
        ],
        "notes": ["Negative values indicate frames below the requested SINR."],
    }


def run(job, params):
    """Independent scalar check using a reference supplied by the caller."""
    return summarize(job, [params["sinr"]], [0.0], params["target"])


def run_scene(job, scene, params, arrays, output):
    """Process the solver's channel receipt without rerunning propagation."""
    return summarize(job, arrays["sinr_db"], arrays["time_s"], params["target"])
