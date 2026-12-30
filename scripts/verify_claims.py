"""Check the local claims register. --partial-root adds an offline metadata audit."""

import argparse
import ast
import hashlib
import json
import re
import tomllib
import zipfile
from pathlib import Path

import yaml

import deeptelecom as dt
from deeptelecom.datasets import release
from deeptelecom.datasets.tensors import SCHEMAS, parse_json
from deeptelecom.experiments import Experiment, Project, Spec
from deeptelecom.experiments.engine import source_digest
from deeptelecom.experiments.registry import WEB_KINDS, builtin_registry

ROOT = Path(__file__).resolve().parents[1]


def _same(name, expected, *values):
    if any(type(v) is not type(expected) or v != expected for v in values):
        raise ValueError(f"Conflicting {name}")


def _windows_notices(profile):
    """Confirm attribution and the review gate without conferring redistribution rights."""
    _same("desktop runtime review", "pending", profile["review"])
    _same("desktop publication", False, profile["publication_authorized"])
    source = "https://github.com/astral-sh/python-build-standalone/"
    _same("runtime release", source + "releases/tag/" + profile["build"], profile["source"])
    _same(
        "runtime recipe",
        source + "blob/" + profile["build"] + "/cpython-windows/build.py",
        profile["recipe"],
    )
    notices = profile["notices"]
    directory = ROOT / "studio/release/notices"
    _same("supplementary notices", set(notices), {p.stem for p in directory.glob("*.txt")})
    if len(notices) < 9:
        raise ValueError("incomplete Windows runtime notices")
    native = {}

    def bind(files):
        if not files or native.keys() & files.keys():
            raise ValueError("empty or duplicate native runtime binding")
        for name, sha in files.items():
            if (
                not name.startswith("runtime/")
                or ".." in name
                or not re.fullmatch("[0-9a-f]{64}", sha)
            ):
                raise ValueError("unexpected runtime path or digest")
        native.update(files)

    for name, item in notices.items():
        if (
            not re.fullmatch(r"[a-z0-9]+-[0-9.]+", name)
            or not item["license"]
            or not item["source"].startswith("https://github.com/")
        ):
            raise ValueError("missing runtime notice attribution")
        text = (directory / (name + ".txt")).read_bytes().replace(b"\r\n", b"\n")
        _same(name + " notice digest", item["sha256_lf"], hashlib.sha256(text).hexdigest())
        bind(item["files"])

    vc = profile["microsoft_vc"]
    _same("Microsoft runtime review", "pending", vc["review"])
    _same("Microsoft redistribution", False, vc["redistribution_authorized"])
    _same("local build scope", "local_private_build_on_existing_machine", vc["evaluated_scope"])
    _same("Visual Studio entitlement", "not_verified", vc["visual_studio_entitlement"])
    _same("transfer to other users", "blocked_pending_review", vc["transfer_to_others"])
    if not vc["open_check"] or not all(
        vc[k].startswith("https://learn.microsoft.com/") for k in ("source", "redist_list")
    ):
        raise ValueError("missing Visual C++ review references")
    for vendor in ("cpython_runtime", "numpy_runtime"):
        bind(vc[vendor]["files"])
    return dict(
        profile=profile["profile"],
        build=profile["build"],
        files=native,
        notices={name + ".txt": item["sha256_lf"] for name, item in notices.items()},
        review=profile["review"],
        microsoft_vc=vc["review"],
        redistribution_authorized=vc["redistribution_authorized"],
        local_build_review={
            k: vc[k]
            for k in (
                "evaluated_scope",
                "visual_studio_entitlement",
                "transfer_to_others",
                "source",
                "redist_list",
                "open_check",
            )
        },
    )


def _software(platform, code, contracts, rights):
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["project"]
    citation = yaml.safe_load((ROOT / "CITATION.cff").read_bytes())
    studio = parse_json((ROOT / "studio/package.json").read_bytes())
    lock = parse_json((ROOT / "studio/package-lock.json").read_bytes())
    generator = parse_json((ROOT / "schemas/generate.json").read_bytes())["schema"]
    licenses = {}
    for row in rights["records"]:
        if "license" in row:
            licenses.setdefault(row["evidence"], set()).add(row["license"])
    _same(
        "platform versions",
        platform["version"],
        studio["version"],
        lock["version"],
        lock["packages"][""]["version"],
        citation["version"],
    )
    _same("package name", code["package"], pyproject["name"], dt.__name__)
    _same("code versions", code["version"], dt.__version__, pyproject["version"])
    _same("project contract", contracts["project"], Project.model_fields["version"].default)
    _same(
        "experiment contract", contracts["experiment"], Experiment.model_fields["version"].default
    )
    _same("tensor contract", contracts["tensor"], Spec.version)
    _same("original code", "MIT", platform["code_license"], citation["license"])
    _same("original license", {platform["code_license"]}, licenses["LICENSE"])
    _same("adapted code", "Apache-2.0", platform["adapted_code_license"])
    _same("adapted license", {platform["adapted_code_license"]}, licenses["THIRD_PARTY.md"])
    _same("asset policy", "exclude_unlisted_third_party_assets", rights["default"])
    _same(
        "configuration contract",
        dt.capabilities()["schema"],
        platform["config"],
        generator["properties"]["schema_id"]["const"],
    )
    _same("publication", False, platform["released"])
    _same("validation grade", "unvalidated", platform["physical_validation"])
    _same(
        "pending reviews",
        "pending",
        platform["third_party_review"],
        platform["external_user_reproduction"],
    )
    profiles = [r for r in rights["records"] if "wheel_sha256" in r and "Sionna" in r["asset"]]
    if len(profiles) != 2:
        raise ValueError("Missing or ambiguous Sionna parameter provenance")
    text = (ROOT / "THIRD_PARTY.md").read_text("utf8")
    for family in ("TDL", "CDL"):
        entries = [r for r in profiles if family in r["asset"] and family in r["scope"]]
        if len(entries) != 1:
            raise ValueError("Missing or ambiguous " + family + " provenance")
        source = entries[0]
        _same(family + " license", "Apache-2.0", source["license"])
        _same(family + " origin", "https://pypi.org/project/sionna/2.2.1/", source["source"])
        _same(family + " attribution", "THIRD_PARTY.md", source["evidence"])
        _same(family + " wheel", profiles[0]["wheel_sha256"], source["wheel_sha256"])
        if not all(
            k in text
            for k in (
                source["source"],
                "NVIDIA",
                "v19_2/",
                "LICENSE.Apache-2.0.txt",
                family + "-A",
                family + "-E",
                "tr38901/cdl.py",
            )
        ):
            raise ValueError("Incomplete " + family + " attribution")
    return dict(wheel_sha256=profiles[0]["wheel_sha256"], records=profiles)


def _profiles(wheel, source):
    """Compare raw profile pairs against the authorized, pinned wheel without installing it."""
    from deeptelecom.experiments.radio._profiles import CDL, OFFSETS, TDL

    with wheel.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    _same("Sionna wheel digest", source["wheel_sha256"], actual)
    evidence = {}
    with zipfile.ZipFile(wheel) as z:
        prefix = "sionna-2.2.1.dist-info/"
        license_text = z.read(prefix + "licenses/LICENSE").decode("utf8")
        metadata = z.read(prefix + "METADATA").decode("utf8")
        if (
            "License: Apache-2.0" not in metadata
            or "SPDX-License-Identifier: Apache-2.0" not in license_text
            or "NVIDIA CORPORATION & AFFILIATES" not in license_text
        ):
            raise ValueError("Missing or unexpected Sionna license")
        _same("TDL family", set(TDL), {"TDL-" + name for name in "ABCDE"})
        for name, values in TDL.items():
            member = "sionna/phy/channel/tr38901/models/v19_2/" + name + ".json"
            raw = z.read(member)
            item = parse_json(raw)
            pairs = tuple(zip(item["delays"], item["powers"], strict=True))
            _same(name + " normalized delays and powers", pairs, values)
            evidence[name] = dict(pairs=len(pairs), sha256=hashlib.sha256(raw).hexdigest())
        _same("CDL family", set(CDL), {"CDL-" + name for name in "ABCDE"})
        for name, values in CDL.items():
            raw = z.read("sionna/phy/channel/tr38901/models/v19_2/" + name + ".json")
            item = parse_json(raw)
            spreads = tuple(item[k] for k in ("cASD", "cASA", "cZSD", "cZSA", "xpr"))
            keys = ("delays", "powers", "aod", "aoa", "zod", "zoa")
            rows = tuple(zip(*(item[k] for k in keys), strict=True))
            _same(name + " spreads, XPR and path table", (spreads, rows), values)
            evidence[name] = dict(
                rows=len(rows), spreads=len(spreads), sha256=hashlib.sha256(raw).hexdigest()
            )
        raw = z.read("sionna/phy/channel/tr38901/cdl.py")
        arrays = [
            n for n in ast.walk(ast.parse(raw)) if isinstance(n, ast.List) and len(n.elts) == 20
        ]
        if len(arrays) != 1:
            raise ValueError("Missing or ambiguous signed angular offsets")
        _same(
            "CDL angular offsets",
            [v for x in OFFSETS for v in (x, -x)],
            ast.literal_eval(arrays[0]),
        )
        evidence["cdl.py"] = dict(
            signed_offsets=2 * len(OFFSETS), sha256=hashlib.sha256(raw).hexdigest()
        )
    return dict(status="PASS", wheel_sha256=actual, profiles=evidence)


def _partial(data, counts, root):
    # Reuse the SDK's pinned inventory reader. It checks manifest and checksum bytes,
    # semantic uniqueness, contiguous IDs, membership and all 140 shard names.
    _, shards, inventory = release._inventory(root)
    registry = yaml.safe_load((root / "dataset_registry.yaml").read_bytes())
    stats = parse_json((root / "site/data/stats.json").read_bytes())
    sidecar = (root / "schemas/sample-v1.schema.json").read_bytes().replace(b"\r\n", b"\n")
    fields = parse_json(sidecar)["properties"]
    artifacts = registry["artifacts"]
    _same("manifest SHA", data["manifest_sha256"], artifacts["all_samples_gzip"]["sha256"])
    _same("checksums SHA", release.CHECKSUM_HASH, artifacts["hf_checksums"]["sha256"])
    _same(
        "sidecar SHA",
        data["sidecar_sha256_lf"],
        artifacts["sidecar_schema"]["sha256"],
        hashlib.sha256(sidecar).hexdigest(),
    )
    _same(
        "sample IDs",
        data["samples"],
        registry["counts"]["accepted_unique"],
        stats["sample_count"],
        inventory["unique_semantic_hashes"],
    )
    _same(
        "shards",
        data["shards"],
        registry["payload"]["shard_count"],
        stats["shard_count"],
        len(shards),
    )
    _same("members", data["members"], stats["sample_members"])
    _same(
        "member count",
        data["tar_members"],
        stats["tar_member_count"],
        registry["counts"]["tar_members"],
    )
    _same(
        "classes",
        data["classes"],
        stats["classes"],
        registry["class_counts"],
        inventory["class_counts"],
    )
    _same("contracts", counts, inventory["tensor_schema_counts"], registry["tensor_schema_counts"])
    _same(
        "website contracts",
        sorted((data["contracts"][k]["website_profile"], v) for k, v in counts.items()),
        sorted((r["name"], r["sample_count"]) for r in stats["schemas"]),
    )
    _same("sidecar", data["sidecar"], fields["sidecar_version"]["const"])
    _same("dataset ID", registry["dataset_id"], stats["dataset"], fields["dataset_id"]["const"])
    _same(
        "dataset version",
        data["version"],
        fields["dataset_version"]["const"],
        registry["dataset_version"],
        stats["release"],
    )
    _same("HF revision", data["hf_revision"], stats["revision"], registry["final_hf_commit"])
    _same("website", data["sources"]["website"], registry["urls"]["pages"])
    _same("repository", data["sources"]["repository"], stats["links"]["github"])
    _same(
        "frozen link",
        data["sources"]["frozen"],
        stats["links"]["hugging_face"],
        registry["urls"]["commit_tree"],
    )
    _same("split", False, registry["splits"]["defined"], stats["predefined_split"])
    _same("payload license", data["payload_license"], registry["data_license"])
    return {"status": "PASS", "metadata": inventory, "shards_listed": len(shards)}


def audit(claims, partial_root=None):
    """Check scope and provenance. Success here cannot authorize redistribution."""
    _same("register version", "deeptelecom-claims-v1", claims["schema_id"])
    platform, data = claims["platform"], claims["dataset"]
    rights = yaml.safe_load((ROOT / "registry/rights_manifest.yaml").read_bytes())
    source = _software(platform, claims["code"], claims["contracts"], rights)
    pages = claims["pages"]
    _same("Pages execution", "local-browser", pages["execution"])
    _same("Pages allowlist", "web_kinds", pages["scope"])
    _same("Pages route", "?generate", pages["entry"])
    _same("Pages catalog", "experiments.json", pages["catalog"])
    _same("Pages modes", True, pages["batch_only"], pages["procedural_scenes"])
    web = builtin_registry(web=True)
    _same("Pages registered definitions", set(WEB_KINDS), set(web.nodes))
    if not {"scene.channel", "scene.sensors", "scene.taps", "channel.apply"} <= WEB_KINDS:
        raise ValueError("Missing procedural scene processing in the local Pages catalog")
    if any(node.causal or node.preflight or node.device != "cpu" for node in web.nodes.values()):
        raise ValueError("Pages may only expose CPU batch definitions without external runtimes")
    _same(
        "Pages scope",
        False,
        pages["remote_compute"],
        pages["code_upload"],
        pages["deployment_verified"],
    )
    _same("HF revision", release.REVISION, data["hf_revision"])
    _same("manifest hash", release.MANIFEST_HASH, data["manifest_sha256"])
    _same(
        "frozen link",
        data["sources"]["data_card"] + "/tree/" + release.REVISION,
        data["sources"]["frozen"],
    )
    _same("tensor contracts", set(SCHEMAS), set(data["contracts"]))
    counts = {}
    for key, contract in SCHEMAS.items():
        record = data["contracts"][key]
        _same("tensor ID", key, contract["tensor_schema_id"])
        _same("scene", contract["scene"], record["scene"])
        _same("dataset version", contract["dataset_version"], data["version"])
        _same("array count", len(contract["arrays"]), record["keys"])
        _same("classes", set(contract["geometry"]), set(data["classes"]))
        counts[key] = record["samples"]
    _same("sample counts", data["samples"], sum(counts.values()), sum(data["classes"].values()))
    _same("members", ["npz", "png", "json"], data["members"])
    _same("member count", len(data["members"]) * data["samples"], data["tar_members"])
    _same("payload license", None, data["payload_license"])
    _same("data redistribution", False, data["redistribution_authorized"])
    _same("published split", None, data["official_split"])

    paper = claims["papers"]["extension"]
    fig = paper["figure_10"]
    _same("paper split", fig["samples"], sum(fig["split_counts"]))
    _same("paper linkage", None, paper["mapping_to_partial"])
    _same("paper reproduction", False, paper["main_result_reproduced"])
    rotor = paper["figure_6"]
    _same("figure reproduction", False, rotor["original_figure_reproduced"])
    _same("rotor project", "examples/rotor_sionna.json", rotor["controlled_project"])
    experiment = Project.load((ROOT / rotor["controlled_project"]).read_bytes()).experiment()
    flight = experiment.node("flight")
    _same("rotor backend", "uav.sionna", flight.kind)
    _same("nominal speed", flight.params["rotor_rpm"], rotor["nominal_rotor_hz"] * 60)
    _same(
        "blade-pass frequency",
        rotor["nominal_rotor_hz"] * flight.params["blades"],
        rotor["nominal_line_spacing_hz"],
    )
    if not fig["missing"] or not paper["table_II"]["missing"] or not rotor["missing"]:
        raise ValueError("Missing evidence for the unresolved paper results must be named")

    metadata = _partial(data, counts, Path(partial_root)) if partial_root else {"status": "NOT_RUN"}
    return {
        "local_consistency": "PASS",
        "windows_runtime": _windows_notices(rights["windows_runtime"]),
        "platform_version": platform["version"],
        "code_version": claims["code"]["version"],
        "code_sha256": source_digest(),
        "contracts": claims["contracts"],
        "npz_contracts": sorted(counts),
        "pages": pages | {"web_kinds": sorted(WEB_KINDS)},
        "sionna_parameters": source,
        "wheel_comparison": {"status": "NOT_RUN"},
        "config": platform["config"],
        "dataset_version": data["version"],
        "hf_revision": data["hf_revision"],
        "partial_metadata": metadata,
        "payload_validation": "NOT_RUN",
        "external_publication_audit": "NOT_RUN",
        "paper_reproduction": "BLOCKED",
        "release": "BLOCKED",
        "blockers": [
            "payload rights",
            "runtime distribution review",
            "paper inputs",
            "independent user reproduction",
            "publication authorization",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--partial-root", type=Path, help="Local Partial source checkout. No downloads."
    )
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--sionna-wheel",
        type=Path,
        help="Local Sionna 2.2.1 reference wheel for offline TDL and CDL comparison",
    )
    parser.add_argument(
        "--pages-root", type=Path, help="Local static build to compare with this source tree"
    )
    parser.add_argument(
        "--desktop-exe", type=Path, help="Local Windows bundle to inspect without executing"
    )
    parser.add_argument(
        "--require-release", action="store_true", help="Exit nonzero if release is blocked."
    )
    args = parser.parse_args(argv)
    try:
        report = audit(parse_json((ROOT / "registry/claims.json").read_bytes()), args.partial_root)
        if args.sionna_wheel:
            report["wheel_comparison"] = _profiles(args.sionna_wheel, report["sionna_parameters"])
        if args.pages_root or args.desktop_exe:
            from scripts.verify_bundles import inspect_desktop, inspect_pages

            for name, check, path in (
                ("pages_bundle", inspect_pages, args.pages_root),
                ("desktop_bundle", inspect_desktop, args.desktop_exe),
            ):
                if path is not None:
                    report[name] = check(ROOT, path, report)
                    if report[name]["status"] != "PASS":
                        report["local_consistency"] = "FAIL"
    except (
        ImportError,
        OSError,
        KeyError,
        TypeError,
        ValueError,
        yaml.YAMLError,
        zipfile.BadZipFile,
    ) as exc:
        report = {"local_consistency": "FAIL", "release": "BLOCKED", "error": str(exc)}
    text = json.dumps(report, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf8") as stream:
            stream.write(text + "\n")
    print(text)
    if report["local_consistency"] != "PASS":
        return 1
    return 2 if args.require_release and report["release"] != "PASS" else 0


if __name__ == "__main__":
    raise SystemExit(main())
