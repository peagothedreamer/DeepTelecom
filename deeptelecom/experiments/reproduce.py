"""Re-run an archived graph and compare every declared tensor in bounded chunks."""

from __future__ import annotations

import numpy as np

from .engine import execute
from .project import Project
from .storage import digest, local, manifest_at, read_array, verify
from .workspace import Workspace


def compare(before, after, *, atol=1e-12, rtol=1e-9):
    if not (0 <= atol <= 1e-2 and 0 <= rtol <= 1e-2):
        raise ValueError("comparison tolerances must be finite and in [0,0.01]")
    a, b = manifest_at(before), manifest_at(after)

    def outputs(m):
        return {n + "." + k: v for n, ports in m["outputs"].items() for k, v in ports.items()}

    x, y = outputs(a), outputs(b)
    if x.keys() != y.keys():
        raise ValueError("declared outputs differ")
    detail = {}
    for key, left in x.items():
        right = y[key]
        contract = set(left) | set(right)
        contract -= {"stats", "ref", "bytes"}
        same = all(left.get(k) == right.get(k) for k in contract)
        exact = left["ref"] == right["ref"]
        maximum = 0.0
        passed = same
        if same and not exact:
            ref = read_array(before, left).reshape(-1)
            actual = read_array(after, right).reshape(-1)
            for start in range(0, len(ref), 65536):
                r = ref[start : start + 65536]
                v = actual[start : start + 65536]
                if r.dtype.kind in "bui":
                    passed &= np.array_equal(v, r)
                    error = np.abs(v.astype(float) - r.astype(float))
                else:
                    passed &= bool(np.allclose(v, r, atol=atol, rtol=rtol, equal_nan=False))
                    error = np.abs(v - r)
                maximum = max(maximum, float(error.max(initial=0)))
        detail[key] = dict(
            contract=same,
            sha256Matches=exact,
            passed=bool(passed),
            max_abs_error=maximum if same and np.isfinite(maximum) else None,
        )
    return dict(
        status="PASS" if all(v["passed"] for v in detail.values()) else "FAIL",
        originalRunId=a["runId"],
        repeatRunId=b["runId"],
        atol=atol,
        rtol=rtol,
        outputs=detail,
        sameEnvironment=digest(a["environment"]) == digest(b["environment"]),
        sameConfiguration=digest(a["config"]) == digest(b["config"]),
        physicalValidation="unvalidated",
    )


def reproduce(folder, out, *, atol=1e-12, rtol=1e-9, workspace=None):
    folder = folder.resolve()
    receipt = verify(folder)
    m = manifest_at(folder, receipt["sha256"])
    if not (0 <= atol <= 1e-2 and 0 <= rtol <= 1e-2):
        raise ValueError("comparison tolerances must be finite and in [0,0.01]")
    project = Project.load(m["project"] or dict(id=m["projectId"], experiments=[m["config"]]))
    ws = Workspace(workspace or out)
    plan = ws.prepare(project, m["experimentId"], m["targets"])
    if digest(m["config"]) != digest(plan.experiment.model_dump(mode="json")):
        raise ValueError("archived project and executed experiment disagree")
    result = execute(
        plan,
        out,
        project_id=project.id,
        project=project.model_dump(mode="json"),
        parent=m["runId"],
        revision=m["revision"],
        force=True,
    )
    repeat = local(out, "runs", result["runId"])
    verify(repeat, result["sha256"])
    return compare(folder, repeat, atol=atol, rtol=rtol) | {"folder": str(repeat)}
