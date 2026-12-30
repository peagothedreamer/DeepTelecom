"""Assemble the static Studio after Vite. No project outputs, user data or host environment."""

from __future__ import annotations

import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SITE = HERE / "pages-dist"
VERSION = "0.29.3"
CDN = f"https://cdn.jsdelivr.net/pyodide/v{VERSION}/full/"
CACHE = ROOT / ".cache" / "studio-py" / VERSION
RUNTIME = SITE / f"python-{VERSION}"
PACKAGES = ["hashlib", "ssl", "numpy", "scipy", "pyyaml", "pydantic"]
# Verify the lockfile first. Its hashes cover the transitive wheels and shared libraries.
CORE = {
    "pyodide-lock.json": "3256ffc76388de0e37f4b34d42ab484268d1afc675179ff97b2a5bb14f84ccac",
    "pyodide.mjs": "23213d27e9dacbda6f25f955fb38dabfc40ada082c04ee253047ea5dddcaa3b5",
    "pyodide.asm.js": "1263f02b5b26099b96112378156f242dd98b39a8201ba7765e5fe3d455c5ce91",
    "pyodide.asm.wasm": "e2f4ee75b325e35eb31bfb8c613d4dd5098f5502c156a97847686875b5025480",
    "python_stdlib.zip": "4298b6ee445cb724c3973437da47789752b9e6ff4e26619026b283ec801fc46b",
}
NOTICES = {
    "pyodide/pyodide/0.29.3": "1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5",
    "python/cpython/v3.13.2": "78b12c3a81360b357002334f0e70ea0e92eebf7a9b358805c03c48484945f3bb",
    "OpenMathLib/OpenBLAS/v0.3.26": "190b5a9c8d9723fe958ad33916bd7346d96fab3c5ea90832bb02d854f620fcff",
    "openssl/openssl/OpenSSL_1_1_1w": "c32913b33252e71190af2066f08115c69bc9fddadf3bf29296e20c835389841c",
    "emscripten-core/emscripten/4.0.9": "620a78084fc7ca97c0b5dea9abf891f3ffcadfdbf305276f099c9c4e12fc1d86",
}


def fetch(name, url, digest):
    target = CACHE / name
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
        return target
    CACHE.mkdir(parents=True, exist_ok=True)
    with urlopen(url, timeout=100) as response:
        content = response.read()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError(f"Unexpected checksum for {name}")
    target.write_bytes(content)
    return target


def runtime(destination=RUNTIME):
    files = CORE.copy()
    lock = json.loads(
        fetch(
            "pyodide-lock.json", CDN + "pyodide-lock.json", files["pyodide-lock.json"]
        ).read_bytes()
    )

    def require(package):
        item = lock["packages"][package.replace("_", "-")]
        if item["file_name"] not in files:
            files[item["file_name"]] = item["sha256"]
            for dep in item["depends"]:
                require(dep)

    for package in PACKAGES:
        require(package)

    def copy(name):
        source = fetch(name, CDN + name, files[name])
        # Some static hosts use text/plain for .mjs.
        shutil.copyfile(source, destination / ("loader.js" if name == "pyodide.mjs" else name))

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(copy, files))


def notices(*, root=ROOT, site=SITE, browser=True, frontend=HERE):
    sections = []
    for name in ("LICENSE", "THIRD_PARTY.md", "deeptelecom/weather/LICENSE.Apache-2.0.txt"):
        sections.append(name + "\n" + (root / name).read_text("utf8"))
    for project, digest in NOTICES.items() if browser else ():
        path = fetch(
            project.split("/")[0].lower() + ".txt",
            "https://raw.githubusercontent.com/" + project + "/LICENSE",
            digest,
        )
        repository, ref = project.rsplit("/", 1)
        sections.append(f"https://github.com/{repository}/tree/{ref}\n" + path.read_text("utf8"))
    for wheel in sorted((site / RUNTIME.name).glob("*.whl")) if browser else ():
        if wheel.name.startswith(("hashlib-", "ssl-")):
            sections.append(
                wheel.name
                + "\nCPython standard library module. See the CPython and OpenSSL licenses above."
            )
        with ZipFile(wheel) as z:
            for name in z.namelist():
                if ".dist-info/" in name and Path(name).name.upper().startswith(
                    ("LICENSE", "COPYING", "NOTICE")
                ):
                    sections.append(wheel.name + "\n" + z.read(name).decode("utf8"))
    for package in (
        "react",
        "react-dom",
        "react-reconciler",
        "scheduler",
        "three",
        "echarts",
        "zrender",
        "tslib",
        "lucide-react",
        "fflate",
        "@fontsource/noto-sans-sc",
        "@fontsource-variable/inter",
        "@fontsource-variable/jetbrains-mono",
    ):
        path = frontend / "node_modules" / package
        texts = [
            p
            for p in path.iterdir()
            if p.is_file() and p.name.upper().startswith(("LICENSE", "NOTICE", "COPYRIGHT"))
        ]
        if not texts:
            raise ValueError(f"Missing license for {package}")
        for text in sorted(texts + list((path / "licenses").glob("LICENSE*"))):
            sections.append(f"{package} · {text.name}\n" + text.read_text("utf8"))
    (site / "notices.txt").write_text("\n\n".join(sections), encoding="utf8", newline="\n")


def package_sdk(*, root=ROOT, site=SITE):
    """Only the SDK, explicit laboratory inputs and the in-browser worker are eligible."""
    here = root / "studio"
    # The local control client and its compatibility tables never enter the browser SDK.
    sources = [
        path
        for path in (root / "deeptelecom").rglob("*.py")
        if not path.stem.startswith("studio")
        and path.stem not in {"algorithms", "_algorithm_worker", "_numeric_worker", "portable"}
    ]
    sources += [here / "__init__.py", here / "browser.py"]
    backend = here / "backend"
    sources.extend(
        [
            backend / "modules.json",
            backend / "scene-products.json",
            backend / "material-database.json",
        ]
    )
    sources += [
        backend / (name + ".py")
        for name in (
            "__init__",
            "cache",
            "receipts",
            "catalog",
            "modules",
            "materials",
            "materials_rt",
            "materials_parts",
            "lineage",
            "surface_index",
            "dependencies",
            "job",
            "worker",
            "solver",
            "solver_adapter",
            "solver_arrays",
            "solver_cache",
            "solver_geometry",
            "solver_maps",
            "solver_rt",
            "map_solver",
            "maps",
            "geography",
            "linked",
            "linked_analysis",
            "linked_radio",
            "lte_sites",
            "lte_beam",
            "signal_study",
            "radio",
            "workflows/weather",
            "workflows/antenna",
            "workflows/__init__",
            "workflows/ris",
            "workflows/uav",
            "workflows/isac",
            "workflows/signal",
        )
    ]
    sources += [
        root / "deeptelecom/presets" / (name + ".yaml")
        for name in ("uav", "ris", "ris_blocked", "joint_isac")
    ]
    sources += [
        root / name
        for name in ("LICENSE", "THIRD_PARTY.md", "deeptelecom/weather/LICENSE.Apache-2.0.txt")
    ]
    bundle = site / "studio-sdk.zip"
    with ZipFile(bundle, "w", ZIP_DEFLATED) as z:
        for path in sorted(sources):
            if path.resolve() != path or path.name.startswith("test_") or "tests" in path.parts:
                raise ValueError(f"Unexpected SDK input {path.name}")
            info = ZipInfo(path.relative_to(root).as_posix())
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED)
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    target = bundle.with_name(f"studio-sdk-{digest[:16]}.zip")
    bundle.replace(target)
    return target.name


if __name__ == "__main__":
    if not (SITE / "index.html").is_file():
        raise SystemExit("Run npm --prefix studio run build:pages first")
    CACHE.mkdir(parents=True, exist_ok=True)
    RUNTIME.mkdir(exist_ok=True)
    runtime()
    notices()
    config = {"runtime": RUNTIME.name, "packages": PACKAGES, "sdk": package_sdk()}
    (SITE / "runtime.json").write_text(json.dumps(config), "utf8")
    print(f"Studio Pages ready · Pyodide {VERSION} · {config['sdk']}")
