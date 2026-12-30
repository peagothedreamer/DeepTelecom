from ..job import Job

FIELDS = [
    {
        "key": "control",
        "label": "Panel control",
        "zh": "面板控制",
        "default": "optimize",
        "options": ["optimize", "codebook", "focus", "random"],
    },
    {
        "key": "bits",
        "label": "Phase bits",
        "zh": "相位量化位数",
        "default": 2,
        "min": 1,
        "max": 4,
        "step": 1,
        "unit": "bit",
    },
    {
        "key": "side",
        "label": "Cells per side",
        "zh": "每边单元数",
        "default": 16,
        "min": 4,
        "max": 28,
        "step": 1,
    },
    {
        "key": "frequency",
        "label": "Carrier",
        "zh": "载频",
        "default": 3.5,
        "min": 1.0,
        "max": 28.0,
        "step": 0.1,
        "unit": "GHz",
    },
    {
        "key": "threshold",
        "label": "Coverage threshold",
        "zh": "覆盖门限",
        "default": -80,
        "min": -150,
        "max": -30,
        "step": 1,
        "unit": "dBm",
    },
    {"key": "screen", "label": "Opaque screen", "zh": "遮挡屏", "default": True},
]


def _estimate(job, config, data):
    """Probe 16 binary control groups on the same physical aperture, at nine tones."""
    import numpy as np

    import deeptelecom as dt

    root = job.path / "csi"
    root.mkdir()
    p = config.ris
    row, col = np.indices((p.rows, p.columns))
    groups = 4 * (4 * row // p.rows) + 4 * col // p.columns
    rng = np.random.default_rng(config.seed)
    labels = rng.choice(2**16, size=64, replace=False)
    states = ((labels[:, None] >> np.arange(16)) & 1).reshape(-1, 4, 4)
    # Binary 0 and pi are available in every requested phase alphabet.
    command = np.exp(1j * np.pi * states.reshape(-1, 16)[:, groups.ravel()])
    csi = data["direct"] + command @ (data["h_br"] * data["h_ru"] * p.amplitude).T
    tones = np.arange(config.radio.subcarriers) - config.radio.subcarriers // 2
    for name, sl in (("train", slice(0, 48)), ("holdout", slice(48, 64))):
        sweep = dt.CSISweep("studio-ris", config.radio.frequency_hz, tones, states[sl], csi[sl])
        sweep.save(root / f"{name}.npz")
    training = dt.CSISweep.load(root / "train.npz")
    holdout = dt.CSISweep.load(root / "holdout.npz")
    dt.fit_csi(training).save(root / "profile.npz")
    model = dt.CSIProfile.load(root / "profile.npz")
    scores = model.evaluate(holdout)
    predicted = model.predict(dt.CSISweep(**holdout.axes()))
    job.write("csi/scores.json", scores)
    np.savez_compressed(root / "predictions.npz", predicted=predicted, groups=groups)
    check = config.model_copy(deep=True)
    check.ris.mode = "fixed"
    check.ris.phase_rad = (np.pi * holdout.states[0].ravel()[groups]).tolist()
    observed = dt.RISBackend().solve(check)["cfr"]
    job.check(
        "Binary command replay",
        np.allclose(observed, holdout.csi[0], atol=1e-15, rtol=1e-10),
        "Full aperture, 16 control groups",
    )
    error = scores["model"]["complex_nrmse"]
    job.check("Held-out complex CSI", scores["commands"] == 16 and error < 1e-9, f"{error:.3g}")
    return error, np.linalg.norm(predicted - holdout.csi, axis=1) / np.linalg.norm(
        holdout.csi, axis=1
    )


def run(job: Job, params: dict) -> dict:
    import numpy as np

    import deeptelecom as dt
    from deeptelecom.channels import C
    from deeptelecom.ris_coverage import export_map
    from deeptelecom.ris_program import command_bytes

    from ..solver_maps import grid as display_grid

    job.progress(0.05, "Checking panel geometry and reference link")
    cfg = dt.preset("ris_blocked" if params["screen"] else "ris")
    cfg.radio.frequency_hz = params["frequency"] * 1e9
    cfg.ris.rows = cfg.ris.columns = params["side"]
    cfg.ris.bits = params["bits"]
    cfg.ris.spacing_m = C / (2 * (cfg.radio.frequency_hz + cfg.radio.bandwidth_hz / 2))
    offsets = [0.0, -1.2, -0.8, -0.4, 0.4, 0.8, 1.2]
    cfg.receivers = [
        dt.Receiver(name=f"UE{i}", position_m=[10, y, 1.5], associated_tx="BS")
        for i, y in enumerate(offsets)
    ]
    cfg = dt.load_config(job.write("design.json", cfg.model_dump()))
    job.preflight(cfg)
    job.progress(0.15, "Searching seven focus commands and optimizing the carrier")
    solver = dt.RISBackend()
    focus = solver.solve(cfg)
    book, report = dt.scan_codebook(cfg, objective="worst")
    job.write("codebook/scores.json", report)
    job.write("codebook/winning-command.json", book.model_dump())
    score = np.min(np.asarray(report["candidate_by_link_dbm"], float), axis=1)
    best = report["selected"]
    job.check(
        "Maximin codeword", np.isclose(score[best], score.max()), f"{best + 1} / {len(score)}"
    )
    optimum = dt.optimize_ris(cfg)
    job.write("optimized.json", optimum.model_dump())
    before = float(focus["coverage_dbm"][1, 10])
    after = float(solver.solve(optimum)["coverage_dbm"][1, 10])
    job.check("Carrier optimum vs focus", after >= before - 1e-8, f"{before:.3f} → {after:.3f} dBm")
    random = cfg.model_copy(deep=True)
    random.ris.mode = "random"
    selected = {"optimize": optimum, "codebook": book, "focus": cfg, "random": random}[
        params["control"]
    ]
    selected = dt.load_config(job.write("selected.json", selected.model_dump()))
    job.progress(0.32, "Comparing panel-off and selected coverage on the same grid")
    grid = dt.CoverageGrid(
        x_m=[6, 11], y_m=[-2, 2], z_m=1.5, columns=51, rows=41, threshold_dbm=params["threshold"]
    )
    root = job.path / "coverage"
    export_map(selected, grid, root)
    summary = dt.verify_map(root)
    job.check(
        "Verified coverage grid",
        summary["valid_probes"] == grid.rows * grid.columns,
        f"{summary['valid_probes']} locations",
    )
    bundle = dt.load(root / "reference")
    (job.path / "commands.csv").write_bytes(command_bytes(bundle))
    state = bundle.data["state_index"]
    job.check(
        "Quantized phase alphabet",
        state.shape == (params["side"],) * 2 and state.min() >= 0 and state.max() < 2**cfg.ris.bits,
        f"{state.size} cells, {2**cfg.ris.bits} possible states",
    )
    with np.load(root / "map.npz", allow_pickle=False) as raw:
        selected_dbm = raw["selected_dbm"]
        off_dbm = raw["off_dbm"]
        valid = raw["valid"]
        y = raw["y_m"]
        x = raw["x_m"]
        cut = selected_dbm[grid.rows // 2]
        ref = float(cut[np.argmin(abs(x - 10))])
        job.check(
            "Reference point readback",
            np.isclose(ref, bundle.data["coverage_dbm"][1, 10], atol=1e-8, rtol=0),
            f"{ref:.4f} dBm",
        )
    paired = valid & np.isfinite(selected_dbm) & np.isfinite(off_dbm)
    delta = np.subtract(selected_dbm, off_dbm, where=paired, out=np.zeros_like(selected_dbm))
    # A valid probe with no field is below threshold, even when its dBm is undefined.
    change = (selected_dbm >= grid.threshold_dbm).astype(int) - (off_dbm >= grid.threshold_dbm)
    job.check(
        "Coverage change map",
        np.sum(change[valid] == 1) == summary["new_service"]
        and np.sum(change[valid] == -1) == summary["lost_service"]
        and paired.sum() == summary["finite_pairs"],
        f"{paired.sum()} finite power pairs",
    )
    maps = [
        display_grid(label, "East (m)", "North (m)", unit, x, y, values, valid=mask)
        for label, unit, values, mask in [
            ("Selected power", "dBm", selected_dbm, valid),
            ("Panel off", "dBm", off_dbm, valid),
            (f"Service change at {grid.threshold_dbm:g} dBm", "change", change, valid),
            ("Power difference", "dB", delta, paired),
        ]
    ]
    maps.append(
        display_grid(
            "Programmed phase",
            "Column",
            "Row",
            "°",
            np.arange(state.shape[1]),
            np.arange(state.shape[0]),
            np.rad2deg(bundle.data["phase_rad"]),
        )
    )
    job.progress(0.83, "Fitting synthetic CSI and replaying held-out phase commands")
    error, errors = _estimate(job, cfg, focus)
    return {
        "maps": maps,
        "metrics": [
            {"label": "Reference power", "value": round(ref, 3), "unit": "dBm"},
            {"label": "New coverage", "value": summary["new_service"], "unit": "cells"},
            {"label": "Lost coverage", "value": summary["lost_service"], "unit": "cells"},
            {"label": "CSI NRMSE", "value": f"{error:.2e}"},
        ],
        "series": [
            {
                "label": "Coverage at y = 0 m",
                "xLabel": "East (m)",
                "yLabel": "Power (dBm)",
                "x": x.tolist(),
                "y": cut.tolist(),
            },
            {
                "label": "Quantized phases",
                "xLabel": "Cell",
                "yLabel": "Phase (°)",
                "x": list(range(state.size)),
                "y": np.rad2deg(bundle.data["phase_rad"].ravel()).tolist(),
            },
            {
                "label": "Weakest receiver per beam",
                "xLabel": "Codeword",
                "yLabel": "Power (dBm)",
                "x": list(range(1, len(score) + 1)),
                "y": score.tolist(),
            },
            {
                "label": "Held-out complex CSI",
                "xLabel": "Command",
                "yLabel": "Relative error",
                "x": list(range(1, len(errors) + 1)),
                "y": errors.tolist(),
            },
        ],
        "notes": [
            f"One {params['control']} program across {summary['valid_probes']} probes. "
            f"Coverage above {params['threshold']} dBm changed from "
            f"{summary['fraction_off']:.1%} to {summary['fraction_selected']:.1%}.",
            "Service change is +1 for gained coverage, 0 for unchanged and −1 for lost coverage. "
            "Blank power cells have no finite field or valid probe. Differences need two finite levels.",
            f"Codeword {best + 1} maximizes the weakest of seven receivers. "
            "Carrier optimization targets only the reference receiver.",
            "CSI uses 48 noiseless binary commands for fitting and 16 unseen commands for "
            "evaluation. The 4 × 4 control groups span the full simulated aperture.",
        ],
    }
