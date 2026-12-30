from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType


@dataclass(frozen=True)
class Module:
    """The embedded SDK supports a subset of the desktop examples."""

    label: str
    zh: str
    engine: str
    description: str
    info: str
    shared_description: str
    shared_info: str
    example_in_browser: bool = False
    coverage: bool = False
    group: str = "simulation"
    shared_in_browser: bool = True
    scene_handler: bool = False


def _register(entries):
    """Only names in the installed registry may resolve to a Python workflow."""
    registry = {}
    for name, values in entries:
        if (
            not re.fullmatch("[a-z][a-z0-9_]{0,31}", name)
            or name in {"scene", "native"}
            or name in registry
        ):
            raise ValueError(f"Invalid or duplicate module ID: {name}")
        if len(dict(values)) != len(values):
            raise ValueError(f"Duplicate metadata field: {name}")
        spec = Module(**dict(values))
        for key, value in vars(spec).items():
            flag = key in {"example_in_browser", "coverage", "shared_in_browser", "scene_handler"}
            if type(value) is not (bool if flag else str) or not flag and not value.strip():
                raise ValueError(f"Invalid module field: {name}.{key}")
        if spec.group not in {"simulation", "research"}:
            raise ValueError(f"Invalid module group: {name}")
        registry[name] = spec
    return MappingProxyType(registry)


MODULES = _register(
    json.loads(Path(__file__).with_suffix(".json").read_text("utf8"), object_pairs_hook=list)
)
# Keep the existing SDK-facing tuple layout for tools and old callers.
CATALOG = MappingProxyType(
    {key: (m.label, m.zh, m.engine, m.description, m.info) for key, m in MODULES.items()}
)


def requires_coverage(name: str) -> bool:
    return name == "scene" or MODULES[name].coverage


def available(*, shared: bool, browser: bool) -> tuple[str, ...]:
    return tuple(
        name
        for name, spec in MODULES.items()
        if not browser or (spec.shared_in_browser if shared else spec.example_in_browser)
    )


# Shared and standalone forms use these quantities with the same numerical type.
# A step is for the keyboard control. It carries no validation semantics.
_INTEGERS = frozenset(
    "depth bits side threshold rpm noise range seed samples pilot rows columns coverage flights "
    "wall history codebook steps sample views width".split()
)
_REALS = frozenset(
    "frequency power speed altitude rain water temperature spacing azimuth thresholdDbm rcs "
    "snr delta".split()
)


def integer_field(field: dict) -> bool:
    if type(field.get("integer")) is bool:
        return field["integer"]
    key = field["key"]
    if key in _INTEGERS:
        return True
    if key in _REALS:
        return False
    raise ValueError(f"Specify the numeric type for {key} with integer=True or integer=False.")


def study_fields(name: str, controls: list, *, browser: bool) -> list:
    """Extend the existing local experiments. Inactive options never enter a saved request."""
    if browser:
        return controls
    if name == "calibration":
        return [
            dict(
                key="differentiable",
                label="Differentiable materials",
                zh="可微材料校准",
                default=False,
                optional=True,
            ),
            *[dict(field, when={"differentiable": False}) for field in controls],
            dict(
                key="materialId",
                label="Materials",
                zh="待校准材料",
                default="",
                maxLength=1024,
                when={"differentiable": True},
            ),
            dict(
                key="targetMode",
                label="Target path loss",
                zh="目标路径损耗",
                default="synthetic",
                options=["synthetic", "anchors"],
                when={"differentiable": True},
            ),
            dict(
                key="anchors",
                label="Anchor CSV",
                zh="锚点 CSV",
                default="-",
                maxLength=65536,
                when={"differentiable": True, "targetMode": "anchors"},
            ),
            dict(
                key="steps",
                label="Adam steps",
                zh="Adam 迭代步数",
                default=200,
                min=1,
                max=500,
                integer=True,
                when={"differentiable": True},
            ),
        ]
    if name == "dataset":
        return [
            dict(
                key="multimodal",
                label="Synchronized modalities",
                zh="同步生成多模态数据",
                default=False,
                optional=True,
            ),
            *controls,
            dict(
                key="views",
                label="Camera views",
                zh="相机视角数",
                default=2,
                options=[2, 3],
                when={"multimodal": True},
            ),
            dict(
                key="width",
                label="Image width",
                zh="图像宽度",
                unit="px",
                default=192,
                options=[192, 320],
                when={"multimodal": True},
            ),
            dict(
                key="rcs",
                label="Radar cross section",
                zh="雷达散射截面",
                unit="m²",
                default=1.0,
                min=0.0001,
                max=10000,
                step=0.01,
                when={"multimodal": True},
            ),
            dict(
                key="scenarioPackage",
                label="Scenario ZIP · HDF5",
                zh="场景包 · HDF5",
                default=False,
                optional=True,
                when={"multimodal": True},
            ),
        ]
    return controls


def project_fields(name: str, controls: list, *, shared: bool, browser: bool) -> list:
    """A caller can edit the returned fields without mutating other runtime profiles."""
    result = deepcopy(study_fields(name, controls, browser=browser) if shared else controls)
    for field in result:
        if type(field["default"]) in (int, float):
            field["integer"] = integer_field(field)
        if not browser:
            continue
        key = field["key"]
        if shared and name == "signal":
            if key == "waveform":
                field.update(default="SDK QPSK", options=["SDK QPSK"])
            if key in {"samples", "pilot"}:
                limit = 2048 if key == "samples" else 256
                field["options"] = [v for v in field["options"] if v <= limit]
        if not shared and name == "isac" and key == "profile":
            field.update(default="joint_isac", options=["joint_isac"])
    return result


def describe(name: str, *, shared: bool, browser: bool) -> dict:
    spec = MODULES[name]
    engine = spec.engine
    description = spec.shared_description if shared else spec.description
    info = spec.shared_info if shared else spec.info
    if shared and not browser and name == "calibration":
        engine = "Power offset · Differentiable RT"
        description = (
            "Fit a power offset or calibrate permittivity and conductivity on fixed Sionna paths."
        )
        info = "用观测功率拟合偏差，或在固定的 Sionna 路径上校准介电常数与电导率。"
    if shared and not browser and name == "dataset":
        engine = "CIR · RGB · Echo · ENU · IQ"
        description = "Align channels, camera views, echoes, positions and signal recovery on the scene clock."
        info = "在同一场景和帧时钟下同步信道、图像、回波、位置与 IQ 恢复结果。"
    if shared and name == "city":
        engine = "Analytic" if browser else "Analytic · Sionna RT"
    if shared and name == "signal":
        engine = "SDK QPSK · IQ" if browser else "MATLAB LTE · SDK QPSK · IQ"
        if browser:
            description = "Run QPSK in this tab. Two receivers enable joint beamforming. MATLAB LTE requires the local edition."
            info = "浏览器内运行 QPSK，选择两个接收端可联合波束赋形。MATLAB LTE 需在本机版运行。"
    return {
        "id": name,
        "label": spec.label,
        "zh": spec.zh,
        "engine": engine,
        "description": description,
        "info": info,
        "group": spec.group,
        "scope": "scene" if shared else "example",
        "runtime": "browser" if browser else "local",
        "coverage": ("required" if spec.coverage else "optional") if shared else "independent",
        "products": (["channel", "coverage"] if spec.coverage else ["channel"])
        if shared
        else ["report"],
    }
