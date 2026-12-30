"""Replay two utility histories with delayed feedback. Run in a fresh local workspace."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from deeptelecom.experiments import Experiment, Project, Schedule, Workspace, attach_tensor
from deeptelecom.experiments.portable import pack
from deeptelecom.experiments.storage import read_array


def create(workspace):
    project = Project(id="beams", name="Delayed beam choice under a route change")
    folder = workspace.directory(project.id)
    steps = 36
    slot = 0.005
    # Synthetic fixture. Each column is a possible unitless beam utility.
    rng = np.random.default_rng(590)
    samples = np.arange(steps) * slot
    base = 1.5 + np.cos(38 * samples[:, None] + np.arange(4) * np.pi / 2)
    base = base + rng.normal(scale=0.07, size=base.shape)
    changed = base.copy()
    changed[21:] = np.roll(changed[21:], 2, axis=1)
    for label, data in (("arrival", base), ("turn", changed)):
        attach_tensor(
            project,
            folder,
            label,
            data,
            dict(
                kind="State",
                unit="1",
                axes=["slot", "choice"],
                role="ground_truth",
                shape=[steps, 4],
                fs=1 / slot,
            ),
            origin="synthetic route fixture",
        )
        for strategy in ("fixed", "greedy", "smoothed"):
            e = Experiment(
                id=label + "_" + strategy,
                name=label + " · " + strategy,
                schedule=Schedule(mode="stream", interval_s=slot, steps=steps),
                seed=39,
            )
            e.add("trace", "replay." + label)
            e.add(
                "decision",
                "control.select",
                choices=4,
                strategy=strategy,
                margin=0.12,
                smoothing=0.65,
            )
            e.add("link", "network.payoff", switch_cost=0.4, sigma=0.08)
            e.connect("trace.value", "link.values")
            e.connect("decision.action", "link.action")
            e.connect("link.observation", "decision.observation", delay=3)
            project.experiments.append(e)
    return project


def run(root):
    ws = Workspace(root)
    project = create(ws)
    rev = ws.save(project, 0)
    rows = {}
    for e in project.experiments:
        result = ws.dispatch(
            dict(action="run", projectId=project.id, revision=rev, experimentId=e.id)
        )
        folder = ws.directory(project.id) / "runs" / result["runId"]
        ports = result["outputs"]["link"]
        rows[e.id] = dict(
            runId=result["runId"],
            sha256=result["sha256"],
            total=float(read_array(folder, ports["cumulative"])[-1]),
            switches=int(np.sum(read_array(folder, ports["switched"]))),
        )
    package = pack(ws, project.id, rev, root / "beams.zip", include_data=True)
    return dict(
        status="completed",
        source="simulation",
        physicalValidation="unvalidated",
        package=package,
        experiments=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.out), indent=2))
