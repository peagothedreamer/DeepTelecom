"""Physical RIS aperture shared by interactive and array-valued link simulations."""

import numpy as np

import deeptelecom as dt

from .. import ris
from ..channels import C
from ..ris_response import quantize
from . import geometry as geom


def panel_paths(c, panel, bounds, rx, velocity, serving, rays, *, cache=None, focus_rx=None):
    """SDK element fields with common phase commands for all cochannel stations."""
    fc = c.radio.frequency_hz
    angle = np.deg2rad(panel.yaw)
    centre = np.array(panel.position)
    normal = np.array([np.cos(angle), np.sin(angle), 0.0])
    aperture = dt.RISPanel(
        position_m=panel.position,
        normal=normal.tolist(),
        spacing_m=C / (2 * (fc + c.radio.bandwidth_hz / 2)),
        rows=panel.rows,
        columns=panel.columns,
        bits=panel.bits,
        cut_half_span_m=0,
    )
    tx = np.array([t.position_m for t in c.transmitters])

    def eligible(positions):
        front = (positions - centre) @ normal >= C / fc
        if hasattr(bounds, "visible"):
            return np.flatnonzero(front & bounds.visible(centre, positions))
        return np.flatnonzero(front & (geom.crossings(bounds, centre, positions) == 0))

    def lookup(name, meta, fn):
        return cache(name, meta, fn) if cache else fn()

    base = {
        "geometry": bounds.layers.geometry if cache else None,
        "fc": fc,
        "centre": panel.position,
        "normal": normal.tolist(),
        "tx": tx.tolist(),
        "rx": rx.tolist(),
    }
    visibility = lookup(
        "ris_visibility",
        base,
        lambda: {"tx": eligible(tx), "rx": eligible(rx)},
    )
    s, i = visibility["tx"], visibility["rx"]
    if not len(s) or not len(i):
        return False
    # One scalar aperture and one quantized focus per frame, sampled at the
    # carrier. The centre delay represents its unresolved cluster in the CFR.
    link = c.model_copy(
        update={
            "transmitters": [c.transmitters[k] for k in s],
            "receivers": [dt.Receiver(name=f"r{k}", position_m=rx[k].tolist()) for k in i],
            "solver": dt.SolverConfig(backend="ris", device="cpu"),
            "ris": aperture,
            "outputs": ["ris"],
        }
    )
    # The SDK scalar aperture checks against z=0. Express all participants
    # in the same ground-relative coordinates for that check only.
    if hasattr(bounds, "relative_link"):
        dt.preflight(bounds.relative_link(link), execution=True)
    else:
        dt.preflight(link, execution=True)

    # Commands and phase resolution do not enter the two propagation legs.
    # Re-evaluate SDK attenuation when weather changes, before rounding complex fields.
    def legs():
        cells = ris.cells(aperture)[0]
        freq = np.array([fc])
        _, _, br = ris._legs(link, link.antenna, link.transmitters[0], tx[s], cells, freq)
        d2, _, ru = ris._legs(link, link.rx_array, link.receivers[0], rx[i], cells, freq)
        return {"cells": cells, "br": br, "ru": ru, "d2": d2}

    cascade = lookup(
        "ris",
        {
            **base,
            "aperture": aperture.model_dump(mode="json", exclude={"bits"}),
            "weather": link.weather.model_dump(mode="json"),
            "antenna": link.antenna.model_dump(mode="json"),
            "rxArray": link.rx_array.model_dump(mode="json"),
        },
        legs,
    )
    cells, br, ru, d2 = (cascade[k] for k in ("cells", "br", "ru", "d2"))
    incoming = np.linalg.norm(tx[serving] - cells, axis=1)
    target = rx[i] if focus_rx is None else focus_rx[i]
    reference = np.linalg.norm(target - tx[serving], axis=1)
    focus_distance = (
        d2 if focus_rx is None else np.linalg.norm(target[:, None, :] - cells[None, :, :], axis=2)
    )
    focus = 2 * np.pi * fc / C * (incoming + focus_distance - reference[:, None])
    phase = quantize(focus + np.deg2rad(panel.phaseDeg), aperture.bits)
    weights = ru[:, 0] * np.exp(1j * phase)
    response = np.einsum("in,sn->is", weights, br[:, 0])
    shift = geom.doppler(fc, rx[i] - centre, velocity[i])
    delay = (
        np.linalg.norm(rx[i] - centre, axis=1)[:, None] + np.linalg.norm(tx[s] - centre, axis=1)
    ) / C
    for row, frame in enumerate(i):
        for col, station in enumerate(s):
            rays[frame][station].append(
                geom.Ray("ris", [panel.position], delay[row, col], response[row, col], shift[row])
            )
    return serving in s
