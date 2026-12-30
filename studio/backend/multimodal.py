"""One scene-channel clock drives RGB, depth, labels, reciprocal echo and ENU pose."""

import math
import sys

import numpy as np

from .job import digest, read_json
from .solver_arrays import KINDS, surface_names

MAX_PIXELS = 30_000_000


def _anchors(scene):
    receiver = next(item for item in scene["receivers"] if item["id"] == scene["receiver"])
    return receiver.get("sampling") == "anchors"


def validate(scene, params):
    """Reject unsupported capture settings before requesting a channel solve."""
    if sys.platform == "emscripten":
        raise ValueError(
            "Synchronized camera export requires local Studio. 请在本地 Studio 生成同步数据。"
        )
    frames = scene["simulation"]["frames"]
    width, views, rcs = params["width"], params["views"], params["rcs"]
    if not 0 <= params["sample"] < frames or (frames < 4 and not _anchors(scene)):
        raise ValueError(
            "Need at least four frames and a valid sample. 至少需要四帧，且样本序号须有效。"
        )
    if (
        type(width) is not int
        or width not in (192, 320)
        or type(views) is not int
        or views not in (2, 3)
    ):
        raise ValueError("Choose two or three cameras, 192 or 320 pixels wide.")
    if type(rcs) not in (int, float) or not math.isfinite(rcs) or not 0.0001 <= rcs <= 10000:
        raise ValueError("Radar cross section must be 0.0001–10000 m².")
    if frames * views * width * (width * 9 // 16) > MAX_PIXELS:
        raise ValueError(
            "Above 30 MP per capture. Reduce image width, views or frames. 请降低图像宽度、视角数或帧数。"
        )
    if params.get("scenarioPackage"):
        from .multimodal_package import preflight

        preflight()
    if params.get("includeSignal"):
        from .multimodal_signal import validate as validate_signal

        validate_signal(scene, params)


def _dbm(mw):
    # The rest of Studio uses a finite floor for charts. No floor is a physical reading.
    return 10 * math.log10(mw) if mw > 0 else None


def _iq(z):
    return [float(z.real), float(z.imag)]


def _samples(a, echo, power):
    carrier = a["cfr"].shape[-1] // 2
    serving = int(a["serving"])
    names = surface_names(a)
    for i, time in enumerate(a["time_s"]):
        links = []
        for j in range(len(a["tx_m"])):
            taps = np.flatnonzero(a["valid"][i, j])
            strongest = taps[np.argsort(-abs(a["cir"][i, j, taps]), kind="stable")[:3]]
            paths = []
            for k in strongest:
                vertices = a["vertices_m"][i, j, k][a["vertex_valid"][i, j, k]]
                paths.append(
                    dict(
                        tap=int(k),
                        kind=KINDS[a["kind"][i, j, k]],
                        viaM=vertices.tolist(),
                        delayNs=float(a["tau_s"][i, j, k] * 1e9),
                        surfaces=[
                            dict(shape=names[shape], primitive=int(primitive))
                            for shape, primitive in zip(
                                a["surface_index"][i, j, k],
                                a["primitive_index"][i, j, k],
                                strict=True,
                            )
                            if shape >= 0
                        ]
                        if names
                        else [],
                    )
                )
            # DeepTelecom VII uses an incoherent path-power sum. The ordinary RX
            # meter instead averages coherent per-subcarrier power over frequency.
            gain = float(np.sum(np.abs(a["cir"][i, j, taps]) ** 2, dtype=np.float64))
            links.append(
                dict(
                    taps=len(taps),
                    paths=paths,
                    powerDbm=_dbm(a["rx_mw"][i, j]),
                    incoherentPathLossDb=-10.0 * math.log10(gain) if gain > 0 else None,
                    hIQ=_iq(a["cfr"][i, j, carrier]),
                    echoIQ=_iq(echo[i, j]),
                    echoDbm=_dbm(power[i, j]),
                )
            )
        yield dict(
            frame=i,
            timeS=float(time),
            positionM=a["rx_m"][i].tolist(),
            velocityMps=a["velocity_m_s"][i].tolist(),
            sinrDb=float(a["sinr_db"][i]) if links[serving]["powerDbm"] is not None else None,
            links=links,
        )


def _capture(job, scene, params, a, output):
    from deeptelecom.channels import C

    from .multimodal_render import SEMANTICS, render

    views = render(job, scene, params, a, output)
    anchors = _anchors(scene)
    job.progress(None, "Verifying synchronized capture")
    with np.load(job.path / "echo.npz", allow_pickle=False) as data:
        echo = data["echo"]
        power = data["power_mw"]
        if anchors:
            job.check(
                "Independent stationary points",
                not np.any(a["velocity_m_s"])
                and not np.any(a["doppler_hz"][a["valid"]])
                and not any(data[key].size for key in ("stft", "stft_hz", "stft_s")),
                "Zero target velocity. Independent points have no motion spectrum.",
            )
        job.check(
            "One scene clock",
            np.array_equal(data["time_s"], a["time_s"])
            and np.array_equal(data["positions_m"], a["rx_m"])
            and np.array_equal(data["velocity_m_s"], a["velocity_m_s"])
            and np.isfinite(power).all()
            and np.isfinite(echo).all(),
            f"{len(a['time_s'])} shared timestamps, ENU positions and velocities",
        )
    context = read_json(job.path / "scene-context.json")["context"]
    filenames = [
        "request.json",
        "scene-context.json",
        "linked-channel.json",
        "scene-channel.npz",
        "samples.npz",
        "sample.json",
        "echo.npz",
    ]
    filenames.extend(view[key] for view in views for key in ("snapshots", "atlas"))
    signal = None
    if params.get("includeSignal"):
        from .multimodal_signal import generate as generate_signal

        signal = generate_signal(job, scene, params, a, output)
        job.check(
            "Signal frame clock",
            len(signal["frames"]) == len(a["time_s"])
            and all(
                row["frame"] == i and row["timeS"] == a["time_s"][i]
                for i, row in enumerate(signal["frames"])
            ),
            f"{len(signal['frames'])} matched waveform snapshots",
        )
        filenames.extend(signal["files"])
    for name in (
        "scene-materials.json",
        "scene-dependencies.json",
        "map-binding.json",
        "lte-sites-map-binding.json",
    ):
        if (job.path / name).is_file():
            filenames.append(name)
    files = {
        name: dict(sha256=digest(job.path / name), bytes=(job.path / name).stat().st_size)
        for name in filenames
    }
    job.check(
        "Camera and channel provenance",
        files["scene-channel.npz"]["sha256"] == context["channelSha256"]
        and context["geometrySha256"] == output["geometrySha256"]
        and context["linkSha256"] == output["linkSha256"],
        context["sceneKey"],
    )
    frequency = scene["simulation"]["frequencyGHz"]
    rows = list(_samples(a, echo, power))
    summary = dict(
        schema="studio-multimodal-v1",
        sampling="anchors" if anchors else "track",
        physicalValidation="unvalidated",
        sceneKey=context["sceneKey"],
        geometrySha256=context["geometrySha256"],
        linkSha256=context["linkSha256"],
        frequencyGHz=frequency,
        receiver=scene["receiver"],
        stations=[s["id"] for s in scene["stations"]],
        txM=a["tx_m"].tolist(),
        serving=int(a["serving"]),
        rcsM2=params["rcs"],
        sample=params["sample"],
        files=files,
        views=views,
        frames=rows,
    )
    if signal is not None:
        summary["signal"] = signal
    if output.get("materials"):
        evidence = output["materials"]
        if "scene-materials.json" not in files:
            raise ValueError("Missing scene material provenance.")
        summary["materials"] = dict(
            model=evidence["model"],
            bindings=len(evidence["bindings"]),
            values=[
                {
                    k: row[k]
                    for k in (
                        "id",
                        "name",
                        "kind",
                        "epsilonR",
                        "conductivitySm",
                        "roughnessMm",
                        "thicknessM",
                    )
                }
                for row in evidence["values"]
            ],
        )
    job.write(
        "multimodal/index.json",
        dict(
            **summary,
            coordinates="World ENU in metres. Relative seconds. Velocity in m/s. Zero-based indices.",
            pathLoss="incoherentPathLossDb = -10*log10(sum(abs(valid CIR taps)**2)). Null at zero gain. Calibration adds offsetDb. powerDbm uses TX power and mean(abs(CFR)**2) over frequency.",
            clock=(
                "Independent stationary ENU anchors for the active receiver. Row i is point i. "
                "Its velocity and path Doppler are zero. Its time_s only orders the points."
                if anchors
                else "The active receiver follows the scene trajectory."
            )
            + " Every modality shares frame i and time_s. Channel, cameras and echo follow "
            "the active receiver. IQ sites have their own positions and sampling modes.",
            layout={
                "root": "Paths are relative to the run root containing scene-context.json.",
                "scene-channel.npz": "cfr[frame,station,frequency], cir[frame,station,tap], valid, tau_s, doppler_hz, vertices_m and vertex_valid. Frequencies in MHz.",
                "samples.npz": "Legacy channel dataset. The active receiver position field is rx_m.",
                "echo.npz": "echo[frame,station], power_mw, time_s, positions_m, velocity_m_s. "
                + (
                    "STFT arrays are empty for independent anchors."
                    if anchors
                    else "STFT uses separate window centres stft_s."
                ),
                "snapshots": "Per-view NPZ. rgb[frame,v,u,channel] uint8 RGB, depth_m[frame,v,u] float32, semantic[frame,v,u] uint8, geometry_depth_m[v,u] float32, target_uv_px[frame,2], target_visible[frame], station_visible[station]. Atlas PNG tiles row-major.",
                **(
                    {
                        "signal": "signal.files[0] is the IQ NPZ. See signal.arrayAxes and signal.receiverSites for the actual receiver order and sampling."
                    }
                    if signal is not None
                    else {}
                ),
            },
            camera=dict(
                model="Orthographic. Fixed ENU pose over the full track. Integer pixel centres, top left (0,0).",
                transform="q = worldToCamera @ (xyz_m - originM). (u,v) = centerPx + pixelsPerM * q[:2]. depth_m = q[2] along forward.",
                semantics=dict(enumerate(SEMANTICS)),
                rendering="Flat shaded solver geometry. geometry_depth_m excludes icons. RGB, semantic and depth_m include BS, enabled RIS and active receiver discs, in that draw order. Illustrative colours, no optical calibration. Paths only in UI.",
                visibility="target_visible and station_visible test projected centres against geometry_depth_m only. Markers cannot occlude other sites. A visible centre may share a pixel with a later marker. This is not radio LOS.",
                background="Zero depth means background in each depth buffer. semantic=0 denotes background in the annotated frame.",
            ),
            radar=dict(
                motionSpectrum=not anchors,
                model="Reciprocal narrowband scalar point target at receiver. No clutter, noise, rotor or independent return tracing.",
                equation="echo[j] = H[serving] * H[j] * sqrt(4*pi*rcsM2) / wavelengthM. power_mw[j] = 10**(tx_dbm[serving]/10) * abs(echo[j])**2.",
                wavelengthM=C / (frequency * 1e9),
                carrierBin=a["cfr"].shape[-1] // 2,
                links="Serving BS illuminates target. Monostatic at serving BS and bistatic at other synchronized receivers. H[j] is the complex centre-frequency downlink, including all solved paths. IQ pairs are [real, imaginary], dimensionless.",
            ),
            validity="valid masks CIR taps. Power and echo in dBm are null at zero power. Serving SINR is null without serving power. Retain zero I/Q and timestamps. Legacy arrays/plots can have finite dB floors.",
            preview="Each links[j] shows at most three strongest CIR taps by magnitude. Full path data in scene-channel.npz.",
        ),
    )
    return summary


def generate(job, scene, params, a, output):
    """Reuse the ordinary dataset and ISAC implementations with the identical array object."""
    from .linked_analysis import dataset, metric, radar

    validate(scene, params)
    result = dataset(job, params, a)
    returns = radar(job, scene, params, a)
    summary = _capture(job, scene, params, a, output)
    if params.get("scenarioPackage"):
        from .multimodal_package import build

        summary["scenarioPackage"] = build(job, scene, params, a, output, summary)
    result["multimodal"] = summary
    result["metrics"] = [
        metric("Synchronized frames", len(summary["frames"])),
        metric("Camera views", len(summary["views"])),
        metric("Radar pairs", len(summary["stations"])),
        metric("Radar cross section", params["rcs"], "m²"),
    ]
    if summary["frames"][params["sample"]]["sinrDb"] is None:
        result["series"] = []
    result["series"].extend(returns["series"])
    result["maps"] = returns["maps"]
    result["notes"] = returns["notes"] + [
        "Simulated geometry and scalar point echoes only. No measured data. Missing power is null in the index. Legacy plots may show a finite dB floor."
    ]
    return result
