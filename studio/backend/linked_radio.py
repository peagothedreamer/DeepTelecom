"""Waveform and transmit-array experiments on the exact Scene channel archive.

The Scene solver owns geometry, propagation, weather, RIS and physical backend checks.
Only explicitly selected extra signal receivers need a static link solve.
"""

from __future__ import annotations

import numpy as np

from .job import digest


def _shared(job, scene, arrays):
    sim = scene["simulation"]
    sites = scene["stations"]
    selected = next(x for x in scene["receivers"] if x["id"] == scene["receiver"])
    tx = [x["id"] for x in sites]
    serving = tx.index(scene["serving"])
    frequency = sim["frequencyGHz"] * 1e9
    offsets = arrays["frequencies_mhz"] * 1e6 - frequency
    valid = arrays["valid"]
    job.check(
        "Shared station, receiver and carrier axes",
        int(arrays["serving"]) == serving
        and valid.ndim == 3
        and valid.shape == arrays["tau_s"].shape == arrays["cir"].shape
        and valid.shape[:2] == (sim["frames"], len(sites))
        and np.iscomplexobj(arrays["cir"])
        and np.isfinite(arrays["cir"]).all()
        and np.isfinite(arrays["tau_s"]).all()
        and (arrays["tau_s"][valid] >= 0).all()
        and np.array_equal(arrays["tx_m"], [t["position"] for t in sites])
        and np.array_equal(arrays["tx_dbm"], [t["powerDbm"] for t in sites])
        and np.allclose(arrays["rx_m"][0], selected["position"], rtol=0, atol=1e-7)
        and arrays["cfr"].shape == (*valid.shape[:2], len(offsets))
        and abs(offsets[len(offsets) // 2]) < 1e-3,
        f"{len(sites)} TX · {scene['receiver']} · {frequency * 1e-9:g} GHz",
    )
    source = {
        "source": "scene-channel.npz",
        "backend": sim["backend"],
        "device": sim.get("device", "cpu"),
        "map": scene.get("map"),
        "rainRate": sim["rainRate"],
        "stationIds": tx,
        "receiver": selected["id"],
        "serving": scene["serving"],
        "frequencyHz": frequency,
        "physicalValidation": "unvalidated",
    }
    file = job.path / "scene-channel.npz"
    if file.is_file():
        source["sha256"] = digest(file)
    return serving, offsets, source


def _archive(job, name, data):
    file = job.path / f"{name}.npz"
    np.savez(file, **data)
    with np.load(file, allow_pickle=False) as saved:
        verified = set(saved.files) == set(data) and all(
            np.isfinite(value).all() and np.array_equal(saved[k], value)
            for k, value in data.items()
        )
    job.check("Complex array readback", verified, f"{file.name} · {len(data)} arrays")
    return {
        "file": file.name,
        "sha256": digest(file),
        "arrays": {key: list(np.shape(value)) for key, value in data.items()},
    }


def _curve(name, x_label, y_label, x, y):
    return dict(
        label=name,
        xLabel=x_label,
        yLabel=y_label,
        x=np.asarray(x).tolist(),
        y=np.asarray(y).tolist(),
    )


def _fir(gain, tau, active, rate, kernel, pilot, *, sources=2):
    """The carrier phase is already present in Scene CIR. Apply only baseband delays."""
    from deeptelecom.signal_channel.separation import pilot_shape
    from deeptelecom.signal_fields import _kernel

    if kernel not in {"sinc", "linear"}:
        raise ValueError("Choose a sinc or linear fractional delay")
    pad = 12 if kernel == "sinc" else 0
    delays = tau * rate
    end = float(delays[active].max())
    support = int(np.floor(end)) + 2 * pad if pad else int(np.ceil(end))
    pilot_shape(sources, pilot, support)
    taps = np.stack(
        [
            _kernel(delay[mask], g[mask], support, pad)
            for delay, g, mask in zip(delays, gain, active, strict=True)
        ]
    )
    return taps, pad


def _recover(payload, taps, powers, pilot, noise, seed):
    from deeptelecom.signal_channel import (
        build_training_frames,
        orthogonal_pilots,
        separate_and_recover,
    )
    from deeptelecom.signal_fields import _observe

    codes = orthogonal_pilots(len(payload), pilot, seed=91)
    frames, layout = build_training_frames(
        dict(zip(codes, payload, strict=True)), codes, guard_samples=max(8, taps.shape[-1] + 3)
    )
    scale = 10 ** (powers[:, None] / 20)
    tx = payload * scale
    parts, raw_noise, raw_rx = _observe(tx, taps, noise, np.random.SeedSequence([seed, 1]))
    coded_tx = np.stack(list(frames.values())) * scale
    del frames
    _, coded_noise, coded_rx = _observe(coded_tx, taps, noise, seed)
    del _, coded_tx
    # Each station uses only its own received IQ and the known training design.
    estimates = [
        separate_and_recover(row, pilots=codes, layout=layout, max_delay_samples=taps.shape[-1] - 1)
        for row in coded_rx
    ]
    diagnostics = [
        {
            key: float(a[key])
            for key in (
                "pilot_rank",
                "pilot_condition",
                "payload_rank",
                "payload_condition",
                "pilot_fit_relative_residual",
                "mean_block_fit_relative_residual",
            )
        }
        for a in estimates
    ]
    return (
        dict(
            tx_sqrt_mw=tx,
            contribution_sqrt_mw=parts,
            noise_sqrt_mw=raw_noise,
            rx_sqrt_mw=raw_rx,
            pilot=np.stack(list(codes.values())),
            coded_rx_sqrt_mw=coded_rx,
            coded_noise_sqrt_mw=coded_noise,
            estimated_taps_sqrt_mw=np.array(
                [[a["estimated_taps"][k] for k in codes] for a in estimates]
            ),
            recovered=np.stack([a["payloads"] for a in estimates]),
            block_fit_residual=np.stack([a["block_fit_relative_residuals"] for a in estimates]),
        ),
        layout,
        diagnostics,
    )


def _waveforms(job, params, samples):
    seed = params["seed"]
    if params.get("waveform", "MATLAB LTE") == "SDK QPSK":
        from deeptelecom.signal_channel import qpsk_waveform

        job.progress(None, "Generating SDK QPSK waveforms")
        rate = 1.92e6
        raw = np.stack(
            [
                qpsk_waveform(
                    samples,
                    tx_id=f"bs-{i + 1:03d}",
                    samples_per_symbol=1,
                    sample_rate_hz=rate,
                    seed=seed + i,
                ).as_1d()
                for i in range(2)
            ]
        )
        return raw.astype(np.complex64), rate, []
    from scipy.io import loadmat

    from .workflows.signal import _lte

    job.progress(None, "MATLAB LTE Toolbox · generating two A3-2 uplinks")
    pair = _lte(job, seed)
    recordings = [loadmat(p, variable_names=["y", "Fs"]) for p in pair]
    x, y = [record["y"].ravel() for record in recordings]
    rate, other = [float(record["Fs"].item()) for record in recordings]
    job.check(
        "LTE sample clock",
        rate == other == 1.92e6
        and x.size == y.size == round(rate * 0.01)
        and x.size >= samples
        and np.iscomplexobj(x)
        and np.iscomplexobj(y),
        f"{x.size} × 2 at {rate:g} Hz",
    )
    return np.stack([x[:samples], y[:samples]]).astype(np.complex64), rate, pair


def signal(job, scene: dict, params: dict, arrays: dict) -> dict:
    """Freeze the active scene at t=0 and process two signals at the selected sites."""
    from deeptelecom.signal_channel._io import MAX_SAMPLES

    from . import lte_sites, signal_study

    tx, rx = lte_sites.resolve_sites(scene, params)
    samples, pilot = params["samples"], params["pilot"]
    if (samples + 1) * (pilot + 8) > MAX_SAMPLES:
        raise ValueError("Spread frame exceeds the SDK limit. Reduce IQ samples or pilot length.")
    bandwidth = scene["simulation"]["bandwidthMHz"] * 1e6
    if bandwidth < (1.92e6 if params.get("waveform") == "SDK QPSK" else 1.4e6):
        raise ValueError("Increase the scene bandwidth for this waveform.")
    job.progress(None, "Checking shared LTE paths")
    _, offsets, source = _shared(job, scene, arrays)
    frame = arrays["cir"][0]
    fields = np.where(arrays["valid"][0], frame, 0)
    response = np.einsum(
        "tp,tpf->tf", fields, np.exp(-2j * np.pi * arrays["tau_s"][0, ..., None] * offsets)
    )
    job.check(
        "Frame-zero complex transfer",
        np.allclose(response, arrays["cfr"][0], rtol=1e-6, atol=1e-16),
    )
    sites = lte_sites.links(job, scene, params, arrays)
    cir, tau = sites["cir"], sites["tau_s"]
    active = sites["valid"] & (abs(cir) > 0)
    missing = [f"{tx[t]} → {rx[r]}" for r, t in np.argwhere(~active.any(axis=-1))]
    if missing:
        raise ValueError(
            "No path at frame 0. 首帧未检出路径，请调整收发端或传播模型。 " + ", ".join(missing)
        )
    # A common FIR support keeps every RX on exactly the same time axis.
    taps, pad = _fir(
        *(a.reshape(-1, a.shape[-1]) for a in (cir, tau, active)), 1.92e6, params["kernel"], pilot
    )
    taps = taps.reshape(len(rx), len(tx), -1)
    if (samples + 1) * (pilot + max(8, taps.shape[-1] + 3)) > MAX_SAMPLES:
        raise ValueError("Insufficient guard budget. 请减少 IQ 采样数或导频长度。")
    job.check(
        "Fractional-delay DC response",
        np.any(abs(taps) > 0, axis=-1).all()
        and np.allclose(taps.sum(-1), np.where(active, cir, 0).sum(-1), rtol=1e-8, atol=1e-18),
    )
    raw, rate, pair = _waveforms(job, params, samples)
    rms = np.sqrt(np.mean(abs(raw.astype(complex)) ** 2, axis=1))
    job.check(
        "Finite complex source IQ",
        np.iscomplexobj(raw) and np.isfinite(raw).all() and (rms > 0).all(),
    )
    payload = (raw / rms[:, None]).astype(np.complex64)
    rho = abs(np.vdot(payload[0].astype(complex), payload[1].astype(complex))) / samples
    job.check("Distinct finite complex uplinks", rho < 1 - 1e-7, f"|ρ| = {rho:.6g}")
    job.check("Unit RMS payload", np.allclose(np.mean(abs(payload) ** 2, axis=1), 1))
    job.progress(None, "Recovering IQ from shared channel paths")
    noise_mw = float(10 ** (float(arrays["noise_dbm"]) / 10) * rate / bandwidth)
    data, layout, diagnostics = _recover(
        payload, taps, sites["tx_dbm"], pilot, np.sqrt(noise_mw), params["seed"]
    )
    job.check(
        "Identifiable training and payload",
        all(
            row["pilot_rank"] == taps[0].size
            and row["payload_rank"] == 2
            and np.isfinite(list(row.values())).all()
            for row in diagnostics
        ),
    )
    job.check(
        "Received IQ superposition",
        np.allclose(
            data["contribution_sqrt_mw"].sum(1) + data["noise_sqrt_mw"],
            data["rx_sqrt_mw"],
            rtol=1e-12,
            atol=0,
        ),
    )
    error = data["recovered"].astype(complex) - payload
    evm = np.linalg.norm(error, axis=-1) / np.linalg.norm(payload.astype(complex), axis=-1)
    nmse = evm**2
    data.update(
        source_prefix=raw,
        payload=payload,
        taps=taps,
        tap_delay_s=(np.arange(taps.shape[-1]) - pad) / rate,
        tx_power_dbm=sites["tx_dbm"],
        tx_m=sites["tx_m"],
        rx_m=sites["rx_m"],
        frequency_hz=source["frequencyHz"],
        sample_rate_hz=rate,
        cir=cir,
        tau_s=tau,
        active=active,
        evm_rms=evm,
        nmse=nmse,
    )
    # Retain the pre-existing single-receiver NPZ axes for archived notebooks.
    if len(rx) == 1:
        for key in (
            "taps",
            "cir",
            "tau_s",
            "active",
            "evm_rms",
            "nmse",
            "estimated_taps_sqrt_mw",
            "block_fit_residual",
        ):
            data[key] = data[key][0]
    archive = _archive(job, "linked-signal", data)
    with np.load(job.path / archive["file"], allow_pickle=False) as saved:
        job.check(
            "MAT prefix readback" if pair else "SDK IQ readback",
            np.array_equal(saved["source_prefix"], raw),
        )
        ratio = np.linalg.norm(
            saved["recovered"].astype(complex) - saved["payload"], axis=-1
        ) / np.linalg.norm(saved["payload"].astype(complex), axis=-1)
        job.check("EVM and NMSE from IQ", np.allclose(ratio, evm) and np.allclose(ratio**2, nmse))
    bindings = []
    for i, station in enumerate(tx):
        entry = dict(station=station, code=layout["source_ids"][i])
        if pair:
            entry.update(file=pair[i].relative_to(job.path).as_posix(), sha256=digest(pair[i]))
        else:
            entry.update(waveform="SDK QPSK", seed=params["seed"] + i)
        bindings.append(entry)
    job.write(
        "linked-signal.json",
        dict(
            source=source,
            frame=0,
            params=params,
            arrays=archive,
            layout=layout,
            transmitterIds=tx,
            receiverIds=rx,
            interpolationPad=pad,
            noiseMw=noise_mw,
            noiseSeed=params["seed"],
            pilotSeed=91,
            diagnostics=diagnostics[0] if len(rx) == 1 else diagnostics,
            bindings=bindings,
            silentStations=[sid for sid in source["stationIds"] if sid not in tx],
        ),
    )
    job.write(
        "link-errors.json",
        [
            dict(
                index=r * len(tx) + t + 1,
                receiver=rx[r],
                transmitter=tx[t],
                evm_rms=float(evm[r, t]),
                nmse=float(nmse[r, t]),
            )
            for r, t in np.ndindex(evm.shape)
        ],
    )
    study = signal_study.analyze(job, data, pair, tx, rx, noise_mw)
    t = np.arange(512) * 1e6 / rate
    preview = [
        _curve(f"{name} · {label}", "Time (µs)", "Normalized amplitude", t, values[:512])
        for name, vector in [
            (f"{'LTE' if pair else 'QPSK'} · TX 1", payload[0]),
            ("Recovered · RX 1 / TX 1", data["recovered"][0, 0]),
        ]
        for label, values in [("I", vector.real), ("Q", vector.imag)]
    ]
    return dict(
        signal=study,
        metrics=[
            dict(label="IQ rate", value=rate / 1e6, unit="MHz"),
            dict(label="Recovered links", value=evm.size),
            dict(label="Mean EVM", value=float(evm.mean() * 100), unit="%"),
            dict(label="Max NMSE", value=f"{nmse.max():.5g}"),
        ],
        series=preview
        + [
            _curve(
                "Receiver EVM",
                "Resolved link",
                "EVM (%)",
                np.arange(1, evm.size + 1),
                evm.ravel() * 100,
            )
        ],
        notes=[
            "The selected channel is frozen during the coded frame. Doppler evolution is omitted.",
            "MATLAB LTE Toolbox A3-2 prefixes use unit RMS and scene transmit powers. AWGN uses the scene noise density at the IQ sample rate."
            if pair
            else "The SDK generates independent symbol-rate QPSK sequences at 1.92 MS/s.",
        ],
    )


def _directions(arrays, station):
    """Departure to the first interaction, or to the RX for a straight path."""
    mask = arrays["valid"][:, station]
    frame, tap = np.nonzero(mask)
    if not len(frame):
        raise ValueError("No detected serving path for the antenna array.")
    target = arrays["rx_m"][frame].astype(float)
    hits = arrays["vertex_valid"][frame, station, tap]
    bounced = hits.any(axis=1)
    if bounced.any():
        rows = frame[bounced]
        target[bounced] = arrays["vertices_m"][
            rows, station, tap[bounced], hits[bounced].argmax(axis=1)
        ]
    delta = target - arrays["tx_m"][station]
    length = np.linalg.norm(delta, axis=1)
    if not np.isfinite(length).all() or (length <= 0).any():
        raise ValueError("Cannot determine a path departure at zero distance.")
    direction = np.zeros((*mask.shape, 3))
    direction[frame, tap] = delta / length[:, None]
    return direction, length


def antenna(job, scene: dict, params: dict, arrays: dict) -> dict:
    """Apply a power-normalized broadside TX array to every serving path."""
    import deeptelecom as dt
    from deeptelecom.antennas import C, field, ports

    job.progress(None, "Resolving serving-path departure angles")
    s, offsets, source = _shared(job, scene, arrays)
    array = dt.AntennaArray(
        rows=params["rows"],
        columns=params["columns"],
        pattern=params["pattern"],
        horizontal_spacing_lambda=params["spacing"],
        vertical_spacing_lambda=params["spacing"],
    )
    angle = np.deg2rad(params["azimuth"])
    node = dt.Transmitter(
        name="array", position_m=arrays["tx_m"][s].tolist(), orientation_rad=[float(angle), 0, 0]
    )
    wave = C / source["frequencyHz"]
    xyz = ports(array, node, source["frequencyHz"]) - node.position_m
    n = len(xyz)

    def response(u):
        phase = 2 * np.pi / wave * (u @ xyz.T)
        return field(array, node, u) * np.exp(1j * phase).sum(axis=1) / np.sqrt(n)

    def cut(az, el):
        a, e = np.deg2rad(az), np.deg2rad(el)
        u = np.column_stack([np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])
        return 20 * np.log10(np.maximum(np.abs(response(u)), 1e-5))

    az = np.linspace(-180, 180, 721)
    el = np.linspace(-90, 90, 361)
    az_gain = cut(az, np.zeros_like(az))
    el_gain = cut(np.full_like(el, params["azimuth"]), el)
    ref = {"iso": 1, "dipole": 1.5, "hw_dipole": 1.643, "tr38901": 10**0.8}
    peak = 10 * np.log10(n * ref[params["pattern"]])
    job.check(
        "Analytical boresight gain",
        np.isclose(el_gain[len(el) // 2], peak, rtol=0, atol=1e-7)
        and max(az_gain.max(), el_gain.max()) <= peak + 1e-7,
        f"{peak:.4f} dBi",
    )
    directions, lengths = _directions(arrays, s)
    valid = arrays["valid"][:, s]
    cir = np.where(valid, arrays["cir"][:, s], 0)
    tau = arrays["tau_s"][:, s]
    baseline = arrays["cfr"][:, s]
    factors = np.zeros_like(cir, dtype=complex)
    beam = np.zeros_like(baseline, dtype=complex)
    frames = len(beam)
    stage = "Combining shared paths at the transmit array"
    job.progress(None, stage, completed=0, total=frames, unit="frames")
    for i in range(frames):
        mask = valid[i]
        if mask.any():
            factors[i, mask] = response(directions[i, mask])
            paths = cir[i, mask, None] * np.exp(-2j * np.pi * tau[i, mask, None] * offsets)
            direct = paths.sum(axis=0)
            if np.max(abs(direct - baseline[i])) > 1e-6 * abs(cir[i, mask]).sum():
                raise ValueError("Shared CIR and frequency response do not agree.")
            beam[i] = factors[i, mask] @ paths
        elif np.any(baseline[i]):
            raise ValueError("A missing channel has nonzero frequency response.")
        if (i + 1) % 16 == 0 or i + 1 == frames:
            job.progress(None, stage, completed=i + 1, total=frames, unit="frames")
    job.check(
        "Serving path directions and array gain",
        np.allclose(np.linalg.norm(directions[valid], axis=1), 1)
        and np.max(abs(factors) ** 2) <= n * ref[params["pattern"]] + 1e-7,
    )
    power = 10 ** (arrays["tx_dbm"][s] / 10)
    single = power * np.mean(abs(baseline) ** 2, axis=1)
    received = power * np.mean(abs(beam) ** 2, axis=1)
    job.check(
        "Shared isotropic power and array synthesis",
        np.allclose(single, arrays["rx_mw"][:, s], rtol=1e-7, atol=0)
        and np.isfinite(received).all(),
    )
    aperture = wave * params["spacing"] * np.hypot(array.columns - 1, array.rows - 1)
    boundary = 2 * aperture**2 / wave
    archive = _archive(
        job,
        "linked-array",
        dict(
            tx_m=arrays["tx_m"][s],
            rx_m=arrays["rx_m"],
            time_s=arrays["time_s"],
            offset_hz=offsets,
            ports_m=xyz,
            valid=valid,
            cir=cir,
            tau_s=tau,
            departure_unit=directions,
            array_response=factors,
            beam_cir=factors * cir,
            isotropic_cfr=baseline,
            beam_cfr=beam,
            isotropic_mw=single,
            beam_mw=received,
        ),
    )
    job.write(
        "pattern.json",
        dict(
            source=source,
            params=params,
            arrays=archive,
            ports_m=xyz.tolist(),
            aperture_m=float(aperture),
            fraunhofer_m=float(boundary),
            near_paths=int((lengths < boundary).sum()),
            azimuth_deg=az.tolist(),
            gain_dbi=az_gain.tolist(),
            elevation_deg=el.tolist(),
            elevation_dbi=el_gain.tolist(),
        ),
    )
    curves = [
        _curve("Azimuth", "Azimuth (°)", "Gain (dBi)", az, az_gain),
        _curve("Elevation", "Elevation (°)", "Gain (dBi)", el, el_gain),
    ]
    for label, values in [("Single port", single), ("Array", received)]:
        detected = values > 0
        if detected.any():
            curves.append(
                _curve(
                    label,
                    "Time (s)",
                    "Power (dBm)",
                    arrays["time_s"][detected],
                    10 * np.log10(values[detected]),
                )
            )
    mean = float(received.mean())
    return dict(
        metrics=[
            dict(label="TX ports", value=n),
            dict(label="Spacing", value=round(params["spacing"] * wave * 1000, 3), unit="mm"),
            dict(label="Broadside", value=round(float(peak), 3), unit="dBi"),
            dict(
                label="Mean array power",
                value=round(float(10 * np.log10(mean)), 4) if mean else "—",
                unit="dBm",
            ),
        ],
        series=curves,
        notes=[
            f"{scene['serving']} → {scene['receiver']} · {source['backend']} · {len(lengths)} serving path samples.",
            "A scalar, far-field TX array weights the first departure direction of each path at the carrier. The receiver is isotropic. Paths and RIS commands stay fixed.",
            "Pattern cuts use coherent broadside weights with unit total input power. Nulls are clipped at −100 dBi.",
            f"2D²/λ = {boundary:.3f} m. {int((lengths < boundary).sum())} first segments fall inside this estimate. Near-field curvature is omitted.",
        ],
    )
