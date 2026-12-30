"""Fixed-topology calibration following DeepTelecom VII, Eqs. 17–28.

The courtyard, hidden target, physical bounds and optimizer settings are local choices.
The optimizer only receives training path losses, never target material parameters.
"""

from __future__ import annotations

import csv
import io

import numpy as np

from . import materials, solver
from .linked_analysis import line, metric
from .material_replay import replay
from .solver_geometry import track

BOUNDS = (1.0, 100.0)
HUBER_DB = 1.0
PRIOR = 1e-5
LR = 0.025
DELTA = 5e-4
FD_STEPS = (DELTA, 2 * DELTA, 4 * DELTA)
GRAD_REL_TOL = 0.05
GRAD_ABS_TOL = 5e-4
SYNTHETIC = (6.35, 0.18)
SPLITS = ("train", "validation", "heldout")
ENU_HEADER = "eastM,northM,upM,split,pathLossDb,offsetDb,frequencyGHz,serving,receiver"
POSITION_TOL_M = 1e-6


def _register(data, rows):
    """Check supplied carrier, IDs and ENU sites against the active scene before tracing."""
    rx = next(r for r in data.receivers if r.id == data.receiver)
    if rx.sampling != "anchors":
        raise ValueError("Assign the ENU anchors to the active receiver before calibration.")
    if len(rows) != data.simulation.frames or any(len(row) != 9 for row in rows):
        raise ValueError("Each frame needs one ENU anchor row with exactly nine columns.")
    try:
        sites = np.array([row[:3] for row in rows], dtype=float)
        carriers = np.array([row[6] for row in rows], dtype=float)
    except ValueError as exc:
        raise ValueError("Use numeric ENU coordinates and frequencyGHz.") from exc
    if not np.all(carriers == data.simulation.frequencyGHz):
        raise ValueError("Anchor frequencyGHz differs from the scene carrier.")
    if any(row[7:] != [data.serving, data.receiver] for row in rows):
        raise ValueError("Anchor serving or receiver ID differs from the active link.")
    if not np.isfinite(sites).all() or len(np.unique(sites, axis=0)) != len(rows):
        raise ValueError("Use distinct finite ENU coordinates.")
    points = np.array([rx.position, *rx.waypoints])
    if sites.shape != points.shape or np.any(
        np.linalg.norm(sites - points, axis=1) > POSITION_TOL_M
    ):
        raise ValueError(
            "Anchor ENU positions must match the receiver frame by frame within 1e-6 m."
        )
    return sites


def _anchors(params, frames, data=None):
    if params["targetMode"] == "synthetic":
        ids = np.arange(frames)
        return ids, np.array([0, 0, 1, 2])[ids % 4], None, np.zeros(frames), None
    text = params.get("anchors", "").removeprefix("\ufeff")
    try:
        table = list(csv.reader(io.StringIO(text), strict=True))
    except csv.Error as exc:
        raise ValueError("Malformed calibration CSV.") from exc
    sites = None
    if table and len(table[0]) == 9:
        if text.splitlines()[0] != ENU_HEADER or data is None:
            raise ValueError("Expected CSV header " + ENU_HEADER)
        sites = _register(data, table[1:])
        table = [[str(index), *row[3:6]] for index, row in enumerate(table[1:])]
    rows = []
    for row in table:
        if not row or not any(s.strip() for s in row):
            continue
        row = [s.strip() for s in row]
        if not rows and row in (
            ["frame", "split", "pathLossDb"],
            ["frame", "split", "pathLossDb", "offsetDb"],
        ):
            continue
        try:
            frame = int(row[0])
            part = SPLITS.index(row[1])
            target = float(row[2])
            offset = float(row[3]) if len(row) == 4 else 0.0
            if (
                len(row) not in (3, 4)
                or not 0 <= frame < frames
                or not abs(target) <= 500
                or not abs(offset) <= 500
            ):
                raise ValueError
        except (IndexError, ValueError):
            raise ValueError(
                "Use frame,split,pathLossDb[,offsetDb]. Splits are train, validation, heldout."
            ) from None
        rows.append((frame, part, target, offset))
    if (
        len({r[0] for r in rows}) != len(rows)
        or sum(r[1] == 0 for r in rows) < 2
        or {r[1] for r in rows} != {0, 1, 2}
    ):
        raise ValueError("Use distinct frames with ≥2 train, ≥1 validation and ≥1 heldout anchors.")
    ids, split, target, offset = np.array(sorted(rows)).T
    return ids.astype(int), split.astype(int), target, offset, sites


def validate(scene, params):
    data = solver._parse(scene, include_coverage=False)
    sim = data.simulation
    if sim.backend != "sionna" or sim.device != "cpu" or sim.reflectionOrder < 1:
        raise ValueError("Select Sionna RT on CPU with at least one reflection for calibration.")
    if any(panel.enabled for panel in data.panels):
        raise ValueError("Disable RIS panels before calibrating specular material paths.")
    if sim.frames < 4 or params["targetMode"] not in ("synthetic", "anchors"):
        raise ValueError("Calibration needs at least four frames and a supported target mode.")
    if type(params["steps"]) is not int or not 1 <= params["steps"] <= 500:
        raise ValueError("Choose 1–500 Adam updates.")
    bound = materials.resolve(data)
    ids = [s.strip() for s in params["materialId"].split(",")]
    if len(ids) != len(set(ids)):
        raise ValueError("Select each material only once.")
    if bound is None or any(key not in bound.values for key in ids):
        raise ValueError("Bind each material ID to a surface in this scene before calibration.")
    selected = {key: bound.values[key] for key in ids}
    for m in selected.values():
        if not BOUNDS[0] < m.epsilonR < BOUNDS[1] or not 0 < m.conductivitySm <= 100:
            raise ValueError(f"{m.id}: calibration needs 1 < εr < 100 and 0 < σ ≤ 100 S/m.")
    anchors = _anchors(params, sim.frames, data)
    if np.count_nonzero(anchors[1] == 0) < 2 * len(ids):
        raise ValueError(
            f"Select at least {2 * len(ids)} training anchors for {len(ids)} materials."
        )
    receiver = next(r for r in data.receivers if r.id == data.receiver)
    positions, _ = track(receiver, np.linspace(0, sim.duration, sim.frames))
    frames = anchors[0]
    if len(np.unique(positions[frames], axis=0)) != len(frames):
        raise ValueError(
            "Use distinct receiver positions for the calibration anchors. "
            "Assign ENU sites or edit the active receiver track."
        )
    return data, selected, anchors


def _jacobian(job, model, initial, train, ids):
    """Differentiate each training observation in physical (εr, σ / 1 S/m) coordinates."""
    import drjit as dr
    import mitsuba as mi

    rows = []
    for i in train:
        job.check_cancelled()
        theta = [dr.opaque(mi.Float64, float(x)) for x in initial]
        dr.enable_grad(*theta)
        pl, _ = model.evaluate(theta)
        dr.backward(dr.gather(mi.Float64, pl, dr.opaque(mi.UInt, int(i))))
        rows.append([float(dr.grad(x)[0]) for x in theta])
    jac = np.array(rows)
    return jac, _sensitivity(jac, ids)


def _sensitivity(jac, ids):
    if not np.all(np.isfinite(jac)):
        raise ValueError("Non-finite material sensitivity")
    for i, key in enumerate(ids):
        if not np.any(jac[:, 2 * i : 2 * i + 2]):
            raise ValueError(f"Training anchors have zero sensitivity to material {key}")
    _, sv, vt = np.linalg.svd(jac, full_matrices=False)
    tolerance = float(sv[0] * max(jac.shape) * np.finfo(np.float32).eps)
    rank = int(np.count_nonzero(sv > tolerance))
    return dict(
        parameterCount=jac.shape[1],
        tolerance=tolerance,
        rank=rank,
        nullProjection=np.linalg.norm(vt[rank:], axis=0).tolist(),
        singularValues=sv.tolist(),
        conditionNumber=float(sv[0] / sv[-1]) if rank == jac.shape[1] else None,
        sensitiveTrainAnchors=int(np.count_nonzero(np.linalg.norm(jac, axis=1) > 1e-9)),
    )


def _gradient_audit(initial, ids, jac, diagnostic, residual, ad, slopes):
    """Check each unconstrained coordinate at initialization, before any Adam step.

    Eq. (27) keeps the original common step. A second check uses three central
    differences because the native field is float32 and weak columns can cancel.
    The resolution estimate is a numerical diagnostic, not a confidence interval.
    """
    if not np.isfinite(slopes).all():
        raise ValueError("Non-finite central difference")
    # The quadratic prior has zero derivative at z0. Rebuild the data gradient
    # independently in NumPy from Eq. (28), the Huber score and d(theta)/dz.
    psi = np.clip(residual, -HUBER_DB, HUBER_DB)
    scale = initial.copy()
    lo, hi = BOUNDS
    er = initial[::2]
    scale[::2] = (er - lo) * (hi - er) / (hi - lo)
    terms = jac * psi[:, None] * scale
    chain = terms.mean(axis=0)
    eps = np.finfo(np.float32).eps
    chain_tol = 1e-8 + 256 * eps * np.mean(abs(terms), axis=0)
    # First-order PL change from a relative float32 error in gain. Include
    # the quadratic term when all residuals are near zero.
    pl_eps = (10 / np.log(10)) * eps
    floor = pl_eps * (np.mean(abs(psi)) + 0.5 * pl_eps) / FD_STEPS[-1]
    median = np.median(slopes, axis=0)
    spread = np.maximum(np.ptp(slopes, axis=0) / 2, floor)
    items = []
    for i, (g, fd, resolution) in enumerate(zip(ad, median, spread, strict=True)):
        difference = abs(g - fd)
        chain_error = abs(g - chain[i])
        tolerance = GRAD_REL_TOL * abs(fd)
        if chain_error > chain_tol[i] or difference > tolerance + 4 * resolution:
            status = "inconsistent"
        elif diagnostic["nullProjection"][i] > np.sqrt(eps):
            status = "unidentifiable"
        elif resolution > tolerance or difference > tolerance:
            status = "belowResolution"
        else:
            status = "verified"
        items.append(
            dict(
                materialId=ids[i // 2],
                parameter=("epsilonR", "conductivitySm")[i % 2],
                coordinate=("u", "v")[i % 2],
                status=status,
                ad=float(g),
                chain=float(chain[i]),
                chainError=float(chain_error),
                chainTolerance=float(chain_tol[i]),
                fd=float(fd),
                absoluteError=float(difference),
                relativeError=float(difference / (abs(fd) + 1e-9)),
                resolution=float(resolution),
                samples=[
                    dict(step=h, fd=float(row[i])) for h, row in zip(FD_STEPS, slopes, strict=True)
                ],
            )
        )
    absolute = float(np.linalg.norm(ad - slopes[0]))
    return dict(
        point="initial",
        belowResolution=bool(
            np.all(np.maximum(abs(ad), abs(median)) <= 4 * spread)
            and all(item["status"] in ("belowResolution", "unidentifiable") for item in items)
        ),
        perParameter=items,
        chainRelativeError=float(np.linalg.norm(ad - chain) / (np.linalg.norm(chain) + 1e-9)),
        ad=ad.tolist(),
        fd=slopes[0].tolist(),
        relativeError=float(absolute / (np.linalg.norm(slopes[0]) + 1e-9)),
        absoluteError=absolute,
        step=DELTA,
        relativeTolerance=GRAD_REL_TOL,
        absoluteTolerance=GRAD_ABS_TOL,
    )


def _fit(job, model, initial, train, training_targets, steps, *, ids, jac, diagnostic):
    """Full-batch reverse-mode AD and Adam. The caller computes all hold-out metrics."""
    import drjit as dr
    import mitsuba as mi

    lower, upper = BOUNDS
    # Eq. (21) interleaves (u, v) per material in user selection order.
    er = initial[::2]
    z0 = np.log(initial)
    z0[::2] = np.log((er - lower) / (upper - er))
    n = len(z0)
    target = mi.Float64(training_targets)
    index = mi.UInt(train)

    def evaluate(z, backward=False):
        # Avoid compiling a distinct LLVM kernel for every optimizer state.
        job.check_cancelled()
        variables = [dr.opaque(mi.Float64, float(x)) for x in z]
        if backward:
            dr.enable_grad(*variables)
        theta = []
        for u, v in zip(variables[::2], variables[1::2], strict=True):
            theta.extend((lower + (upper - lower) / (1.0 + dr.exp(-u)), dr.exp(v)))
        pl, power = model.evaluate(theta)
        diff = dr.gather(mi.Float64, pl, index) - target
        magnitude = dr.abs(diff)
        huber = dr.select(
            magnitude <= HUBER_DB, 0.5 * dr.square(diff), HUBER_DB * (magnitude - 0.5 * HUBER_DB)
        )
        prior = sum(dr.square(x - float(init)) for x, init in zip(variables, z0, strict=True))
        loss = dr.mean(huber) + PRIOR * prior
        if not backward:
            return float(loss[0])
        dr.backward(loss)
        grad = [float(dr.grad(x)[0]) for x in variables]
        row = np.array([float(loss[0]), *(float(x[0]) for x in theta), *grad])
        if not np.all(np.isfinite(row)) or np.any(row[2 : n + 1 : 2] > 100):
            raise ValueError("Optimizer left the finite Studio material domain")
        return row, pl.numpy().copy(), power.numpy().copy()

    slopes = np.array(
        [
            [(evaluate(z0 + delta) - evaluate(z0 - delta)) / (2 * h) for delta in h * np.eye(n)]
            for h in FD_STEPS
        ]
    )
    history, prediction = [], []
    z = z0.copy()
    m, v = np.zeros(n), np.zeros(n)
    for step in range(steps + 1):
        if step % 5 == 0 or step == steps:
            job.progress(None, "Calibrating material", completed=step, total=steps, unit="steps")
        row, pl, power = evaluate(z, backward=True)
        history.append(row)
        prediction.append(pl)
        g = row[-n:]
        if step == 0:
            first_power = power
            gradient = _gradient_audit(
                initial, ids, jac, diagnostic, pl[train] - training_targets, g, slopes
            )
            error, absolute = gradient["relativeError"], gradient["absoluteError"]
            failed = [
                f"{item['materialId']}.{item['parameter']}"
                for item in gradient["perParameter"]
                if item["status"] == "inconsistent"
            ]
            unresolved = gradient["belowResolution"]
            job.check(
                "Initial chain rule (finite difference unresolved)"
                if unresolved
                else "Reverse-mode field gradient",
                not failed
                and np.isfinite(error)
                and (error < GRAD_REL_TOL or absolute < GRAD_ABS_TOL or unresolved),
                f"relative discrepancy {error:.5g}, absolute difference {absolute:.5g}"
                + (f", inconsistent: {', '.join(failed)}" if failed else ""),
            )
        if step == steps:
            break
        m = 0.9 * m + 0.1 * g
        v = 0.999 * v + 0.001 * g**2
        mhat, vhat = m / (1 - 0.9 ** (step + 1)), v / (1 - 0.999 ** (step + 1))
        z -= LR * mhat / (np.sqrt(vhat) + 1e-8)
    return np.stack(history), np.stack(prediction), first_power, power, gradient


def _summary(predicted, target, spread, reference, mask):
    diff = predicted[mask] - target[mask]
    delay = None
    if reference is not None:
        delay = float(np.mean(abs(spread[mask] - reference[mask]) / (reference[mask] + 1e-9)))
    return dict(
        maeDb=float(np.mean(abs(diff))), rmseDb=float(np.sqrt(np.mean(diff**2))), delayRae=delay
    )


def _pair(theta):
    return dict(epsilonR=float(theta[0]), conductivitySm=float(theta[1]))


def run(job, scene, params, arrays, output):
    data, selected, (frames, split, target, offsets, sites) = validate(scene, params)
    initial = np.array([[m.epsilonR, m.conductivitySm] for m in selected.values()]).ravel()
    n = len(initial)
    job.progress(None, "Reading fixed path topology")
    train = np.flatnonzero(split == 0)
    positions = arrays["rx_m"][frames]
    if len(np.unique(positions, axis=0)) != len(frames):
        raise ValueError("Use distinct receiver positions for the calibration anchors")
    if sites is not None:
        errors = np.linalg.norm(sites - positions, axis=1)
        job.check(
            "ENU sites registered to the serving link",
            np.all(errors <= POSITION_TOL_M) and np.all(arrays["velocity_m_s"][frames] == 0),
            "Metadata only. Measurement provenance is unverified.",
        )
    with replay(data, arrays, frames, output, selected) as model:
        model.evaluate(initial)
        initial_cir = model.baseband()
        touches = model.assignment >= 0
        job.check(
            "Fixed topology delay and initial complex field",
            np.allclose(model.delay, model.buf.tau.numpy(), rtol=3e-6, atol=1e-13)
            and np.allclose(model.reference, initial_cir, rtol=2e-4, atol=1e-13),
            f"{len(model.delay)} paths, {int(touches.sum())} material interactions",
        )
        reference = None
        if target is None:
            # Assign distinct controls independent of target selection order.
            ordinal = {key: i for i, key in enumerate(sorted(selected))}
            control = np.array([SYNTHETIC + np.array([0.1, 0.01]) * ordinal[k] for k in selected])
            truth, ref_power = model.evaluate(control.ravel())
            target = truth.numpy().copy()
            reference = model.spread_ns(ref_power.numpy())
        jac, diagnostic = _jacobian(job, model, initial, train, selected)
        history, pl, before, after, gradient = _fit(
            job,
            model,
            initial,
            train,
            (target - offsets)[train],
            params["steps"],
            ids=list(selected),
            jac=jac,
            diagnostic=diagnostic,
        )
        pl += offsets
        spread0 = model.spread_ns(before)
        spread1 = model.spread_ns(after)
        final_cir = model.baseband()
        job.check(
            "Retained path delays and complex power",
            np.allclose(model.delay, model.buf.tau.numpy(), rtol=3e-6, atol=1e-13)
            and np.allclose(abs(initial_cir) ** 2, before, rtol=2e-5, atol=1e-26)
            and np.allclose(abs(final_cir) ** 2, after, rtol=2e-5, atol=1e-26),
        )
        counts = np.bincount(model.anchor)
        audit = dict(
            paths=len(model.delay),
            minPaths=int(counts.min()),
            maxPaths=int(counts.max()),
            interactions=int(touches.sum()),
            maxInitialCirError=float(np.max(abs(initial_cir - model.reference))),
            maxDelayErrorS=float(np.max(abs(model.delay - model.buf.tau.numpy()))),
            nlosAnchors=int(len(frames) - len(np.unique(model.anchor[model.kind == 1]))),
            additionalTraceCalls=0,
            solverSceneSha256=output["trace"]["sceneSha256"],
        )
        numeric = dict(
            frame=frames,
            position_m=positions,
            split=split,
            offset_db=offsets,
            target_db=target,
            path_anchor=model.anchor,
            tap=model.tap,
            delay_s=model.delay,
            trained_interactions=touches,
            material_index=model.assignment,
            initial_cir=initial_cir,
            final_cir=final_cir,
            initial_gain=before,
            final_gain=after,
            initial_rms_ns=spread0,
            final_rms_ns=spread1,
            predicted_db=pl,
            objective=history[:, 0],
            parameters=history[:, 1 : n + 1],
            gradient=history[:, -n:],
            jacobian=jac,
            train_anchor=train,
        )
    items = []
    for i, material in enumerate(selected.values()):
        key = material.id
        mask = model.assignment == i
        item = dict(
            materialId=key,
            initial=_pair(initial[2 * i :]),
            final=_pair(history[-1, 1 + 2 * i :]),
            thicknessM=material.thicknessM,
            roughnessMm=material.roughnessMm,
            surfaces=[b.surface for b in data.materials.bindings if b.material == key],
            interactions=int(mask.sum()),
            trainInteractions=int(mask[split[model.anchor] == 0].sum()),
        )
        if reference is not None:
            item["syntheticTarget"] = _pair(control[i])
        items.append(item)
    if reference is not None:
        numeric["target_rms_ns"] = reference
    report = dict(
        schema="studio-material-calibration-v1",
        physicalValidation="unvalidated",
        targetMode=params["targetMode"],
        materials=items,
        history=dict(objective=history[:, 0].tolist()),
        frequencyGHz=data.simulation.frequencyGHz,
        gradient=gradient,
        jacobian=diagnostic,
        topology=audit,
        settings=dict(
            optimizer="Adam",
            steps=params["steps"],
            learningRate=LR,
            beta1=0.9,
            beta2=0.999,
            epsilonBounds=list(BOUNDS),
            sigmaReferenceSm=1.0,
            huberDb=HUBER_DB,
            priorWeight=PRIOR,
            gainStabilizer=1e-30,
            gradientStabilizer=1e-9,
            parameterOrder="(epsilonR, conductivitySm / 1 S/m) for each material in listed order",
            relativeDelayStabilizerNs=1e-9,
        ),
        anchors=[
            dict(
                frame=int(f),
                positionM=positions[i].tolist(),
                split=SPLITS[split[i]],
                pathLossDb=float(target[i]),
                offsetDb=float(offsets[i]),
                initialDb=float(pl[0, i]),
                finalDb=float(pl[-1, i]),
            )
            for i, f in enumerate(frames)
        ],
    )
    if sites is not None:
        numeric["registered_m"] = sites
        report["registration"] = dict(
            mode="enu",
            frequencyGHz=data.simulation.frequencyGHz,
            serving=data.serving,
            receiver=data.receiver,
            toleranceM=POSITION_TOL_M,
            maxPositionErrorM=float(errors.max()),
            provenance="unverified",
        )
        for row, position, error in zip(report["anchors"], sites, errors, strict=True):
            row["registration"] = dict(positionM=position.tolist(), positionErrorM=float(error))
    if len(items) == 1:
        report.update(items[0])
    series = []
    for code, label in enumerate(SPLITS):
        mask = split == code
        report[label] = dict(
            count=int(mask.sum()),
            initial=_summary(pl[0], target, spread0, reference, mask),
            final=_summary(pl[-1], target, spread1, reference, mask),
        )
        mae = np.mean(abs(pl[:, mask] - target[mask]), axis=1)
        report["history"][label + "MaeDb"] = mae.tolist()
        series.append(line(label, "Path-loss MAE (dB)", mae, np.arange(len(mae)), "Adam updates"))
    for label, values in (("Target", target), ("Initial", pl[0]), ("Calibrated", pl[-1])):
        series.append(line(label, "Path loss (dB)", values, frames, "Frame"))
    job.write("material-calibration.json", report)
    filepath = job.path / "material-calibration.npz"
    np.savez(filepath, **numeric)
    with np.load(filepath, allow_pickle=False) as archive:
        job.check(
            "Material calibration readback",
            all(np.isfinite(a).all() and np.array_equal(archive[k], a) for k, a in numeric.items()),
        )
    held = report["heldout"]
    metrics = [
        metric("Held-out MAE before", held["initial"]["maeDb"], "dB"),
        metric("Held-out MAE after", held["final"]["maeDb"], "dB"),
        metric("Held-out RMSE after", held["final"]["rmseDb"], "dB"),
        metric("Training Jacobian rank", diagnostic["rank"]),
        metric("Material parameters", n),
        metric("Gradient discrepancy", gradient["relativeError"]),
    ]
    if len(items) == 1:
        metrics.extend(
            [
                metric("Relative permittivity", report["final"]["epsilonR"]),
                metric("Conductivity", report["final"]["conductivitySm"], "S/m"),
            ]
        )
    if reference is not None:
        metrics.append(metric("Held-out delay spread RAE", held["final"]["delayRae"]))
    notes = [
        "DeepTelecom VII · fixed specular paths. Only training path losses enter Adam.",
        "Synthetic targets are generated on this scene."
        if reference is not None
        else "Imported path-loss targets have unverified provenance.",
        "Local sensitivity does not establish unique material recovery or field validation.",
    ]
    if diagnostic["rank"] < n:
        notes.append("Rank deficient. The training anchors cannot distinguish all parameters.")
    if sites is not None:
        notes.append(
            "ENU sites, carrier and endpoint IDs match the scene. Only metadata was checked."
        )
    if any(item["status"] == "belowResolution" for item in gradient["perParameter"]):
        notes.append(
            "Some initial derivatives could not be resolved by finite differences. Inspect each coordinate."
        )
    if held["final"]["maeDb"] > held["initial"]["maeDb"]:
        notes.append("Held-out path-loss MAE increased. Review the anchor geometry and data.")
    if reference is not None and held["final"]["delayRae"] > held["initial"]["delayRae"]:
        notes.append("Held-out delay-spread RAE increased. This quantity was never optimized.")
    return dict(metrics=metrics, series=series, notes=notes, calibration=report)
