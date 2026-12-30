"""Assemble a relocatable, offline Windows interpreter without copying a virtualenv."""

from __future__ import annotations

import base64
import csv
import hashlib
import os
import platform
import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYTHON = "3.12.15"


def copy(source, target):
    if not source.is_file() or source.resolve() != source or target.exists():
        raise ValueError(f"Invalid or duplicate runtime file: {target.name}")
    target.parent.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(source, target)


def dependency(dest: Path, name: str, expected: str):
    """Use only files with a matching RECORD digest. Regenerate RECORD for the subset."""
    package = distribution(name)
    if package.version != expected or not package.files:
        raise ValueError(f"Install the locked {name}=={expected} before packaging.")
    root = Path(package.locate_file("")).resolve()
    if not root.is_relative_to(Path(sys.prefix).resolve()):
        raise ValueError(f"Unexpected package source: {name}")
    rows = []
    record = None
    notices = []
    for entry in package.files:
        path = Path(entry)
        if path.is_absolute() or ".." in path.parts:
            # Console launchers are tied to the original interpreter path.
            continue
        if path.name == "RECORD" and path.parent.name.endswith(".dist-info"):
            record = path
            continue
        if name == "pywin32" and not path.parts[0].endswith(".dist-info"):
            # Only the bindings. Omit the IDE, demos, examples and service executables.
            if path.parts[0] not in {"win32", "pywin32_system32", "pywin32.pth"}:
                continue
            if path.suffix not in {".py", ".pyd", ".dll", ".pth"} or any(
                p.lower() in {"test", "demos", "scripts"} for p in path.parts
            ):
                continue
        if (
            path.suffix in {".pyc", ".whl", ".pdb"}
            or path.name in {"INSTALLER", "REQUESTED", "direct_url.json", "uv_cache.json"}
            or {"tests", "benchmarks", "__pycache__"}.intersection(path.parts)
        ):
            continue
        if not entry.hash or entry.hash.mode != "sha256":
            raise ValueError(f"Missing checksum: {entry}")
        src = root / path
        if src.resolve() != src:
            raise ValueError(f"Unexpected linked input: {entry}")
        digest = hashlib.sha256(src.read_bytes()).digest()
        pin = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        if pin != entry.hash.value or entry.size != src.stat().st_size:
            raise ValueError(f"Unexpected dependency content: {entry}")
        copy(src, dest / path)
        rows.append((path.as_posix(), "sha256=" + pin, entry.size))
        if path.name.upper().startswith(("LICENSE", "COPYING", "NOTICE", "COPYRIGHT")):
            notices.append(path.as_posix())
    if not notices or not record:
        raise ValueError(f"Missing license or RECORD: {name}")
    with (dest / record).open("x", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerows(sorted(rows))
        writer.writerow((record.as_posix(), "", ""))
    return {"name": name, "version": expected, "notices": sorted(notices)}


def windows_runtime(dest: Path):
    if (os.name, platform.machine().upper(), platform.python_version()) != ("nt", "AMD64", PYTHON):
        raise RuntimeError(f"Use Windows x64 CPython {PYTHON} for this profile.")
    base = Path(sys.base_prefix).resolve()
    for filename in (
        "python.exe",
        "python3.dll",
        "python312.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
        "LICENSE.txt",
    ):
        copy(base / filename, dest / filename)
    for notice in sorted(Path(__file__).with_name("notices").glob("*.txt")):
        copy(notice, dest / "notices" / notice.name)
    for dll in (base / "DLLs").iterdir():
        if dll.suffix not in {".pyd", ".dll"} or dll.name.startswith(
            ("_test", "_ctypes_test", "_tkinter", "tk86", "tcl86")
        ):
            continue
        copy(dll, dest / "DLLs" / dll.name)
    skip = {
        "site-packages",
        "ensurepip",
        "tkinter",
        "turtledemo",
        "idlelib",
        "test",
        "tests",
        "__pycache__",
    }
    for code in (base / "Lib").rglob("*.py"):
        if skip.intersection(code.relative_to(base).parts):
            continue
        copy(code, dest / code.relative_to(base))
    site = dest / "Lib/site-packages"
    deps = []
    locks = HERE if (HERE / "requirements.txt").exists() else HERE.parents[1]
    for lock in ("requirements.txt", "requirements-mcp.txt"):
        for line in (locks / lock).read_text("utf8").splitlines():
            deps.append(dependency(site, *line.split("==")))
    return {
        "interpreter": "CPython",
        "version": PYTHON,
        "architecture": "win_amd64",
        "packages": deps,
    }
