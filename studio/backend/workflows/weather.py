"""Evaluate weather on freshly traced common geometry, with a weather-off control."""

from ..job import Job
from ..radio import run_link

FIELDS = [
    dict(
        key="frequency",
        label="Carrier",
        zh="载频",
        default=28.0,
        min=1,
        max=100,
        step=0.1,
        unit="GHz",
    ),
    dict(
        key="rain", label="Rain rate", zh="雨强", default=25.0, min=0, max=200, step=1, unit="mm/h"
    ),
    dict(
        key="water",
        label="Liquid water",
        zh="液态含水量",
        default=0.2,
        min=0,
        max=5,
        step=0.1,
        unit="g/m³",
    ),
    dict(
        key="temperature",
        label="Air temperature",
        zh="气温",
        default=15.0,
        min=-35,
        max=50,
        step=1,
        unit="°C",
    ),
    dict(key="gas", label="Gaseous attenuation", zh="气体衰减", default=True),
    dict(
        key="range",
        label="Maximum distance",
        zh="最大距离",
        default=1000,
        min=100,
        max=5000,
        step=50,
        unit="m",
    ),
]


def run(job: Job, params: dict) -> dict:
    import numpy as np

    import deeptelecom as dt

    job.progress(0.08, "Preparing an outdoor line-of-sight range sweep")
    c = dt.load_config("configs/indoor.yaml")
    c.scene = dt.SceneSpec(id="outdoor")
    c.weather = dt.WeatherConfig(enabled=False)
    c.radio.frequency_hz = params["frequency"] * 1e9
    c.radio.subcarriers = 17
    distances = np.linspace(10, params["range"], 51)
    c.receivers = [
        dt.Receiver(name=f"rx{k}", position_m=[float(x), 0, 1.5]) for k, x in enumerate(distances)
    ]
    job.progress(0.18, "Tracing the weather-off reference in Sionna")
    raw = run_link(job, c, "reference")
    c.weather = dt.WeatherConfig(
        enabled=True,
        gas_enabled=params["gas"],
        rain_rate_mm_h=params["rain"],
        liquid_water_density_g_m3=params["water"],
        temperature_k=params["temperature"] + 273.15,
        liquid_water_temperature_k=params["temperature"] + 273.15,
        polarization_tilt_deg=90,
        elevation_mode="auto",
    )
    job.progress(0.68, "Applying atmospheric losses to the verified paths")
    weather = run_link(job, c, "weather", rays=job.path / "reference")
    job.check(
        "Identical paths",
        all(np.array_equal(raw[k], weather[k]) for k in ["valid", "tau_s", "a_raw"]),
        "Reference and weather branches",
    )
    selected = weather["valid"]
    dry = raw["power_dbm"][:, 0]
    wet = weather["power_dbm"][:, 0]
    delta = dry - wet
    job.check(
        "Weather loss matches received power",
        int(selected.sum()) == len(distances)
        and np.allclose(delta, weather["weather_loss_db"][selected], atol=1e-5)
        and np.all(delta >= -1e-8),
        f"{len(distances)} links, {delta[-1]:.5f} dB at {distances[-1]:g} m",
    )
    job.check(
        "Free-space reference",
        np.allclose(
            dry,
            c.radio.power_dbm
            + 20 * np.log10(299792458 / (4 * np.pi * c.radio.frequency_hz * distances)),
            atol=0.01,
            rtol=0,
        ),
        "Friis · 0.01 dB tolerance",
    )
    job.progress(0.93, "Reading received powers in dBm")

    def series(label, vec, unit="Power (dBm)"):
        return dict(
            label=label, xLabel="Range (m)", yLabel=unit, x=distances.tolist(), y=vec.tolist()
        )

    return dict(
        metrics=[
            dict(label="Reference", value=round(float(dry[-1]), 3), unit="dBm"),
            dict(label="With weather", value=round(float(wet[-1]), 3), unit="dBm"),
            dict(label="Excess loss", value=round(float(delta[-1]), 4), unit="dB"),
            dict(label="Range", value=params["range"], unit="m"),
        ],
        series=[
            series("Reference", dry),
            series("With weather", wet),
            series("Excess loss", delta, "Loss (dB)"),
        ],
        notes=[
            "Uniform exposure along each line of sight. The reference disables all weather terms.",
            f"The farthest receiver defines the summary. Gaseous attenuation is "
            f"{'enabled' if params['gas'] else 'disabled'}. The SDK ITU models use "
            f"{params['rain']:g} mm/h rain and {params['water']:g} g/m³ liquid water.",
        ],
    )


SCENE_FIELDS = []


def run_scene(job, scene, params, a, output):
    """Use the rain rate already present in the shared scene."""
    import numpy as np

    import deeptelecom as dt
    from deeptelecom.weather import loss_db

    from ..linked_analysis import line, metric

    sim = scene["simulation"]
    rate = sim["rainRate"]
    model = dt.WeatherConfig(
        enabled=rate > 0,
        rain_rate_mm_h=rate,
        gas_enabled=False,
        fog_enabled=False,
        elevation_mode="auto",
        polarization_tilt_deg=90,
    )
    # The lumped RIS tap lacks per-element lengths. Never treat its midpoint as a full aperture.
    ok = a["valid"] & (a["kind"] != 4)
    losses = np.zeros_like(a["tau_s"])
    for i, j, k in zip(*np.nonzero(ok), strict=True):
        vertices = a["vertices_m"][i, j, k][a["vertex_valid"][i, j, k]]
        v = np.diff(np.vstack([a["tx_m"][j], vertices, a["rx_m"][i]]), axis=0)
        elevation = np.rad2deg(np.arctan2(v[:, 2], np.hypot(v[:, 0], v[:, 1])))
        if rate:
            losses[i, j, k] = np.sum(
                loss_db(model, sim["frequencyGHz"] * 1e9, np.linalg.norm(v, axis=1), elevation)
            )
    job.check(
        "Segment rain loss",
        np.all(np.isfinite(losses)) and np.all(losses >= 0),
        f"{int(ok.sum())} paths",
    )
    np.savez(job.path / "rain.npz", loss_db=losses, valid=ok, rx_mw=a["rx_mw"], time_s=a["time_s"])
    j = int(a["serving"])
    strongest = np.where(ok[:, j], abs(a["cir"][:, j]), -1).argmax(-1)
    curve = losses[np.arange(len(strongest)), j, strongest]
    detected = ok[:, j].any(-1)
    return dict(
        metrics=[
            metric("Rain rate", rate, "mm/h"),
            metric("Analyzed paths", ok.sum()),
            metric("Peak attenuation", losses.max(), "dB"),
        ],
        series=[line("Excess loss", "Attenuation (dB)", curve[detected], a["time_s"][detected])]
        if detected.any()
        else [],
        notes=[
            "Per-segment rain attenuation on the strongest non-RIS path. Total power includes all enabled paths."
        ],
    )
