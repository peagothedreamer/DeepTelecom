"""Shared strict JSON decoding for manifests, projects and dataset contracts."""

import json
import math
from typing import Any


def _pairs(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"duplicate JSON key {k}")
        obj[k] = v
    return obj


def _reject(token):
    raise ValueError(f"invalid JSON number {token}")


def _finite(token):
    number = float(token)
    return number if math.isfinite(number) else _reject(token)


def parse_json(raw: bytes | str) -> Any:
    return json.loads(raw, object_pairs_hook=_pairs, parse_constant=_reject, parse_float=_finite)
