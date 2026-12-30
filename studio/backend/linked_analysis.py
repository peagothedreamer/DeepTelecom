from __future__ import annotations

import numpy as np

from deeptelecom.channels import C

from .solver import _db
from .solver_maps import grid


def metric(label, value, unit=""):
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        value = float(f"{value:.7g}")
    return dict(label=label, value=value, unit=unit)


def line(label, ylabel, y, x, xlabel="Time (s)"):
    return dict(
        label=label,
        xLabel=xlabel,
        yLabel=ylabel,
        x=np.asarray(x).tolist(),
        y=np.asarray(y).tolist(),
    )


def _response(scene, a, keep):
    """Independent transform of the complex carrier taps, never of displayed dB."""
    n, m, p = a["cir"].shape
    bins = a["cfr"].shape[-1]
    offsets = (np.arange(bins) - bins // 2) * (scene["simulation"]["bandwidthMHz"] * 1e6 / bins)
    out = np.empty_like(a["cfr"])
    block = max(1, 1_000_000 // (m * p * bins))
    for start in range(0, n, block):
        sl = slice(start, start + block)
        phase = np.exp(-2j * np.pi * a["tau_s"][sl, ..., None] * offsets)
        out[sl] = np.einsum("ijk,ijkf->ijf", np.where(keep[sl], a["cir"][sl], 0), phase)
    return out


def _power(h, tx):
    return np.mean(abs(h) ** 2, axis=-1) * 10 ** (tx / 10)


def city(job, scene, a, output):
    data = output["coverage"]
    n = data["size"]
    x, y = data.get("center", [0, 0])
    axis = ((np.arange(n) + 0.5) * 2 / n - 1) * data["extent"]
    keep = a["coverage_mask"]
    step = (n + 127) // 128
    job.check(
        "Coverage mask",
        int(keep.sum()) == sum(v is not None for v in data["values"]),
        f"{int(keep.sum())}/{n * n}",
    )
    heat = grid(
        "Serving coverage",
        "East (m)",
        "North (m)",
        "dBm",
        axis + x,
        (axis + y)[::step],
        a["coverage_dbm"][::step],
        valid=keep[::step],
    )
    return dict(
        metrics=[
            metric("Base stations", len(scene["stations"])),
            metric("Solved paths", a["valid"].sum()),
            metric("Detected cells", keep.sum(), "cells"),
        ],
        series=[
            line(st["id"], "Power (dBm)", _db(a["rx_mw"][:, i]), a["time_s"])
            for i, st in enumerate(scene["stations"])
        ],
        maps=[heat],
        notes=["Serving power only. The grid excludes RIS and cochannel interference."],
    )


def ris(job, scene, params, a):
    j = int(a["serving"])
    panel = a["kind"] == 4
    off = _response(scene, a, a["valid"] & ~panel)
    cascaded = _response(scene, a, a["valid"] & panel)
    active = panel[:, j].any(1)
    bits = [p["bits"] for p in scene["panels"] if p["enabled"] and p["bits"]]
    # Integer multiples of the coarsest active phase step preserve every panel's alphabet.
    size = min(params["codebook"], 2 ** min(bits)) if bits else params["codebook"]
    phases = np.arange(size) * 2 * np.pi / size
    powers = np.stack(
        [_power(off + cascaded * np.exp(1j * theta), a["tx_dbm"]) for theta in phases]
    )
    baseline = _power(off, a["tx_dbm"])
    job.check(
        "RIS command replay",
        np.allclose(powers[0], a["rx_mw"], rtol=1e-10, atol=1e-25),
        f"{size} phases",
    )
    best = int(np.argmax(powers[:, :, j].mean(1)))
    # Two ideal, opposite pilot states estimate the *aggregate* linear response
    # to a common phase offset. They do not identify individual RIS elements.
    plus = a["cfr"]
    minus = off - cascaded
    estimated_off = (plus + minus) / 2
    estimated_ris = (plus - minus) / 2
    checked = [k for k in range(size) if k not in (0, size // 2)]
    errors = [
        float(
            np.max(
                np.abs(
                    estimated_off
                    + estimated_ris * np.exp(1j * phases[k])
                    - (off + cascaded * np.exp(1j * phases[k]))
                )
            )
        )
        for k in checked
    ]
    job.check(
        "Aggregate RIS CSI",
        np.allclose(estimated_off, off, rtol=1e-9, atol=1e-14)
        and np.allclose(estimated_ris, cascaded, rtol=1e-9, atol=1e-14)
        and max(errors, default=0) < 1e-12,
        f"{len(checked)} held-out offsets",
    )
    threshold = 10 ** (params["thresholdDbm"] / 10)
    before = baseline[:, j] >= threshold
    after = powers[best, :, j] >= threshold
    np.savez(
        job.path / "ris-sweep.npz",
        phase_rad=phases,
        rx_mw=powers,
        without_mw=baseline,
        cascaded_cfr=cascaded,
        pilots=np.stack([plus, minus]),
        estimated_direct_cfr=estimated_off,
        estimated_ris_cfr=estimated_ris,
        test_phase_indices=np.array(checked, dtype=int),
        test_max_abs_error=np.array(errors),
        threshold_dbm=params["thresholdDbm"],
        without_covered=before,
        best_covered=after,
        visible=panel.any(-1),
        best_index=best,
    )
    return dict(
        metrics=[
            metric("RIS frames", active.sum()),
            metric("Phase candidates", size),
            metric("Best offset", np.rad2deg(phases[best]), "°"),
            metric("Held-out phases", len(checked)),
            metric("Covered without RIS", np.mean(before) * 100, "%"),
            metric("Covered at best phase", np.mean(after) * 100, "%"),
        ],
        series=[
            line("Without RIS", "Power (dBm)", _db(baseline[:, j]), a["time_s"]),
            line("Configured RIS", "Power (dBm)", _db(a["rx_mw"][:, j]), a["time_s"]),
            line("Best common phase", "Power (dBm)", _db(powers[best, :, j]), a["time_s"]),
        ],
        notes=[
            "Common phase offsets preserve quantization. Selection maximizes mean serving power over this track.",
            "Two noiseless phase pilots identify the aggregate RIS channel. Coverage is the share of track frames above the power threshold.",
        ]
        if active.any()
        else [
            "No visible two-leg path to the serving station. Check the panel orientation and line of sight."
        ],
    )


def _radar_axis(scene, time):
    independent = any(
        r.get("sampling") == "anchors" and r["id"] == scene["receiver"]
        for r in scene.get("receivers", [])
    )
    if independent:
        return True, np.arange(len(time)), "Site index"
    return False, time, "Time (s)"


def radar(job, scene, params, a):
    from scipy.signal import stft

    j = int(a["serving"])
    time = a["time_s"]
    dt = float(time[1] - time[0])
    # Scalar reciprocal point target. Forward leg is the serving link.
    # Every other BS is a passive, synchronized bistatic receiver.
    wavelength = C / (scene["simulation"]["frequencyGHz"] * 1e9)
    h = a["cfr"][:, :, a["cfr"].shape[-1] // 2]
    echo = h[:, j, None] * h * np.sqrt(4 * np.pi * params["rcs"]) / wavelength
    power = abs(echo) ** 2 * 10 ** (a["tx_dbm"][j] / 10)
    independent, axis, xlabel = _radar_axis(scene, time)
    if independent:
        # Discrete measurement sites have no temporal continuity or Doppler spectrum.
        frequency = centres = np.empty(0)
        spec = np.empty((0, 0), complex)
    else:
        win = min(64, max(4, len(time) // 3))
        frequency, centres, spec = stft(
            echo[:, j],
            fs=1 / dt,
            window="hann",
            nperseg=win,
            noverlap=win - 1,
            nfft=128,
            return_onesided=False,
            boundary=None,
            padded=False,
        )
        frequency = np.fft.fftshift(frequency)
        spec = np.fft.fftshift(spec, axes=0)
    np.savez(
        job.path / "echo.npz",
        echo=echo,
        power_mw=power,
        time_s=time,
        positions_m=a["rx_m"],
        velocity_m_s=a["velocity_m_s"],
        stft=spec,
        stft_hz=frequency,
        stft_s=centres,
        sinr_db=a["sinr_db"],
    )
    job.check(
        "Synchronized echoes",
        echo.shape == a["rx_mw"].shape and np.isfinite(spec).all() and np.isfinite(echo).all(),
        str(echo.shape),
    )
    notes = [
        "Reciprocal point scatterer. The serving BS illuminates the active receiver. The spectrum shows the monostatic return."
    ]
    if independent:
        notes = ["Independent static sites. No continuous track, Doppler or STFT."]
    elif 2 * np.max(np.abs(a["doppler_hz"])) >= 0.5 / dt:
        notes.append("Doppler may alias. Shorten duration or increase the frame count.")
    if not independent and not np.any(a["velocity_m_s"]):
        notes.append("The target is stationary. Add waypoints for a moving target.")
    return dict(
        metrics=[
            metric("Radar pairs", echo.shape[1]),
            metric("Synchronized frames", len(time)),
            *(
                []
                if independent
                else [
                    metric("STFT windows", len(centres)),
                    metric("Nyquist limit", 0.5 / dt, "Hz"),
                ]
            ),
        ],
        series=[
            line(
                ("Monostatic " if k == j else "Bistatic ") + st["id"],
                "Power (dBm)",
                _db(power[:, k]),
                axis,
                xlabel,
            )
            for k, st in enumerate(scene["stations"])
        ],
        maps=[]
        if independent
        else [
            grid(
                "Echo STFT",
                "Time (s)",
                "Doppler (Hz)",
                "dB",
                centres,
                frequency,
                _db(abs(spec) ** 2),
            )
        ],
        notes=notes,
    )


def observations(text, frames):
    try:
        rows = np.array(
            [[float(v.strip()) for v in row.split(",")] for row in text.splitlines() if row.strip()]
        )
        if (
            rows.ndim != 2
            or rows.shape[1] != 2
            or not 3 <= len(rows) <= frames
            or not np.isfinite(rows).all()
            or (abs(rows[:, 1]) > 500).any()
            or (rows[:, 0] % 1 != 0).any()
            or (rows[:, 0] < 0).any()
            or (rows[:, 0] >= frames).any()
            or (np.diff(rows[:, 0]) <= 0).any()
        ):
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError(
            "Supply at least three increasing frame,dBm rows. 请输入至少三行帧序号递增的观测数据。"
        ) from None
    return rows[:, 0].astype(int), rows[:, 1]


def calibrate(job, params, a):
    ids, measured = observations(params["observations"], len(a["time_s"]))
    power = a["rx_mw"][ids, int(a["serving"])]
    if np.any(power <= 0):
        raise ValueError(
            "No serving signal at one of the specified frames. 部分观测帧没有检出服务站信号。"
        )
    simulated = _db(power)
    split = 2 * len(ids) // 3
    offset = np.mean(measured[:split] - simulated[:split])
    residual = simulated[split:] + offset - measured[split:]
    rmse = np.sqrt(np.mean(residual**2))
    np.savez(
        job.path / "calibration.npz",
        frame=ids,
        input_dbm=measured,
        model_dbm=simulated,
        split=split,
        offset_db=offset,
        test_error_db=residual,
    )
    job.check(
        "Held-out power samples",
        np.isfinite(rmse) and ids[split] > ids[split - 1],
        str(len(residual)),
    )
    return dict(
        metrics=[
            metric("Power offset", offset, "dB"),
            metric("Held-out RMSE", rmse, "dB"),
            metric("Held-out samples", len(residual)),
        ],
        series=[
            line("Observations", "Power (dBm)", measured, a["time_s"][ids]),
            line("Adjusted power", "Power (dBm)", simulated + offset, a["time_s"][ids]),
        ],
        notes=[
            "Constant offset fitted on the first two thirds of supplied rows. Input provenance has not been verified."
        ],
    )


def dataset(job, params, a):
    from .job import digest

    index = params["sample"]
    fields = (
        "time_s",
        "rx_m",
        "velocity_m_s",
        "sinr_db",
        "rx_mw",
        "cfr",
        "cir",
        "tau_s",
        "doppler_hz",
        "valid",
        "kind",
    )
    path = job.path / "samples.npz"
    np.savez(path, **{f: a[f] for f in fields})
    sha = digest(path)
    with np.load(path, allow_pickle=False) as data:
        job.check(
            "Sample archive readback",
            all(np.array_equal(a[f], data[f]) for f in fields) and digest(path) == sha,
            sha,
        )
        h = data["cfr"][index, int(a["serving"])]
        job.write(
            "sample.json",
            dict(
                index=index,
                time_s=float(data["time_s"][index]),
                position_m=data["rx_m"][index].tolist(),
                sinr_db=float(data["sinr_db"][index]),
                sha256=sha,
                fields=list(fields),
            ),
        )
    return dict(
        metrics=[
            metric("Samples", len(a["time_s"])),
            metric("Sample index", index),
            metric("Sample SINR", a["sinr_db"][index], "dB"),
        ],
        series=[
            line(
                "Sample CFR", "Gain (dB)", _db(abs(h) ** 2), a["frequencies_mhz"], "Frequency (MHz)"
            )
        ],
        notes=[],
    )


def reproduce(job, scene, params, a):
    h = _response(scene, a, a["valid"])
    err = np.max(np.abs(h - a["cfr"]))
    job.check(
        "Complex channel replay",
        np.allclose(h, a["cfr"], atol=1e-15, rtol=1e-10),
        f"max error {err:.3g}",
    )
    p = _power(h, a["tx_dbm"])
    j = int(a["serving"])
    noise = 10 ** (float(a["noise_dbm"]) / 10)
    interference = np.delete(p, j, axis=1).sum(-1)
    step = params["delta"]
    offsets = np.array([-step, 0.0, step])
    gain = 10 ** (offsets[:, None] / 10)
    curves = _db(p[:, j] * gain / (noise + interference))
    job.check(
        "SINR replay",
        np.allclose(curves[1], a["sinr_db"], atol=1e-7, rtol=1e-10),
        f"{len(interference)} frames",
    )
    np.savez(job.path / "power-replay.npz", offset_db=offsets, sinr_db=curves, complex_error=err)
    job.write(
        "replay-summary.json",
        dict(
            offset_db=offsets.tolist(),
            median_sinr_db=np.median(curves, axis=1).tolist(),
            max_cfr_error=float(err),
        ),
    )
    return dict(
        metrics=[metric("Maximum CFR error", err), metric("Power budgets", len(offsets))],
        series=[
            line(f"{v:+g} dB", "SINR (dB)", y, a["time_s"])
            for v, y in zip(offsets, curves, strict=True)
        ],
        notes=[
            "A fixed-channel transmit-power sweep. The archived scene stores the exact propagation inputs."
        ],
    )


def run(job, name, scene, params, a, output):
    from .modules import MODULES

    if name in MODULES and MODULES[name].scene_handler:
        from .catalog import workflow

        result = workflow(name).run_scene(job, scene, params, a, output)
    elif name == "city":
        result = city(job, scene, a, output)
    elif name == "ris":
        result = ris(job, scene, params, a)
    elif name in {"uav", "isac"}:
        result = radar(job, scene, params, a)
    elif name == "calibration":
        if params.get("differentiable"):
            from .material_calibration import run as calibrate_material

            result = calibrate_material(job, scene, params, a, output)
        else:
            result = calibrate(job, params, a)
    elif name == "dataset":
        if params.get("multimodal"):
            from .multimodal import generate

            result = generate(job, scene, params, a, output)
        else:
            result = dataset(job, params, a)
    elif name == "reproduce":
        result = reproduce(job, scene, params, a)
    else:
        raise ValueError("Unsupported scene experiment")
    axis, xlabel = a["time_s"], "Time (s)"
    if name in {"isac", "uav"} or (name == "dataset" and params.get("multimodal")):
        _, axis, xlabel = _radar_axis(scene, axis)
    result["series"].append(line("SINR", "SINR (dB)", a["sinr_db"], axis, xlabel))
    if name in {"weather", "isac", "uav"}:
        result["series"].append(
            line(
                scene["serving"], "Power (dBm)", _db(a["rx_mw"][:, int(a["serving"])]), axis, xlabel
            )
        )
    return result
