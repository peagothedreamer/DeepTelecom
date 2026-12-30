"""Synchronous first-frame LTE sites on the already validated Studio Scene.

The replay keeps its original serving station, moving receiver and channel archive.
Only additional static recipients need propagation. One RIS command per panel is
derived from the original serving-to-active focus at t=0, even for a silent BS.
"""

from __future__ import annotations

from contextlib import contextmanager, nullcontext

import numpy as np

import deeptelecom as dt
from deeptelecom import ris
from deeptelecom.channels import C
from deeptelecom.ris_response import quantize

from . import map_solver, solver, solver_rt
from . import solver_geometry as geom
from .solver_arrays import pack_rays
from .solver_cache import Layers


def resolve_sites(scene: dict, params: dict) -> tuple[list[str], list[str]]:
    """Resolve choices in IQ axis order. Prefix literal IDs with 'id:' to escape tokens."""
    stations = {s["id"]: s["position"] for s in scene["stations"]}
    positions = {**stations, **{r["id"]: r["position"] for r in scene["receivers"]}}
    if len(stations) < 2:
        raise ValueError("LTE requires at least two base stations. LTE 至少需要两个基站。")

    def choice(key, default, tokens):
        value = params.get(key, default)
        if not isinstance(value, str) or not value:
            raise ValueError(f"Invalid LTE site selection: {key}. 站点选择无效。")
        if value in tokens:
            return tokens[value]
        if value.startswith("@"):
            raise ValueError(f"Unknown LTE site selector: {key}. 未知站点选择。")
        return value.removeprefix("id:")

    tx_a = choice("txA", "@serving", {"@serving": scene["serving"]})
    other = next(s for s in stations if s != tx_a)
    tx_b = choice("txB", "@other", {"@other": other, "@serving": scene["serving"]})
    tx = [tx_a, tx_b]
    if tx_a == tx_b or not all(s in stations for s in tx):
        raise ValueError("Choose two distinct LTE base stations. 请选择两个不同的发射基站。")
    active = {"@active": scene["receiver"]}
    rx_a = choice("rxA", "@active", active)
    rx_b = choice("rxB", "@off", {**active, "@off": None})
    rx = [rx_a] if rx_b is None else [rx_a, rx_b]
    if rx_a == rx_b or not all(s in positions and s not in tx for s in rx):
        raise ValueError(
            "Select distinct UE, UAV or non-transmitting BS receivers. "
            "接收站须为不同的 UE、UAV 或未发射的基站。"
        )
    wavelength = C / (scene["simulation"]["frequencyGHz"] * 1e9)
    for t in tx:
        for r in rx:
            if np.linalg.norm(np.subtract(positions[t], positions[r])) < wavelength:
                raise ValueError(
                    f"{t} and {r} must be at least one wavelength apart. "
                    "发射站与接收站间距须至少为一个波长。"
                )
    return tx, rx


class _MapJob:
    """Reuse the real job's cancellation, verified cache and RT worker identity.

    map_solver.prepare writes its index metadata through job.write. A static
    receiver can extend the index beyond the original trajectory's envelope.
    """

    def __init__(self, job):
        self.job = job

    def __getattr__(self, name):
        return getattr(self.job, name)

    def write(self, filename, data):
        from .job import read_json

        name = "lte-sites-" + filename
        existing = self.job.path / name
        if existing.exists():
            if read_json(existing) != data:
                raise ValueError("Static LTE map binding changed within the same job.")
            return existing
        return self.job.write(name, data)


@contextmanager
def _geometry(job, data, rx):
    if data.map:
        # The map index bounds include active waypoints, but not dormant UEs.
        # Supply only the queried positions for this broad phase. No trajectory
        # is sampled and the original Scene and its coverage plane stay intact.
        active = next(r for r in data.receivers if r.id == data.receiver)
        envelope = active.model_copy(update={"waypoints": rx.tolist()})
        geometry = data.model_copy(update={"receivers": [envelope]})
        layers = Layers(_MapJob(job) if job is not None else None, False, geometry)
        with map_solver.prepare(geometry, layers) as bounds:
            yield bounds
    else:
        bounds = geom.indexed_boxes(data.buildings, Layers(job, False, data))
        with solver_rt.prepare(bounds) if data.simulation.backend == "sionna" else nullcontext():
            yield bounds


def _fixed_panel(config, panel, bounds, rx, rays, reference_tx, reference_rx):
    """Scene scalar aperture with a single phase vector for every selected pair."""
    fc = config.radio.frequency_hz
    angle = np.deg2rad(panel.yaw)
    normal = np.array([np.cos(angle), np.sin(angle), 0.0])
    centre = np.asarray(panel.position)
    tx = np.asarray([t.position_m for t in config.transmitters])

    def visible(points):
        front = (points - centre) @ normal >= C / fc
        clear = (
            bounds.visible(centre, points)
            if hasattr(bounds, "visible")
            else geom.crossings(bounds, centre, points) == 0
        )
        return np.flatnonzero(front & clear)

    sources, recipients = visible(tx), visible(rx)
    if not len(sources) or not len(recipients):
        return
    aperture = dt.RISPanel(
        position_m=panel.position,
        normal=normal.tolist(),
        spacing_m=C / (2 * (fc + config.radio.bandwidth_hz / 2)),
        rows=panel.rows,
        columns=panel.columns,
        bits=panel.bits,
        cut_half_span_m=0,
    )
    # Match solver._panel's phase reference and rounding order exactly. Keep
    # the reference independent of which LTE sites are selected or visible.
    cells = ris.cells(aperture)[0]
    incoming = np.linalg.norm(reference_tx - cells, axis=1)
    outgoing = np.linalg.norm(reference_rx - cells, axis=1)
    direct = np.linalg.norm((reference_rx - reference_tx)[None], axis=1)
    focus = 2 * np.pi * fc / C * (incoming + outgoing - direct)
    phase = quantize(focus + np.deg2rad(panel.phaseDeg), aperture.bits)
    fixed = aperture.model_copy(
        update={"mode": "fixed", "phase_rad": phase.reshape(panel.rows, panel.columns).tolist()}
    )
    link = config.model_copy(
        update={
            "transmitters": [config.transmitters[k] for k in sources],
            "receivers": [config.receivers[k] for k in recipients],
            "solver": dt.SolverConfig(backend="ris", device="cpu"),
            "ris": fixed,
            "outputs": ["ris"],
        }
    )
    relative = bounds.relative_link(link) if hasattr(bounds, "relative_link") else link
    dt.preflight(relative, execution=True)
    carrier = np.array([fc])
    _, _, br = ris._legs(link, link.antenna, link.transmitters[0], tx[sources], cells, carrier)
    _, _, ru = ris._legs(link, link.rx_array, link.receivers[0], rx[recipients], cells, carrier)
    response = np.einsum("in,sn->is", ru[:, 0] * np.exp(1j * phase), br[:, 0])
    delay = (
        np.linalg.norm(rx[recipients] - centre, axis=1)[:, None]
        + np.linalg.norm(tx[sources] - centre, axis=1)
    ) / C
    for i, r in enumerate(recipients):
        for j, t in enumerate(sources):
            rays[r][t].append(geom.Ray("ris", [panel.position], delay[i, j], response[i, j], 0))


def _supplement(job, scene, tx_ids, rx):
    data = solver._Scene.model_validate(scene)
    sim = data.simulation
    if sim.backend == "sionna":
        if sim.device == "gpu":
            from .device_gate import require_gpu

            require_gpu()
        else:
            availability = solver.capabilities()
            if not availability["sionna"]:
                raise RuntimeError(availability["sionnaReason"])
    stations = {t.id: t for t in data.stations}
    selected = data.model_copy(update={"stations": [stations[s] for s in tx_ids]})
    velocity = np.zeros_like(rx)
    config = solver._config(selected, rx, velocity)
    rays = [[[] for _ in tx_ids] for _ in rx]
    with _geometry(job, data, rx) as bounds:
        if sim.backend == "sionna":
            solver_rt.trace(config, bounds, sim.reflectionOrder, rays, lambda *_: None)
        elif data.map:
            bounds.trace(config, rx, velocity, rays)
        else:
            geom.trace(config, bounds, rx, velocity, rays, sim.reflectionOrder)
        reference_tx = np.asarray(stations[data.serving].position)
        reference_rx = np.asarray(next(r.position for r in data.receivers if r.id == data.receiver))
        for panel in data.panels:
            if panel.enabled:
                bounds.layers.check()
                _fixed_panel(config, panel, bounds, rx, rays, reference_tx, reference_rx)
    packed = pack_rays(rays)
    if (
        not np.isfinite(packed["cir"]).all()
        or not np.isfinite(packed["tau_s"]).all()
        or (packed["tau_s"] < 0).any()
    ):
        raise ValueError("Invalid static LTE channel gains or delays. 静态信道增益或时延无效。")
    return packed


def links(job, scene: dict, params: dict, arrays: dict) -> dict[str, np.ndarray]:
    """Return (RX, TX, tap) inputs from a verified replay and missing static links."""
    tx, rx = resolve_sites(scene, params)
    indices = {s["id"]: i for i, s in enumerate(scene["stations"])}
    columns = [indices[t] for t in tx]
    positions = {n["id"]: n["position"] for n in scene["stations"] + scene["receivers"]}
    locations = np.asarray([positions[r] for r in rx], dtype=float)
    extra = [i for i, r in enumerate(rx) if r != scene["receiver"]]
    result = {
        "tx_m": arrays["tx_m"][columns],
        "tx_dbm": arrays["tx_dbm"][columns],
        "rx_m": locations,
    }
    fields = ("cir", "tau_s", "valid")
    if not extra:
        return {**result, **{k: arrays[k][0, columns][None] for k in fields}}
    if job is not None:
        job.progress(None, "Preparing static LTE receiver links")
    supplement = _supplement(job, scene, tx, locations[extra])
    if len(extra) == len(rx):
        return {**result, **{k: supplement[k] for k in fields}}
    # Preserve both native tap orders and any zero padding in the replay.
    old, new = arrays["valid"].shape[-1], supplement["valid"].shape[-1]
    for key in fields:
        combined = np.zeros((len(rx), len(tx), max(old, new)), dtype=supplement[key].dtype)
        combined[rx.index(scene["receiver"]), :, :old] = arrays[key][0, columns]
        combined[extra, :, :new] = supplement[key]
        result[key] = combined
    return result


def synchronized_sites(scene, params):
    """Resolve one/two TX and RX. Keep the existing two-TX selection rules."""
    if params["txB"] != "@off":
        return resolve_sites(scene, params)
    station_ids = {s["id"] for s in scene["stations"]}
    token = params["txA"]
    source = scene["serving"] if token == "@serving" else token.removeprefix("id:")
    if source not in station_ids:
        raise ValueError("Choose a scene transmitter. 请选择场景中的发射站。")
    targets = [params.get("rxA", "@active")]
    if params.get("rxB", "@off") != "@off":
        targets.append(params["rxB"])
    rx = [scene["receiver"] if r == "@active" else r.removeprefix("id:") for r in targets]
    available = station_ids | {r["id"] for r in scene["receivers"]}
    if len(rx) != len(set(rx)) or not set(rx) <= available - {source}:
        raise ValueError(
            "Choose distinct receivers outside the transmitting sites. 请选择不同的非发射站作为接收端。"
        )
    return [source], rx


def synchronized_tracks(scene, tx, rx, times):
    """Sample every receiver on the scene clock. An idle BS is a stationary receiver."""
    data = solver._Scene.model_validate(scene)
    fixed = {s.id: np.array(s.position) for s in data.stations}
    nodes = {r.id: r for r in data.receivers}
    positions, velocities = [], []
    for name in rx:
        if name in fixed:
            xyz = np.repeat(fixed[name][None], len(times), axis=0)
            velocity = np.zeros_like(xyz)
        else:
            xyz, velocity = geom.track(nodes[name], times)
        for source in tx:
            if np.min(np.linalg.norm(xyz - fixed[source], axis=1)) < C / (
                data.simulation.frequencyGHz * 1e9
            ):
                raise ValueError(
                    f"{source} and {name} must stay at least one wavelength apart at every frame."
                )
        positions.append(xyz)
        velocities.append(velocity)
    return np.stack(positions, 1), np.stack(velocities, 1)


def _trajectory(job, scene, tx, rx_m, velocity, extra, reference):
    """Trace additional trajectories in batches and apply the *same* physical RIS states."""
    data = solver._Scene.model_validate(scene)
    sim = data.simulation
    stations = {s.id: s for s in data.stations}
    selected = data.model_copy(update={"stations": [stations[s] for s in tx]})
    ref_tx = np.asarray(stations[data.serving].position)
    panels = [panel for panel in data.panels if panel.enabled]
    result = {}
    # Keep separate batches per receiver to respect the SDK's 256-receiver limit.
    with _geometry(job, data, rx_m[:, extra].reshape(-1, 3)) as bounds:
        for r in extra:
            xyz, v = rx_m[:, r], velocity[:, r]
            # Independent ENU anchors have zero velocity at different positions.
            stationary = not v.any() and np.all(xyz == xyz[0])
            points, speeds = (xyz[:1], v[:1]) if stationary else (xyz, v)
            config = solver._config(selected, points, speeds)
            rays = [[[] for _ in tx] for _ in points]
            if sim.backend == "sionna":
                solver_rt.trace(config, bounds, sim.reflectionOrder, rays, lambda *_: None)
            elif data.map:
                bounds.trace(config, points, speeds, rays)
            else:
                geom.trace(config, bounds, points, speeds, rays, sim.reflectionOrder)
            if stationary:
                rays = [[link.copy() for link in rays[0]] for _ in xyz]
            if panels:
                for i, frame in enumerate(rays):
                    bounds.layers.check()
                    # The scalar RIS SDK takes fixed poses, as in solver._panel.
                    pose = dt.Receiver(name="rx0", position_m=xyz[i].tolist())
                    one = config.model_copy(update={"receivers": [pose]})
                    for panel in panels:
                        _fixed_panel(
                            one, panel, bounds, xyz[i : i + 1], [frame], ref_tx, reference[i]
                        )
            result[r] = pack_rays(rays)
    return result


def synchronized_links(job, scene, tx, rx, arrays):
    """Return true [frame,rx,tx,tap] data without changing the active channel receipt."""
    positions, velocity = synchronized_tracks(scene, tx, rx, arrays["time_s"])
    selected = [s["id"] for s in scene["stations"]]
    columns = [selected.index(t) for t in tx]
    fields = ("cir", "tau_s", "valid")
    extra = [r for r, name in enumerate(rx) if name != scene["receiver"]]
    captures = {}
    if extra:
        job.progress(None, "Tracing synchronized signal receivers")
        captures.update(_trajectory(job, scene, tx, positions, velocity, extra, arrays["rx_m"]))
    if scene["receiver"] in rx:
        r = rx.index(scene["receiver"])
        job.check("Active receiver IQ clock", np.array_equal(positions[:, r], arrays["rx_m"]))
        captures[r] = {key: arrays[key][:, columns] for key in fields}
    width = max(c["cir"].shape[-1] for c in captures.values())
    result = dict(rx_m=positions, velocity_m_s=velocity)
    for key in fields:
        combined = np.zeros((len(positions), len(rx), len(tx), width), dtype=arrays[key].dtype)
        for r, capture in captures.items():
            combined[:, r, :, : capture[key].shape[-1]] = capture[key]
        result[key] = combined
    job.check(
        "IQ receiver channel axes",
        np.isfinite(result["cir"]).all()
        and np.isfinite(result["tau_s"]).all()
        and (result["tau_s"] >= 0).all(),
        f"{len(positions)} frames · {len(rx)} RX · {len(tx)} TX",
    )
    return result
