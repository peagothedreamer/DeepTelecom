from ..job import Job

FIELDS = [
    {
        "key": "trajectory",
        "label": "Flight path",
        "zh": "飞行轨迹",
        "default": "linear",
        "options": ["linear", "bezier", "waypoint"],
    },
    {
        "key": "speed",
        "label": "Mean eastward speed",
        "zh": "平均向东速度",
        "default": 10.0,
        "min": 1.0,
        "max": 20.0,
        "step": 0.5,
        "unit": "m/s",
    },
    {
        "key": "altitude",
        "label": "Altitude",
        "zh": "高度",
        "default": 50.0,
        "min": 5.0,
        "max": 150.0,
        "step": 1,
        "unit": "m",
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
    {
        "key": "frequency",
        "label": "Carrier",
        "zh": "载频",
        "default": 28.0,
        "min": 1.0,
        "max": 28.0,
        "step": 0.1,
        "unit": "GHz",
    },
    {
        "key": "rain",
        "label": "Rain rate",
        "zh": "降雨强度",
        "default": 25.0,
        "min": 0,
        "max": 200,
        "step": 1,
        "unit": "mm/h",
    },
]


def _trajectory(params, duration):
    from deeptelecom import Trajectory

    kind = params["trajectory"]
    east = params["speed"] * duration
    altitude = params["altitude"]
    points = [[80, 0, altitude], [80 + east, 0, altitude]]
    if kind != "linear":
        points.insert(1, [80 + east / 2, east / 4, altitude])
    if kind == "waypoint":
        return Trajectory(
            kind=kind, points_m=points, times_s=[0, duration / 2, duration], interpolation="smooth"
        )
    return Trajectory(kind=kind, points_m=points)


def run(job: Job, params: dict) -> dict:
    import numpy as np

    import deeptelecom as dt
    from deeptelecom.channels import C, db

    from ..solver_maps import spectrogram

    job.progress(0.06, "Checking flight speed, clearance and Doppler sampling")
    config = dt.preset("uav")
    config.radio.frequency_hz = params["frequency"] * 1e9
    config.weather.rain_rate_mm_h = params["rain"]
    flight = config.uav
    flight.rotor_rpm = params["rpm"]
    flight.window, flight.overlap, flight.nfft = 256, 192, 512
    rate = config.radio.sample_rate_hz
    duration = flight.samples / rate
    flight.trajectory = _trajectory(params, duration)
    config = dt.load_config(job.write("flight.json", config.model_dump()))
    job.preflight(config)
    job.progress(0.2, "Solving the body and rotor fields at two independent stations")
    out = job.path / "echo"
    dt.run(config, out, device="cpu")
    job.progress(0.6, "Verifying the exported trajectory, weather and complex echo")
    d = dt.load_data(out)
    shape = (len(config.transmitters), flight.samples)
    positions = d["trajectory_m"]
    ranges = np.linalg.norm(positions[None] - d["station_m"][:, None, :], axis=2)
    job.check(
        "Geometric round trip",
        np.allclose(d["round_trip_delay_s"][:, :, 0], 2 * ranges / C, rtol=1e-10, atol=1e-15),
        f"{flight.samples} samples per site",
    )
    job.check(
        "Dynamic one-way channel",
        d["one_way"].shape[:2] == shape
        and np.isfinite(d["one_way"]).all()
        and np.ptp(ranges[0]) > 0,
        str(d["one_way"].shape),
    )
    expected = np.sum(d["scatterer_weight"] * d["one_way"] ** 2, axis=-1)
    job.check(
        "Coherent body and rotor echo",
        d["echo"].shape == shape and np.allclose(expected, d["echo"], atol=1e-19, rtol=1e-9),
        str(shape),
    )
    job.progress(0.83, "Reading the two-sided Hann spectrogram")
    windows = 1 + (flight.samples - flight.window) // (flight.window - flight.overlap)
    job.check(
        "Two-sided STFT",
        d["stft"].shape == (shape[0], flight.nfft, windows)
        and np.allclose(d["stft_db"].max(axis=(1, 2)), 0),
        str(d["stft"].shape),
    )
    freq = d["stft_frequency_hz"]
    mean_psd = np.mean(abs(d["stft"][0]) ** 2, axis=1)
    spectrum = db(np.maximum(mean_psd / mean_psd.max(), 1e-30))
    peak = freq[np.argmax(spectrum)]
    times = d["time_s"] * 1e3
    # Plot short block means in linear units before conversion to dBm.
    block_time = times.reshape(-1, 4).mean(axis=1)
    echo_power = d["echo_power_mw"][0].reshape(-1, 4).mean(axis=1)
    body_gain = abs(d["one_way"][0, :, 0]) ** 2
    return {
        "maps": [
            spectrogram(f"{site.name.title()} · STFT", d["stft_time_s"], freq, d["stft_db"][i])
            for i, site in enumerate(config.transmitters)
        ],
        "metrics": [
            {"label": "Radar samples", "value": d["echo"].shape[-1]},
            {"label": "STFT windows", "value": windows},
            {"label": "Peak Doppler", "value": round(float(peak), 2), "unit": "Hz"},
            {"label": "Mean echo", "value": round(float(db(echo_power.mean())), 3), "unit": "dBm"},
        ],
        "series": [
            {
                "label": "Flight path",
                "xLabel": "East (m)",
                "yLabel": "North (m)",
                "x": positions[::4, 0].tolist(),
                "y": positions[::4, 1].tolist(),
            },
            {
                "label": "One-way body channel",
                "xLabel": "Time (ms)",
                "yLabel": "Gain (dB)",
                "x": times[::4].tolist(),
                "y": db(body_gain[::4]).tolist(),
            },
            {
                "label": "Monostatic echo",
                "xLabel": "Time (ms)",
                "yLabel": "Power (dBm)",
                "x": block_time.tolist(),
                "y": db(echo_power).tolist(),
            },
            {
                "label": "Mean STFT power",
                "xLabel": "Doppler (Hz)",
                "yLabel": "Relative power (dB)",
                "x": freq.tolist(),
                "y": spectrum.tolist(),
            },
            {
                "label": "STFT peak by window",
                "xLabel": "Time (ms)",
                "yLabel": "Doppler (Hz)",
                "x": (d["stft_time_s"] * 1e3).tolist(),
                "y": freq[np.argmax(d["stft_db"][0], axis=0)].tolist(),
            },
        ],
        "notes": [
            f"{duration * 1e3:.1f} ms at {rate / 1e3:g} kHz. Line charts use the west station. "
            "The archive contains both stations and the full complex STFT.",
            "Maps show each station’s peak-relative magnitude. Each band keeps the strongest "
            "of four FFT bins at their centre frequency. Non-finite cells are blank.",
            "Echo power is averaged over four samples per plot point. STFT uses a 256-sample "
            "Hann window, a 64-sample hop and a 512-point FFT.",
            "Free-space point scattering with atmospheric attenuation. Uncalibrated rotor "
            "and body weights. No clutter, noise or inter-site reflections.",
        ],
    }
