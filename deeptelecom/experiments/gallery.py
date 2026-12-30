"""Curated project files shared by the wheel, desktop and the source distribution."""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from .project import Project

# Keep discovery independent of the current working directory and local user files.
EXAMPLES = {
    "radio_ambiguity": (
        "Sensing",
        "Measure monostatic range and bistatic excess path from two synchronized IQ observations.",
    ),
    "ofdm": ("Communication", "Track bits, symbols and a cyclic prefix through an AWGN link."),
    "radio_ofdm": (
        "Communication",
        "Synchronize a continuous waveform before pilot estimation and equalization.",
    ),
    "stream_iq": (
        "Communication",
        "Propagate IQ across block boundaries with delayed, Doppler-shifted paths.",
    ),
    "radio_crc": (
        "Communication",
        "Compare detected and undetected bit errors with cyclic redundancy checks.",
    ),
    "radio_ldpc": (
        "Communication",
        "Compare a sparse systematic code and soft message passing with uncoded detection.",
    ),
    "radio_weather": ("Propagation", "Separate gas, rain and fog losses from a ground reflection."),
    "radio_tdl": ("Propagation", "Drive a continuous link through a tapped delay line."),
    "radio_cdl": ("Propagation", "Assess time-selective fading and interleaved pilots."),
    "radio_lte_sionna": (
        "Communication",
        "Generate two independent uplinks and pass them through a ray-traced channel.",
    ),
    "mobile": ("Scene", "Follow all active transmitter and receiver pairs and a range sensor."),
    "radio_moving": ("Scene", "Link motion and shadowing to continuous waveform samples."),
    "optical_world": ("Scene", "Compare camera visibility with RF blockage in the same world."),
    "uav_ris": ("Scene", "Compare a direct and panel-assisted airborne path."),
    "radio_radar": (
        "Sensing",
        "Detect targets in a range–Doppler map without access to their labels.",
    ),
    "radio_echoes": (
        "Sensing",
        "Compare monostatic and bistatic paths through a moving obstruction.",
    ),
    "rotor_sionna": (
        "Sensing",
        "Inspect simulated rotor harmonics in a controlled line-of-sight flight.",
    ),
    "feedback": (
        "Control",
        "Run delayed power control together with a mobile link and a fluid queue.",
    ),
    "handover": ("Network", "Compare handover policies and queue service over two cells."),
    "learning_iq": (
        "Learning",
        "Fit a ridge equalizer on training samples and evaluate on held-out IQ.",
    ),
    "radio_replay": (
        "Learning",
        "Use the same time-varying waveform to compare observed and predicted taps.",
    ),
}
REQUIREMENTS = {
    "matlab.lte": ["MATLAB", "LTE Toolbox"],
    "channel.sionna": ["Sionna RT"],
    "uav.sionna": ["Sionna RT"],
}


def directory():
    root = Path(__file__).resolve().parents[2]
    if (root / "pyproject.toml").is_file() and (root / "examples").is_dir():
        return root / "examples"
    return Path(sys.prefix) / "share" / "deeptelecom" / "examples"


@lru_cache(maxsize=64)
def _document(name):
    path = directory() / (name + ".json")
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 1_400_000:
        raise ValueError("example unavailable in this installation")
    project = Project.load(path.read_bytes())
    if project.datasets or project.algorithms or project.models:
        raise ValueError("a built-in example must be self-contained")
    return project


def examples(name=None):
    if name is not None:
        if not isinstance(name, str) or name not in EXAMPLES:
            raise ValueError("unknown example")
        return dict(project=_document(name).model_dump(mode="json"))
    items = []
    for key, (category, description) in EXAMPLES.items():
        project = _document(key)
        nodes = [n for e in project.experiments for n in e.nodes]
        requirements = sorted({dep for n in nodes for dep in REQUIREMENTS.get(n.kind, [])})
        items.append(
            dict(
                id=key,
                name=project.name,
                nodes=len(nodes),
                category=category,
                description=description,
                requirements=requirements,
            )
        )
    return dict(examples=items)
