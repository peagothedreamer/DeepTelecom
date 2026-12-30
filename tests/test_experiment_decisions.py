import numpy as np

from deeptelecom.experiments import Workspace
from deeptelecom.experiments.storage import read_array
from examples.beam_replay import create


def test_future_route_change_cannot_affect_earlier_decisions(tmp_path):
    ws = Workspace(tmp_path)
    p = create(ws)
    rev = ws.save(p, 0)
    trajectories = {}
    for exp in p.experiments:
        run = ws.dispatch(dict(action="run", projectId=p.id, experimentId=exp.id, revision=rev))
        folder = ws.directory(p.id) / "runs" / run["runId"]

        def values(node, name, run=run, folder=folder):
            return read_array(folder, run["outputs"][node][name])

        utility = values("trace", "value")
        data = values("link", "observation")
        seen = values("decision", "observed_at")
        np.testing.assert_array_equal(seen[:3], -np.ones(3))
        np.testing.assert_allclose(seen[3:], np.arange(33) * 0.005)
        actions, rewards = [], []
        choice, mean = 0, None
        strategy = exp.id.split("_")[1]
        for t, row in enumerate(utility):
            last = choice
            if t >= 3 and strategy != "fixed":
                obs = data[t - 3]
                mean = obs if mean is None else 0.65 * obs + 0.35 * mean
                where = mean if strategy == "smoothed" else obs
                best = max(range(len(where)), key=where.__getitem__)
                if where[best] - where[choice] > 0.12:
                    choice = best
            actions.append(choice)
            rewards.append(row[choice] - 0.4 * int(choice != last))
        np.testing.assert_array_equal(actions, values("decision", "action"))
        np.testing.assert_array_equal(rewards, values("link", "net"))
        np.testing.assert_array_equal(np.cumsum(rewards), values("link", "cumulative"))
        trajectories[exp.id] = (actions, utility)
    for policy in ("greedy", "fixed", "smoothed"):
        a, x = trajectories["arrival_" + policy]
        b, y = trajectories["turn_" + policy]
        np.testing.assert_array_equal(x[:21], y[:21])
        assert not np.array_equal(x[21:], y[21:])
        assert a[:24] == b[:24]
        if policy != "fixed":
            assert a[24:] != b[24:]
