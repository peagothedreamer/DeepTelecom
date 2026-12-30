"""The hardware probe and the real solver must use the same CUDA policy."""

import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from deeptelecom import channels


def _driver(monkeypatch, variant, mode, *, works=True):
    monkeypatch.setattr(channels, "CUDA_CONTROL_FLOW", mode)
    monkeypatch.setitem(sys.modules, "mitsuba", SimpleNamespace(variant=lambda: variant))
    options = SimpleNamespace(SymbolicLoops=1, SymbolicCalls=2, SymbolicConditionals=3)
    flags = {1: True, 2: False, 3: True}

    @contextmanager
    def set_flag(option, value):
        previous = flags[option]
        if works:
            flags[option] = value
        try:
            yield
        finally:
            flags[option] = previous

    driver = SimpleNamespace(JitFlag=options, flag=flags.get, scoped_set_flag=set_flag)
    monkeypatch.setitem(sys.modules, "drjit", driver)
    return flags


@pytest.mark.parametrize("fail", [False, True])
def test_cuda_scoped_mode(monkeypatch, fail):
    state = _driver(monkeypatch, channels.CUDA_VARIANT, "evaluated")
    initial = state.copy()

    def solve():
        with channels.rt_solver(SimpleNamespace, deterministic=True) as solver:
            assert solver.deterministic is True and solver.loop_mode == "evaluated"
            assert not any(state.values())
            if fail:
                raise ValueError("failed trace")

    if fail:
        with pytest.raises(ValueError, match="failed trace"):
            solve()
    else:
        solve()
    assert state == initial


@pytest.mark.parametrize(
    "variant,mode",
    [
        ("llvm_ad_mono_polarized", "evaluated"),
        (channels.CUDA_VARIANT, "native"),
    ],
)
def test_unchanged_control_flow(monkeypatch, variant, mode):
    state = _driver(monkeypatch, variant, mode)
    initial = state.copy()
    with channels.rt_solver(SimpleNamespace, loop_mode="symbolic") as solver:
        assert solver.loop_mode == "symbolic"
        assert state == initial


def test_no_fallback_to_another_backend(monkeypatch):
    state = _driver(monkeypatch, channels.CUDA_VARIANT, "evaluated", works=False)
    initial = state.copy()
    with pytest.raises(RuntimeError, match="CUDA execution mode"):
        with channels.rt_solver(SimpleNamespace):
            pytest.fail("Failed device configuration should block the solve")
    assert state == initial


def test_rt_scene_uses_same_file_in_non_ascii_working_directory(tmp_path, monkeypatch):
    folder = tmp_path / "案例 验证"
    mesh = folder / "assets" / "city.xml"
    mesh.parent.mkdir(parents=True)
    mesh.touch()
    monkeypatch.chdir(folder)
    monkeypatch.setattr(sys, "platform", "win32")

    def load(path, **options):
        assert path.isascii()
        assert Path(path).samefile(mesh)
        assert Path.cwd() == folder
        assert options == {"merge_shapes": False}
        return "loaded"

    rt = SimpleNamespace(load_scene=load)
    assert channels.load_rt_scene(rt, mesh, merge_shapes=False) == "loaded"


def test_rt_scene_keeps_native_failure_outside_ascii_tree(tmp_path, monkeypatch):
    path = tmp_path / "楼宇.xml"
    path.touch()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "platform", "win32")
    called = []

    def load(source):
        called.append(source)
        raise RuntimeError("[FileStream] Cannot open mesh")

    with pytest.raises(RuntimeError, match="ASCII") as error:
        channels.load_rt_scene(SimpleNamespace(load_scene=load), path)
    assert called == [str(path)]
    assert "[FileStream]" in str(error.value.__cause__)


def test_rt_scene_leaves_native_paths_and_unrelated_errors_unchanged(monkeypatch):
    seen = []

    def load(source):
        seen.append(source)
        raise RuntimeError("invalid material")

    rt = SimpleNamespace(load_scene=load)
    for platform, path in [("win32", "assets/file.xml"), ("linux", "资产/file.xml")]:
        monkeypatch.setattr(sys, "platform", platform)
        with pytest.raises(RuntimeError, match="^invalid material$"):
            channels.load_rt_scene(rt, path)
    assert seen == ["assets/file.xml", "资产/file.xml"]
