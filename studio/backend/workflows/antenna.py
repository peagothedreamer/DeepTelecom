from ..job import Job
from ..radio import run_link

FIELDS = [
    dict(
        key="frequency",
        label="Carrier",
        zh="载频",
        default=3.5,
        min=1,
        max=100,
        step=0.1,
        unit="GHz",
    ),
    dict(key="rows", label="Rows", zh="行数", default=4, min=1, max=16),
    dict(key="columns", label="Columns", zh="列数", default=8, min=1, max=16),
    dict(
        key="spacing",
        label="Spacing",
        zh="阵元间距",
        default=0.5,
        min=0.05,
        max=2,
        step=0.05,
        unit="λ",
    ),
    dict(
        key="pattern",
        label="Element pattern",
        zh="单元方向图",
        default="tr38901",
        options=["tr38901", "iso", "dipole", "hw_dipole"],
    ),
    dict(
        key="azimuth",
        label="Array bearing",
        zh="阵列朝向",
        default=15.0,
        min=-180,
        max=180,
        step=1,
        unit="°",
    ),
]


def run(job: Job, params: dict) -> dict:
    import numpy as np

    import deeptelecom as dt
    from deeptelecom.antennas import C, field, ports

    job.progress(0.12, "Configuring array ports, polarization and bearing")
    c = dt.load_config("configs/indoor.yaml")
    c.radio.frequency_hz = params["frequency"] * 1e9
    c.antenna = dt.AntennaArray(
        rows=params["rows"],
        columns=params["columns"],
        pattern=params["pattern"],
        horizontal_spacing_lambda=params["spacing"],
        vertical_spacing_lambda=params["spacing"],
    )
    c.rx_antenna = dt.AntennaArray()
    tx = c.transmitters[0]
    tx.orientation_rad = [float(np.deg2rad(params["azimuth"])), 0, 0]
    job.progress(0.24, "Solving the native synthetic-array MIMO channel")
    data = run_link(job, c, "array")
    h = data["cfr"]
    n = params["rows"] * params["columns"]
    job.check(
        "Port and frequency axes",
        h.shape == (1, 1, 1, n, c.radio.subcarriers)
        and np.isfinite(h).all()
        and np.linalg.norm(h) > 0,
        str(h.shape),
    )
    job.progress(0.82, "Evaluating element field and normalized broadside weights")
    xyz = ports(c.antenna, tx, c.radio.frequency_hz) - tx.position_m
    wave = C / c.radio.frequency_hz
    az = np.linspace(-180, 180, 721)

    def cut(bearing, tilt):
        a, e = np.deg2rad(bearing), np.deg2rad(tilt)
        direction = np.column_stack((np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)))
        element = field(c.antenna, tx, direction)
        fields = np.exp(2j * np.pi * (direction @ xyz.T) / wave)
        coherent = element * np.abs(fields.sum(axis=1)) / np.sqrt(n)
        return 20 * np.log10(np.maximum(coherent, 1e-5))

    gain = cut(az, np.zeros_like(az))
    el = np.linspace(-90, 90, 361)
    elevation = cut(np.full_like(el, params["azimuth"]), el)
    # Equal-phase excitation and unit total input power give N times the element power.
    element_gain = {"iso": 1.0, "dipole": 1.5, "hw_dipole": 1.643, "tr38901": 10**0.8}
    expected = 10 * np.log10(n * element_gain[params["pattern"]])
    boresight = float(elevation[len(el) // 2])
    job.check(
        "Analytical boresight gain",
        np.isclose(boresight, expected, atol=1e-8, rtol=0)
        and max(elevation.max(), gain.max()) <= expected + 1e-8,
        f"Expected {expected:.4f}, solved {boresight:.4f} dBi at constant input power",
    )
    ports_cfr = h[0, 0, 0, :, c.radio.subcarriers // 2]
    center = np.abs(ports_cfr)
    ref = C / (4 * np.pi * c.radio.frequency_hz * 10) * float(field(c.antenna, tx, [1, 0, 0]))
    job.check(
        "Sionna element field / analytical LOS",
        np.allclose(center, ref, rtol=0.002, atol=1e-9),
        f"Predicted |h| {ref:.6g}, solved {center.mean():.6g}",
    )
    # A common carrier phase cancels from the magnitude of the normalized array sum.
    los_coherence = abs(np.mean(ports_cfr)) / np.mean(center)
    predicted = abs(np.mean(np.exp(2j * np.pi * xyz[:, 0] / wave)))
    job.check(
        "Coherent LOS port sum",
        np.isclose(los_coherence, predicted, atol=1e-4, rtol=0.002),
        f"Expected {predicted:.6g}, solved {los_coherence:.6g}",
    )
    aperture = wave * params["spacing"] * np.hypot(params["columns"] - 1, params["rows"] - 1)
    boundary = float(2 * aperture**2 / wave)
    job.write(
        "pattern.json",
        dict(
            ports_m=xyz.tolist(),
            azimuth_deg=az.tolist(),
            gain_dbi=gain.tolist(),
            aperture_m=float(aperture),
            fraunhofer_m=boundary,
            elevation_deg=el.tolist(),
            elevation_dbi=elevation.tolist(),
        ),
    )
    return dict(
        metrics=[
            dict(label="TX ports", value=n),
            dict(label="Spacing", value=round(params["spacing"] * wave * 1000, 3), unit="mm"),
            dict(label="Broadside", value=round(boresight, 3), unit="dBi"),
            dict(label="Port gain", value=round(float(data["path_gain_db"][0, 0]), 3), unit="dB"),
        ],
        series=[
            dict(
                label="Azimuth",
                xLabel="Azimuth (°)",
                yLabel="Gain (dBi)",
                x=az.tolist(),
                y=gain.tolist(),
            ),
            dict(
                label="Elevation",
                xLabel="Elevation (°)",
                yLabel="Gain (dBi)",
                x=el.tolist(),
                y=elevation.tolist(),
            ),
        ],
        notes=[
            "Sionna uses a synthetic plane-wave array with one isotropic receiver at 10 m.",
            f"The 2D²/λ distance is {boundary:.3f} m for a {aperture:.3f} m aperture. "
            + (
                "The receiver is inside this estimate. Near-field curvature is omitted."
                if boundary > 10
                else "The receiver lies at or beyond this estimate."
            ),
            "Pattern cuts use coherent broadside weights with unit total input power. Nulls are clipped at −100 dBi.",
        ],
    )
