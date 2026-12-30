from ..job import Job

FIELDS = [
    {
        "key": "profile",
        "label": "Joint preset",
        "zh": "联合仿真预设",
        "default": "persistent_multimodal_joint",
        "options": ["persistent_multimodal_joint", "joint_isac"],
    },
    {
        "key": "bits",
        "label": "RIS phase bits",
        "zh": "RIS 相位量化位数",
        "default": 2,
        "min": 1,
        "max": 4,
        "step": 1,
        "unit": "bit",
    },
    {
        "key": "noise",
        "label": "Noise per subcarrier",
        "zh": "每子载波噪声",
        "default": -100,
        "min": -150,
        "max": -50,
        "step": 1,
        "unit": "dBm",
    },
    {
        "key": "rpm",
        "label": "Rotor speed",
        "zh": "旋翼转速",
        "default": 1500,
        "min": 300,
        "max": 5000,
        "step": 50,
        "unit": "rpm",
    },
    {"key": "radarPanel", "label": "RIS in radar path", "zh": "雷达链路启用 RIS", "default": True},
    {"key": "scatter", "label": "UAV in downlink", "zh": "下行链路加入无人机散射", "default": True},
]


def run(job: Job, params: dict) -> dict:
    import numpy as np

    import deeptelecom as dt
    from deeptelecom.channels import db

    from ..solver_maps import grid, spectrogram

    job.progress(0.04, "Checking the shared channel and radar clock")
    config = dt.joint_preset(params["profile"])
    config.link.ris.bits = params["bits"]
    config.noise_dbm = params["noise"]
    config.uav.rotor_rpm = params["rpm"]
    config.radar_panel = params["radarPanel"]
    config.scatter = params["scatter"]
    config = dt.load_joint(job.write("configuration.json", config.model_dump()))
    if config.rt:
        job.preflight(config)
    else:
        # The native joint API rejects a device override for analytic profiles.
        job.write("preflight.json", dt.preflight(config, execution=True))
        job.log("SDK analytic joint preflight passed")
    job.progress(0.12, "Generating downlink, QPSK grids and multistatic echoes")
    root = job.path / "joint"
    receipt = dt.generate_joint(config, root)
    job.progress(0.61, "Verifying the exported tensors and replaying channel equations")
    data = dt.load_joint_data(root)
    h = data["cfr"]
    echo = data["multistatic_echo"]
    frames = config.motion.frames
    n = config.uav.samples
    stations = len(config.link.transmitters)
    receivers = len(config.link.receivers)
    job.check(
        "CFR and QPSK timing",
        list(h.shape) == receipt["cfr_shape"]
        and h.shape[1:3] == (frames, receivers)
        and h.shape[4] == stations
        and h.shape[-1] == config.link.radio.subcarriers
        and np.array_equal(data["time_s"], data["echo_time_s"][data["frame_sample"]]),
        str(h.shape),
    )
    job.check(
        "Complex downlink decomposition",
        np.allclose(
            h,
            data["direct_cfr"]
            + data["specular_cfr"]
            + data["ris_cfr"]
            + data["scatter_cfr"].sum(axis=2),
            rtol=1e-10,
            atol=1e-15,
        ),
        f"{int(data['specular_count'].sum())} specular paths",
    )
    noise = data["noise_sqrt_mw"]
    reconstructed = np.einsum("abrituf,abtusf->abrisf", h, data["tx_grid_sqrt_mw"]) + noise
    job.check(
        "Received QPSK grid",
        np.allclose(reconstructed, data["rx_grid_sqrt_mw"], rtol=1e-10, atol=1e-15),
        str(reconstructed.shape),
    )
    job.progress(0.88, "Checking monostatic diagonals and cross-station echoes")
    idx = np.arange(stations)
    job.check(
        "Multistatic echo matrix",
        echo.shape == (len(data["carrier_hz"]), stations, stations, n)
        and np.allclose(echo[:, idx, idx], data["echo"], rtol=1e-9, atol=1e-19)
        and bool(np.any(abs(echo[:, 1, 0]) > 0)),
        str(echo.shape),
    )
    delay = data["bistatic_body_tau_s"][0, 0, 1, 0]
    mono = data["body_round_trip_s"][0, 0]
    job.check(
        "Bistatic body delay",
        np.allclose(delay, (mono[1] + mono[0]) / 2, rtol=1e-10, atol=1e-15),
        f"{delay[0] * 1e9:.3f} ns at frame zero",
    )
    if config.rt:
        job.check(
            "Sionna CPU environment",
            bool(receipt["environment"])
            and receipt["runtime"]["device"] == "cpu"
            and data["specular_count"].sum() > 0,
            f"{len(receipt['environment'])} recorded ray solves",
        )
    if config.air_receivers:
        air = next(i for i, r in enumerate(config.link.receivers) if r.name in config.air_receivers)
        job.check(
            "Airborne receiver clock",
            np.allclose(data["rx_m"][:, air], data["uav_m"][0, data["frame_sample"]], atol=1e-9),
            config.link.receivers[air].name,
        )
    power = data["power_dbm"][0]
    band = data["band_gain_db"][0, :, 0, 0] + power
    tx1_rx2 = abs(echo[0, 1, 0]) ** 2 * 10 ** (power / 10)
    t = data["echo_time_s"] * 1000
    tx_name, rx_name = [s.name for s in config.link.transmitters]
    user = config.link.receivers[0].name
    return {
        "maps": [
            grid(
                f"{tx_name} → {user} · Channel gain",
                "Time (ms)",
                "Offset (MHz)",
                "dB",
                data["time_s"] * 1000,
                data["offsets_hz"] * 1e-6,
                db(abs(h[0, :, 0, 0, 0, 0, :].T) ** 2),
            ),
            spectrogram(
                f"{tx_name} · Monostatic STFT",
                data["stft_time_s"][0],
                data["stft_frequency_hz"][0],
                data["stft_db"][0, 0],
            ),
        ],
        "metrics": [
            {"label": "Downlink pairs", "value": h.shape[2] * h.shape[4]},
            {"label": "Radar pairs", "value": echo.shape[1] * echo.shape[2]},
            {"label": "Synchronized frames", "value": len(data["time_s"])},
            {"label": "Bistatic echo", "value": round(float(db(tx1_rx2.mean())), 3), "unit": "dBm"},
        ],
        "series": [
            {
                "label": f"{tx_name} → {user} · Band power",
                "xLabel": "Time (ms)",
                "yLabel": "Power (dBm)",
                "x": (data["time_s"] * 1000).tolist(),
                "y": band.tolist(),
            },
            {
                "label": f"{tx_name} → UAV → {rx_name}",
                "xLabel": "Time (ms)",
                "yLabel": "Echo (dBm)",
                "x": t.reshape(-1, 4).mean(axis=1).tolist(),
                "y": db(tx1_rx2.reshape(-1, 4).mean(axis=1)).tolist(),
            },
            {
                "label": "Bistatic delay",
                "xLabel": "Time (ms)",
                "yLabel": "Delay (ns)",
                "x": t[::4].tolist(),
                "y": (delay[::4] * 1e9).tolist(),
            },
            {
                "label": "Bistatic body Doppler",
                "xLabel": "Time (ms)",
                "yLabel": "Doppler (Hz)",
                "x": t[::4].tolist(),
                "y": data["bistatic_body_doppler_hz"][0, 0, 1, 0, ::4].tolist(),
            },
        ],
        "notes": [
            "Sionna RT adds synthetic ground and wall reflections to the moving downlink."
            if config.rt
            else "The joint_isac preset uses analytic propagation and two UE ports.",
            f"{len(data)} arrays share {frames} downlink frames and {n} radar samples. "
            "The multistatic axes are receiving station, then transmitting station.",
            "Maps show the first port pair and the first station’s monostatic STFT. "
            "Each band keeps the peak-relative maximum across four FFT bins. "
            "Non-finite values are blank.",
            "Echo power is averaged over four samples per plotted point. Simulated rotor "
            "weights and QPSK pilots do not establish field accuracy.",
        ],
    }
