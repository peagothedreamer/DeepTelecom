"""Offline artifact checks for verify_claims. Never launch or extract a client bundle."""

import hashlib
import json
import re
import tempfile
from email.parser import BytesHeaderParser
from pathlib import Path
from zipfile import ZipFile

from deeptelecom.datasets.tensors import parse_json
from deeptelecom.experiments import Project, builtin_registry

NOTICES = ("LICENSE", "THIRD_PARTY.md", "deeptelecom/weather/LICENSE.Apache-2.0.txt")


def _hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _notices(root, text):
    missing = [k for k in NOTICES if (root / k).read_text("utf8") not in text]
    names = parse_json((root / "studio/package.json").read_bytes())["dependencies"]
    missing += [name for name in names if f"{name} · " not in text]
    return missing


def _check_dependencies(z, runtime, files):
    """Compare packaged metadata and License-File fields to the runtime inventory."""
    site = "runtime/Lib/site-packages/"

    def key(name):
        return re.sub(r"[._-]+", "-", name).lower()

    packages = runtime["packages"]
    expected = {key(d["name"]): d for d in packages}
    if len(expected) != len(packages):
        raise ValueError("duplicate dependency in desktop runtime inventory")
    missing = []
    for name in files:
        if not name.startswith(site) or not name.endswith(".dist-info/METADATA"):
            continue
        headers = BytesHeaderParser().parsebytes(z.read(name))
        item = expected.pop(key(headers["Name"]), None)
        if not item or item["version"] != headers["Version"]:
            raise ValueError("unexpected dependency or version in Windows bundle")
        if not item["notices"] or any(
            site + n not in files or not z.getinfo(site + n).file_size for n in item["notices"]
        ):
            missing.append(item["name"])
        directory = name.removesuffix("METADATA")
        for path in headers.get_all("License-File", []):
            if not any(directory + prefix + path in files for prefix in ("", "licenses/")):
                missing.append(item["name"] + "/" + path)
    if expected:
        raise ValueError("missing Windows dependency metadata")
    return missing


def _runtime(folder):
    from studio.build_pages import CORE, PACKAGES

    for name, expected in CORE.items():
        path = folder / ("loader.js" if name == "pyodide.mjs" else name)
        if _hash(path) != expected:
            raise ValueError(f"Pages runtime checksum mismatch in {name}")
    lock = parse_json((folder / "pyodide-lock.json").read_bytes())["packages"]
    pending = list(PACKAGES)
    files = set()
    while pending:
        item = lock[pending.pop().replace("_", "-")]
        name = item["file_name"]
        if name not in files:
            if _hash(folder / name) != item["sha256"]:
                raise ValueError(f"Pages runtime dependency mismatch in {name}")
            files.add(name)
            pending.extend(item["depends"])
    return files


def inspect_pages(root, site, claims):
    from studio import build_pages

    runtime = parse_json((site / "runtime.json").read_bytes())
    if (
        runtime["runtime"] != build_pages.RUNTIME.name
        or runtime["packages"] != build_pages.PACKAGES
    ):
        raise ValueError("Unrecognized local browser runtime")
    catalog = parse_json((site / claims["pages"]["catalog"]).read_bytes())
    expected = builtin_registry(web=True).catalog() | {
        "project_schema": Project.model_json_schema()
    }
    changes = [
        key for key, value in expected.items() if catalog.get(key) != json.loads(json.dumps(value))
    ]
    name = runtime["sdk"]
    if Path(name).name != name or name != f"studio-sdk-{_hash(site / name)[:16]}.zip":
        raise ValueError("Pages SDK checksum mismatch")
    files = _runtime(site / runtime["runtime"])
    text = (site / "notices.txt").read_text("utf8")
    missing = _notices(root, text)
    for project in build_pages.NOTICES:
        repo, version = project.rsplit("/", 1)
        if f"https://github.com/{repo}/tree/{version}" not in text:
            missing.append(project)
    # Recreate only the SDK zip with the shipping allowlist. No downloads or JS evaluation.
    with tempfile.TemporaryDirectory() as tmp:
        expected_name = build_pages.package_sdk(root=root, site=Path(tmp))
        with ZipFile(site / name) as a, ZipFile(Path(tmp) / expected_name) as b:
            different = sorted(set(a.namelist()) ^ set(b.namelist()))
            for key in sorted(set(a.namelist()) & set(b.namelist())):
                if a.getinfo(key).file_size != b.getinfo(key).file_size or a.read(key) != b.read(
                    key
                ):
                    different.append(key)
            if len(set(a.namelist())) != len(a.namelist()):
                raise ValueError("Duplicate Pages SDK members")
    return dict(
        status="PASS" if not (changes or different or missing) else "FAIL",
        sdk=name,
        source_differences=different,
        catalog_differences=changes,
        runtime=runtime["runtime"],
        dependencies=len(files),
        missing_notices=missing,
        wheels_without_separate_notice=sorted(
            k for k in files if k.endswith(".whl") and k not in text
        ),
        runtime_rights_review="pending",
        browser_execution="not tested by this audit",
    )


def inspect_desktop(root, exe, claims):
    from studio.release.build_desktop import MANIFEST, _source_inputs

    sha = _hash(exe)
    if exe.with_suffix(exe.suffix + ".sha256").read_text("utf8").split()[0].lower() != sha:
        raise ValueError("EXE checksum mismatch")
    with ZipFile(exe) as z:
        if sum(i.file_size for i in z.infolist()) > 2 << 30:
            raise ValueError("Unexpected Windows bundle size")
        manifest = parse_json(z.read(MANIFEST))
        hashes = manifest["sha256"]
        if len({name.casefold() for name in hashes}) != len(hashes) or any(
            ":" in name
            or "\\" in name
            or any(not part or part.endswith((".", " ")) for part in name.split("/"))
            for name in hashes
        ):
            raise ValueError("ambiguous Windows bundle path")
        if (
            set(hashes) | {MANIFEST} != set(z.namelist())
            or len(hashes) + 1 != len(z.namelist())
            or manifest["edition"] != "windows-x64"
            or manifest["publicationAuthorized"] is not False
            or manifest["physicalValidation"] != "unvalidated"
            or manifest["package"] != "DeepTelecom-Studio-" + claims["platform_version"]
        ):
            raise ValueError("Unexpected Windows package declaration or member set")
        for name, expected in hashes.items():
            with z.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("Windows bundle member checksum mismatch")
        runtime = parse_json(z.read("runtime.json"))
        notices = _notices(root, z.read("notices.txt").decode("utf8").replace("\r\n", "\n"))
        profile = claims["windows_runtime"]
        if (
            profile["profile"] != "CPython " + runtime["version"] + " Windows x64"
            or runtime["architecture"] != "win_amd64"
        ):
            raise ValueError("Unexpected Windows runtime profile")
        native_differences = [
            name for name, pinned in profile["files"].items() if hashes.get(name) != pinned
        ]
        for name, expected in profile["notices"].items():
            member = "runtime/notices/" + name
            if (
                member not in hashes
                or hashlib.sha256(z.read(member).replace(b"\r\n", b"\n")).hexdigest() != expected
            ):
                notices.append(member)
        for name in (
            "runtime/LICENSE.txt",
            "runtime/node-LICENSE.txt",
            "runtime/webview2/LICENSE.txt",
        ):
            if name not in hashes or not z.getinfo(name).file_size:
                notices.append(name)
        notices.extend(_check_dependencies(z, runtime, hashes))
        # The desktop builder appends local runtime exclusions to .gitignore.
        sources = (set(_source_inputs(root)) | {"registry/claims.json"}) - {".gitignore"}
        different = sorted(k for k in sources if hashes.get(k) != _hash(root / k))
    return dict(
        status="PASS" if not (different or notices or native_differences) else "FAIL",
        sha256=sha,
        verified_members=len(hashes),
        source_differences=different,
        absent_sources=sorted(sources - hashes.keys()),
        pinned_binaries=len(profile["files"]),
        native_differences=native_differences,
        supplemental_notices=len(profile["notices"]),
        python=runtime["version"],
        node=runtime["node"],
        webview2=runtime["webview2Sdk"],
        dependencies=len(runtime["packages"]),
        missing_notices=notices,
        runtime_rights_review="pending",
        microsoft_vc_redistribution=profile["microsoft_vc"],
        publication_authorized=False,
    )
