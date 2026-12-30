"""Sionna RT 2.2.1 specular field replay on the archived Studio trajectory.

No visibility queries, path sampling, or image-method solve take place here.
The archive contains stable XML shape names, never native pointers.
"""

from __future__ import annotations

import sys
from contextlib import contextmanager
from math import log

import numpy as np

import deeptelecom as dt
from deeptelecom import channels
from deeptelecom.scenes import inspect_xml

from . import materials, solver, solver_geometry, solver_rt
from .materials_rt import coherent_factor
from .solver_arrays import surface_names
from .solver_cache import Layers


@contextmanager
def replay(data, arrays, frames, output, material_ids):
    """Reopen the same geometry, verify it and bind each archived hit to its live mesh."""
    layers = Layers(None, True, data, include_coverage=False)
    if data.map:
        from .map_solver import prepare

        geometry = prepare(data, layers)
    else:
        bounds = solver_geometry.indexed_boxes(data.buildings, layers)
        geometry = solver_rt.prepare(bounds)
    with geometry:
        local = layers.mesh[0]
        if inspect_xml(local.path) != local or output["trace"]["sceneSha256"] != local.digest:
            raise ValueError("The calibration geometry differs from the traced scene")
        config = solver._config(data, arrays["rx_m"][frames], arrays["velocity_m_s"][frames])
        station = config.transmitters[int(arrays["serving"])]
        config = config.model_copy(update={"transmitters": [station]})
        cfg = solver_rt._config(config, layers, data.simulation.reflectionOrder, config.receivers)
        dt.preflight(cfg, local_scene=local, execution=True)
        rt = channels.rt_runtime("cpu")
        import drjit as dr

        scene = channels.load_rt_scene(rt, local.path, merge_shapes=False)
        scene.frequency = cfg.radio.frequency_hz
        scene.bandwidth = cfg.radio.bandwidth_hz
        scene.tx_array = rt.PlanarArray(num_rows=1, num_cols=1, pattern="iso", polarization="V")
        scene.rx_array = rt.PlanarArray(num_rows=1, num_cols=1, pattern="iso", polarization="V")
        scene.add(rt.Transmitter("tx", station.position_m))
        for rx in cfg.receivers:
            scene.add(rt.Receiver(rx.name, rx.position_m))
        # Windows LLVM can abort on nested symbolic virtual calls for distinct slabs
        # at successive bounces. Evaluate the same Sionna dispatches individually.
        symbolic = dr.flag(dr.JitFlag.SymbolicCalls) and sys.platform != "win32"
        with dr.scoped_set_flag(dr.JitFlag.SymbolicCalls, symbolic):
            yield Replay(scene, cfg, arrays, frames, material_ids, materials.resolve(data))


def _fixed_loss(cfg, rays, rx, roughness):
    """Rain and coherent roughness stay fixed for every material update."""
    if not cfg.weather.enabled and not np.any(roughness):
        return np.ones(len(rx))
    factor = np.ones(len(rx))
    tx = cfg.transmitters[0].position_m
    for i, (points, endpoint) in enumerate(zip(rays, rx, strict=True)):
        edges = np.diff(np.vstack([tx, points, endpoint]), axis=0)
        factor[i] *= 10 ** (-np.sum(solver_geometry.rain(cfg, edges)) / 20)
        factor[i] *= coherent_factor(
            cfg.radio.frequency_hz, tx, endpoint, points, roughness[i, : len(points)]
        )
    return factor


class Replay:
    def __init__(self, scene, cfg, arrays, frames, material_ids, resolved):
        import drjit as dr
        import mitsuba as mi
        from sionna.rt.constants import InteractionType
        from sionna.rt.path_solvers.field_calculator import FieldCalculator
        from sionna.rt.path_solvers.paths_buffer import PathsBuffer

        from .materials_rt import material_id as xml_material

        self.scene = scene
        self.materials = [scene.radio_materials[xml_material(k)] for k in material_ids]
        slots = {m.name: i for i, m in enumerate(self.materials)}
        self.samples = cfg.solver.samples
        self.source, self.tx_orientation, *_ = scene.sources(True, True)
        self.target, self.rx_orientation, *_ = scene.targets(True, True)
        self.size = len(frames)
        serving = int(arrays["serving"])
        self.anchor, self.tap = np.nonzero(arrays["valid"][frames, serving])
        if len(np.unique(self.anchor)) != self.size:
            raise ValueError("Each calibration anchor must have a serving path")
        idx = (frames[self.anchor], serving, self.tap)
        self.delay = arrays["tau_s"][idx]
        self.reference = arrays["cir"][idx]
        self.kind = arrays["kind"][idx]
        names = surface_names(arrays)
        if not names or not np.all(np.isin(self.kind, (1, 3))):
            raise ValueError("Calibration requires archived specular surface interactions")
        valid = arrays["vertex_valid"][idx]
        pos = arrays["vertices_m"][idx]
        shape = arrays["surface_index"][idx]
        primitive = arrays["primitive_index"][idx]
        if (
            not valid.any()
            or np.any((shape[valid] < 0) | (shape[valid] >= len(names)))
            or np.any(primitive[valid] < 0)
        ):
            raise ValueError("Missing calibration surface or triangle indices")
        objects = {o.mi_mesh.id(): o for o in scene.objects.values()}
        pointers = np.zeros_like(shape, dtype=np.uint32)
        rough = np.zeros_like(shape, dtype=float)
        self.assignment = np.full(valid.shape, -1, dtype=np.int16)
        rough_mm = {xml_material(k): v.roughnessMm for k, v in resolved.values.items()}
        for index, name in enumerate(names):
            mask = (shape == index) & valid
            if not mask.any():
                continue
            obj = objects.get(name)
            if obj is None or np.any(primitive[mask] >= obj.mi_mesh.face_count()):
                raise ValueError("Unknown mesh or triangle in calibration archive")
            pointers[mask] = obj.object_id
            self.assignment[mask] = slots.get(obj.radio_material.name, -1)
            rough[mask] = rough_mm.get(obj.radio_material.name, 0.0)
        for i, name in enumerate(material_ids):
            if not np.any(self.assignment == i):
                raise ValueError(f"No retained path interacts with selected material {name}")
        fixed = _fixed_loss(
            cfg,
            [p[m] for p, m in zip(pos, valid, strict=True)],
            arrays["rx_m"][idx[0]],
            rough,
        )
        self.fixed = mi.Float64(fixed)
        count, depth = valid.shape
        buf = self.buf = PathsBuffer(count, depth, diffraction=False)
        dr.scatter(buf.target_indices, mi.UInt(self.anchor), dr.arange(mi.UInt, count))
        locations = dr.arange(mi.UInt, count * depth)

        def fill(tensor, values):
            dr.scatter(
                tensor.array, type(tensor.array)(np.ascontiguousarray(values.ravel())), locations
            )

        fill(buf.shapes, pointers)
        fill(buf.primitives, np.where(valid, primitive, 0))
        fill(buf.interaction_types, valid.astype(np.uint32) * int(InteractionType.SPECULAR))
        fill(buf.probs, valid.astype(np.float32))
        for axis, tensor in enumerate((buf.vertices_x, buf.vertices_y, buf.vertices_z)):
            fill(tensor, pos[..., axis])
        self.field = FieldCalculator()
        self.field.loop_mode = "evaluated"

    def evaluate(self, theta):
        import drjit as dr
        import mitsuba as mi

        for material, er, sigma in zip(self.materials, theta[::2], theta[1::2], strict=True):
            material.relative_permittivity = mi.Float(er)
            material.conductivity = mi.Float(sigma)
        self.buf.valid = dr.full(mi.Bool, True, self.buf.buffer_size)
        paths = self.field(
            self.scene.wavelength,
            self.buf,
            self.samples,
            False,
            self.source,
            self.target,
            self.tx_orientation,
            self.rx_orientation,
            self.scene.tx_array.antenna_pattern.patterns,
            self.scene.rx_array.antenna_pattern.patterns,
        )
        power = mi.Float64(dr.squared_norm(paths.a[0][0])) * dr.square(self.fixed)
        gain = dr.zeros(mi.Float64, self.size)
        dr.scatter_reduce(dr.ReduceOp.Add, gain, power, paths.target_indices)
        return (-10.0 / log(10.0)) * dr.log(gain + 1e-30), power

    def baseband(self):
        """Reapply the SDK's absolute carrier phase to the archived specular delays."""
        from deeptelecom.specular import carrier_phase

        phase = carrier_phase(self.scene.frequency[0], self.delay)
        return self.buf.a[0][0].numpy() * phase * self.fixed.numpy()

    def spread_ns(self, power):
        """Power-weighted RMS delay spread of each anchor, in ns."""
        time = self.delay * 1e9
        total = np.bincount(self.anchor, weights=power)
        if np.any(total <= 0):
            raise ValueError("Undefined delay spread on a zero-power anchor")
        mean = np.bincount(self.anchor, weights=power * time) / total
        return np.sqrt(
            np.bincount(self.anchor, weights=power * (time - mean[self.anchor]) ** 2) / total
        )
