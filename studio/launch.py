"""Start or reopen the local DeepTelecom Studio application."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import webbrowser
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from .backend import server
from .backend.environment import child_environment, seal
from .backend.job import ROOT, SOURCE_PIN, configure_cpu
from .backend.modules import CATALOG

STUDIO = ROOT / "studio"


def running(port: int) -> bool:
    """Do not open an unrelated program that happens to use the same port."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            pass
    except (ConnectionRefusedError, TimeoutError):
        return False
    try:
        client = build_opener(ProxyHandler({}))
        with client.open(f"http://127.0.0.1:{port}/api/status", timeout=25) as stream:
            info = json.load(stream)
        if info.get("sdkVersion") and {r["id"] for r in info["workflows"]} == set(CATALOG):
            return True
    except (ValueError, AttributeError, TypeError, KeyError, URLError, OSError):
        pass
    raise SystemExit(f"Port {port} is in use. Select another port with --port.")


def needs_build() -> bool:
    html = server.DIST / "index.html"
    if not html.is_file():
        return True
    timestamp = html.stat().st_mtime_ns
    return any(
        item.is_file() and item.stat().st_mtime_ns > timestamp
        for item in [
            STUDIO / "index.html",
            STUDIO / "package-lock.json",
            STUDIO / "vite.config.ts",
            STUDIO / "tsconfig.json",
            *(STUDIO / "src").rglob("*"),
            *(STUDIO / "public").rglob("*"),
        ]
    )


def build():
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit("Install Node.js and npm or use an existing studio/dist build.")
    env = {k: v for k, v in child_environment().items() if not k.startswith("DT_STUDIO_")}
    if not (STUDIO / "node_modules" / "vite" / "package.json").exists():
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=STUDIO, check=True, env=env)
    subprocess.run([npm, "run", "build"], cwd=STUDIO, check=True, env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true", help="Serve without launching a browser")
    parser.add_argument(
        "--headless", action="store_true", help="Start the shared project without a window"
    )
    opts = parser.parse_args()
    os.chdir(ROOT)
    configure_cpu()
    if not 1 <= opts.port <= 65535:
        parser.error("Choose a port between 1 and 65535")
    if opts.headless:
        from deeptelecom.studio import _NATIVE_TOKEN

        if not _NATIVE_TOKEN.fullmatch(os.getenv("DT_STUDIO_NATIVE_TOKEN", "")):
            parser.error("Set DT_STUDIO_NATIVE_TOKEN in the local client and server environment")
        if os.environ.setdefault("DT_STUDIO_NATIVE", "agent") not in {"ask", "edit", "agent"}:
            parser.error("DT_STUDIO_NATIVE must be ask, edit or agent")
        os.environ["DT_STUDIO_HEADLESS"] = "1"
        opts.no_open = True
    if SOURCE_PIN:
        server.serve(opts.port, not opts.no_open)
        return
    url = f"http://127.0.0.1:{opts.port}/"
    if running(opts.port):
        if opts.headless:
            raise SystemExit(
                "A service already owns this port. Attach to it or choose a free port."
            )
        print(
            f"DeepTelecom Studio is running at {url} Restart to load backend changes.", flush=True
        )
        if not opts.no_open:
            seal()
            webbrowser.open(url)
        return
    if opts.headless:
        if not (STUDIO / "core.cjs").is_file():
            raise SystemExit("Run npm ci and npm run build:core in studio first.")
        server.serve(opts.port, False)
        return
    if needs_build():
        build()
    server.serve(opts.port, not opts.no_open)


if __name__ == "__main__":
    main()
