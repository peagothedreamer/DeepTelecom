"""Fresh MATLAB LTE uplinks, a real Sionna channel and verified IQ recovery."""

import json

from ..job import Job, digest, read_json

FIELDS = [
    dict(key="seed", label="Payload seed", zh="载荷种子", default=42, min=0, max=999999),
    dict(
        key="samples",
        label="IQ samples",
        zh="IQ 采样数",
        default=2048,
        options=[1024, 2048, 4096, 8192],
    ),
    dict(
        key="kernel",
        label="Fractional delay",
        zh="分数时延",
        default="sinc",
        options=["sinc", "linear"],
    ),
    dict(key="depth", label="Path depth", zh="反射阶数", default=2, min=1, max=3),
    dict(key="pilot", label="Pilot length", zh="导频长度", default=256, options=[128, 256, 512]),
]


def _lte(job, seed):
    from deeptelecom.experiments.radio.matlab import generate_pair

    return generate_pair(job.path / "lte", seed, command=job.command)


def run(job: Job, params: dict) -> dict:
    import numpy as np
    from scipy.io import loadmat

    import deeptelecom as dt

    job.progress(0.04, "Checking the CPU ray tracing backend")
    # Check the actual pilot, payload and ray budgets before starting MATLAB.
    planned = dt.preset("signal_munich")
    planned.payload_samples = params["samples"]
    planned.pilot_length = params["pilot"]
    planned.kernel = params["kernel"]
    planned.channel.solver.max_depth = params["depth"]
    planned.channel.radio.bandwidth_hz = 1.4e6
    dt.preflight(planned, device="cpu", execution=True)
    job.progress(0.12, "MATLAB LTE Toolbox · generating two A3-2 uplinks")
    pair = _lte(job, params["seed"])
    recordings = [loadmat(file, variable_names=["y", "Fs"]) for file in pair]
    x, y = [r["y"].ravel() for r in recordings]
    fs, other = [float(r["Fs"].item()) for r in recordings]
    job.check(
        "LTE sample clock",
        fs == other and x.size == y.size == round(fs * 0.01),
        f"{len(x)} × 2 at {fs:g} Hz",
    )
    rho = abs(np.vdot(x, y)) / (np.linalg.norm(x) * np.linalg.norm(y))
    job.check(
        "Distinct finite complex uplinks",
        np.iscomplexobj(x) and np.iscomplexobj(y) and np.isfinite(rho) and rho < 1 - 1e-7,
        f"|ρ| = {rho:.6g}",
    )
    planned.channel.radio.sample_rate_hz = fs
    bindings = {tx.name: path for tx, path in zip(planned.channel.transmitters, pair, strict=True)}
    job.preflight(dt.bind_waveforms(planned, bindings))
    job.progress(0.38, "Sionna RT · Munich · propagating and recovering IQ")
    out = job.path / "recovery"
    receipt = job.cli(
        "signal",
        "flow",
        "--scene-profile",
        "munich",
        "--waveform-a",
        pair[0],
        "--waveform-b",
        pair[1],
        "--sample-rate-hz",
        fs,
        "--bandwidth-hz",
        1.4e6,
        "--kernel",
        params["kernel"],
        "--num-samples",
        params["samples"],
        "--pilot-length",
        params["pilot"],
        "--max-depth",
        params["depth"],
        "--device",
        "cpu",
        "--out",
        out,
    )
    job.progress(0.88, "Reopening IQ tensors and matching the signal receipt")
    pin = json.loads(receipt)["signal_sha256"]
    verification = dt.verify_run(out, expected_sha256=pin)
    job.write("verification.json", verification)
    info = read_json(out / "manifest.json")
    job.check(
        "Live CPU ray tracer",
        info["propagation"]["live_sionna_rt"] and verification["runtime"]["device"] == "cpu",
        info["sionna"]["solver_variant"],
    )
    waveforms = verification["waveforms"]
    job.check(
        "Waveform bindings",
        waveforms["independent_mat_files"]
        and all(waveforms[tx]["sha256"] == digest(path) for tx, path in bindings.items()),
        pin,
    )
    arrays = dt.load_data(out, expected_sha256=pin)
    raw = np.stack([x, y])[:, : params["samples"]].astype(np.complex64)
    job.check(
        "MAT prefix readback",
        np.array_equal(raw, arrays["source_prefix"]) and float(arrays["sample_rate_hz"]) == fs,
        str(raw.shape),
    )
    rms = np.sqrt(np.mean(abs(raw.astype(complex)) ** 2, axis=1))
    payload = arrays["payload"].astype(complex)
    job.check(
        "Unit RMS payload",
        np.allclose(payload, raw / rms[:, None], rtol=1e-6, atol=1e-8),
        f"MAT prefix RMS {rms[0]:.6g}, {rms[1]:.6g}",
    )
    job.check(
        "All IQ streams recovered",
        arrays["recovery_available"].all()
        and arrays["recovered"].shape == (2, 2, params["samples"]),
        str(arrays["recovered"].shape),
    )
    job.write("inventory.json", {k: list(v.shape) for k, v in arrays.items()})
    # Recompute each error ratio from complex samples in receiver-major order.
    error = arrays["recovered"].astype(complex) - payload[None]
    nmse = (np.sum(abs(error) ** 2, axis=-1) / np.sum(abs(payload) ** 2, axis=-1)).ravel()
    evm = np.sqrt(nmse)
    links = [(rx, tx) for rx in info["scene"]["receivers"] for tx in info["scene"]["transmitters"]]
    streams = [info["metrics"][rx]["sources"][tx] for rx, tx in links]
    job.check(
        "EVM and NMSE from IQ",
        len(links) == 4
        and np.isfinite(nmse).all()
        and np.allclose(evm, [v["evm_rms"] for v in streams], rtol=1e-8, atol=1e-15)
        and np.allclose(nmse, [v["nmse"] for v in streams], rtol=1e-8, atol=1e-18),
        f"max EVM {max(evm):.5g} across {len(links)} links",
    )
    job.write(
        "link-errors.json",
        [
            {
                "index": i + 1,
                "receiver": rx,
                "transmitter": tx,
                "evm_rms": float(evm[i]),
                "nmse": float(nmse[i]),
            }
            for i, (rx, tx) in enumerate(links)
        ],
    )
    from ..signal_study import analyze

    study = analyze(
        job,
        {**arrays, "evm_rms": evm},
        pair,
        info["scene"]["transmitters"],
        info["scene"]["receivers"],
        planned.noise_std**2,
    )
    preview = []
    for label, values in [
        ("LTE · TX 1", payload[0]),
        ("Recovered · RX 1 / TX 1", arrays["recovered"][0, 0]),
    ]:
        for component, samples in [("I", values.real), ("Q", values.imag)]:
            preview.append(
                dict(
                    label=f"{label} · {component}",
                    xLabel="Time (µs)",
                    yLabel="Normalized amplitude",
                    x=(np.arange(512) * 1e6 / fs).tolist(),
                    y=samples[:512].tolist(),
                )
            )
    return dict(
        signal=study,
        metrics=[
            dict(label="IQ rate", value=fs / 1e6, unit="MHz"),
            dict(label="Recovered links", value=len(streams)),
            dict(label="Mean EVM", value=round(float(np.mean(evm)) * 100, 5), unit="%"),
            dict(label="Max NMSE", value=f"{max(nmse):.5g}"),
        ],
        series=preview
        + [
            dict(
                label="Receiver EVM",
                xLabel="Resolved link",
                yLabel="EVM (%)",
                x=list(range(1, len(evm) + 1)),
                y=(evm * 100).tolist(),
            )
        ],
        notes=[
            "MATLAB LTE A3-2 · Munich · Sionna RT",
            "The selected channel is frozen during the coded frame. Doppler evolution is omitted.",
        ],
    )
