"""Immutable Studio layer cache. A completed run owns each published entry."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import sys
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .job import SOURCE_PIN, SOURCE_ROOT, digest

SCHEMA = "studio-layer-v1"
PACKAGES = (
    "numpy",
    "scipy",
    "pydantic",
    "pydantic-core",
    "sionna",
    "sionna-rt",
    "drjit",
    "mitsuba",
    "torch",
    "h5py",
    "PyYAML",
    "trimesh",
    "plyfile",
)


def key_digest(value) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf8")).hexdigest()


def inventory(root: Path, *, legacy=False):
    """One source list for staging, in-process checks and exported provenance."""
    folders = [root / "studio/backend", root / "deeptelecom"]
    suffixes = {".py", ".m", ".ps1"}
    if not legacy:
        folders.append(root / "signal_channel")
        suffixes.update({".json", ".yaml", ".yml", ".csv", ".txt"})
    files = {
        p.relative_to(root).as_posix(): digest(p)
        for folder in folders
        for p in sorted(folder.rglob("*"))
        if p.is_file()
        and p.suffix in suffixes
        and (
            legacy
            or (not p.name.startswith("test_") and "tests" not in p.relative_to(folder).parts)
        )
    }
    if not legacy:
        from deeptelecom.experiments.gallery import EXAMPLES

        for name in (
            "studio/__init__.py",
            "studio/launch.py",
            "pyproject.toml",
            *(f"examples/{key}.json" for key in EXAMPLES),
        ):
            if (root / name).is_file():
                files[name] = digest(root / name)
    return files


def sources(*, legacy=False):
    files = inventory(SOURCE_ROOT, legacy=legacy)
    if not legacy and SOURCE_PIN:
        if key_digest(files) != SOURCE_PIN:
            raise RuntimeError("Frozen Studio source was modified. Restart the local application.")
        for name, module in sys.modules.copy().items():
            if name.partition(".")[0] not in {
                "studio",
                "deeptelecom",
                "signal_channel",
            }:
                continue
            origin = getattr(module, "__file__", None)
            if origin and (
                not Path(origin).is_relative_to(SOURCE_ROOT)
                or Path(origin).relative_to(SOURCE_ROOT).as_posix() not in files
            ):
                raise RuntimeError(
                    "Studio imported an unapproved source outside the active version"
                )
    return files


@lru_cache(maxsize=8)
def _binary_digest(file, size, modified, changed):
    return digest(file)


def dependencies():
    """No installation paths, machine names or secrets in exported provenance."""
    from deeptelecom import __version__

    packages = {}
    for name in PACKAGES:
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    llvm = Path(os.environ.get("DRJIT_LIBLLVM_PATH", Path(sys.executable).with_name("LLVM-C.dll")))
    llvm_sha = None
    if llvm.is_file():
        stat = llvm.stat()
        llvm_sha = _binary_digest(llvm, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    return {
        "python": sys.version.split()[0],
        "sdk": __version__,
        "packages": packages,
        "system": [platform.system(), platform.release(), platform.machine()],
        "llvmSha256": llvm_sha,
    }


def environment():
    return {"source": sources(), "dependencies": dependencies()}


def compatible(manifest, runtime, device):
    return (
        manifest.get("source") == runtime["source"]
        and manifest.get("dependencies") == runtime["dependencies"]
        and manifest.get("deviceIdentity") == device
        and manifest.get("cacheSchema") == SCHEMA
    )


def _linked(path):
    # Path.is_junction() first appeared in Python 3.12.
    return path.is_symlink() or (os.name == "nt" and path.resolve() != path.absolute())


def _inventory(folder: Path):
    entries = {}
    directories = []
    if not folder.is_dir() or _linked(folder):
        raise ValueError("Missing or linked cache directory")
    for f in sorted(folder.rglob("*")):
        if _linked(f):
            raise ValueError("Linked cache file")
        if f.is_dir():
            directories.append(f.relative_to(folder).as_posix())
            continue
        if not f.is_file():
            raise ValueError("Expected a regular cache file")
        entries[f.relative_to(folder).as_posix()] = {"bytes": f.stat().st_size, "sha256": digest(f)}
    if not entries:
        raise ValueError("Empty cache directory")
    return {"files": entries, "directories": directories}


class Cache:
    """Reuse only identical layer inputs and runtime dependencies from a verified run.

    Inputs must describe every external asset and solver parameter affecting this layer.
    load() returns a read-only source directory by contract. store() snapshots new data.
    """

    def __init__(self, job, namespace: str, inputs, *, force_recompute=False):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", namespace):
            raise ValueError("Invalid cache namespace")
        self.job = job
        self.namespace = namespace
        self.source_id = None
        self.forced = force_recompute or (job is not None and job.force_recompute)
        self.inputs_sha = key_digest(inputs)
        self.key = key_digest(
            {
                "schema": SCHEMA,
                "namespace": namespace,
                "inputSha256": self.inputs_sha,
                "runtime": job.runtime_key if job else None,
                "deviceIdentity": job.device_identity if job else None,
                "quality": job.state.get("quality", "standard") if job else None,
            }
        )
        self.rel = Path("_private", "cache", namespace, self.key)

    def _event(self, outcome, **extra):
        self.job.cache_event(
            {
                "namespace": self.namespace,
                "key": self.key,
                "inputSha256": self.inputs_sha,
                "outcome": outcome,
                **extra,
            }
        )

    def load(self):
        self.source_id = None
        if self.job is None:
            return None
        self.job.check_cancelled()
        if self.forced:
            self._event("miss", reason="forceRecompute")
            return None
        from .receipts import RunSources

        if not hasattr(self.job, "_cache_sources"):
            self.job._cache_sources = RunSources(self.job.path)
        sources = self.job._cache_sources
        reason = "no matching inputs or runtime"
        for source in sources.paths:
            target = source / self.rel
            if not target.is_dir():
                continue
            self.job.check_cancelled()
            try:
                if _linked(source) or target.resolve() != target:
                    raise ValueError("Linked cache directory")
                manifest, receipt = sources.verify(source)
                if not compatible(manifest, self.job.runtime, self.job.device_identity):
                    raise ValueError("Different cache runtime")
                item = manifest["cacheEntries"][self.key]
                contents = _inventory(target)
                if (
                    item["namespace"] != self.namespace
                    or item["inputSha256"] != self.inputs_sha
                    or item["files"] != contents["files"]
                    or item["directories"] != contents["directories"]
                ):
                    raise ValueError("Cache integrity mismatch")
            except (OSError, ValueError, KeyError, TypeError):
                reason = "unverified or incompatible source"
                continue
            self.source_id = source.name
            self._event("hit", sourceId=self.source_id, manifestSha256=receipt)
            return target
        self._event("miss", reason=reason)
        return None

    def store(self, source_dir: Path):
        if self.job is None:
            return
        self.job.check_cancelled()
        source = Path(source_dir)
        destination = self.job.path / self.rel
        if destination.resolve() != destination or destination.is_relative_to(source.resolve()):
            raise ValueError("Invalid cache destination")
        contents = _inventory(source)
        if self.key in self.job.cache_entries:
            if any(self.job.cache_entries[self.key][k] != v for k, v in contents.items()):
                raise ValueError("Different results for one cache key")
            return
        shutil.copytree(source, destination)
        if _inventory(destination) != contents:
            raise ValueError("Cache snapshot changed during copy")
        self.job.cache_entries[self.key] = {
            "namespace": self.namespace,
            "inputSha256": self.inputs_sha,
            **contents,
        }
        self._event("stored")
