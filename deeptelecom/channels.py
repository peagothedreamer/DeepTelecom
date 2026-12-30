"""Narrowband ray tracing, port-aware complex responses and path statistics."""

import os
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

import numpy as np

from .config import CITIES, SimulationConfig
from .scenes import inspect_xml, write_room
from .weather import loss_db

ChannelData = dict[str, np.ndarray]
C = 299792458.0
CUDA_VARIANT = "cuda_ad_mono_polarized"
CUDA_CONTROL_FLOW = "evaluated" if os.name == "nt" else "native"


class SolverBackend(Protocol):
    def solve(self, config: SimulationConfig, local=None) -> ChannelData: ...


def offsets(r):
    if r.offsets_hz is not None:
        return np.asarray(r.offsets_hz)
    return (np.arange(r.subcarriers) - r.subcarriers // 2) * r.bandwidth_hz / r.subcarriers


def db(x):
    with np.errstate(divide="ignore"):
        return 10 * np.log10(x)


def rt_runtime(device):
    if device == "gpu":
        import mitsuba as mi

        mi.set_variant(CUDA_VARIANT)
        import sionna.rt as rt
    else:
        dll = Path(sys.executable).with_name("LLVM-C.dll")
        if os.name == "nt" and dll.is_file():
            os.environ.setdefault("DRJIT_LIBLLVM_PATH", str(dll))
        from .weather.sionna_adapter import cpu_runtime

        rt = cpu_runtime()
    import mitsuba as mi

    expected = CUDA_VARIANT if device == "gpu" else "llvm_ad_mono_polarized"
    if mi.variant() != expected:
        raise RuntimeError("Mitsuba variant changed. Run different devices in separate processes.")
    return rt


def load_rt_scene(rt, path, **settings):
    """Keep the XML and its relative meshes together on Windows native file readers."""
    source = os.fspath(path)
    if sys.platform == "win32" and not source.isascii():
        # An extracted directory may contain Unicode or spaces. A relative path
        # can remove the common prefix without changing the worker's cwd.
        try:
            relative = os.path.relpath(source)
            if relative.isascii() and Path(relative).samefile(source):
                source = relative
        except (ValueError, OSError):
            # Different drives or a missing file. Preserve the native error.
            pass
    try:
        return rt.load_scene(source, **settings)
    except RuntimeError as exc:
        if sys.platform == "win32" and not source.isascii() and "[FileStream]" in str(exc):
            raise RuntimeError(
                "The native scene reader could not open a mesh. Check that the file exists "
                "and use an ASCII-only path for the RT environment and scene."
            ) from exc
        raise


@contextmanager
def rt_solver(factory, **settings):
    """Use the same OptiX execution policy in preflight, SDK and Studio.

    Some Windows drivers reject a fused copysign.f32 PTX intrinsic. Keep
    rays on CUDA, split control flow, and restore the caller's Dr.Jit flags
    even if a live scene fails. CPU and native CUDA keep their own defaults.
    """
    import mitsuba as mi

    if CUDA_CONTROL_FLOW != "evaluated" or mi.variant() != CUDA_VARIANT:
        yield factory(**settings)
        return

    import drjit as dr

    with ExitStack() as stack:
        for flag in (
            dr.JitFlag.SymbolicLoops,
            dr.JitFlag.SymbolicCalls,
            dr.JitFlag.SymbolicConditionals,
        ):
            stack.enter_context(dr.scoped_set_flag(flag, False))
            if dr.flag(flag):
                raise RuntimeError("Could not set the CUDA execution mode")
        solver = factory(**settings)
        solver.loop_mode = "evaluated"
        if solver.loop_mode != "evaluated":
            raise RuntimeError("Unexpected Sionna loop mode")
        yield solver


class SionnaBackend:
    def solve(self, c, local=None, *, trace=None, local_acceleration=None):
        """An optional caller-owned local scene cache must stay in one worker process."""
        from .config import validate
        from .specular import specular_cir

        if c.solver.backend != "sionna":
            raise ValueError("SionnaBackend requires solver.backend=sionna")
        validate(c, local_scene=local, execution=True)

        s = c.solver
        rt = rt_runtime(s.device)
        with TemporaryDirectory() as folder:
            sid = c.scene.id
            if sid in CITIES:
                scene = load_rt_scene(rt, getattr(rt.scene, sid))
            elif sid == "local":
                if inspect_xml(local.path) != local:
                    raise ValueError("stale asset")
                key = (os.getpid(), s.device, local.digest)
                scene = (
                    local_acceleration.pop(key, None) if local_acceleration is not None else None
                )
                if trace is not None and local_acceleration is not None:
                    trace["acceleration_reused"] = scene is not None
                if scene is None:
                    scene = load_rt_scene(rt, local.path, merge_shapes=False)
            elif sid == "outdoor" and not c.scene.surfaces:
                scene = rt.load_scene()
            else:
                scene = load_rt_scene(rt, write_room(c.scene, folder))
        scene.frequency = c.radio.frequency_hz
        scene.bandwidth = c.radio.bandwidth_hz
        if sid in CITIES:
            from .rt_materials import city_objects, fix_city_materials

            reference = fix_city_materials(scene, sid, c.radio.frequency_hz)
            if trace is not None:
                trace.update(material_reference=reference, object_map=city_objects(scene))

        def array(a):
            return rt.PlanarArray(
                num_rows=a.rows,
                num_cols=a.columns,
                vertical_spacing=a.vertical_spacing_lambda,
                horizontal_spacing=a.horizontal_spacing_lambda,
                pattern=a.pattern,
                polarization=a.polarization,
            )

        scene.tx_array = array(c.antenna)
        scene.rx_array = array(c.rx_array)
        for tx in c.transmitters:
            scene.add(
                rt.Transmitter(
                    tx.name,
                    tx.position_m,
                    orientation=tx.orientation_rad,
                    velocity=tx.velocity_m_s,
                    power_dbm=c.radio.power_dbm if tx.power_dbm is None else tx.power_dbm,
                )
            )
        for rx in c.receivers:
            scene.add(
                rt.Receiver(
                    rx.name, rx.position_m, orientation=rx.orientation_rad, velocity=rx.velocity_m_s
                )
            )
        with rt_solver(rt.PathSolver, deterministic=s.deterministic) as solver:
            p = solver(
                scene,
                max_depth=s.max_depth,
                max_num_paths_per_src=s.max_paths,
                samples_per_src=s.samples,
                synthetic_array=True,
                los=c.propagation.los,
                specular_reflection=c.propagation.specular,
                diffuse_reflection=False,
                refraction=False,
                diffraction=False,
                seed=c.seed,
            )
        if p.valid.shape[-1] > s.padded_paths:
            raise ValueError("solved path tensor exceeds the per-link output budget")
        rays = specular_cir(p, scene)
        mask = rays.valid
        raw = dict(
            valid=mask,
            tau_s=np.where(mask, rays.tau, 0.0).astype(float),
            a_raw=np.where(mask[:, None, :, None, :], rays.a[..., 0], 0),
            lengths_m=rays.lengths_m,
            elevations_deg=rays.elevations_deg,
        )
        for k in [
            "interactions",
            "objects",
            "vertices",
            "theta_t",
            "theta_r",
            "phi_t",
            "phi_r",
            "doppler",
        ]:
            raw[k] = getattr(p, k).numpy().copy()
        if sid == "local" and local_acceleration is not None:
            # Keep only static mesh acceleration. A failed solve never returns
            # its scene to the cache, and endpoints are rebuilt on each call.
            for node in (*c.transmitters, *c.receivers):
                scene.remove(node.name)
            if scene.transmitters or scene.receivers:
                raise RuntimeError("RT scene still has endpoints after reset")
            local_acceleration[key] = scene
        return raw


def response(c, raw):
    tau = raw["tau_s"]
    ok = raw["valid"]
    loss = (
        loss_db(c.weather, c.radio.frequency_hz, raw["lengths_m"], raw["elevations_deg"]).sum(-1)
        if ok.any() and c.weather.enabled
        else np.zeros_like(tau)
    )
    a = raw["a_raw"].astype(complex) * 10 ** (-loss[:, None, :, None, :] / 20)
    f = offsets(c.radio)
    H = np.einsum("ritjp,rtpf->ritjf", a, np.exp(-2j * np.pi * tau[..., None] * f))
    pdp = (abs(a) ** 2).mean(axis=(1, 3))
    gain = pdp.sum(-1)
    powers = np.array(
        [t.power_dbm if t.power_dbm is not None else c.radio.power_dbm for t in c.transmitters]
    )
    power = db(gain) + powers
    first = np.min(np.where(ok, tau, np.inf), axis=-1, initial=np.inf)
    strongest = (
        np.take_along_axis(tau, pdp.argmax(-1)[..., None], -1)[..., 0]
        if tau.shape[-1]
        else first.copy()
    )
    return dict(
        weather_loss_db=loss,
        cir=a,
        offsets_hz=f,
        cfr=H,
        pdp=pdp,
        coherent_gain=abs(H) ** 2,
        path_gain_db=db(gain),
        path_loss_db=-db(gain),
        power_dbm=power,
        detected=ok.any(-1),
        relative_tau_s=np.where(ok, tau - first[..., None], 0.0),
        first_tau_s=np.where(ok.any(-1), first, 0.0),
        strongest_tau_s=np.where(ok.any(-1), strongest, 0.0),
        best_gain_tx=np.where(gain.max(-1) > 0, gain.argmax(-1), -1),
        best_power_tx=np.where(gain.max(-1) > 0, power.argmax(-1), -1),
    )
