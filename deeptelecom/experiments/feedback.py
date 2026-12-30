"""Causal examples. Only the simulator knows true range or received power."""

import math

import numpy as np
from pydantic import Field
from scipy.constants import Boltzmann

from ..propagation_calibration import free_space_db
from .contracts import Definition, Params, Port, Spec


class Mobile(Params):
    carrier_hz: float = Field(default=3.5e9, ge=1e8, le=300e9)
    bandwidth_hz: float = Field(default=20e6, ge=1, le=100e6)
    noise_figure_db: float = Field(default=6, ge=0, le=40)
    base_dbm: float = Field(default=0, ge=-100, le=55)
    closest_m: float = Field(default=80, ge=10, le=1e6)
    offset_m: float = Field(default=-30, ge=-1e6, le=1e6)
    speed_m_s: float = Field(default=20, ge=-1000, le=1000)
    measurement_std_db: float = Field(default=0.5, ge=0, le=40)


class Integral(Params):
    target_db: float = Field(default=12, ge=-100, le=100)
    gain: float = Field(default=0.5, ge=0, le=2)
    limit_db: float = Field(default=20, ge=0, le=50)


class Queue(Params):
    offered_bps: float = Field(default=40e6, ge=0, le=1e12)
    efficiency: float = Field(default=0.65, ge=0, le=1)
    capacity_bits: float = Field(default=2e6, gt=0, le=1e12)


def fluid(p, dt, backlog, rate):
    work = backlog + p.offered_bps * dt
    sent = np.minimum(work, rate * dt)
    remaining = work - sent
    next_backlog = np.minimum(remaining, p.capacity_bits)
    return sent, next_backlog, remaining - next_backlog


def capacity(p, bandwidth, snr_db):
    return p.efficiency * bandwidth * np.logaddexp(0, snr_db * math.log(10) / 10) / math.log(2)


def _port(kind, unit, role="observation"):
    return Port(kind, unit, ("value",), role)


def _spec(p, **kwargs):
    return Spec(p.kind, p.unit, p.axes, (1,), "float64", p.role, **kwargs)


def _values(**fields):
    return {name: np.asarray([value], dtype=float) for name, value in fields.items()}


COMMAND = _port("Action", "dB", "prediction")
SNR = _port("Observation", "dB")
LINK = dict(
    snr=SNR,
    range=_port("State", "m", "ground_truth"),
    true_snr=_port("State", "dB", "ground_truth"),
    power=_port("State", "dBm", "ground_truth"),
)
SERVICE = dict(
    backlog=_port("Metrics", "bit"),
    sent=_port("Metrics", "bit"),
    dropped=_port("Metrics", "bit"),
    rate=_port("Metrics", "bit/s"),
)


def _link_specs(p, _):
    if p.bandwidth_hz > p.carrier_hz * 0.1:
        raise ValueError("this flat link requires bandwidth <= 10% of carrier")
    return {
        k: _spec(port, fc=p.carrier_hz, attrs={"bandwidth_hz": p.bandwidth_hz})
        for k, port in LINK.items()
    }


def _link(p, x, c):
    distance = math.hypot(p.closest_m, p.offset_m + p.speed_m_s * c.time_s)
    loss = free_space_db([distance], p.carrier_hz)[0]
    noise = 10 * math.log10(Boltzmann * 290 * p.bandwidth_hz * 1000) + p.noise_figure_db
    power = p.base_dbm + x["command"][0]
    true_snr = power - loss - noise
    return _values(
        snr=true_snr + c.rng.normal(scale=p.measurement_std_db),
        range=distance,
        true_snr=true_snr,
        power=power,
    )


def _control(p, x, c):
    error = p.target_db - x["snr"][0]
    command = c.state.get("command", 0.0) + p.gain * error
    c.state["command"] = max(-p.limit_db, min(command, p.limit_db))
    return _values(action=c.state["command"])


def _queue_specs(_, x):
    bandwidth = x["snr"].attrs.get("bandwidth_hz")
    if not bandwidth or bandwidth <= 0:
        raise ValueError("queue needs the observed channel bandwidth")
    return {k: _spec(port) for k, port in SERVICE.items()}


def _queue(p, x, c):
    # Integrate the elapsed interval at its previous service rate, never the one just observed.
    dt = c.time_s - c.state.get("time_s", c.time_s)
    sent, backlog, dropped = fluid(p, dt, c.state.get("backlog", 0.0), c.state.get("rate", 0.0))
    bandwidth = c.inputs["snr"].attrs["bandwidth_hz"]
    rate = capacity(p, bandwidth, x["snr"][0])
    c.state.update(time_s=c.time_s, backlog=backlog, rate=rate)
    return _values(backlog=backlog, sent=sent, dropped=dropped, rate=rate)


def definitions():
    options = dict(causal=True, stateful=True, cacheable=False)
    return [
        Definition(
            "link.mobile",
            "Moving free-space link",
            "Propagation",
            Mobile,
            dict(command=COMMAND),
            LINK,
            _link_specs,
            _link,
            "simulator",
            (
                "Isotropic Friis far-field loss, straight-line motion, 290 K kTB noise.",
                "No interference. Independent Gaussian SNR measurement error in dB.",
                "Transmitter applies the most recent delayed command relative to base power.",
            ),
            ("numpy", "scipy"),
            feedback=dict(command=_spec(COMMAND)),
            **options,
        ),
        Definition(
            "control.power",
            "Integral power control",
            "Control",
            Integral,
            dict(snr=SNR),
            dict(action=COMMAND),
            lambda p, x: dict(action=_spec(COMMAND)),
            _control,
            "controller",
            ("One clipped integral update per observation tick. Initial command is 0 dB.",),
            **options,
        ),
        Definition(
            "network.queue",
            "Finite fluid queue",
            "Network",
            Queue,
            dict(snr=SNR),
            SERVICE,
            _queue_specs,
            _queue,
            "simulator",
            (
                "Fluid arrivals and service at scaled Shannon AWGN capacity from the previous SNR.",
                "Sent and dropped bits cover the preceding network interval. Fractional bits allowed.",
            ),
            **options,
        ),
    ]
