from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from deeptelecom.base import Strict
from deeptelecom.experiments.radio.materials import fresnel_te as fresnel_te
from deeptelecom.experiments.radio.materials import roughness as roughness

MaterialId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)]
# Same outward-facing order as solver_geometry.faces. A box bottom shares the
# ground plane and cannot be a second reflecting surface in this scene model.
EXPOSED = ("east", "west", "north", "south", "roof")
DATABASE = {"materials": {}}


class FitRecord(Strict):
    """Metadata from the Studio result. A citation never certifies a measurement."""

    runId: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,96}$")
    targetMode: Literal["anchors", "synthetic"]
    heldoutMaeDb: float = Field(ge=0)
    gradientResolved: bool
    thicknessM: float = Field(gt=0, le=10)


class Point(Strict):
    frequencyGHz: float = Field(ge=0.001, le=1000)
    epsilonR: float = Field(ge=1, le=100)
    conductivitySm: float = Field(ge=0, le=100)
    roughnessMm: float = Field(ge=0, le=1000)
    fit: FitRecord | None = None


class _Description(Strict):
    id: MaterialId
    name: str = Field(min_length=1, max_length=96, pattern=r"\S")
    kind: Literal["manual", "reference", "calibrated"] = "manual"
    ituType: str | None = None
    source: Description
    assumption: Description
    thicknessM: float = Field(gt=0, le=10)


class Effective(_Description):
    epsilonR: float
    conductivitySm: float
    roughnessMm: float
    fit: FitRecord | None = None


class _Curve(_Description):
    points: list[Point] = Field(max_length=128)
    roughnessMm: float | None = Field(default=None, ge=0, le=1000)
    calibrate: bool = False

    @model_validator(mode="after")
    def ordered(self):
        if self.ituType is not None:
            if not DATABASE["materials"]:
                raise ValueError(
                    "No reference table is bundled. Supply material points. 此版本需提供自定义材料参数。"
                )
            if self.kind != "reference" or self.ituType not in DATABASE["materials"] or self.points:
                raise ValueError(
                    "ITU materials require a known reference type and no sampled points."
                )
        elif not self.points or self.roughnessMm is not None:
            raise ValueError("Custom curves require sampled points with per-point roughness.")
        if any(
            a.frequencyGHz >= b.frequencyGHz
            for a, b in zip(self.points, self.points[1:], strict=False)
        ):
            raise ValueError("Material frequencies must be strictly increasing.")
        return self

    def at(self, frequency_ghz: float) -> Effective:
        """Table 3, a constant or a user curve. Never extrapolate a sampled curve."""
        description = self.model_dump(include=set(_Description.model_fields))
        if self.ituType:
            row = DATABASE["materials"][self.ituType]
            if not row["minGHz"] <= frequency_ghz <= row["maxGHz"]:
                raise ValueError(
                    f"{self.ituType}: carrier outside the ITU material frequency range."
                )
            description["source"] = DATABASE["source"]
            return Effective(
                **description,
                epsilonR=row["a"] * frequency_ghz ** row["b"],
                conductivitySm=row["c"] * frequency_ghz ** row["d"],
                roughnessMm=self.roughnessMm or 0.0,
            )
        a = b = self.points[0]
        if self.kind == "calibrated" and len(self.points) == 1 and frequency_ghz != a.frequencyGHz:
            raise ValueError(
                f"{self.id}: calibrated only at {a.frequencyGHz:g} GHz. "
                "Extrapolation to another carrier is not supported."
            )
        ratio = 0.0
        if len(self.points) > 1:
            if not a.frequencyGHz <= frequency_ghz <= self.points[-1].frequencyGHz:
                raise ValueError(
                    f"{self.id}: carrier outside the supplied material frequency range."
                )
            for b in self.points:
                if b.frequencyGHz == frequency_ghz:
                    a = b
                    break
                if b.frequencyGHz > frequency_ghz:
                    ratio = (frequency_ghz - a.frequencyGHz) / (b.frequencyGHz - a.frequencyGHz)
                    break
                a = b
        values = {}
        for k in ("epsilonR", "conductivitySm", "roughnessMm"):
            low = getattr(a, k)
            values[k] = low + (getattr(b, k) - low) * ratio
        return Effective(**description, **values)


class Material(_Curve):
    # Preserve the original table or measured curve. A fit changes a single carrier
    # and must never create a new interpolation interval in that curve.
    baseline: _Curve | None = None

    @model_validator(mode="after")
    def check_fits(self):
        if self.baseline is not None:
            if self.kind != "calibrated" or any(p.fit is None for p in self.points):
                raise ValueError("Each fitted carrier needs a calibration record.")
            if any(p.fit for p in self.baseline.points):
                raise ValueError("A material baseline cannot contain further fits.")
            for point in self.points:
                self.baseline.at(point.frequencyGHz)
        elif any(p.fit for p in self.points):
            raise ValueError("Carrier-specific fits require their original material model.")
        return self

    def at(self, frequency_ghz: float) -> Effective:
        if self.baseline is None:
            return super().at(frequency_ghz)
        sample = next((p for p in self.points if p.frequencyGHz == frequency_ghz), None)
        if sample is None:
            return self.baseline.at(frequency_ghz).model_copy(
                update=dict(id=self.id, name=self.name, thicknessM=self.thicknessM)
            )
        fit = sample.fit
        citation = f"DeepTelecom · {fit.runId} · {fit.targetMode} · {frequency_ghz:g} GHz · {self.baseline.source}"
        return (
            super()
            .at(frequency_ghz)
            .model_copy(
                update=dict(
                    fit=fit,
                    source=citation[:512],
                    assumption=(
                        "Carrier-specific fit. No field validation. " + self.baseline.assumption
                    )[:512],
                )
            )
        )


class Binding(Strict):
    surface: str = Field(min_length=1, max_length=512)
    material: MaterialId


class Materials(Strict):
    library: list[Material] = Field(max_length=128)
    bindings: list[Binding] = Field(max_length=16384)

    @model_validator(mode="after")
    def unique(self):
        known = {m.id for m in self.library}
        if len(known) != len(self.library):
            raise ValueError("Material IDs must be unique.")
        if len({b.surface for b in self.bindings}) != len(self.bindings):
            raise ValueError("A surface may have only one material binding.")
        if not all(b.material in known for b in self.bindings):
            raise ValueError("Unknown surface material.")
        return self


@dataclass(frozen=True)
class Resolved:
    frequencyGHz: float
    values: dict[str, Effective]
    bindings: dict[str, str]
    faces: tuple[str, ...]


def resolve(data) -> Resolved | None:
    """Only assigned materials have a carrier constraint or change the solver."""
    registry = getattr(data, "materials", None)
    if not registry or not registry.bindings:
        return None
    bindings = {b.surface: b.material for b in registry.bindings}
    faces = ()
    if data.map:
        # validate_scene and map_solver.prepare additionally verify the pinned XML.
        if any(not k.startswith("mesh:") or not k[5:].strip() for k in bindings):
            raise ValueError("Registered maps require mesh:<XML shape id> surface bindings.")
    else:
        faces = ("ground", *(f"building:{b.id}:{side}" for b in data.buildings for side in EXPOSED))
        if set(bindings).difference(faces):
            raise ValueError("Unknown or buried building face. Bottoms coincide with ground.")
    frequency = data.simulation.frequencyGHz
    used = set(bindings.values())
    values = {m.id: m.at(frequency) for m in registry.library if m.id in used}
    return Resolved(frequency, values, bindings, faces)
