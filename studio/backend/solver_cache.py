"""Typed cache layers for the editable Scene. All durable reads go through Cache."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

import numpy as np

from .cache import Cache, key_digest
from .dependencies import product_keys
from .materials import resolve


def load_arrays(folder):
    with np.load(folder / "data.npz", allow_pickle=False) as data:
        return dict(data)


@contextmanager
def scene_directory(prefix: str):
    # Windows can report TEMP using an 8.3 alias. Resolve only the parent before
    # creating the directory so cache checks still reject links in the snapshot.
    parent = Path(gettempdir()).resolve(strict=True)
    with TemporaryDirectory(prefix=prefix, dir=parent) as tmp:
        yield Path(tmp)


@contextmanager
def snapshot(entry):
    """Publish only complete layer snapshots, and only into this job's private staging area."""
    with scene_directory("dt-scene-") as folder:
        yield folder
        entry.store(folder)


def save_arrays(entry, data):
    if entry.job is not None:
        with snapshot(entry) as folder:
            np.savez(folder / "data.npz", **data)


def cached_arrays(entry, compute):
    folder = entry.load()
    if folder is not None:
        return load_arrays(folder)
    data = compute()
    save_arrays(entry, data)
    return data


class Layers:
    """One calculation. Only numerical dependencies enter the keys, never display names."""

    def __init__(self, job, force_recompute, data, *, include_coverage=True):
        self.job = job
        self.include_coverage = include_coverage
        self.materials = resolve(data)
        self.products = product_keys(data, include_coverage=include_coverage)
        self.force = force_recompute or (job is not None and job.force_recompute)
        self.geometry = key_digest([[b.position, b.size] for b in data.buildings])
        region = data.study and data.study.coverage
        self.region = region.model_dump(mode="json") if region else {}
        self.device = data.simulation.device
        self.samples = 40000 if data.simulation.quality == "high" else 20000
        self.mesh = None
        self.mesh_verified = False
        self.dependencies = {}

    def check(self):
        if self.job is not None:
            self.job.check_cancelled()

    def entry(self, name, inputs):
        self.check()
        product = {"channels": "channel", "response": "power", "coverage": "coverage"}.get(name)
        if product is not None:
            inputs = {**inputs, "productInputsSha256": self.products[product]}
        entry = Cache(self.job, "scene_" + name, inputs, force_recompute=self.force)
        if self.job is not None:
            self.dependencies[entry.key] = {"layer": entry.namespace, "inputs": inputs}
        return entry

    def write_dependencies(self):
        if self.job is not None:
            self.job.write(
                "scene-dependencies.json",
                {
                    "schema": "scene-dependencies-v1",
                    "productInputsSha256": self.products,
                    "geometrySha256": self.geometry,
                    "coverageRequested": self.include_coverage,
                    "forceRecompute": self.force,
                    "layers": self.dependencies,
                },
            )
