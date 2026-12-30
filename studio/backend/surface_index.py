"""Local, optional object names for merged PLY files. Physical bindings use face ranges."""

from __future__ import annotations

import math

from .cache import key_digest
from .job import ROOT, put_json, read_json

INDEX = ROOT / "outputs" / "studio" / "surface-index"


def save_index(asset_sha, blend_sha, parts):
    payload = {"map": asset_sha, "blend": blend_sha, "parts": parts}
    INDEX.mkdir(parents=True, exist_ok=True)
    put_json(INDEX / (asset_sha + ".json"), {"data": payload, "sha256": key_digest(payload)})


def named_surfaces(asset_sha, meshes):
    """Layer ordinals may change with the global material, source triangle ordinals may not."""
    path = INDEX / (asset_sha + ".json")
    if not path.exists():
        return meshes
    receipt = read_json(path)
    data = receipt.get("data") if isinstance(receipt, dict) else None
    if (
        not isinstance(data, dict)
        or data.get("map") != asset_sha
        or receipt.get("sha256") != key_digest(data)
        or not isinstance(data.get("parts"), list)
    ):
        raise ValueError("Object index failed verification. Rebuild the local surface index.")
    sources = {row["surface"].removeprefix("mesh:"): row for row in meshes}
    offsets = dict.fromkeys(sources, 0)
    result = []
    for part in data["parts"]:
        if not isinstance(part, dict) or not all(
            isinstance(part.get(k), str) for k in ("shape", "object", "collection", "slot")
        ):
            raise ValueError("Invalid object slot in surface index.")
        sid, first, count = part["shape"], part.get("start"), part.get("count")
        if (
            sid not in sources
            or type(first) is not int
            or type(count) is not int
            or first != offsets[sid]
            or count < 1
            or first + count > sources[sid]["faceCount"]
        ):
            raise ValueError("Object index has a gap or overlap")
        bounds = part.get("bounds")
        if (
            not isinstance(bounds, list)
            or len(bounds) != 2
            or not all(
                isinstance(row, list)
                and len(row) == 3
                and all(type(x) in (int, float) and math.isfinite(x) for x in row)
                for row in bounds
            )
            or any(lo > hi for lo, hi in zip(*bounds, strict=True))
        ):
            raise ValueError("Invalid bounds in surface index.")
        offsets[sid] += count
        src = sources[sid]
        result.append(
            {
                **src,
                "surface": f"mesh:part:{first}:{count}:{sid}",
                "parent": src["surface"],
                "name": part["object"],
                "collection": part["collection"],
                "slot": part["slot"],
                "bounds": part["bounds"],
                "firstFace": src["firstFace"] + first,
                "faceCount": count,
            }
        )
    if any(offsets[sid] != mesh["faceCount"] for sid, mesh in sources.items()):
        raise ValueError("Object index is incomplete")
    return result
