"""Independent moving-link, cyclic-prefix and feedback checks, built without templates.

Run python -m scripts.verify_experiment_benchmark --out outputs/benchmark.
The cochannel SINR includes both transmitters. The waveform comparison isolates one
frozen serving path without interference, Doppler extrapolation or noise.
"""

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

from deeptelecom.experiments import Experiment, Project, Scene, Workspace, verify

C = 299792458.0
K = 1.380649e-23


def _node(e, node, kind, x, y, **params):
    e.add(node, kind, **params)
    e.node(node).position = [26 + x * 244, 30 + y * 270]


def _receiver(e, name, cp, row):
    branch = [
        ("cp", "ofdm.prefix", "blocks", "waveform", dict(cp=cp)),
        ("line", "channel.apply", "waveform", "waveform", {}),
        ("fft", "ofdm.demodulate", "waveform", "grid", {}),
        ("ls", "ofdm.estimate", "grid", "cfr", {}),
        ("eq", "ofdm.equalize", "cfr", "grid", {}),
        ("data", "ofdm.extract", "grid", "symbols", {}),
        ("hard", "mod.decision", "symbols", "bits", dict(order=16)),
        ("ber", "metrics.ber", "estimate", "metrics", {}),
    ]
    prev = "ifft.blocks"
    for col, (suffix, kind, port, out, params) in enumerate(branch):
        node = name + "_" + suffix
        _node(e, node, kind, col, row, **params)
        e.node(node).group = name
        e.connect(prev, node + "." + port)
        prev = node + "." + out
    e.connect("freeze.cir", name + "_line.cir").connect("pilots.pilots", name + "_ls.pilots")
    e.connect(name + "_fft.grid", name + "_eq.grid").connect("bits.bits", name + "_ber.reference")
    _node(e, name + "_evm", "metrics.evm", 8, row)
    e.connect("qam.symbols", name + "_evm.reference").connect(
        name + "_data.symbols", name + "_evm.estimate"
    )


def _control():
    e = Experiment(
        id="control",
        name="Power and burst service",
        seed=147,
        schedule=dict(
            mode="event",
            steps=1001,
            interval_s=0.001,
            events={"traffic": [0.0, 0.009, 0.082, 0.151, 0.26, 0.442, 0.831, 1.0]},
        ),
        clocks=dict(channel=0.017, sensor=0.029),
    )
    _node(
        e,
        "radio",
        "link.mobile",
        0,
        0,
        carrier_hz=2.65e9,
        bandwidth_hz=5e6,
        noise_figure_db=3.5,
        base_dbm=-4.5,
        closest_m=132.0,
        offset_m=-18.0,
        speed_m_s=61.0,
        measurement_std_db=0.0,
    )
    _node(e, "policy", "control.power", 1, 0, target_db=9.75, gain=0.32, limit_db=5.0)
    _node(
        e,
        "traffic",
        "network.queue",
        1,
        1,
        offered_bps=14.8e6,
        efficiency=0.69,
        capacity_bits=120000.0,
    )
    e.node("radio").clock = "channel"
    e.node("policy").clock = "sensor"
    e.connect("radio.snr", "policy.snr").connect("policy.action", "radio.command", delay=3)
    return e.connect("radio.snr", "traffic.snr")


def project():
    def obj(name, x, y, stop=None, **role):
        result = dict(id=name, transform=dict(position=[x, y, 2.0]), **role)
        if stop is not None:
            result["motion"] = dict(waypoints=[[stop, y, 2.0]])
        return result

    scene = Scene(
        id="road",
        name="Two transmitters and two receivers",
        format="components-v1",
        data=dict(
            frequencyGHz=3.7,
            bandwidthMHz=12.8,
            duration=3.4,
            noiseFigureDb=5.4,
            objects=[
                obj("west", 0.0, 0.0, 13.6, transmitter=dict(powerDbm=22.0)),
                obj("east", 120.0, 0.0, transmitter=dict(powerDbm=19.0)),
                obj("runner", 20.0, 0.0, 88.0, receiver=True),
                obj("reference", 58.0, 31.0, receiver=True),
            ],
        ),
    )
    e = Experiment(
        name="Isolated OFDM snapshot in an interfering network",
        scene=scene.id,
        seed=221,
        clocks=dict(channel=0.025, sample=1 / 12.8e6),
    )
    _node(e, "world", "scene.channel", 0, 0, frames=137, tones=130, path_slots=1, chunk=7)
    _node(e, "freeze", "scene.taps", 1, 0, frame=91, station=0, receiver=0, lags=8, kernel="linear")
    _node(e, "bits", "bits.source", 2, 0, count=2044)
    _node(e, "qam", "mod.qam", 3, 0, order=16)
    _node(e, "grid", "ofdm.grid", 4, 0, nfft=80, fs=12.8e6, fc=3.7e9, guard=3, null_dc=True)
    _node(e, "pilots", "ofdm.pilots", 5, 0, count=2)
    _node(e, "ifft", "ofdm.modulate", 6, 0)
    e.bindings = {"freeze.fs": "grid.fs"}
    e.connect("world.paths", "freeze.paths").connect("bits.bits", "qam.bits")
    e.connect("qam.symbols", "grid.symbols").connect("grid.grid", "pilots.grid")
    e.connect("pilots.grid", "ifft.grid")
    _receiver(e, "guarded", 8, 1)
    _receiver(e, "unguarded", 0, 2)
    return Project(
        id="benchmark",
        name="Mobility, delay and service",
        scenes=[scene],
        experiments=[e, _control()],
    )


def _check(actual, expected, tolerance):
    a, b = np.asarray(actual), np.asarray(expected)
    if a.shape != b.shape or not a.size:
        raise ValueError(f"benchmark shape mismatch {a.shape} vs {b.shape}")
    error = float(np.max(np.abs(a - b)))
    if not math.isfinite(error):
        raise ValueError("nonfinite benchmark error")
    return dict(max_abs_error=error, atol=tolerance, passed=error <= tolerance)


def _radio(p, read):
    scene = p.scenes[0].data
    e = p.experiment()
    params = e.node("world").params
    fc = scene["frequencyGHz"] * 1e9
    bw = scene["bandwidthMHz"] * 1e6
    times = np.arange(params["frames"]) * e.clocks.channel
    tx, rx = scene["objects"][:2], scene["objects"][2:]

    def positions(items):
        start = np.array([item["transform"]["position"] for item in items])
        end = np.array(
            [
                item["motion"]["waypoints"][0] if "motion" in item else pos
                for item, pos in zip(items, start, strict=True)
            ]
        )
        speed = (end - start) / scene["duration"]
        return start + times[:, None, None] * speed, speed

    a, va = positions(tx)
    b, vb = positions(rx)
    offset = b[:, :, None] - a[:, None, :]
    distances = np.linalg.norm(offset, axis=-1)
    delay = distances / C
    radial = (offset * (vb[:, None] - va[None, :])).sum(axis=-1) / distances
    tones = params["tones"]
    freqs = fc + (np.arange(tones) - tones // 2) * bw / tones
    mag = C / (4 * np.pi * fc * distances)
    field = mag[..., None] * np.exp(-2j * np.pi * freqs * delay[..., None])
    power = mag**2 * np.array([10 ** (node["transmitter"]["powerDbm"] / 10) for node in tx])
    noise = 1000 * K * 290 * bw * 10 ** (scene["noiseFigureDb"] / 10)
    sinr = 10 * np.log10(power / (power[..., ::-1] + noise))
    paths = read("world", "paths")[:, :, :, 0]
    checks = dict(
        positions_m=_check(read("world", "trajectory"), b, 1e-11),
        delay_s=_check(paths[..., 2], delay, 1e-16),
        doppler_hz=_check(paths[..., 3], -fc / C * radial, 1e-9),
        cfr=_check(read("world", "cfr"), field, 1e-13),
        sinr_db=_check(read("world", "sinr"), sinr, 1e-9),
    )
    select = e.node("freeze").params
    idx = tuple(select[k] for k in ("frame", "receiver", "station"))
    lag = delay[idx] * e.node("grid").params["fs"]
    h = field[idx][tones // 2] * np.maximum(0.0, 1 - np.abs(np.arange(select["lags"]) - lag))
    checks["linear_FIR"] = _check(read("freeze", "cir")[0], h, 1e-13)
    report = dict(
        links=4,
        frames=len(times),
        tones=tones,
        snapshot_lag_samples=float(lag),
        switches=int(np.count_nonzero(np.diff(np.argmax(sinr[:, 0, :], axis=1)))),
        checks=checks,
    )
    n = e.node("grid").params["nfft"]
    pilots = read("pilots", "pilots")
    active = np.flatnonzero(abs(pilots[0]) > 0)
    bits = read("bits", "bits")
    ideal = read("qam", "symbols")
    for branch in ("guarded", "unguarded"):
        wave = read(branch + "_cp", "waveform")
        cp = e.node(branch + "_cp").params["cp"]
        y = np.convolve(wave, h)[: len(wave)]
        checks[branch + "_iq"] = _check(read(branch + "_line", "waveform"), y, 1e-13)
        blocks = y.reshape(-1, n + cp)[:, cp:]
        bins = np.fft.fftshift(np.fft.fft(blocks, axis=1), axes=1)[:, active] / np.sqrt(n)
        estimate = np.mean(bins[: len(pilots)] / pilots[:, active], axis=0)
        recovered = (bins[len(pilots) :] / estimate).ravel()
        checks[branch + "_symbols"] = _check(read(branch + "_data", "symbols"), recovered, 1e-9)
        # Nearest PAM level with Gray labels. Real and imaginary axes are MSB-first.
        axes = np.column_stack((recovered.real, recovered.imag)) * np.sqrt(10)
        labels = np.argmin(abs(axes[..., None] - [3.0, 1.0, -1.0, -3.0]), axis=-1)
        decoded = np.array([[0, 0], [0, 1], [1, 1], [1, 0]])[labels].ravel()
        errors = int(np.count_nonzero(decoded != bits))
        evm = float(np.linalg.norm(recovered - ideal) / np.linalg.norm(ideal))
        checks[branch + "_ber"] = _check(
            read(branch + "_ber", "metrics"), [errors / len(bits), errors, len(bits)], 1e-13
        )
        checks[branch + "_evm"] = _check(read(branch + "_evm", "metrics"), [evm, evm**2], 1e-9)
        report[branch] = dict(cp=cp, bits=len(bits), errors=errors, evm=evm)
    report["passed"] = (
        all(item["passed"] for item in checks.values())
        and report["switches"] > 0
        and report["guarded"]["errors"] == 0
        and report["guarded"]["evm"] < 1e-9
        and report["unguarded"]["evm"] > 1e-3
    )
    return report


def _feedback(p, read):
    """Independent dense millisecond timeline. No priority queue or ring buffer."""
    e = p.experiment("control")
    r, c, q = [e.node(node).params for node in ("radio", "policy", "traffic")]
    dt = e.schedule.interval_s
    rc, cc = round(e.clocks.channel / dt), round(e.clocks.sensor / dt)
    events = {round(s / dt) for s in e.schedule.events["traffic"]}
    delay = next(a.delay for a in e.edges if a.target == "radio.command")
    radio, control, traffic = [], [], []
    action = service = balance = last = 0.0
    noise_w = K * 290 * r["bandwidth_hz"] * 10 ** (r["noise_figure_db"] / 10)
    for k in range(e.schedule.steps):
        t = k * dt
        if k % rc == 0:
            distance = math.hypot(r["offset_m"] + r["speed_m_s"] * t, r["closest_m"])
            applied = 0.0 if k < delay * rc else control[(k - delay * rc) // cc][1]
            power = r["base_dbm"] + applied
            gain = (C / (4 * math.pi * r["carrier_hz"] * distance)) ** 2
            snr = 10 * math.log10(10 ** ((power - 30) / 10) * gain / noise_w)
            radio.append((t, distance, power, snr, snr))
        if k % cc == 0:
            limit = c["limit_db"]
            action = min(limit, max(-limit, action + c["gain"] * (c["target_db"] - snr)))
            control.append((t, action))
        if k in events:
            span = (k - last) * dt
            arrivals = q["offered_bps"] * span
            sent = min(balance + arrivals, service * span)
            balance += arrivals - sent
            dropped = max(0.0, balance - q["capacity_bits"])
            balance -= dropped
            service = q["efficiency"] * r["bandwidth_hz"] * math.log2(1 + 10 ** (snr / 10))
            traffic.append((t, balance, sent, dropped, service))
            last = k
    checks = {}
    for node, rows, fields, limit in (
        ("radio", radio, ["time_s", "range", "power", "true_snr", "snr"], 1e-9),
        ("policy", control, ["time_s", "action"], 1e-9),
        ("traffic", traffic, ["time_s", "backlog", "sent", "dropped", "rate"], 1e-6),
    ):
        for i, port in enumerate(fields):
            checks[node + "." + port] = _check(
                read(node, port).ravel(), np.array(rows)[:, i], 1e-12 if port == "time_s" else limit
            )
    dropped = float(read("traffic", "dropped").sum())
    sent = float(read("traffic", "sent").sum())
    backlog = float(read("traffic", "backlog").ravel()[-1])
    checks["bit_balance"] = _check(sent + dropped + backlog, q["offered_bps"] * last * dt, 1e-6)
    return dict(
        radio_ticks=len(radio),
        control_ticks=len(control),
        service_events=len(traffic),
        command_delay_s=delay * rc * dt,
        dropped=dropped,
        sent=sent,
        backlog=backlog,
        checks=checks,
        passed=sent > 0 and dropped > 0 and all(v["passed"] for v in checks.values()),
    )


def _negative(ws, p):
    problems = {}
    for key, experiment, pattern in [
        ("receiver_range", "main", "freeze: Invalid receiver index or scene axis"),
        ("clock", "main", "channel clock"),
        ("memory", "main", "budget"),
        ("cycle", "control", "zero-delay cycle"),
        ("future_event", "control", "exceed horizon"),
        ("truth_as_observation", "control", "type/unit/axes"),
    ]:
        variant = p.model_copy(deep=True)
        e = variant.experiment(experiment)
        if key == "receiver_range":
            e.node("freeze").params["receiver"] = len(variant.scenes[0].data["objects"])
        elif key == "clock":
            e.clocks.channel *= 2
        elif key == "memory":
            e.budget.memory_bytes = 4096
        elif key == "cycle":
            next(a for a in e.edges if a.delay).delay = 0
        elif key == "future_event":
            e.schedule.events["traffic"].append(1.2)
        else:
            next(a for a in e.edges if a.target == "policy.snr").source = "radio.true_snr"
        try:
            ws.prepare(variant, experiment)
        except ValueError as exc:
            problems[key] = dict(error=str(exc), passed=pattern in str(exc))
        else:
            problems[key] = dict(passed=False)
    return problems


def benchmark(out, *, cli=True):
    out.mkdir(parents=True, exist_ok=False)
    p = project()
    path = out / "benchmark.json"
    path.write_text(p.model_dump_json(indent=2), encoding="utf8")
    ws = Workspace(out)
    rev = ws.save(p, 0)
    negative = _negative(ws, p)
    report = dict(
        version=1,
        negative=negative,
        physicalValidation="unvalidated",
        validationLevel="simulation",
        benchmark_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        definition_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        assumptions=[
            "Isotropic LOS at 3.7 GHz. Network SINR treats the second station as interference.",
            "Frozen direct path only in the waveform experiment. Two-tap linear fractional delay.",
            "Both prefixes see identical information and pilot symbols. No added noise or interferer.",
            "Power control uses a separate flat AWGN experiment with exact SNR observations.",
        ],
    )
    for eid, evaluate in (("main", _radio), ("control", _feedback)):
        r = ws.dispatch(dict(action="run", projectId=p.id, experimentId=eid, revision=rev))
        folder = ws.directory(p.id) / "runs" / r["runId"]
        integrity = verify(folder, r["sha256"])

        def read(node, port, folder=folder, r=r):
            return np.load(
                folder / (r["outputs"][node][port]["ref"][7:] + ".npy"), allow_pickle=False
            )

        result = evaluate(p, read)
        result["sdk"] = integrity
        current = json.loads((folder / "run.json").read_bytes())["environment"]
        result["sdk"]["source_sha256"] = current["source_sha256"]
        if cli:
            cmd = [sys.executable] + (["-I"] if sys.flags.isolated else [])
            run = json.loads(
                subprocess.run(
                    cmd
                    + [
                        "-m",
                        "deeptelecom",
                        "experiment",
                        "run",
                        str(path),
                        "--experiment",
                        eid,
                        "--out",
                        str(out),
                    ],
                    check=True,
                    capture_output=True,
                    timeout=120,
                ).stdout
            )
            result["cli"] = verify(Path(run["folder"]), run["sha256"])
            other = json.loads((Path(run["folder"]) / "run.json").read_bytes())["environment"]
            result["cli"]["source_sha256"] = other["source_sha256"]
            result["identical_environment"] = current == other
            expected = json.loads(json.dumps(r["outputs"]))
            result["identical_outputs"] = run["outputs"] == expected
            result["changed_outputs"] = [
                f"{n}.{k}"
                for n, items in expected.items()
                for k, v in items.items()
                if run["outputs"].get(n, {}).get(k) != v
            ]
            result["passed"] &= result["identical_outputs"] and result["identical_environment"]
        report[eid] = result
    report["passed"] = all(r["passed"] for r in negative.values()) and all(
        report[k]["passed"] for k in ("main", "control")
    )
    (out / "acceptance.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Fresh local workspace")
    report = benchmark(parser.parse_args().out)
    for key in ("main", "control", "negative"):
        print(key, json.dumps(report[key], allow_nan=False))
    raise SystemExit(0 if report["passed"] else 1)
