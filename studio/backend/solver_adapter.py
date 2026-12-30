"""Worker-local Sionna acceleration structures for the editable slab mesh only."""

from __future__ import annotations

from collections import OrderedDict

import numpy as np

from deeptelecom import channels
from deeptelecom.reports import physics

# Only the Studio resident worker retains native scenes. Never serialize native
# pointers or transfer them between devices, processes or unrelated geometries.
_SCENES = OrderedDict()


def verify(config, raw):
    """Apply the SDK's original weather, field, geometry and angular checks."""
    data = {
        **raw,
        **channels.response(config, raw),
        "tx_m": np.array([t.position_m for t in config.transmitters]),
        "rx_m": np.array([r.position_m for r in config.receivers]),
        "frequency_hz": np.array(config.radio.frequency_hz),
        "time_s": np.zeros(1),
    }
    physics(config, data)
    return data["cir"][:, 0, :, 0, :]


def solve(config, local, *, resident_key, verified, capture=False):
    """Call the normal SDK solver with an optional, previously verified scene."""
    cache = {} if capture else None
    if resident_key:
        key = (resident_key, config.solver.device, local.digest)
        previous = _SCENES.pop(key, None)
        cache = previous if verified and previous is not None else {}
    trace = {}
    raw = channels.SionnaBackend().solve(config, local, trace=trace, local_acceleration=cache)
    verify(config, raw)
    if capture:
        from .materials_rt import attach

        attach(raw, cache, local, config)
    if resident_key:
        _SCENES[key] = cache
        while len(_SCENES) > 2:
            _SCENES.popitem(last=False)
    return raw, trace.get("acceleration_reused", False)
