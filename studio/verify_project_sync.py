"""Optional integration test for the attached editor. Build the UI and core first."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from deeptelecom.studio import StudioClient

from .verify_core import EDITS, ROOT, owner, profile_root, request


def verify(port, folder, report):
    client = StudioClient(port)
    url = f"http://127.0.0.1:{port}/"

    def execute(operator, **args):
        return client.call(operator, args, approved=True)

    execute("project_new", blank=True)
    execute("history_apply_transaction", calls=EDITS)
    execute("project_rename", name="Before attach")
    channel = client.channels()
    assert len(channel) == 1
    errors = []
    requests = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--enable-webgl", "--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
        )

        def attach(name):
            page = browser.new_page(locale="en-US", viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda error: errors.append(str(error)[:160]))
            page.on("request", lambda item: requests.append(item.url.removeprefix(url)))
            page.route(
                "**/*",
                lambda route: (
                    route.continue_() if route.request.url.startswith(url) else route.abort()
                ),
            )
            page.goto(url)
            expect(page.get_by_test_id("project-name")).to_have_text(name, timeout=30000)
            expect(page.get_by_test_id("run")).to_be_enabled(timeout=30000)
            assert page.evaluate("() => window.studioFlushProject()")
            return page

        def rename(page, name):
            page.get_by_test_id("projects").click()
            page.get_by_text("Rename scene", exact=True).click()
            page.get_by_label("Scene name", exact=True).fill(name)
            page.get_by_label("Scene name", exact=True).press("Enter")
            expect(page.get_by_test_id("project-name")).to_have_text(name)
            assert page.evaluate("() => window.studioFlushProject()")

        page = attach("Before attach")
        assert not request(port, "jobs")
        execute("project_rename", name="Remote edit")
        expect(page.get_by_test_id("project-name")).to_have_text("Remote edit", timeout=15000)
        rename(page, "Window edit")
        assert client.context()["project"]["name"] == "Window edit"
        run = execute("simulation_force_recompute", includeCoverage=False)["runId"]
        deadline = time.monotonic() + 30
        while f"api/jobs/{run}/result" not in requests and time.monotonic() < deadline:
            page.wait_for_timeout(100)
        assert f"api/jobs/{run}/result" in requests
        expect(page.get_by_test_id("run")).to_be_enabled(timeout=30000)
        rename(page, "Close immediately")
        page.close()
        assert client.context()["project"]["name"] == "Close immediately"
        disk = json.loads((folder / "active-project.json").read_bytes())
        assert disk["scene"]["name"] == "Close immediately"
        page = attach("Close immediately")
        assert len(request(port, "jobs")) == 1
        assert len(client.channels()) == 1
        assert not any(item.endswith("/connect") for item in requests)
        assert not errors, errors
        report.update(
            chrome=browser.version,
            readThrough=True,
            writeThrough=True,
            closeFlush=True,
            reattached=True,
            ownerChannels=1,
            receivedResult=run,
            implicitRuns=0,
        )
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run without -O")
    os.environ["DT_STUDIO_NATIVE_TOKEN"] = secrets.token_hex(32)
    profile = "editor-" + secrets.token_hex(6)
    folder = profile_root(ROOT, profile)
    report = dict(profile=profile, status="FAIL", physicalValidation="unvalidated")
    try:
        with owner(profile) as port:
            verify(port, folder, report)
        report["status"] = "PASS"
    finally:
        path = args.out or folder / "editor-sync.json"
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        print(path, report)


if __name__ == "__main__":
    main()
