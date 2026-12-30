from types import SimpleNamespace

import numpy as np
import pytest

from deeptelecom import specular
from deeptelecom.channels import C


def _tensor(x):
    a = np.asarray(x)
    return SimpleNamespace(numpy=lambda: a, shape=a.shape)


def _paths():
    # A long direct ray plus a ground bounce, with two antenna ports at TX.
    f = 60e9
    x = 1234.5
    raw = np.array([[[[[1j, 1 - 2j, 8], [-0.5, 0.3j, 8]]]]], np.complex64)
    length = np.array([np.hypot(x, 8), np.hypot(x, 12), 0.0])
    p = SimpleNamespace(
        synthetic_array=True,
        a=(_tensor(raw.real), _tensor(raw.imag)),
        sources=_tensor([[0], [0], [10]]),
        targets=_tensor([[x], [0], [2]]),
        valid=_tensor([[[True, True, False]]]),
        tau=_tensor((length / C).astype(np.float32).reshape(1, 1, 3)),
        interactions=_tensor([[[[0, 1, 0]]]]),
        objects=_tensor([[[[0, 7, 0]]]]),
        primitives=_tensor([[[[0, 41, 0]]]]),
        vertices=_tensor([[[[[0.0, 0.0, 0.0], [x * 10 / 12, 0.0, 0.0], [0.0, 0.0, 0.0]]]]]),
    )
    obj = SimpleNamespace(object_id=7, mi_mesh="plane")
    scene = SimpleNamespace(frequency=[f], objects={"ground": obj})
    return scene, p, raw, length


def test_phase_uses_ordered_faces_once_per_ray(monkeypatch):
    scene, p, raw, length = _paths()

    def triangle(mesh, faces):
        assert mesh == "plane" and faces.tolist() == [41]
        return [np.asarray([v], float) for v in ((0, 0, 0), (2200, -50, 0), (2200, 50, 0))]

    monkeypatch.setattr(specular, "_triangle", triangle)
    rays = specular.specular_cir(p, scene)
    np.testing.assert_allclose(rays.tau[0, 0], length / C, rtol=2e-15)
    phase = np.exp(-2j * np.pi * (length / (C / scene.frequency[0]) % 1))
    raw[..., 2] = 0
    np.testing.assert_allclose(rays.a[..., 0], raw * phase, rtol=1e-7)
    assert rays.a.dtype == np.complex64 and not rays.valid[0, 0, -1]
    np.testing.assert_allclose(rays.lengths_m.sum(-1)[0, 0], length)


def test_two_nonparallel_planes_are_applied_in_travel_order():
    origin = np.array([[1.0, 2.0, 3.0]])
    zero = np.zeros((1, 3))
    x, y, z = np.eye(3)[:, None, :]
    first = specular._mirror(origin, zero, x, z)
    second = specular._mirror(first, zero, x + y, z)
    np.testing.assert_allclose(second, [[-2.0, 1.0, 3.0]])
    np.testing.assert_array_equal(origin, [[1.0, 2.0, 3.0]])
    with pytest.raises(ValueError, match="plane"):
        specular._mirror(origin, zero, x, 2 * x)


def test_trace_cannot_silently_turn_into_a_direct_path(monkeypatch):
    scene, p, *_ = _paths()
    p.interactions = _tensor([[[[0, 4, 0]]]])
    with pytest.raises(ValueError, match="specular paths"):
        specular.specular_cir(p, scene)
    p.interactions = _tensor([[[[0, 1, 0]]]])
    monkeypatch.setattr(
        specular,
        "_triangle",
        lambda *_: [np.asarray([v], float) for v in ((0, 0, 40), (100, 0, 40), (0, 1, 40))],
    )
    with pytest.raises(ValueError, match="disagrees"):
        specular.specular_cir(p, scene)
    scene.objects.clear()
    with pytest.raises(ValueError, match="Missing specular mesh"):
        specular.specular_cir(p, scene)
