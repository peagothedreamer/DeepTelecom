from __future__ import annotations

from .modules import MODULES, available, project_fields

BROWSER = available(shared=True, browser=True)


def fields(name, *, browser=False):
    descriptors = project_fields(name, _fields(name), shared=True, browser=browser)
    if name == "dataset" and not browser:
        # Same waveforms, pilot recovery and transmitter references as Signal Processing.
        descriptors.append(
            dict(
                key="includeSignal",
                label="Signal processing",
                zh="信号处理",
                default=True,
                when={"multimodal": True},
            )
        )
        for field in fields("signal"):
            key = field["key"]
            if key == "waveform":
                field["default"] = "SDK QPSK"
            if key == "txB":
                field["default"] = "@off"
            if key in {"samples", "pilot"}:
                field["default"] = 256 if key == "samples" else 64
                field["options"] = [field["default"], *field["options"]]
            descriptors.append(dict(field, when={"multimodal": True, "includeSignal": True}))
    return descriptors


def _fields(name):
    if name in MODULES and MODULES[name].scene_handler:
        from .catalog import workflow

        return workflow(name).SCENE_FIELDS
    if name in ("signal", "antenna"):
        from .catalog import fields as reference_fields

        controls = [
            f.copy() for f in reference_fields(name) if f["key"] not in ("frequency", "depth")
        ]
        if name == "signal":
            return [
                dict(
                    key="waveform",
                    label="Waveform",
                    zh="波形",
                    default="MATLAB LTE",
                    options=["MATLAB LTE", "SDK QPSK"],
                ),
                dict(key="txA", label="TX 1", zh="发射站 1", default="@serving", maxLength=83),
                dict(key="txB", label="TX 2", zh="发射站 2", default="@other", maxLength=83),
                dict(key="rxA", label="RX 1", zh="接收端 1", default="@active", maxLength=83),
                dict(key="rxB", label="RX 2", zh="接收端 2", default="@off", maxLength=83),
                *controls,
            ]
        return controls
    if name in ("uav", "isac"):
        return [
            dict(
                key="rcs",
                label="Radar cross section",
                zh="雷达散射截面",
                unit="m²",
                default=1.0,
                min=0.0001,
                max=10000,
                step=0.01,
            )
        ]
    if name == "calibration":
        return [
            dict(
                key="observations",
                label="Frame (0-based), dBm",
                zh="帧序号（从 0 起）, dBm",
                default="",
                maxLength=8192,
            )
        ]
    if name == "dataset":
        return [dict(key="sample", label="Sample index", zh="样本序号", default=0, min=0, max=255)]
    if name == "reproduce":
        return [
            dict(
                key="delta",
                label="Power step",
                zh="功率步长",
                unit="dB",
                default=3.0,
                min=0.1,
                max=20,
                step=0.1,
            )
        ]
    if name == "ris":
        return [
            dict(
                key="codebook",
                label="Global phase candidates",
                zh="全局相位候选数",
                default=8,
                options=[2, 4, 8, 16, 32],
            ),
            dict(
                key="thresholdDbm",
                label="Track threshold",
                zh="轨迹覆盖门限",
                default=-90.0,
                min=-200,
                max=70,
                step=1,
                unit="dBm",
            ),
        ]
    if name not in available(shared=True, browser=False):
        raise ValueError("No shared analysis for this module")
    return []


def catalog(*, browser=False):
    from .catalog import catalog as module_catalog

    return module_catalog(shared=True, browser=browser)


def validate(name, scene, params):
    frames = scene["simulation"]["frames"]
    receiver = next(r for r in scene["receivers"] if r["id"] == scene["receiver"])
    if name == "ris" and not any(panel["enabled"] for panel in scene["panels"]):
        raise ValueError("Enable a RIS in Scene first. 请先在地图上部署并启用 RIS。")
    if name == "uav" and receiver["kind"] != "uav":
        raise ValueError("Choose a UAV receiver. 请先选择无人机作为接收端。")
    if name in ("uav", "isac") and receiver.get("sampling") != "anchors" and frames < 4:
        raise ValueError("At least four frames are required for the spectrum. 时频谱至少需要四帧。")
    if name == "signal":
        from deeptelecom.signal_channel._io import MAX_SAMPLES

        from .lte_sites import resolve_sites

        resolve_sites(scene, params)
        minimum = 1.4 if params["waveform"] == "MATLAB LTE" else 1.92
        if scene["simulation"]["bandwidthMHz"] < minimum:
            raise ValueError(
                f"Set bandwidth to at least {minimum} MHz. 请将带宽设为至少 {minimum} MHz。"
            )
        if (params["samples"] + 1) * (params["pilot"] + 8) > MAX_SAMPLES:
            raise ValueError("Reduce IQ samples or pilot length. 请减少 IQ 采样数或导频长度。")
    if name == "dataset" and params["sample"] >= frames:
        raise ValueError("Sample index outside this track. 样本序号超出当前轨迹。")
    if name == "dataset" and params.get("multimodal"):
        from .multimodal import validate as validate_multimodal

        validate_multimodal(scene, params)
    if name == "calibration":
        if params.get("differentiable"):
            from .material_calibration import validate as validate_calibration

            validate_calibration(scene, params)
        else:
            from .linked_analysis import observations

            observations(params["observations"], frames)


def analyze(job, name, scene, params, output):
    import numpy as np

    from . import linked_analysis
    from .cache import key_digest
    from .job import digest

    job.progress(None, "Reading shared scene channel")
    source = job.path / "scene-channel.npz"
    with np.load(source, allow_pickle=False) as data:
        arrays = dict(data)
    sim = scene["simulation"]
    sites = scene["stations"]
    active = scene["receiver"]
    serving = scene["serving"]
    m = scene.get("map", {})
    context = dict(
        name=scene["name"],
        source=m.get("source", scene["name"]),
        sha256=m.get("sha256"),
        sceneKey=key_digest(scene),
        serving=serving,
        receiver=active,
        channelSha256=digest(source),
        geometrySha256=output["geometrySha256"],
        linkSha256=output["linkSha256"],
        coverageRequested=output["coverageRequested"],
        **({"coverageSha256": output["coverageSha256"]} if "coverage" in output else {}),
    )
    job.write("scene-context.json", {"scene": scene, "context": context})
    job.check(
        "Shared scene binding",
        output.get("map", {}).get("sha256") == m.get("sha256")
        and np.array_equal(arrays["tx_m"], [t["position"] for t in sites])
        and np.array_equal(arrays["tx_dbm"], [t["powerDbm"] for t in sites])
        and sites[int(arrays["serving"])]["id"] == serving
        and np.array_equal(arrays["rx_m"], [f["position"] for f in output["frames"]])
        and arrays["sinr_db"].shape == (sim["frames"],)
        and np.array_equal(arrays["sinr_db"], output["sinrDb"]),
        f"{context['source']} · {serving} → {active} · {sim['frequencyGHz']:g} GHz",
    )
    job.progress(None, "Analyzing shared channel")
    if name in {"signal", "antenna"}:
        from .linked_radio import antenna, signal

        report = (signal if name == "signal" else antenna)(job, scene, params, arrays)
    else:
        report = linked_analysis.run(job, name, scene, params, arrays, output)
    report["context"] = context
    return report
