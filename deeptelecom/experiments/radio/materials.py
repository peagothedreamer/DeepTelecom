"""Scalar half-space reflection shared by the desktop preview and headless channels."""

import numpy as np

from ...channels import C


def roughness(frequency_hz, cosine, rms_mm):
    """Coherent specular field factor, DeepTelecom (arXiv:2610.14545), Eq. (4)."""
    return np.exp(-2 * (2 * np.pi * frequency_hz / C * rms_mm * 1e-3 * cosine) ** 2)


def fresnel_te(frequency_hz, cosine, material):
    """Scalar TE half-space approximation for the analytic preview, µr = 1."""
    epsilon = material.epsilonR - 1j * material.conductivitySm / (
        2 * np.pi * frequency_hz * 8.8541878128e-12
    )
    root = np.sqrt(epsilon - 1 + cosine**2)
    return (cosine - root) / (cosine + root) * roughness(frequency_hz, cosine, material.roughnessMm)
