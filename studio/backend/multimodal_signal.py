"""Frozen-channel IQ experiments on one or two receivers, one probe per scene frame."""

import numpy as np

from . import linked_radio, lte_beam, lte_sites, signal_study
from .job import digest

RATE = 1_920_000
MAX_CHIPS = 64_000_000
PREVIEW = 64


def _budget(params, widths):
    from deeptelecom.signal_channel._io import MAX_SAMPLES

    lengths = [(params["pilot"] + max(8, n + 3)) * (params["samples"] + 1) for n in widths]
    if (
        max(lengths) > MAX_SAMPLES
        or sum(lengths) * (1 if params.get("rxB", "@off") == "@off" else 2) > MAX_CHIPS
    ):
        raise ValueError(
            "IQ exceeds SDK frame limit or 64M chips per capture. "
            "Reduce samples, pilot length or frames. 请减少 IQ 采样数、导频长度或帧数。"
        )


def validate(scene, params):
    tx, rx = lte_sites.synchronized_sites(scene, params)
    sim = scene["simulation"]
    lte_sites.synchronized_tracks(scene, tx, rx, np.linspace(0, sim["duration"], sim["frames"]))
    if params["waveform"] not in {"SDK QPSK", "MATLAB LTE"}:
        raise ValueError("Unsupported waveform.")
    minimum = 1.4 if params["waveform"] == "MATLAB LTE" else 1.92
    if scene["simulation"]["bandwidthMHz"] < minimum:
        raise ValueError(
            f"Set bandwidth to at least {minimum} MHz. 请将带宽设为至少 {minimum} MHz。"
        )
    minimum_width = 25 if params["kernel"] == "sinc" else 1
    _budget(params, [minimum_width] * scene["simulation"]["frames"])


def _filters(sites, params):
    """Common FIR length across all channels, recomputed independently per frame."""
    pilot = params["pilot"]
    kernel = params["kernel"]
    pad = 12 if kernel == "sinc" else 0
    filters = []
    n, nr, nt, rays = sites["cir"].shape
    for i in range(n):
        cir = sites["cir"][i].reshape(-1, rays)
        active = sites["valid"][i].reshape(-1, rays) & (abs(cir) > 0)
        if active.any():
            taps, pad = linked_radio._fir(
                cir, sites["tau_s"][i].reshape(-1, rays), active, RATE, kernel, pilot, sources=nt
            )
        else:
            # Preserve a physical noise-only observation during a full outage.
            taps = np.zeros((nr * nt, 2 * pad + 1), complex)
        if not np.allclose(taps.sum(-1), np.where(active, cir, 0).sum(-1), rtol=1e-8, atol=1e-18):
            raise ValueError(f"Frame {i} violates the fractional-delay DC response.")
        filters.append(taps.reshape(nr, nt, -1))
    _budget(params, [h.shape[-1] for h in filters])
    return filters, pad


def _waveform(job, params, count):
    raw, rate, pair = linked_radio._waveforms(job, params, params["samples"])
    raw, pair = raw[:count], pair[:count]
    rms = np.sqrt(np.mean(abs(raw.astype(complex)) ** 2, axis=1))
    job.check(
        "Synchronized IQ source",
        (params["waveform"] == "MATLAB LTE") == bool(pair)
        and rate == RATE
        and np.iscomplexobj(raw)
        and np.isfinite(raw).all()
        and (rms > 0).all(),
        f"{params['waveform']} · {count} × {params['samples']} · {rate:g} Hz",
    )
    payload = (raw / rms[:, None]).astype(np.complex64)
    if count == 2 and abs(np.vdot(payload[0].astype(complex), payload[1].astype(complex))) >= len(
        payload[0]
    ) * (1 - 1e-7):
        raise ValueError("The two IQ sources are indistinguishable.")
    refs, transform, plans = signal_study._symbols(pair, payload.astype(complex), rate)
    check = np.stack([transform(i, x) for i, x in enumerate(payload.astype(complex))])
    job.check(
        "IQ source symbols",
        refs.shape[1] >= PREVIEW
        and np.allclose(check, refs, rtol=0, atol=1e-6)
        and np.allclose(abs(refs), 1, rtol=0, atol=1e-6),
        f"{refs.shape[1]} QPSK symbols per stream",
    )
    return raw, payload, refs, transform, plans, [p.relative_to(job.path).as_posix() for p in pair]


def _measure(storage, i, method, values, transform):
    """Score [rx,tx,sample] local or [tx,sample] jointly combined estimates."""
    from deeptelecom.receiver import hard_decision

    valid = storage["valid"][i]
    if values.ndim == 2:
        valid = valid.any(axis=0)
    iq = np.where(valid[..., None], values, 0)
    refs = storage["reference_symbols"]
    symbols = np.stack(
        [transform(j % len(refs), v) for j, v in enumerate(iq.reshape(-1, iq.shape[-1]))]
    ).reshape(*valid.shape, -1)
    evm = signal_study._evm(iq.astype(complex), storage["payload"].astype(complex))
    sym = signal_study._evm(symbols, refs)
    wrong = (hard_decision(symbols) != hard_decision(refs)).sum(axis=-1)
    for key, row in (
        ("recovered", iq),
        ("symbols", symbols),
        ("iq_evm", np.where(valid, evm, 0)),
        ("symbol_evm", np.where(valid, sym, 0)),
        ("symbol_errors", np.where(valid, wrong, 0)),
    ):
        storage[f"{method}_{key}"][i] = row
    scores = np.empty(valid.shape, object)
    for k in np.ndindex(valid.shape):
        if valid[k]:
            scores[k] = dict(
                iqEvm=float(evm[k]), symbolEvm=float(sym[k]), symbolErrors=int(wrong[k])
            )
    return scores.tolist()


def _outputs(frames, nr, nt, width, samples, symbols, pilot):
    length = samples + width - 1
    local = (frames, nr, nt)
    storage = dict(
        taps=np.zeros((*local, width), complex),
        estimated_taps_sqrt_mw=np.zeros((*local, width), complex),
        pilot_rx_sqrt_mw=np.zeros((frames, nr, pilot + width - 1), complex),
        contribution_sqrt_mw=np.zeros((*local, length), complex),
        rx_sqrt_mw=np.zeros((frames, nr, length), complex),
        noise_sqrt_mw=np.zeros((frames, nr, length), complex),
    )
    for method in ("spread", "single", "mrc", "lmmse"):
        joint = method in ("mrc", "lmmse")
        if joint and nr == 1:
            continue
        shape = (frames, nt) if joint else local
        for key, tail, dtype in (
            ("recovered", (samples,), complex),
            ("symbols", (symbols,), complex),
            ("iq_evm", (), float),
            ("symbol_evm", (), float),
            ("symbol_errors", (), int),
        ):
            storage[f"{method}_{key}"] = np.empty((*shape, *tail), dtype)
    return storage


def _array_axes(storage, nr):
    """Describe the actual NPZ tensors after the legacy single-RX squeeze."""
    receiver = ["frame", "rx"] if nr == 2 else ["frame"]
    link = [*receiver, "tx"]
    axes = {
        "frame": ["frame"],
        "time_s": ["frame"],
        "noise_seed": ["frame"],
        "tap_count": ["frame"],
        "sample_rate_hz": [],
        "noise_mw": [],
        "scene_rx_m": ["frame", "ENU"],
        "rx_m": [*receiver, "ENU"],
        "velocity_m_s": [*receiver, "ENU"],
        "tx_m": ["tx", "ENU"],
        "tx_index": ["tx"],
        "tx_power_dbm": ["tx"],
        "source_prefix": ["tx", "sample"],
        "payload": ["tx", "sample"],
        "tx_sqrt_mw": ["tx", "sample"],
        "reference_symbols": ["tx", "symbol"],
        "pilot": ["tx", "chip"],
        "tap_delay_s": ["fir"],
        "taps": [*link, "fir"],
        "estimated_taps_sqrt_mw": [*link, "fir"],
        "pilot_rx_sqrt_mw": [*receiver, "pilot_sample"],
        "contribution_sqrt_mw": [*link, "rx_sample"],
        "rx_sqrt_mw": [*receiver, "rx_sample"],
        "noise_sqrt_mw": [*receiver, "rx_sample"],
        "valid": link,
        "cir": [*link, "ray"],
        "tau_s": [*link, "ray"],
        "tap_valid": [*link, "ray"],
    }
    methods = ["spread", "single"] + (["mrc", "lmmse"] if nr == 2 else [])
    for method in methods:
        base = ["frame", "tx"] if method in ("mrc", "lmmse") else link
        axes[method + "_recovered"] = [*base, "sample"]
        axes[method + "_symbols"] = [*base, "symbol"]
        for metric in ("iq_evm", "symbol_evm", "symbol_errors"):
            axes[method + "_" + metric] = base
    if axes.keys() != storage.keys():
        raise ValueError("Incomplete IQ archive axes.")
    lengths = {"rx": nr, "ENU": 3}
    for key, names in axes.items():
        for name, length in zip(names, np.shape(storage[key]), strict=True):
            if lengths.setdefault(name, length) != length:
                raise ValueError(f"Inconsistent IQ axis {name} for {key}.")
    return axes


def _receiver_sites(scene, rx):
    nodes = {r["id"]: r for r in scene["receivers"]}
    result = []
    for name in rx:
        node = nodes.get(name, {})
        result.append(
            dict(
                id=name,
                kind=node.get("kind", "station"),
                sampling=node.get("sampling") or ("track" if node.get("waypoints") else "fixed"),
                source="active" if name == scene["receiver"] else "supplemental",
            )
        )
    return result


def generate(job, scene, params, a, output):
    validate(scene, params)
    tx, rx = lte_sites.synchronized_sites(scene, params)
    _, _, source = linked_radio._shared(job, scene, a)
    indices = [source["stationIds"].index(s) for s in tx]
    sites = lte_sites.synchronized_links(job, scene, tx, rx, a)
    filters, pad = _filters(sites, params)
    raw, payload, refs, transform, plans, files = _waveform(job, params, len(tx))
    powers = a["tx_dbm"][indices]
    noise = float(
        10 ** (float(a["noise_dbm"]) / 10) * RATE / (scene["simulation"]["bandwidthMHz"] * 1e6)
    )
    frames, nr, nt, samples = len(filters), len(rx), len(tx), params["samples"]
    width = max(h.shape[-1] for h in filters)
    storage = _outputs(frames, nr, nt, width, samples, refs.shape[1], params["pilot"])
    storage.update(
        rx_m=sites["rx_m"],
        velocity_m_s=sites["velocity_m_s"],
        cir=sites["cir"],
        tau_s=sites["tau_s"],
        tap_valid=sites["valid"],
        valid=np.array([np.any(abs(h) > 0, axis=-1) for h in filters]),
    )
    local_axes = list(storage)
    storage.update(
        frame=np.arange(frames),
        time_s=a["time_s"],
        scene_rx_m=a["rx_m"],
        tx_m=a["tx_m"][indices],
        tx_index=np.array(indices),
        tx_power_dbm=powers,
        sample_rate_hz=np.float64(RATE),
        noise_mw=np.float64(noise),
        noise_seed=params["seed"] + np.arange(frames),
        source_prefix=raw,
        payload=payload,
        reference_symbols=refs,
        tap_delay_s=(np.arange(width) - pad) / RATE,
        tap_count=np.array([h.shape[-1] for h in filters]),
    )
    channels = 10 if nr == 2 else 6
    previews = np.empty((frames, nr, nt, channels, PREVIEW), dtype="<c8")
    rows = []
    for i, taps in enumerate(filters):
        job.progress(None, "Recovering synchronized IQ", completed=i, total=frames, unit="frames")
        data, layout, diagnostics = linked_radio._recover(
            payload, taps, powers, params["pilot"], np.sqrt(noise), int(storage["noise_seed"][i])
        )
        if not all(
            d["pilot_rank"] == taps[0].size
            and d["payload_rank"] == nt
            and np.isfinite(list(d.values())).all()
            for d in diagnostics
        ):
            raise ValueError(f"Frame {i} has an unidentifiable IQ training design.")
        if i == 0:
            storage.update(pilot=data["pilot"], tx_sqrt_mw=data["tx_sqrt_mw"])
        d = taps.shape[-1]
        storage["taps"][i, ..., :d] = taps
        storage["estimated_taps_sqrt_mw"][i, ..., :d] = data["estimated_taps_sqrt_mw"]
        pilot_end = params["pilot"] + d - 1
        storage["pilot_rx_sqrt_mw"][i, :, :pilot_end] = data["coded_rx_sqrt_mw"][:, :pilot_end]
        for key in ("rx_sqrt_mw", "noise_sqrt_mw", "contribution_sqrt_mw"):
            storage[key][i, ..., : samples + d - 1] = data[key]
        beam = lte_beam.combine(
            data["rx_sqrt_mw"], data["estimated_taps_sqrt_mw"], noise, samples, RATE
        )
        spread = _measure(storage, i, "spread", data["recovered"], transform)
        single = _measure(storage, i, "single", beam["single_recovered"], transform)
        local = [
            dict(valid=storage["valid"][i, r].tolist(), spread=spread[r], single=single[r])
            for r in range(nr)
        ]
        row = dict(
            frame=i,
            timeS=float(a["time_s"][i]),
            guardSamples=layout["guard_samples"],
            positionsM=sites["rx_m"][i].tolist(),
            **local[0],
        )
        methods = ["spread", "single"]
        if nr == 2:
            row["second"] = local[1]
            for method in ("mrc", "lmmse"):
                methods.append(method)
                row[method] = _measure(storage, i, method, beam[method + "_recovered"], transform)
        rows.append(row)
        previews[i, :, :, 0] = payload[:, :PREVIEW]
        previews[i, :, :, 1] = data["rx_sqrt_mw"][:, None, :PREVIEW]
        for q, method in enumerate(methods):
            previews[i, :, :, 2 + q * 2] = storage[method + "_recovered"][i, ..., :PREVIEW]
            previews[i, :, :, 3 + q * 2] = storage[method + "_symbols"][i, ..., :PREVIEW]
        del data, beam

    job.check(
        "IQ mixture and timing",
        np.array_equal(storage["scene_rx_m"], [frame["position"] for frame in output["frames"]])
        and np.allclose(
            storage["contribution_sqrt_mw"].sum(2) + storage["noise_sqrt_mw"],
            storage["rx_sqrt_mw"],
            rtol=1e-12,
            atol=0,
        )
        and np.isfinite(previews).all(),
        f"{frames} frames × {nr} RX × {nt} TX, {int(storage['valid'].sum())} nonzero FIR links",
    )
    if nr == 1:
        # Preserve the original single-receiver capture axes.
        for key in local_axes:
            storage[key] = storage[key][:, 0]
    axes = _array_axes(storage, nr)
    folder = job.path / "multimodal"
    folder.mkdir(exist_ok=True)
    archive = folder / "signal.npz"
    preview = folder / "signal-preview.f32"
    np.savez(archive, **storage)
    previews.tofile(preview)
    with np.load(archive, allow_pickle=False) as saved:
        job.check(
            "IQ snapshot readback",
            all(
                np.isfinite(values).all() and np.array_equal(values, saved[k])
                for k, values in storage.items()
            )
            and np.array_equal(previews.ravel(), np.fromfile(preview, dtype="<c8")),
            digest(archive),
        )
    return dict(
        schema="studio-synchronized-iq-v1",
        files=[
            archive.relative_to(job.path).as_posix(),
            preview.relative_to(job.path).as_posix(),
            *files,
        ],
        previewSha256=digest(preview),
        previewPoints=PREVIEW,
        fsHz=RATE,
        samples=samples,
        symbols=refs.shape[1],
        pilot=params["pilot"],
        pilotSeed=91,
        waveform=params["waveform"],
        plans=plans,
        kernel=params["kernel"],
        interpolationPad=pad,
        tx=tx,
        rx=rx[0],
        receivers=rx,
        receiverSites=_receiver_sites(scene, rx),
        arrayAxes=axes,
        sceneReceiver=scene["receiver"],
        frames=rows,
        model="Independent frozen-channel probes anchored at time_s. Same unit-RMS complex payload every frame. New AWGN with seed + frame. No interpolation or continuous transmission. Unselected TX silent.",
        observations="Unspread mixture and separate spread training observation. Spread uses pilot separation. Single uses per-RX LMMSE. MRC and LMMSE combine both unspread observations using pilot-estimated FIRs. EVM is a ratio. Not measured.",
        positions="scene_rx_m follows the active target. rx_m and velocity_m_s follow receiverSites in listed order. Active links reuse the scene channel. Supplemental links are traced separately. Anchors are independent stationary ENU points. time_s orders these points only. Fixed sites stay at one position.",
        axes="arrayAxes lists every NPZ array. Single-RX arrays omit rx. tx_index indexes scene stations. CIR rays use tap_valid. FIRs use tap_count. Raw observations contain samples + tap_count - 1 values. Only the first pilot + tap_count - 1 coded samples are stored. Right padding is zero.",
        validity="valid marks nonzero FIR per local link. Joint estimates are valid if any receiver has a valid link to that TX. Invalid IQ estimates and metrics use masked zeros in NPZ and null metrics in JSON. Raw captures include thermal noise through outages.",
        previewFormat="Little endian float32 [frame,rx,tx,channels,64,2]. Unit-RMS payload, unspread RX in sqrt(mW), spread IQ, spread symbols, single IQ, single symbols. With two receivers append MRC IQ and symbols, LMMSE IQ and symbols. Last axis I,Q.",
    )
