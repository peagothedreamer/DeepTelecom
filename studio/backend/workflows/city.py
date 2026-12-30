import shutil

from ..cache import Cache
from ..geography import (
    city_sources,
    coordinates,
    partition_munich_ground,
    prepare_mesh,
    render_layers,
    source_xml,
)
from ..job import Job, digest, read_json
from ..radio import run_link

# One native BVH, private to this worker. Never serialize a pointer or warm a failed run.
_RESIDENT = {}


def _draw_layers(job, groups, asset):
    # Single meshes can be copied directly. Only cache expensive multi-PLY merges.
    if all(len(files) == 1 for files in groups.values()):
        return render_layers(job, groups)
    entry = Cache(job, "city-meshes", {"asset": asset.digest, "labels": list(groups)})
    prior = entry.load()
    folder = job.path / "_private" / "view"
    if prior is None:
        result = render_layers(job, groups)
        entry.store(folder)
        return result
    shutil.copytree(prior, folder)
    return [
        dict(
            label=label,
            url=f"/api/jobs/{job.path.name}/mesh/{i}",
            sha256=digest(folder / f"{i}.ply"),
        )
        for i, label in enumerate(groups)
    ]


def _links(job, c, local, asset):
    from deeptelecom.bundle import runtime, sionna_field_inputs

    fields = Cache(
        job,
        "city-rays",
        dict(config=sionna_field_inputs(c), scene=asset.digest, sdk=runtime(c)),
    )
    prior = fields.load()
    acceleration = None
    proof = None
    if prior is None and local is not None:
        proof = Cache(job, "city-bvh", {"asset": local.digest})
        acceleration = {}
        if _RESIDENT.get("key") == proof.key and not job.force_recompute:
            verified = proof.load()
            if verified is not None and proof.source_id == _RESIDENT.get("id"):
                acceleration = _RESIDENT["scene"]
        _RESIDENT.clear()
    total = len(c.transmitters) * len(c.receivers)
    stage = (
        "Sionna CPU · Cached paths and link budget"
        if prior is not None
        else "Sionna CPU · City ray tracing"
    )
    job.progress(None, stage, completed=0, total=total, unit="links")
    data = run_link(job, c, "links", local=local, rays=prior, acceleration=acceleration)
    job.progress(None, stage, completed=total, total=total, unit="links")
    receipt = read_json(job.path / "links" / "run_manifest.json")
    if prior is None:
        if receipt.get("cache") is not None:
            raise ValueError("Unexpected city field source")
        fields.store(job.path / "links")
    else:
        source = read_json(prior / "run_manifest.json")
        if receipt.get("cache") != {
            "run_id": source["run_id"],
            "manifest_sha256": digest(prior / "run_manifest.json"),
        }:
            raise ValueError("SDK could not confirm the cached city fields")
    if proof is not None and acceleration:
        reused = read_json(job.path / "links" / "metadata.json").get("acceleration_reused")
        job.log("City BVH · " + ("reused" if reused else "built"))
        record = job.write("_private/bvh/scene.json", {"asset": local.digest})
        proof.store(record.parent)
        _RESIDENT.update(id=job.path.name, key=proof.key, scene=acceleration)
    return data


def fields():
    options = city_sources()
    return [
        dict(
            key="source",
            label="Geographic model",
            zh="地理模型",
            default=options[0],
            options=options,
        ),
        dict(
            key="frequency",
            label="Carrier",
            zh="载频",
            default=3.5,
            min=1,
            max=10,
            step=0.1,
            unit="GHz",
        ),
        dict(
            key="power",
            label="Power per BS",
            zh="每站发射功率",
            default=30.0,
            min=-30,
            max=60,
            step=1,
            unit="dBm",
        ),
        dict(
            key="material",
            label="Replace concrete",
            zh="混凝土替换为",
            default="Original",
            options=["Original", "brick", "glass", "wood"],
        ),
        dict(key="depth", label="Reflection order", zh="反射阶数", default=1, min=0, max=2),
        dict(
            key="coordinates",
            label="ENU coordinates",
            zh="收发坐标",
            default="Scene defaults",
            maxLength=5000,
        ),
    ]


def run(job: Job, params: dict) -> dict:
    import numpy as np

    import deeptelecom as dt

    source = params["source"]
    job.progress(0.04, "Importing local geographic geometry and radio materials")
    xml = source_xml(source)
    original, asset, groups = prepare_mesh(xml, params["material"], job.path / "_private")
    native = source == "Munich" and params["material"] == "Original"
    solver_asset, subdivision = asset, None
    if source == "Munich" and not native:
        solver_asset, subdivision = partition_munich_ground(job.path / "_private")
        job.check(
            "Munich planar ground subdivision",
            solver_asset.materials == asset.materials and solver_asset.geometry != asset.geometry,
            "2 → 8192 ground triangles · same bounds, height and material",
        )
    inventory = {k: len(v) for k, v in groups.items()}
    job.write(
        "scene.json",
        dict(
            source=source,
            original=original.digest,
            sha256=asset.digest,
            geometry=asset.geometry,
            materials=asset.materials,
            inventory=inventory,
            solverScene="munich" if native else "local",
            solverAssetSha256=solver_asset.digest,
            solverGeometry=solver_asset.geometry,
            groundTessellation=subdivision,
        ),
    )
    job.check(
        "Geometry and material bindings",
        asset.geometry == original.geometry and bool(groups),
        f"{sum(inventory.values())} mesh objects · {len(inventory)} materials",
    )
    tx, rx = coordinates(source, params["coordinates"])
    job.write("station-layout.json", {"tx_m": tx, "rx_m": rx, "axes": "east north up", "unit": "m"})
    c = dt.load_config("configs/reflector.yaml")
    c.radio.frequency_hz = params["frequency"] * 1e9
    c.radio.power_dbm = params["power"]
    c.radio.bandwidth_hz = c.radio.sample_rate_hz = 100e6
    c.radio.subcarriers = 17
    c.scene = (
        dt.SceneSpec(id="munich")
        if native
        else dt.SceneSpec(id="local", asset_sha256=solver_asset.digest)
    )
    c.transmitters = [dt.Transmitter(name=f"BS-{i + 1:02}", position_m=p) for i, p in enumerate(tx)]
    c.receivers = [dt.Receiver(name=f"UE-{i + 1:02}", position_m=p) for i, p in enumerate(rx)]
    c.solver.samples = 65536
    c.solver.max_depth = params["depth"]
    c.solver.max_paths = 512
    c.propagation.specular = bool(params["depth"])
    c.solver.deterministic = True
    job.progress(None, f"Validating city inputs · {len(tx)} base stations × {len(rx)} receivers")
    d = _links(job, c, None if native else solver_asset, solver_asset)
    mask = d["valid"]
    job.check(
        "Both station axes",
        mask.shape[:2] == (len(rx), len(tx))
        and np.allclose(d["tx_m"], tx)
        and np.allclose(d["rx_m"], rx),
        str(mask.shape),
    )
    job.check(
        "Nonempty ray solution at every station",
        mask.any(axis=(0, 2)).all(),
        f"{mask.sum()} paths across {int(mask.any(axis=2).sum())} detected links",
    )
    job.progress(0.82, "Reading interaction vertices, power and delay")
    paths = []
    for r, t, p in zip(*np.where(mask), strict=True):
        gain = float(20 * np.log10(max(1e-20, abs(d["cir"][r, 0, t, 0, p]))))
        reflected = d["interactions"][:, r, t, p] != 0
        vertices = d["vertices"][:, r, t, p][reflected].tolist()
        paths.append(
            dict(
                points=[tx[t], *vertices, rx[r]],
                gainDb=gain,
                delayNs=float(d["tau_s"][r, t, p] * 1e9),
                station=int(t),
                receiver=int(r),
            )
        )
    job.write("paths.json", paths)
    job.progress(0.93, "Preparing material layers for the 3D viewport")
    layers = _draw_layers(job, groups, asset)

    def devices(items):
        return [dict(id=n.name, position=n.position_m) for n in items]

    series = []
    for t, station in enumerate(c.transmitters):
        power = d["power_dbm"][:, t]
        keep = np.isfinite(power)
        series.append(
            dict(
                label=station.name,
                xLabel="Receiver index",
                yLabel="Power (dBm)",
                x=(np.flatnonzero(keep) + 1).tolist(),
                y=power[keep].tolist(),
            )
        )
    return dict(
        metrics=[
            dict(label="Base stations", value=len(tx)),
            dict(label="Receivers", value=len(rx)),
            dict(label="Materials", value=len(groups)),
            dict(label="Solved paths", value=len(paths)),
        ],
        series=series,
        city=dict(
            meshes=layers,
            stations=devices(c.transmitters),
            receivers=devices(c.receivers),
            paths=sorted(paths, key=lambda p: p["gainDb"], reverse=True)[:500],
        ),
        notes=[
            f"{source} · {sum(inventory.values())} PLY meshes. Material classes: {', '.join(groups)}.",
            "Radio materials and BS placements are simulation inputs. Additional BS coordinates in a local profile are hypothetical sites.",
            "Power omits undetected links. The 3D overlay draws at most the 500 strongest paths.",
            *(
                ["Munich uses the SDK city material reference and planar ground checks."]
                if native
                else [
                    "The material override subdivides the Munich ground plane into 8192 triangles in a private solver copy."
                ]
                if subdivision
                else []
            ),
        ],
    )
