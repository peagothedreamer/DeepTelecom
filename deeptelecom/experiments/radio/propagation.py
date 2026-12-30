"""Single-wavelength analytic links and path-resolved atmospheric attenuation.

Free-space spreading follows Friis, DOI 10.1109/JRPROC.1946.234568.
The grounded image has the same two segment lengths as a specular bounce.
The complex TE coefficient and roughness factor are shared with Studio.
"""

from dataclasses import replace
from math import atan2, degrees
from typing import Literal

import numpy as np
from pydantic import Field

from ...channels import C
from ...signal_channel import free_space_path
from ...weather import WeatherConfig, path_attenuation_db
from ..contracts import Definition, Params, Port
from ..surfaces import Material
from .channel import CIR, Clock, Interpolation, fir_spec, taps
from .contracts import METRICS, metrics, spec
from .materials import fresnel_te

LOSS = Port("Channel", "dB", ("path", "mechanism"), "ground_truth")


class FreeSpace(Clock, Interpolation):
    distance_m: float = Field(
        100.0, gt=0, le=1.0e6, description="Horizontal transmitter-receiver separation (m)"
    )
    tx_height_m: float = Field(2.0, ge=0, le=1.0e5, description="Transmitter above ground (m)")
    rx_height_m: float = Field(2.0, ge=0, le=1.0e5, description="Receiver above ground (m)")


class TwoRay(FreeSpace):
    surface: Material | None = Field(
        None,
        description="Optional half-space TE material. Omit to use the supplied constant coefficient.",
    )
    gamma_real: float = Field(
        -0.5, ge=-1, le=1, description="Real part of constant field reflection coefficient"
    )
    gamma_imag: float = Field(
        0.0, ge=-1, le=1, description="Imaginary part of constant field reflection coefficient"
    )


class Weather(WeatherConfig, Params):
    enabled: bool = True
    elevation_mode: Literal["fixed", "auto"] = "auto"


def _geometry(p):
    x, tx, rx = p.distance_m, p.tx_height_m, p.rx_height_m

    def link(height):
        return free_space_path(
            [0.0, 0.0, height], [x, 0.0, rx], sample_rate_hz=p.fs, carrier_frequency_hz=p.fc
        )

    direct = link(tx)
    if direct.distance_m < C / p.fc:
        raise ValueError("Free-space separation must exceed one wavelength")
    rays = [direct]
    gains = [direct.gain]
    lengths = [[direct.distance_m, 0.0]]
    angles = [[degrees(atan2(rx - tx, x)), 0.0]]
    model = "direct"
    if isinstance(p, TwoRay):
        if not tx or not rx:
            raise ValueError("A ground bounce needs positive antenna heights")
        image = link(-tx)
        gamma = complex(p.gamma_real, p.gamma_imag)
        if abs(gamma) > 1:
            raise ValueError("A passive reflector requires |gamma| <= 1")
        model = "constant"
        if p.surface is not None:
            if gamma != -0.5:
                raise ValueError(
                    "Do not combine a scalar reflection coefficient and Fresnel factor"
                )
            model = "fresnel_te"
            gamma = fresnel_te(p.fc, (tx + rx) / image.distance_m, p.surface.at(p.fc / 1e9))
        rays.append(image)
        gains.append(image.gain * gamma)
        a = image.distance_m * tx / (tx + rx)
        lengths.append([a, image.distance_m - a])
        theta = degrees(atan2(tx + rx, x))
        angles.append([-theta, theta])
    meta = {
        "segments_m": lengths,
        "elevations_deg": angles,
        "reflection": model,
        "weather_applied": False,
    }
    return [r.delay_seconds for r in rays], gains, meta


def _link_spec(p, x):
    delays, _, info = _geometry(p)
    return {"cir": fir_spec(p, delays, [0.0] * len(delays), attrs=info)}


def _link(p, x, ctx):
    delays, gains, _ = _geometry(p)
    return {"cir": taps(delays, gains, p.fs, p.pad, ctx.outputs["cir"].shape[1])}


def _loss(p, source):
    if source.attrs.get("weather_applied"):
        raise ValueError("Weather loss already included in the channel")
    if not {"segments_m", "elevations_deg"} <= source.attrs.keys():
        raise ValueError("Weather requires physical path segments before superposition")
    if (
        source.attrs.get("reflection") == "fresnel_te"
        and p.rain_rate_mm_h
        and p.polarization_tilt_deg
    ):
        raise ValueError("Ground TE reflection requires horizontal rain polarization")
    lengths = np.asarray(source.attrs["segments_m"])
    angles = np.asarray(source.attrs["elevations_deg"])
    if lengths.ndim != 2 or lengths.shape != angles.shape or lengths.shape[0] != source.shape[0]:
        raise ValueError("Expected per-path segment lengths and elevation angles")
    return path_attenuation_db(source.fc, lengths, p, elevation_deg=angles, segment_axis=1)


def _weather_spec(p, x):
    src = x["cir"]
    _loss(p, src)
    return {
        "cir": replace(
            src,
            attrs=src.attrs | {"weather_applied": p.enabled, "weather": p.model_dump(mode="json")},
        ),
        "loss": spec(
            LOSS,
            (src.shape[0], 3),
            "float64",
            source=src,
            attrs={"names": ["gas", "rain", "fog"], "basis": "one-way power loss"},
        ),
    }


def _weather(p, x, ctx):
    loss = _loss(p, ctx.inputs["cir"])
    return {"cir": x["cir"] * 10 ** (-loss.total[:, None] / 20), "loss": np.stack(loss, axis=1)}


def _metrics(p, x, ctx):
    h = x["cir"]
    impulse = h.sum(axis=0)
    return {
        "metrics": np.array(
            [
                abs(h.sum()) ** 2,
                np.sum(abs(h.sum(axis=1)) ** 2),
                np.vdot(impulse, impulse).real,
            ]
        )
    }


def definitions():
    spreading = "Isotropic scalar far-field Friis. Absolute phase referenced to carrier, geometric delay in seconds. Interpolation is applied only to the complex envelope."
    return [
        Definition(
            "channel.friis",
            "Free space",
            "Propagation",
            FreeSpace,
            {},
            {"cir": CIR},
            _link_spec,
            _link,
            purpose="source",
            assumptions=(spreading,),
        ),
        Definition(
            "channel.two_ray",
            "Direct and ground-reflected paths",
            "Propagation",
            TwoRay,
            {},
            {"cir": CIR},
            _link_spec,
            _link,
            purpose="source",
            assumptions=(
                spreading,
                "Flat ground and one image. Constant coefficient or TE dielectric half-space evaluated at carrier, ignoring slab thickness. Rayleigh coherent roughness factor, no diffuse power.",
            ),
        ),
        Definition(
            "channel.weather",
            "Gas, rain and fog",
            "Propagation",
            Weather,
            {"cir": CIR},
            {"cir": CIR, "loss": LOSS},
            _weather_spec,
            _weather,
            purpose="simulator",
            assumptions=(
                "Uniform one-way ITU-R P.676-13, P.838-3 and P.840-9. Sum segment losses in dB. Multiply voltage by 10^(-loss/20) once. No refractive phase or weather scattering.",
            ),
        ),
        Definition(
            "metrics.link",
            "Channel power gains",
            "Metrics",
            Params,
            {"cir": CIR},
            {"metrics": METRICS},
            lambda p, x: {
                "metrics": metrics(
                    ("carrier_gain", "1"), ("path_power_sum", "1"), ("mean_spectral_gain", "1")
                )
            },
            _metrics,
            purpose="evaluator",
            assumptions=(
                "Instantaneous at t=0. Coherent carrier power, incoherent sum over FIR rows and full digital-band mean by Parseval. The second is a physical path sum only for path-resolved inputs. TDL rows represent Doppler lines.",
            ),
        ),
    ]
