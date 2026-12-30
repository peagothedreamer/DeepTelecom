"""Read local Bridge assets. Only derived geometry is made available on loopback."""

from __future__ import annotations

import io
import json
import math
import os
import re
import shutil
import tempfile
import zipfile
from collections import defaultdict
from importlib.metadata import distribution
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

from .catalog import import_names, local_settings
from .job import IMPORTS, PROFILE, ROOT, read_json


def _profile_name(profile):
    """An unnamed local Bridge is not necessarily the Zijingang campus."""
    value = profile.get("cityName")
    if not value and profile.get("coordinates"):
        try:
            metadata = read_json(ROOT / profile["coordinates"])
            scene = metadata.get("scene") if isinstance(metadata, dict) else None
            if isinstance(scene, dict) and str(scene.get("id", "")).casefold() == "zijingang":
                return "Zijingang"
        except (ValueError, OSError):
            pass
    if not isinstance(value, str) or not value.strip():
        return "Local Bridge"
    name = value.strip()
    if name.casefold() in {"zijingang", "紫金港"}:
        return "Zijingang"
    if (
        name == "Munich"
        or re.fullmatch(r"[a-f0-9]{16}", name)
        or re.search(r"[/\\:\x00-\x1f]", name)
    ):
        return "Local Bridge"
    return name[:120]


def city_sources():
    custom = local_settings()
    result = ["Munich"]
    if custom.get("city") and (ROOT / custom["city"]).is_file():
        result.insert(0, _profile_name(custom))
    return result + import_names()


def source_xml(source):
    if source == "Munich":
        return Path(distribution("sionna-rt").locate_file("sionna/rt/scenes/munich/munich.xml"))
    if source in import_names():
        return IMPORTS / source / "scene.xml"
    if source not in city_sources():
        raise ValueError("Select a registered city")
    return (ROOT / local_settings()["city"]).resolve(strict=True)


def _clean_name(name):
    path = PurePosixPath(name)
    if (
        not name
        or len(name) > 260
        or path.is_absolute()
        or "\\" in name
        or ":" in name
        or any(
            part in ("..", ".")
            or part.endswith((" ", "."))
            or re.fullmatch(r"(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?", part, re.I)
            for part in path.parts
        )
        or str(path) != name
    ):
        raise ValueError("Use local relative names with forward slashes")
    return path


def import_map(filename: str):
    """Only open a staged local ZIP. Never interpret a caller-supplied path or URL."""
    if (
        not isinstance(filename, str)
        or not re.fullmatch(r"[\w-][\w .()\-]{0,149}\.zip", filename, re.I)
        or _clean_name(filename).name != filename
    ):
        raise ValueError("Specify a single ZIP filename in this project's inbox")
    archive = PROFILE / "inbox" / filename
    if archive.resolve() != archive or not archive.is_file():
        raise ValueError("Stage the ZIP directly in the project's inbox before importing it")
    with archive.open("rb") as stream:
        info = os.fstat(stream.fileno())
        if info.st_nlink != 1 or not 0 < info.st_size <= 150_000_000:
            raise ValueError("Expected a local ZIP without links, up to 150 MB")
        data = stream.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise ValueError("The staged archive changed during import")
    return register_city(data, allow_single=True)


def register_city(raw: bytes, *, allow_single=False):
    from deeptelecom.scenes import inspect_xml

    IMPORTS.mkdir(parents=True, exist_ok=True)
    with (
        zipfile.ZipFile(io.BytesIO(raw)) as archive,
        tempfile.TemporaryDirectory(dir=IMPORTS) as temp,
    ):
        files = [e for e in archive.infolist() if not e.is_dir()]
        if len(files) > 5000 or sum(e.file_size for e in files) > 250_000_000:
            raise ValueError("Scene exceeds the local import limit")
        folder = Path(temp) / "source"
        folder.mkdir()
        names = set()
        for item in files:
            name = _clean_name(item.filename)
            if item.filename.casefold() in names:
                raise ValueError("Duplicate file in scene archive")
            names.add(item.filename.casefold())
            if (
                item.filename not in {"scene.xml", "coordinates.json"}
                and name.suffix.lower() != ".ply"
            ):
                raise ValueError(
                    "ZIP must contain scene.xml, relative PLY meshes and optional coordinates.json"
                )
            if (
                name.suffix == ".xml"
                and item.file_size > 4_000_000
                or name.suffix == ".json"
                and item.file_size > 65536
            ):
                raise ValueError("Scene metadata exceeds the input limit")
            local = folder / name
            local.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as source, local.open("xb") as out:
                shutil.copyfileobj(source, out)
        xml = folder / "scene.xml"
        if not xml.is_file() or b"<!" in re.sub(rb"<!--.*?-->", b"", xml.read_bytes(), flags=re.S):
            raise ValueError("Missing scene.xml, or unsupported XML declaration")
        tree = ET.parse(xml)
        for node in tree.iter("string"):
            if node.get("name") == "filename":
                name = _clean_name(node.get("value", ""))
                if name.suffix.lower() != ".ply" or not (folder / name).is_file():
                    raise ValueError("Missing relative PLY")
        scene = inspect_xml(xml)
        metadata = folder / "coordinates.json"
        if metadata.exists():
            _layout(read_json(metadata), editor=allow_single)
        from hashlib import sha256

        token = sha256(
            scene.digest.encode() + (metadata.read_bytes() if metadata.exists() else b"")
        ).hexdigest()[:16]
        if not (IMPORTS / token).exists():
            folder.rename(IMPORTS / token)
        return dict(source=token, sha256=scene.digest, meshes=len(tree.findall("shape")))


def coordinates(source, override, *, editor=False):
    if source not in city_sources():
        raise ValueError("Select a registered city")
    additional = []
    if override != "Scene defaults":
        values = json.loads(override)
    elif source == "Munich":
        values = {
            "tx_m": [[8.5, 21, 27], [20, 50, 20]],
            "rx_m": [[45, 90, 1.5], [30, 70, 1.5], [50, 90, 1.5]],
        }
    else:
        if source in import_names():
            cfg = IMPORTS / source / "coordinates.json"
        else:
            profile = local_settings()
            cfg = ROOT / profile.get("coordinates", "coordinates.json")
            additional = profile.get("additional_tx_m", [])
        if not cfg.is_file():
            if editor:
                return _layout({}, additional, editor=True)
            raise ValueError(
                'Provide local ENU metres as {"tx_m":[[x,y,z],[x,y,z]],"rx_m":[[x,y,z]]}'
            )
        values = read_json(cfg)
    return _layout(values, additional, editor=editor)


def _layout(values, additional=(), *, editor=False):
    if not isinstance(values, dict) or (
        not editor and (not values.get("tx_m") or not values.get("rx_m"))
    ):
        raise ValueError("Specify nonempty tx_m and rx_m arrays")
    tx, rx = values.get("tx_m", []), values.get("rx_m", [])
    if not isinstance(tx, list) or not isinstance(rx, list):
        raise ValueError("Use tx_m and rx_m lists in local metres")
    if tx and not isinstance(tx[0], list):
        tx = [tx]
    if editor and rx and not isinstance(rx[0], list):
        rx = [rx]
    if not isinstance(additional, (list, tuple)):
        raise ValueError("Use a list for additional base stations")
    tx = [*tx, *additional]
    if editor and (len(tx) > 8 or len(rx) > 64):
        raise ValueError("Use at most 8 base stations and 64 receivers")
    if not editor and not (2 <= len(tx) <= 6 and 1 <= len(rx) <= 64):
        raise ValueError("Choose 2–6 base stations and 1–64 receivers")
    for point in [*tx, *rx]:
        if (
            not isinstance(point, list)
            or len(point) != 3
            or not all(
                type(value) in (int, float) and abs(value) <= 1e6 and math.isfinite(value)
                for value in point
            )
        ):
            raise ValueError("Coordinates must be finite [east,north,up] triples in local metres")
    if len({tuple(point) for point in tx}) != len(tx):
        raise ValueError("Use distinct base station coordinates")
    return tx, rx


def replay_coordinates(source, scene, layout):
    """Freeze the solved station layout and bind it to the original XML and meshes."""
    from deeptelecom.scenes import inspect_xml

    if (
        not isinstance(scene, dict)
        or scene.get("source") != source
        or inspect_xml(source_xml(source)).digest != scene.get("original")
    ):
        raise ValueError("The original city scene has changed. Choose a new experiment.")
    tx, rx = _layout(layout)
    return json.dumps({"tx_m": tx, "rx_m": rx}, separators=(",", ":"), allow_nan=False)


def prepare_mesh(xml: Path, change: str, private: Path):
    """Material overrides are applied only to a private run-local copy."""
    from deeptelecom.scenes import inspect_xml

    original = inspect_xml(xml)
    root = ET.parse(xml)
    mats = {}
    updated = 0
    for mat in root.iter("bsdf"):
        name = mat.find("string[@name='type']")
        if name is not None and name.get("value") == "concrete" and change != "Original":
            name.set("value", change)
            updated += 1
        mats[mat.attrib["id"]] = name.attrib["value"] if name is not None else mat.attrib["id"]
    if change != "Original" and not updated:
        raise ValueError("This asset has no ITU concrete material to replace")
    groups = defaultdict(list)
    for entry in root.findall("shape"):
        ref = entry.find("ref")
        mesh = entry.find("string[@name='filename']")
        if ref is None or mesh is None or ref.get("id") not in mats:
            raise ValueError("Each shape needs a referenced radio material and local mesh")
        filename = _clean_name(mesh.attrib["value"])
        groups[mats[ref.attrib["id"]]].append(xml.parent / filename)
        if updated:
            copy = private / "geometry" / filename
            copy.parent.mkdir(parents=True, exist_ok=True)
            if not copy.exists():
                shutil.copyfile(xml.parent / filename, copy)
    local = original
    if updated:
        newfile = private / "geometry" / "scene.xml"
        root.write(newfile, encoding="utf-8")
        local = inspect_xml(newfile)
        if local.geometry != original.geometry or local.materials == original.materials:
            raise ValueError("Material override failed consistency checks")
    return original, local, groups


def partition_munich_ground(private: Path):
    """Preserve the plane but bound float32 ray errors for the material override solver."""
    import hashlib

    import numpy as np

    from deeptelecom.scenes import inspect_xml

    directory = private / "geometry"
    path = directory / "meshes" / "ground.ply"
    raw = path.read_bytes()
    original = hashlib.sha256(raw).hexdigest()
    # This specific Sionna asset is two +Z triangles with four XYZST vertices, z=0.
    # Reject other revisions. No local/Bridge mesh is eligible for this transformation.
    if original != "93ed6e5e361daaeddd5dd782a6e8d839d949a6b47fd7afc743c6e87ec3df8498":
        raise ValueError("Unrecognized Munich ground mesh. Check the Sionna asset version.")
    header, data = raw.split(b"end_header\n", 1)
    corners = np.frombuffer(data, "<f4", count=20).reshape(4, 5)
    size = 65
    # Shared, representable endpoints avoid cracks. Keep winding and UV orientation.
    low, high = corners[0], corners[2]
    u, v = np.meshgrid(np.linspace(0, 1, size), np.linspace(0, 1, size))
    points = (
        np.asarray(
            [
                low[0] + u * (float(high[0]) - float(low[0])),
                low[1] + v * (float(high[1]) - float(low[1])),
                np.zeros_like(u),
                u,
                1 - v,
            ],
            dtype="<f4",
        )
        .reshape(5, -1)
        .T.copy()
    )
    i = np.arange(size * size).reshape(size, size)[:-1, :-1].ravel()
    faces = np.empty(2 * i.size, dtype=[("n", "u1"), ("tri", "<i4", 3)])
    faces["n"] = 3
    faces["tri"][::2] = np.column_stack([i, i + 1, i + size + 1])
    faces["tri"][1::2] = np.column_stack([i, i + size + 1, i + size])
    header = header.replace(b"vertex 4", f"vertex {len(points)}".encode()).replace(
        b"face 2", f"face {len(faces)}".encode()
    )
    path.write_bytes(header + b"end_header\n" + points.tobytes() + faces.tobytes())
    model = inspect_xml(directory / "scene.xml")
    return model, {
        "sourceSha256": original,
        "solverSha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "faces": [2, len(faces)],
        "bounds_m": [low[:3].tolist(), high[:3].tolist()],
        "reason": "Bound float32 intersection error on the flat ground after ITU material replacement.",
    }


def read_triangles(path: Path):
    """Read the SDK's ASCII or binary Bridge PLY as (xyz, triangle indices)."""
    import numpy as np

    path = Path(path)
    size = path.stat().st_size
    if not 0 < size <= 256_000_000:
        raise ValueError("Invalid PLY size")
    with path.open("rb") as stream:
        lines = []
        while True:
            line = stream.readline(65537)
            if not line or stream.tell() > 65536:
                raise ValueError("Missing or oversized PLY header")
            fields = line.decode("ascii").split()
            if fields == ["end_header"]:
                break
            if fields and fields[0] not in {"comment", "obj_info"}:
                lines.append(fields)
        if (
            len(lines) < 8
            or lines[0] != ["ply"]
            or lines[1]
            not in (
                ["format", "ascii", "1.0"],
                ["format", "binary_little_endian", "1.0"],
            )
        ):
            raise ValueError("Expected ASCII or binary little-endian PLY")
        if (
            lines[2][:2] != ["element", "vertex"]
            or len(lines[2]) != 3
            or lines[-2][:2] != ["element", "face"]
            or len(lines[-2]) != 3
            or len(lines[-1]) != 5
            or lines[-1][:3] != ["property", "list", "uchar"]
            or lines[-1][3] not in ("int", "uint", "int32", "uint32")
            or lines[-1][4] not in ("vertex_indices", "vertex_index")
        ):
            raise ValueError("Expected triangular PLY vertex indices")
        nv, nf = int(lines[2][-1]), int(lines[-2][-1])
        props = lines[3:-2]
        if (
            not (3 <= nv <= size // 6 and 1 <= nf <= size // 8 and 3 <= len(props) <= 64)
            or any(
                len(p) != 3 or p[0] != "property" or p[1] not in ("float", "float32") for p in props
            )
            or [p[2] for p in props[:3]] != ["x", "y", "z"]
        ):
            raise ValueError("Expected float XYZ coordinates and a bounded PLY mesh")
        if lines[1][1] == "ascii":
            vertices = np.loadtxt(stream, dtype="<f4", max_rows=nv, ndmin=2, comments=None)
            faces = np.loadtxt(stream, dtype=float, ndmin=2, comments=None)
            if (
                vertices.shape != (nv, len(props))
                or faces.shape != (nf, 4)
                or not np.all(faces[:, 0] == 3)
                or not np.isfinite(faces).all()
                or not np.all(faces == np.floor(faces))
                or faces[:, 1:].min() < 0
                or faces[:, 1:].max() >= nv
            ):
                raise ValueError("Expected triangular ASCII PLY")
            xyz, indices = vertices[:, :3], faces[:, 1:].astype("<i4")
        else:
            offset = nv * len(props) * 4
            if size - stream.tell() != offset + nf * 13:
                raise ValueError("Unexpected binary mesh size")
            body = stream.read()
            xyz = np.frombuffer(body, "<f4", nv * len(props)).reshape(nv, -1)[:, :3]
            faces = np.frombuffer(body, [("n", "u1"), ("tri", "<i4", 3)], nf, offset)
            if not np.all(faces["n"] == 3):
                raise ValueError("Expected triangular binary PLY")
            indices = faces["tri"]
        if indices.min() < 0 or indices.max() >= nv or not np.isfinite(xyz).all():
            raise ValueError("Invalid triangular indices or positions")
        return xyz, indices


def _join_triangles(meshes, output):
    """Group binary PLYs by material to avoid thousands of HTTP requests in a city."""
    import numpy as np

    verts, faces = [], []
    offset = 0
    face_type = np.dtype([("size", "u1"), ("tri", "<i4", (3,))])
    for mesh in meshes:
        xyz, tri = read_triangles(mesh)
        verts.append(xyz)
        part = np.empty(len(tri), dtype=face_type)
        part["size"] = 3
        part["tri"] = tri + offset
        offset += len(xyz)
        faces.append(part)
    with output.open("wb") as f:
        f.write(
            (
                "ply\nformat binary_little_endian 1.0\n" + f"element vertex {offset}\n"
                "property float x\nproperty float y\nproperty float z\n"
                + f"element face {sum(len(a) for a in faces)}\n"
                + "property list uchar int vertex_indices\nend_header\n"
            ).encode("ascii")
        )
        np.concatenate(verts).tofile(f)
        np.concatenate(faces).tofile(f)


def write_layers(groups, folder: Path, prefix: str):
    """Material-grouped views for either a verified run or a local map preview."""
    from .job import digest

    folder.mkdir(parents=True, exist_ok=True)
    result = []
    for label, files in groups.items():
        i = len(result)
        target = folder / f"{i}.ply"
        if len(files) == 1:
            shutil.copyfile(files[0], target)
        else:
            _join_triangles(files, target)
        result.append(dict(label=label, url=f"{prefix}/{i}", sha256=digest(target)))
    return result


def render_layers(job, groups):
    return write_layers(groups, job.path / "_private" / "view", f"/api/jobs/{job.path.name}/mesh")
