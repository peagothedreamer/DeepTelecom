"""Host-evaluated ITU fits and persistent identifiers for the three packaged cities.

The ITU coefficients are physical constants from the frequency ranges used by
Sionna RT 2.2.1 (ITU-R P.2040, Table 3). Only the active urban ranges are used.
Evaluation deliberately rounds once to float32 before assignment on both devices.
"""

from __future__ import annotations

import math
from struct import pack, unpack

import numpy as np

from .city_limits import MATERIALS
from .scenes import canonical, digest


def _fits():
    """Packages omit the offline fixture. Verify the installed RT table before use."""
    from importlib.util import find_spec

    if find_spec(__package__ + "._city_reference") is not None:
        from ._city_reference import FITS

        return FITS

    try:
        from sionna.rt.radio_materials.itu import ITU_MATERIALS_PROPERTIES as tables
    except ImportError as exc:
        raise ValueError("City materials require a separate Sionna RT 2.2.1 installation.") from exc
    rows = {}
    for name in ("brick", "concrete", "marble", "metal", "wood"):
        bands = tables.get(name)
        if not bands:
            raise ValueError(f"Missing RT material: {name}")
        band = min(bands)
        rows[name] = (*band, *bands[band])
    if (
        digest(canonical(rows))
        != "e76988edee90a00c117ae3b8aba9c1c7a44aa59a3cf14e8c678baf03c66200a0"
    ):
        raise ValueError("Unexpected RT material coefficients. Check the Sionna RT installation.")
    return rows


def _f32(value):
    return unpack("f", pack("f", value))[0]


def material_reference(city, frequency_hz):
    """Offline audit, including the actual carrier used by the RT backend."""
    carrier = _f32(frequency_hz)
    ghz = carrier / 1e9
    fits = _fits()
    base = {}
    coeff = {}
    for name in sorted(MATERIALS[city]):
        lo, hi, a, b, c, d = fits[name]
        if not lo <= ghz <= hi:
            raise ValueError(f"carrier outside the {name} ITU model")
        coeff[name] = fits[name]
        base[name] = dict(
            relative_permittivity=_f32(a * math.pow(ghz, b)),
            conductivity_s_m=_f32(c * math.pow(ghz, d)),
            scattering_coefficient=0.0,
        )
    return dict(
        schema_id="deeptelecom-itu-city-v1",
        source="Sionna RT 2.2.1 ITU material table",
        method="host-float64-then-float32",
        frequency_hz=carrier,
        coefficients_sha256=digest(canonical(coeff)),
        defaults=base,
    )


def fix_city_materials(scene, city, frequency_hz):
    """Bind one fresh scene at one carrier. Apply custom materials afterwards."""
    from sionna.rt.radio_materials.itu import ITU_MATERIALS_PROPERTIES

    reference = material_reference(city, frequency_hz)
    if float(scene.frequency[0]) != reference["frequency_hz"]:
        raise ValueError("RT carrier changed")
    active = {obj.radio_material.name: obj.radio_material for obj in scene.objects.values()}
    if set(active) != MATERIALS[city]:
        raise ValueError("changed city material inventory")
    fits = _fits()
    for name, mat in active.items():
        lo, hi, *row = fits[name]
        if mat.itu_type != name or ITU_MATERIALS_PROPERTIES[name].get((lo, hi)) != tuple(row):
            raise ValueError("installed ITU model changed")
        values = reference["defaults"][name]
        mat.frequency_update_callback = None
        mat.relative_permittivity = values["relative_permittivity"]
        mat.conductivity = values["conductivity_s_m"]
        if (
            float(mat.relative_permittivity[0]) != values["relative_permittivity"]
            or float(mat.conductivity[0]) != values["conductivity_s_m"]
            or float(mat.scattering_coefficient[0]) != values["scattering_coefficient"]
        ):
            raise ValueError("unchanged Sionna ITU assignments required")
    return reference


def check_reference(city, frequency_hz, reference, *, effective=None, overrides=None):
    """Reconstruct the frozen defaults and every user-specified binary32 value."""
    expected = material_reference(city, frequency_hz)
    if reference != expected:
        raise ValueError("city ITU reference mismatch")
    if effective is None:
        return
    rows = expected["defaults"].copy()
    for name, model in (overrides or {}).items():
        del rows[name]
        rows["user_" + name] = {k: _f32(v) for k, v in model.model_dump().items()}
    if effective != rows:
        raise ValueError("effective material mismatch")


def ground_id(city, objects):
    faces = {
        "munich": "3e16a7c74d5cb36fab41572236909d7cfdd68f2080c7afd08647179676632f09",
        "etoile": "4e2413540dfa6ae57f19ac223fcf1c4d2a0eee0f999ce6abfe71d87c0c91d616",
        "florence": "e299c59a4be27f6fce82f3becd68a02204db12f2b02a3356b0d96e8879d16b22",
    }
    if city in faces:
        for key, row in objects.items():
            if (
                row.get("geometry_sha256") == faces[city]
                and row["faces"] == 2
                and row["material"] == "concrete"
            ):
                return int(key)
    return None


def _mesh_key(mesh):
    # Sionna assigns generated names and numeric IDs in allocation order.
    # Hash world-space triangles with winding intact, insensitive to merge order.
    points = mesh.vertex_positions_buffer().numpy().reshape(-1, 3)
    faces = mesh.faces_buffer().numpy().reshape(-1, 3)
    if len(faces) != mesh.face_count() or not np.isfinite(points).all():
        raise ValueError("invalid loaded city mesh")
    triangles = np.ascontiguousarray(points[faces], dtype="<f4").reshape(-1, 9)
    return digest(np.sort(triangles.view("V36").reshape(-1)).tobytes())


def city_objects(scene):
    """Raw shape identifiers belong to a process. Stable names are local to one asset."""
    entries = {
        str(int(obj.object_id)): dict(
            name=name,
            material=obj.radio_material.name,
            faces=int(obj.mi_mesh.face_count()),
            geometry_sha256=_mesh_key(obj.mi_mesh),
        )
        for name, obj in scene.objects.items()
    }
    if len(entries) != len(scene.objects):
        raise ValueError("duplicate RT object identifier")
    return entries


def check_objects(city, mapping, data):
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("missing city object identity")
    names = set()
    keys = set()
    geometry = any(isinstance(row, dict) and "geometry_sha256" in row for row in mapping.values())
    required = {"name", "material", "faces"} | ({"geometry_sha256"} if geometry else set())
    for raw, row in mapping.items():
        if (
            not raw.isdecimal()
            or str(int(raw)) != raw
            or not 0 <= int(raw) < 2**32 - 1
            or not isinstance(row, dict)
            or set(row) != required
            or not isinstance(row["name"], str)
            or not row["name"]
            or row["name"] in names
            or row["material"] not in MATERIALS[city]
            or type(row["faces"]) is not int
            or row["faces"] < 1
        ):
            raise ValueError("invalid city object identity")
        if geometry:
            key = row["geometry_sha256"]
            if (
                not isinstance(key, str)
                or len(key) != 64
                or any(c not in "0123456789abcdef" for c in key)
                or key in keys
            ):
                raise ValueError("invalid RT geometry identity")
            keys.add(key)
        names.add(row["name"])
    active = (data["interactions"] != 0) & data["valid"][None, ...]
    if any(str(int(i)) not in mapping for i in np.unique(data["objects"][active])):
        raise ValueError("unresolved RT object identifier")
    return object_inventory(mapping)


def _identity(row):
    return row.get("geometry_sha256", row["name"])


def object_inventory(mapping):
    return sorted(
        [
            dict(identity=_identity(r), faces=r["faces"], material=r["material"])
            for r in mapping.values()
        ],
        key=lambda r: r["identity"],
    )


def physical_objects(data, mapping):
    """Comparison-only copy. Preserve raw ray tensors in the original artifact."""
    order = {name: i for i, name in enumerate(sorted(_identity(row) for row in mapping.values()))}
    ids = data["objects"]
    stable = np.full_like(ids, np.iinfo(ids.dtype).max)
    for raw, row in mapping.items():
        stable[ids == int(raw)] = order[_identity(row)]
    return dict(data, objects=stable)
