"""Carrier phase for the synthetic-array LOS/specular SDK backend."""

import numpy as np

from .weather.sionna_adapter import C, ray_bundle


def _mirror(points, a, b, c):
    """Reflect the unfolded sources across the already traced triangles in world space."""
    normal = np.cross(b - a, c - a)
    square = np.sum(normal * normal, axis=1)
    if not np.all(np.isfinite(square) & (square > 0)):
        raise ValueError("Invalid specular reflection plane")
    scale = 2 * np.sum((points - a) * normal, axis=1) / square
    return points - scale[:, None] * normal


def _triangle(mesh, faces):
    """Fetch only intersected faces, including for large imported maps."""
    import mitsuba as mi

    if np.any(faces >= mesh.face_count()):
        raise ValueError("Invalid specular face index")
    indices = mesh.face_indices(mi.UInt(faces))
    return [mesh.vertex_position(index).numpy().T.astype(float) for index in indices]


def _delays(paths, scene, valid):
    # Endpoints are the ones used by RT, including its initial float32 conversion.
    # Keep the native hits and segments for visibility, material and weather audits.
    r, t, p = np.nonzero(valid)
    delay = np.zeros(valid.shape, dtype=float)
    if not len(r):
        return delay
    image = paths.sources.numpy().T.astype(float)[t]
    end = paths.targets.numpy().T.astype(float)[r]
    kinds = paths.interactions.numpy()[:, r, t, p]
    if np.any(kinds > 1):
        raise ValueError("Image delays require LOS or specular paths")
    if kinds.any():
        meshes = {int(obj.object_id): obj.mi_mesh for obj in scene.objects.values()}
        objects = paths.objects.numpy()[:, r, t, p]
        faces = paths.primitives.numpy()[:, r, t, p]
        for kind, ids, indices in zip(kinds, objects, faces, strict=True):
            for key in np.unique(ids[kind == 1]):
                hits = (kind == 1) & (ids == key)
                if int(key) not in meshes:
                    raise ValueError("Missing specular mesh")
                plane = _triangle(meshes[int(key)], indices[hits])
                image[hits] = _mirror(image[hits], *plane)
    lengths = np.linalg.norm(end - image, axis=1)
    native = paths.tau.numpy()[valid].astype(float) * C
    if np.any(lengths <= 0) or not np.allclose(lengths, native, atol=2e-4, rtol=2e-5):
        raise ValueError("Unfolded distance disagrees with the RT path")
    delay[valid] = lengths / C
    return delay


def carrier_phase(frequency_hz, delay_s):
    """Evaluate absolute, unnormalized carrier phase before rounding to complex64."""
    return np.exp((-2j * np.pi * float(frequency_hz)) * np.asarray(delay_s, dtype=float))


def specular_cir(paths, scene):
    """Apply propagation phase once to RT's port fields at t=0. No path is retraced."""
    if not paths.synthetic_array:
        raise ValueError("Image delays require a synthetic array")
    valid = paths.valid.numpy().astype(bool)
    delay = _delays(paths, scene, valid)
    real, imaginary = paths.a
    coefficients = real.numpy() + 1j * imaginary.numpy()
    phase = carrier_phase(scene.frequency[0], delay)
    field = (coefficients * phase[:, None, :, None, :]).astype(np.complex64)
    field = np.where(valid[:, None, :, None, :], field, 0)
    return ray_bundle(paths, scene, field[..., None], delay)
