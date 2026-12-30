"""Build a Windows EXE from the current Studio source tree. No previous release is needed."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from studio.build_pages import notices

from .runtime import copy, windows_runtime

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXE = "DeepTelecom-Studio.exe"
MANIFEST = "package-manifest.json"
WEBVIEW = "1.0.3537.50"
WEBVIEW_SHA256 = "5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa"
WEBVIEW_URL = (
    "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/"
    f"{WEBVIEW}/microsoft.web.webview2.{WEBVIEW}.nupkg"
)
SOURCE_TREES = {
    "studio/src": {".css", ".ts", ".tsx", ".json", ".svg"},
    "studio/public": {".svg", ".json", ".woff", ".woff2"},
    "studio/backend": {".py", ".m", ".ps1", ".json"},
    "deeptelecom": {".py", ".yaml", ".json", ".txt", ".csv", ".m", ".ps1"},
    "signal_channel": {".py", ".yaml", ".json"},
    "configs": {".yaml", ".yml"},
    "tools": {".py"},
}
FIXED = """
    LICENSE THIRD_PARTY.md pyproject.toml .gitignore
    requirements.txt requirements-mcp.txt requirements-rt.txt
    examples/ofdm.json examples/feedback.json examples/mobile.json examples/iq_limiter.py
    examples/learning_iq.json examples/radio_ofdm.json examples/radio_radar.json
    examples/radio_weather.json examples/radio_lte_sionna.json
    examples/radio_moving.json examples/stream_iq.json registry/claims.json
    examples/handover.json examples/uav_ris.json
    examples/radio_tdl.json examples/radio_cdl.json
    examples/rotor_sionna.json examples/optical_world.json examples/radio_echoes.json
    examples/radio_replay.json docs/physics.md schemas/signal-channel-v0.schema.json
    examples/radio_crc.json examples/radio_ldpc.json examples/radio_ambiguity.json
    examples/beam_replay.py docs/experiments.md
    registry/rights_manifest.yaml docker/windows-llvm.ps1
    studio/__init__.py studio/launch.py studio/browser.py studio/build_pages.py
    studio/index.html studio/package-lock.json studio/package.json studio/tsconfig.json
    studio/.prettierrc studio/vite.config.ts studio/build_core.mjs studio/core.mjs
    studio_desktop.py studio_stdio.py studio_setup.py
""".split()
TEMPLATES = ["README.md", "Rebuild-UI.cmd"]
EXCLUDE = {
    "node_modules",
    "outputs",
    "dist",
    "build",
    "private",
    "tests",
    "test",
    "__pycache__",
    "secrets",
    "fixtures",
    "runs",
    "artifacts",
    "credentials",
}
SENSITIVE = re.compile(
    rb"[a-z]:[\\/]+(?:Users|Desktop)[\\/]|/home/[^ /]+/|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    rb"|sk-[a-z0-9_-]{24,}|(?:password|api_key|access_token)\s*[:=]\s*['\x22][^'\x22]{10,}",
    re.I,
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _source_inputs(source):
    if not (source / "studio/backend/control.py").is_file():
        raise ValueError("Build from the complete standalone Studio source tree")
    yield from FIXED
    for folder, extensions in SOURCE_TREES.items():
        parent = source / folder
        for path in sorted(parent.rglob("*")):
            relative = path.relative_to(source)
            parts = [item.casefold() for item in relative.parts]
            if (
                path.suffix.lower() not in extensions
                or any(part.startswith(".") or part in EXCLUDE for part in parts)
                or parts[-1].startswith(("test_", "private_", "local_", "secret_"))
                or ".local." in parts[-1]
            ):
                continue
            if not path.is_file() or path.resolve() != path:
                raise ValueError(f"Unsafe desktop source: {relative}")
            yield relative.as_posix()


def stage_sources(source, project):
    """Keep the installed code editable. Leave local data, tests and old assets behind."""
    for name in _source_inputs(source):
        copy(source / name, project / name)
    for name in TEMPLATES:
        copy(source / "studio/release/desktop" / name, project / name)
    for path in project.rglob("*"):
        if not path.is_file():
            continue
        if SENSITIVE.search(path.read_bytes()):
            raise ValueError(f"Sensitive content: {path.relative_to(project)}")
        if path.name == "material-database.json" and json.loads(path.read_bytes())["materials"]:
            raise ValueError("Use the distributable material database")
    with (project / ".gitignore").open("a", encoding="utf8", newline="\n") as handle:
        handle.write(
            "\n/runtime/\n/runtime.json\n/package-manifest.json\n/notices.txt\n/.studio-install\n*.exe\n"
        )


def _webview(project, sdk):
    if sdk:
        data = sdk.read_bytes()
    else:
        with urlopen(WEBVIEW_URL, timeout=90) as stream:
            data = stream.read()
    if hashlib.sha256(data).hexdigest() != WEBVIEW_SHA256:
        raise ValueError("Microsoft.Web.WebView2 package checksum mismatch")
    target = project / "runtime/webview2"
    target.mkdir()
    with ZipFile(BytesIO(data)) as archive:
        for name in (
            "lib/net462/Microsoft.Web.WebView2.Core.dll",
            "lib/net462/Microsoft.Web.WebView2.WinForms.dll",
            "runtimes/win-x64/native/WebView2Loader.dll",
            "LICENSE.txt",
            "NOTICE.txt",
        ):
            (target / Path(name).name).write_bytes(archive.read(name))


def _bundle_node(project, node):
    version = json.loads(
        subprocess.check_output(
            [node, "-p", "JSON.stringify([process.platform, process.arch, process.versions.node])"],
            text=True,
        )
    )
    if version[:2] != ["win32", "x64"] or tuple(map(int, version[2].split(".")[:2])) < (22, 12):
        raise ValueError("Build with x64 Node.js 22.12 or later")
    node = Path(node).resolve()
    license_file = next(
        (p for p in (node.with_name("LICENSE"), node.with_name("LICENSE.txt")) if p.is_file()),
        None,
    )
    if not license_file:
        raise ValueError("Use an official Node.js distribution with its LICENSE beside node.exe")
    copy(node, project / "runtime/node.exe")
    copy(license_file, project / "runtime/node-LICENSE.txt")
    return version[2]


def build_frontend(project, work):
    """All npm writes stay in a throwaway copy. Never install into the user's checkout."""
    node, npm = shutil.which("node.exe"), shutil.which("npm.cmd")
    if not node or not npm:
        raise RuntimeError("Build with Node.js and npm on Windows x64.")
    frontend = project / "studio"
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("DT_STUDIO_", "VITE_", "NODE_OPTIONS"))
        and not k.endswith(("_API_KEY", "_TOKEN", "_SECRET"))
    }
    for command in (
        [npm, "ci", "--prefer-offline", "--no-audit", "--no-fund"],
        [npm, "run", "build"],
        [node, "build_core.mjs"],
    ):
        subprocess.run(command, cwd=frontend, env=env, check=True)
    for name in ("dist/index.html", "core.cjs"):
        if not (frontend / name).is_file():
            raise RuntimeError(f"Missing build output: {name}")
    notices(root=project, site=project, browser=False, frontend=frontend)
    with (project / "notices.txt").open("a", encoding="utf8", newline="\n") as handle:
        for dependency in ("react-reconciler", "react-reconciler/node_modules/scheduler"):
            folder = frontend / "node_modules" / dependency
            if folder.exists():
                handle.write(f"\n\n{dependency}\n" + (folder / "LICENSE").read_text("utf8"))
    (frontend / "node_modules").rename(work / "npm-dependencies")
    return node


def archive_project(project, archive):
    version = tomllib.loads((project / "pyproject.toml").read_text("utf8"))["project"]["version"]
    hashes = {}
    names = set()
    with ZipFile(archive, "x") as output:
        for path in sorted(project.rglob("*")):
            if path.resolve() != path:
                raise ValueError("Package inputs cannot be links")
            if not path.is_file():
                continue
            name = path.relative_to(project).as_posix()
            if (
                name == MANIFEST
                or name.casefold() in names
                or any(p.rstrip(". ") != p for p in name.split("/"))
                or "node_modules" in path.relative_to(project).parts
            ):
                raise ValueError(f"Unexpected package path: {name}")
            names.add(name.casefold())
            hashes[name] = digest(path)
            output.writestr(
                ZipInfo(name), path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=5
            )
        manifest = dict(
            package=f"DeepTelecom-Studio-{version}",
            edition="windows-x64",
            physicalValidation="unvalidated",
            publicationAuthorized=False,
            sha256=hashes,
        )
        data = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
        output.writestr(ZipInfo(MANIFEST), data, compress_type=ZIP_DEFLATED)
    return len(hashes) + 1, version


def _icon(target):
    """Render the Studio mark in studio/public/mark.svg at desktop icon sizes."""
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (288, 288), (23, 28, 36, 255))
    draw = ImageDraw.Draw(image)
    blue = "#438BFF"
    draw.line([(120, 32), (32, 32), (32, 256), (120, 256)], fill=blue, width=28, joint="curve")
    draw.arc((-6, 18, 246, 270), -90, 90, fill=blue, width=28)
    draw.arc((50, 74, 190, 214), -90, 90, fill=blue, width=28)
    for y in (88, 200):
        draw.line([(88, y), (120, y)], fill=blue, width=28)
        draw.ellipse((74, y - 14, 102, y + 14), fill=blue)
    draw.ellipse((98, 122, 142, 166), fill="#35D5E8")
    image.save(target, sizes=[(k, k) for k in (16, 24, 32, 48, 64, 128, 256)])


def compile_exe(source, work, project, archive, version):
    csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    desktop = source / "studio/release/desktop"
    code = (
        (desktop / "Studio.cs")
        .read_text("utf-8-sig")
        .replace("__VERSION__", version)
        .replace("__DIGEST__", digest(archive))
    )
    (work / "Studio.cs").write_text(code, "utf-8-sig")
    _icon(work / "Studio.ico")
    webview = project / "runtime/webview2/Microsoft.Web.WebView2"
    subprocess.run(
        [
            str(csc),
            "/nologo",
            "/platform:x64",
            "/target:winexe",
            "/optimize+",
            "/win32icon:Studio.ico",
            "/r:System.IO.Compression.dll",
            "/r:System.Web.Extensions.dll",
            "/r:System.Drawing.dll",
            "/r:System.Windows.Forms.dll",
            f"/r:{webview}.Core.dll",
            f"/r:{webview}.WinForms.dll",
            "/resource:Project.zip,Project.zip",
            f"/out:{EXE}",
            "Studio.cs",
        ],
        cwd=work,
        check=True,
    )
    return work / EXE


def _checked_copy(source, exe, dest):
    """Only move verified bytes out of the private build directory."""
    from scripts.verify_bundles import inspect_desktop
    from scripts.verify_claims import audit

    claims = audit(json.loads((source / "registry/claims.json").read_bytes()))
    digest_line = f"{digest(exe)}  {EXE}\n"
    check = exe.with_suffix(".exe.sha256")
    check.write_text(digest_line, "ascii", newline="\n")
    report = inspect_desktop(source, exe, claims)
    if report["status"] != "PASS":
        problems = {
            key: report[key]
            for key in ("source_differences", "native_differences", "missing_notices")
            if report.get(key)
        }
        raise ValueError(f"Windows package verification failed: {problems}")
    dest.mkdir(exist_ok=True, parents=True)
    target = dest / EXE
    with exe.open("rb") as src, target.open("xb") as out:
        shutil.copyfileobj(src, out)
    if digest(target) != report["sha256"]:
        raise ValueError("Windows package changed during copy")
    with target.with_suffix(".exe.sha256").open("x", encoding="ascii", newline="\n") as out:
        out.write(digest_line)


def build_desktop(source, dest, sdk=None):
    if os.name != "nt":
        raise RuntimeError("Run on Windows x64 with .NET Framework 4.8.")
    source, dest = source.resolve(), dest.resolve()
    target = dest / EXE
    checksum = target.with_suffix(".exe.sha256")
    if target.exists() or checksum.exists():
        raise FileExistsError("Select a fresh output directory. Existing builds are preserved.")
    base = ROOT / "build"
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base, prefix="desktop-") as temp:
        work = Path(temp)
        project = work / "project"
        stage_sources(source, project)
        node = build_frontend(project, work)
        runtime = windows_runtime(project / "runtime")
        runtime["node"] = _bundle_node(project, node)
        runtime["webview2Sdk"] = WEBVIEW
        _webview(project, sdk)
        (project / "runtime.json").write_text(
            json.dumps(runtime, indent=2) + "\n", "utf8", newline="\n"
        )
        archive = work / "Project.zip"
        count, version = archive_project(project, archive)
        exe = compile_exe(source, work, project, archive, version)
        _checked_copy(source, exe, dest)
        return dict(
            files=count,
            payload=digest(archive),
            exeSha256=digest(target),
            bytes=target.stat().st_size,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "dist/desktop")
    cli.add_argument(
        "--webview2-sdk", type=Path, help="Optional pinned Microsoft.Web.WebView2 .nupkg"
    )
    args = cli.parse_args()
    print(json.dumps(build_desktop(ROOT, args.out, args.webview2_sdk), indent=2))
