"""3.5 GHz indoor CW comparison on local, checksum-pinned T9EDP tables."""

from ..catalog import local_settings
from ..job import ROOT, Job, read_json

FIELDS = [
    {
        "key": "protocol",
        "label": "Holdout",
        "zh": "留出方式",
        "default": "spatial",
        "options": ["spatial", "west", "building_transfer"],
    },
    {
        "key": "building",
        "label": "Test building",
        "zh": "测试建筑",
        "default": "all",
        "options": ["all", "comms", "sse", "library"],
    },
    {
        "key": "coverage",
        "label": "Site interval target",
        "zh": "位置区间目标覆盖率",
        "default": 90,
        "min": 60,
        "max": 90,
        "step": 5,
        "unit": "%",
    },
]


def _survey(points):
    import deeptelecom as dt
    from deeptelecom.propagation_calibration import free_space_db
    from tools.indoor_calibration import FEATURES, FREQUENCY_HZ

    # The tables record path loss. Use a fixed power reference for both
    # measurement and prediction so it cancels in every reported residual.
    tx_dbm = 10.0
    nominal = free_space_db([p.distance_m for p in points], FREQUENCY_HZ)
    rows = [
        dt.PowerRow(
            sample_id=f"{p.building}.{p.coord}.C{p.height}",
            environment=p.building,
            site_id=p.coord,
            regime=f"C{p.height}",
            distance_m=p.distance_m,
            nominal_dbm=float(tx_dbm - loss),
            measured_dbm=tx_dbm - p.loss_db,
            counts=dict(zip(FEATURES, p.counts, strict=True)),
        )
        for p, loss in zip(points, nominal, strict=True)
    ]
    return dt.Survey(
        campaign=dt.Campaign(name="osf-t9edp", source="measured", frequency_hz=FREQUENCY_HZ),
        rows=rows,
    )


def _fold(job, params, points, building):
    import numpy as np

    import deeptelecom as dt
    from deeptelecom.bundle import digest
    from deeptelecom.calibration import metrics
    from tools.indoor_calibration import GRIDS, _partition, compare, split

    if params["protocol"] == "west":
        # Hold out the western quarter and leave one complete column empty.
        cutoff = (ord(GRIDS[building][-2]) - ord("A") + 1) // 4
        candidates, test, guard = [], [], []
        for point in points:
            if point.building == building:
                x = ord(point.coord[0]) - ord("A")
                group = candidates if x > cutoff else test if x < cutoff else guard
                group.append(point)
    else:
        candidates, test, guard = split(
            points, building, transfer=params["protocol"] == "building_transfer"
        )
    train, reserved = [], []
    for point in candidates:
        # Match the platform's power audit. Both antenna heights stay together.
        key = f"{point.building}.{point.coord}".encode()
        group = reserved if int(digest(key)[:12], 16) % 5 == 0 else train
        group.append(point)
    groups = train, reserved, test, guard
    sites = [set(p.site for p in part) for part in groups]
    job.check(
        f"{building} · disjoint sites",
        len(set.union(*sites)) == sum(map(len, sites)),
        f"{len(train)} fit, {len(reserved)} interval, {len(test)} test, {len(guard)} guard",
    )
    # Use identical fitting rows for all four comparisons.
    baseline, path_loss_errors = compare(train, test, guard)
    training, interval, heldout = map(_survey, (train, reserved, test))
    model = dt.fit_power(training, interval, coverage=params["coverage"] / 100)
    saved = job.write(f"profiles/{building}.json", model.model_dump(mode="json"))
    readback = dt.PowerCalibration.model_validate(read_json(saved))
    verification = dt.verify_power(readback, training, interval)
    evaluation = readback.evaluate(heldout, diagnostic=True)
    # Power error is the negative of the path-loss error at the same location.
    errors = {name: -e for name, e in path_loss_errors.items()}
    errors["power"] = np.array(
        [
            pred["corrected_dbm"] - row.measured_dbm
            for pred, row in zip(evaluation["predictions"], heldout.rows, strict=True)
        ]
    )
    job.check(
        f"{building} · profile replay",
        verification["internal_consistency"] == "PASS"
        and metrics(errors["power"]) == evaluation["metrics"]
        and np.isclose(metrics(errors["fspl"])["rmse_db"], evaluation["nominal"]["rmse_db"]),
        f"{evaluation['supported_rows']} of {len(test)} held-out rows within training support",
    )
    height = np.array([p.height for p in test])
    supported = np.array([not p["outside"] for p in evaluation["predictions"]])
    return (
        {
            "propagation": baseline,
            "reserved": _partition(reserved),
            "power": {key: val for key, val in evaluation.items() if key != "predictions"},
            "byHeight": {
                f"C{k}": {name: metrics(e[height == k]) for name, e in errors.items()}
                for k in (1, 2)
            },
        },
        errors,
        supported,
    )


def run(job: Job, params: dict) -> dict:
    import numpy as np

    from deeptelecom.calibration import metrics
    from tools.indoor_calibration import FREQUENCY_HZ, GRIDS, parse_table
    from tools.indoor_data import PL, load_table

    job.progress(0.05, "Checking six local OSF measurement tables")
    folder = ROOT / local_settings().get("calibration", "outputs/indoor-35")
    points, tables = [], {}
    for name, (_, sha) in PL.items():
        try:
            rows, audit = parse_table(name, load_table(folder, name))
        except FileNotFoundError:
            raise ValueError(
                f"Missing {name}.csv. Configure the local T9EDP measurement folder in Studio."
            ) from None
        points.extend(rows)
        tables[name] = {"sha256": sha, "retained": len(rows), "excluded": len(audit["excluded"])}
    job.check(
        "Six pinned measurement sources",
        len(tables) == 6 and all(t["retained"] for t in tables.values()),
        f"{len(points)} retained 3.5 GHz CW readings",
    )
    buildings = list(GRIDS) if params["building"] == "all" else [params["building"]]
    reports, errors, masks = {}, [], []
    for k, building in enumerate(buildings):
        job.progress(0.15 + 0.65 * k / len(buildings), f"Fitting and replaying {building} holdout")
        reports[building], fold, mask = _fold(job, params, points, building)
        errors.append(fold)
        masks.append(mask)
    job.progress(0.88, "Pooling signed power residuals and recording out-of-support cases")
    pooled = {k: np.concatenate([fold[k] for fold in errors]) for k in errors[0]}
    scores = {k: metrics(e) for k, e in pooled.items()}
    tested = len(pooled["power"])
    valid = np.concatenate(masks)
    supported = int(valid.sum())
    in_range = {k: metrics(e[valid]) for k, e in pooled.items()} if supported else None
    intervals = [r["power"]["interval"] for r in reports.values()]
    eligible = sum(i["sites"] for i in intervals)
    covered = sum(i["covered_sites"] for i in intervals)
    report = {
        "source": "https://osf.io/t9edp/",
        "publication": "https://doi.org/10.1038/s41597-026-06650-4",
        "authors": "Patricia Perdomo-Reyes, Giselle M. Galvan-Tejada, Amilcar Meneses-Viveros",
        "tables": tables,
        "frequencyHz": FREQUENCY_HZ,
        "physicalValidation": "unvalidated",
        "scope": "Indoor CW measurements only. No validation of Studio, RT, RIS or UAV.",
        "residual": "Predicted minus measured power, using 10 dBm as a common reference. "
        "Propagation fold diagnostics use path loss, with the opposite error sign.",
        "folds": reports,
        "pooled": scores,
        "pooledSupported": in_range,
        "supportedRows": supported,
        "intervalSites": eligible,
        "coveredSites": covered,
    }
    saved = read_json(job.write("comparison.json", report))
    job.check(
        "Holdout score readback",
        saved["pooled"] == scores
        and saved["pooledSupported"] == in_range
        and all(row["rows"] == tested for row in scores.values())
        and supported == sum(r["power"]["supported_rows"] for r in reports.values()),
        f"{tested} common test rows",
    )
    names = {
        "fspl": "Free space",
        "offset": "Shared offset",
        "walls": "Offset + obstacles",
        "power": "Power calibration",
    }
    q = np.arange(101)
    return {
        "metrics": [
            {"label": f"{label} RMSE", "value": round(scores[key]["rmse_db"], 3), "unit": "dB"}
            for key, label in names.items()
        ],
        "series": [
            {
                "label": label,
                "xLabel": "Percentile (%)",
                "yLabel": "Absolute error (dB)",
                "x": q.tolist(),
                "y": np.percentile(abs(pooled[key]), q).tolist(),
            }
            for key, label in names.items()
        ],
        "notes": [
            f"OSF T9EDP · Perdomo-Reyes, Galvan-Tejada and Meneses-Viveros. "
            f"{tested} held-out indoor 3.5 GHz readings. Both heights share each site split.",
            f"Scores include {tested - supported} readings outside training support. "
            "Power calibration fits separate height offsets and shared obstacle losses.",
            f"Among {supported} in-range rows, obstacle and power calibration RMSE were "
            f"{in_range['walls']['rmse_db']:.3f} and {in_range['power']['rmse_db']:.3f} dB."
            if in_range
            else "All transfer predictions are extrapolations.",
            f"Intervals covered {covered} of {eligible} sites "
            f"({covered / eligible:.1%}, target {params['coverage']}%)."
            if eligible
            else "No supported test sites for intervals. Transfer scores are diagnostic.",
            "This measured comparison does not validate the Studio scene or its radio models.",
        ],
    }
