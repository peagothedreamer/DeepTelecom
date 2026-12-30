"""Open the real static build under a repository path. No Python API is served."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from zipfile import ZipFile

SITE = Path(__file__).resolve().parent / "pages-dist"
PREFIX = "/DeepTelecom-Platform/"


class StaticFiles(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".mjs": "text/javascript",
        ".js": "text/javascript",
        ".css": "text/css",
        ".wasm": "application/wasm",
    }

    def do_GET(self):
        if not self.path.startswith(PREFIX):
            self.send_error(404)
            return
        self.path = self.path[len(PREFIX) - 1 :]
        super().do_GET()

    def log_message(self, *args):
        pass


def check_zip(download, module):
    with ZipFile(download.path()) as z:
        state = json.loads(z.read("state.json"))
        manifest = json.loads(z.read("manifest.json"))
        assert state["status"] == "done" and state["module"] == module
        assert state["manifestSha256"] == hashlib.sha256(z.read("manifest.json")).hexdigest()
        assert manifest["executionMode"] == "browser"
        assert manifest["physicalValidation"] == "unvalidated"
        assert set(z.namelist()) == {"state.json", "manifest.json", *manifest["files"]}
        for name, info in manifest["files"].items():
            assert not name.startswith("_private/")
            assert hashlib.sha256(z.read(name)).hexdigest() == info["sha256"], name
        checks = json.loads(z.read("checks.json"))
        result = json.loads(z.read("result.json"))
        assert result["id"] == state["id"] and checks and all(c["passed"] for c in checks)
        if module == "scene":
            assert result["backend"] == "analytic"
            assert len(result["frames"]) == len(result["sinrDb"]) == 161
            assert len(result["coverage"]["values"]) == 192**2
        if module == "isac":
            assert json.loads(z.read("request.json"))["params"]["profile"] == "joint_isac"
        print(f"PASS {module} · {len(checks)} checks · {len(manifest['files'])} files", flush=True)
        return result


def verify(url, out):
    from playwright.sync_api import sync_playwright

    errors = []
    origin = urlsplit(url).netloc

    def observe(request):
        parsed = urlsplit(request.url)
        if parsed.scheme in {"http", "https"} and (
            parsed.netloc != origin
            or not parsed.path.startswith(PREFIX)
            or "/api/" in parsed.path
            or request.method != "GET"
        ):
            errors.append(request.url)

    with sync_playwright() as pw:
        channel = os.getenv("STUDIO_CHROME_CHANNEL", "chrome" if os.name == "nt" else "") or None
        browser = pw.chromium.launch(
            channel=channel,
            args=["--enable-webgl", "--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
        )
        page = browser.new_page(viewport={"width": 1366, "height": 768}, locale="en-US")
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", observe)
        page.on(
            "response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None
        )
        page.set_default_timeout(30000)
        panel = page.get_by_test_id("status-bar")

        def finish(previous=""):
            page.wait_for_function(
                """prev => {
                  const s = document.querySelector('[data-testid="status-bar"]')?.dataset
                  return document.querySelector('.error-copy') || (s?.taskId && s.taskId !== prev &&
                      ['done','failed','cancelled'].includes(s.jobStatus))
                }""",
                arg=previous,
                timeout=150000,
            )
            if page.locator(".error-copy").count():
                raise AssertionError(page.locator(".error-copy").inner_text())
            assert panel.get_attribute("data-job-status") == "done", panel.inner_text()
            return panel.get_attribute("data-task-id")

        def save(name):
            if out:
                page.screenshot(path=out / (name + ".png"))

        def archive(link, module):
            with page.expect_download() as download:
                link.click()
            return check_zip(download.value, module)

        try:
            page.goto(url)
            current = finish()
            page.get_by_test_id("viewport").locator("canvas").first.wait_for()
            save("scene")
            page.get_by_test_id("projects").click()
            page.locator("#toolbar-projects").get_by_text("Save results", exact=True).click()
            scene = archive(page.locator("a.download-row"), "scene")
            assert len(scene["frames"][62]["paths"]) > 0
            page.keyboard.press("Escape")
            page.locator('[data-mode="Simulate"]').click()
            page.get_by_test_id("reference-scope").click()
            for module in ("ris", "uav", "isac"):
                page.locator(f'[data-module="{module}"]').click()
                page.get_by_test_id("run").click()
                current = finish(current)
                result = archive(page.locator(".lab-title a[download]"), module)
                assert result["id"] == current
                page.locator('[data-tab="files"]').click()
                with page.expect_download() as d:
                    page.locator('a[download="result.json"]').click()
                assert json.loads(d.value.path().read_bytes()) == result
            page.locator('[data-mode="Analyze"]').click()
            page.locator(f'[data-job="{scene["id"]}"]').click()
            page.get_by_role("heading", name="Urban Canyon").wait_for()
            save("history")
            # Exercise the Run button, cancellation and a clean worker restart.
            page.locator('[data-mode="Scene"]').click()
            slider = page.locator('.dta-panel input[type="range"]')
            before = slider.input_value()
            slider.press("ArrowRight")
            assert slider.input_value() != before
            page.get_by_test_id("run").click()
            page.get_by_test_id("cancel").click()
            page.locator('[data-job-status="cancelled"]').wait_for()
            page.get_by_test_id("run").click()
            newest = finish(current)
            assert newest != scene["id"]
            page.locator("#toggle-settings").click()
            page.get_by_text("简体中文", exact=True).click()
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_test_id("browser-edition").click()
            page.get_by_text("在浏览器中", exact=True).wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            save("mobile")
            assert not errors, errors
            print("PASS subpath, downloads, history, Chinese UI, no external or API requests")
        except Exception:
            save("failure")
            print(page.locator("body").inner_text()[-800:], errors[:8], file=sys.stderr)
            raise
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Optional local screenshot directory")
    parser.add_argument(
        "--serve", type=int, help="Only serve the static site on this loopback port"
    )
    args = parser.parse_args()
    if not (SITE / "runtime.json").exists():
        parser.error("Build the static site with npm --prefix studio run build:pages")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(
        ("127.0.0.1", args.serve or 0), partial(StaticFiles, directory=SITE)
    ) as server:
        url = f"http://127.0.0.1:{server.server_port}{PREFIX}"
        if args.serve:
            print(url, flush=True)
            server.serve_forever()
            return
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            verify(url, args.out)
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
