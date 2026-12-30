"""Exercise current-scene modules from the real Studio UI using an authored Bridge mesh.

By default run the browser edition, with no HTTP API. Use --local for the local
worker. --qpsk also runs local SDK QPSK. --matlab opts into licensed LTE waveforms.
No field observations or third-party map assets are bundled in this test.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

import numpy as np
from playwright.sync_api import sync_playwright

from deeptelecom.scenes import _write_mesh, inspect_xml

from .backend.job import now, put_json


def make_bridge(folder):
    folder.mkdir()
    xml = folder / "scene.xml"
    xml.write_text(
        """<scene version="3.0.0">
        <bsdf type="itu-radio-material" id="concrete">
          <string name="type" value="concrete"/>
          <float name="thickness" value="0.1"/>
        </bsdf>
        <shape type="ply" id="mesh-ground">
          <string name="filename" value="ground.ply"/>
          <boolean name="face_normals" value="true"/>
          <ref name="bsdf" id="concrete"/>
        </shape></scene>""",
        encoding="utf8",
    )
    _write_mesh(
        [((-64, -64, 0), (128, 0, 0), (0, 128, 0)), ((-12, 14, 0), (24, 0, 0), (0, 0, 5))],
        folder / "ground.ply",
    )
    sites = dict(tx_m=[[0, 0, 6], [0, 6, 6]], rx_m=[[8, 2, 2]])
    put_json(folder / "coordinates.json", sites)
    file = folder.parent / "map.zip"
    with ZipFile(file, "w", ZIP_STORED) as archive:
        for path in folder.iterdir():
            archive.write(path, path.name)
    return file, inspect_xml(xml).digest


def checked_download(page, button):
    with page.expect_download() as future:
        button.click()
    return future.value.path().read_bytes()


def check_report(blob, module, snapshot):
    with ZipFile(io.BytesIO(blob)) as archive:
        record = json.loads(archive.read("state.json"))
        assert record["status"] == "done" and record["module"] == module and record["linked"]
        manifest = json.loads(archive.read("manifest.json"))
        assert record["manifestSha256"] == hashlib.sha256(archive.read("manifest.json")).hexdigest()
        for name, info in manifest["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == info["sha256"], name
        report = json.loads(archive.read("result.json"))
        channel = json.loads(archive.read("linked-channel.json"))
        request = json.loads(archive.read("request.json"))
        assert request["scene"] == snapshot
        assert report["physicalValidation"] == "unvalidated"
        assert report["checks"] and all(item["passed"] for item in report["checks"])
        assert (
            report["context"]["channelSha256"] == manifest["files"]["scene-channel.npz"]["sha256"]
        )
        assert report["context"]["sha256"] == snapshot["map"]["sha256"]
        assert channel["map"] == snapshot["map"] and channel["frames"][0]["paths"]
        with np.load(io.BytesIO(archive.read("scene-channel.npz")), allow_pickle=False) as arrays:
            assert arrays["cfr"].shape == (8, 2, 65)
            assert np.array_equal(arrays["sinr_db"], channel["sinrDb"])
            assert np.array_equal(arrays["rx_m"][-1], [9, 3, 2])
            assert np.array_equal(arrays["tx_dbm"], [28, 24])
            assert (arrays["kind"] == 4).any()
            requested = module == "city" or request.get("includeCoverage", False)
            context = report["context"]
            assert channel["coverageRequested"] is requested
            assert context["linkSha256"] == channel["linkSha256"]
            assert context["geometrySha256"] == channel["geometrySha256"]
            assert context["coverageRequested"] is requested
            if requested:
                assert np.count_nonzero(arrays["coverage_mask"]) > 0
                assert context["coverageSha256"] == channel["coverageSha256"]
                assert len(channel["coverage"]["values"]) == arrays["coverage_dbm"].size
            else:
                assert "coverage_mask" not in arrays and "coverage_dbm" not in arrays
                assert "coverage" not in channel and "coverageSha256" not in context
        return dict(
            id=record["id"],
            checks=len(report["checks"]),
            binding=report["context"]["sceneKey"],
            link=context["linkSha256"],
            coverageRequested=context["coverageRequested"],
            sha256=record["manifestSha256"],
            files=len(manifest["files"]),
            metrics=report["metrics"],
        )


@contextmanager
def hosting(local):
    if local:
        from .verify_maps import serve

        with serve(argparse.Namespace(run=True, url=None, port=0, dist=None)) as url:
            yield url
        return
    from functools import partial
    from http.server import ThreadingHTTPServer
    from threading import Thread

    from .verify_pages import PREFIX, SITE, StaticFiles

    with ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticFiles, directory=SITE)) as service:
        Thread(target=service.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{service.server_port}{PREFIX}"
        finally:
            service.shutdown()


def exercise(page, url, root, args, summary):
    from urllib.parse import urlsplit

    from playwright.sync_api import expect

    zipfile, sha = make_bridge(root / "source")
    errors = summary["errors"]
    page.on("pageerror", lambda err: errors.append(str(err)))

    def observe(request):
        parsed = urlsplit(request.url)
        if parsed.scheme in {"http", "https"} and (
            parsed.netloc != urlsplit(url).netloc
            or (not args.local and (request.method != "GET" or "/api/" in parsed.path))
        ):
            errors.append(request.url)

    page.on("request", observe)
    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.set_default_timeout(45000)
    page.goto(url + "?autorun=0")
    viewport = page.locator('.dt-viewport[data-map-state="ready"]')

    def select_map():
        page.get_by_test_id("projects").click()
        page.get_by_test_id("map-custom").click()

    def export():
        with page.expect_download() as future:
            page.keyboard.press("Control+s")
        return json.loads(future.value.path().read_bytes())

    def shot(name):
        page.screenshot(path=args.out / (name + ".png"))

    select_map()
    page.locator('.map-dialog input[accept=".zip"]').set_input_files(zipfile)
    viewport.wait_for()
    assert viewport.get_attribute("data-map-sha256") == sha
    original = export()
    assert original["map"]["sha256"] == sha
    assert len(original["stations"]) == 2 and len(original["receivers"]) == 1
    select_map()
    page.locator(".map-dialog input[webkitdirectory]").set_input_files(root / "source")
    expect(page.locator(".map-dialog")).to_have_count(0)
    expect(page.locator(".flash")).to_contain_text("Layout restored")
    assert original == export()
    summary["import"] = {"zip": True, "directory": True, "sha256": sha}
    cfg = json.loads(json.dumps(original))
    cfg["name"] = "Shared link"
    cfg["stations"][0]["powerDbm"] = 28
    cfg["stations"][1]["powerDbm"] = 24
    cfg["receivers"][0].update(kind="uav", id="UAV-01", waypoints=[[9, 3, 2]])
    cfg.update(
        receiver="UAV-01",
        serving="BS-01",
        panels=[
            dict(id="RIS-01", position=[-4, 0, 4], enabled=True, yaw=0, bits=2, rows=4, columns=4)
        ],
    )
    cfg["simulation"].update(
        frames=8,
        duration=0.2,
        gridSize=16,
        frequencyGHz=3.5,
        bandwidthMHz=20,
        backend="analytic",
        reflectionOrder=0,
        rainRate=12,
    )
    cfg["simulation"].pop("coverageMode", None)
    cfg["map"].update(center=[2, 2], extent=32)
    page.keyboard.press("Control+o")
    page.locator('input[type="file"][accept*=".json"]').first.set_input_files(
        dict(name="shared.json", mimeType="application/json", buffer=json.dumps(cfg).encode())
    )
    expect(page.get_by_test_id("project-name")).to_have_text("Shared link")
    viewport.wait_for()
    assert export() == cfg
    shot("track")
    page.locator('button[data-mode="Simulate"]').click()
    expect(page.get_by_test_id("scene-scope")).to_have_attribute("aria-pressed", "true")
    viewport.wait_for()
    shot("workbench")
    modules = [
        "city",
        "ris",
        "uav",
        "isac",
        "weather",
        "antenna",
        "dataset",
        "reproduce",
        "calibration",
    ]
    if args.matlab or args.qpsk or not args.local:
        modules.append("signal")
    if args.modules:
        assert set(args.modules) <= set(modules)
        modules = args.modules
    status = page.get_by_test_id("status-bar")
    for module in modules:
        page.locator(f'[data-module="{module}"]').click()
        viewport.wait_for()
        if module == "calibration":
            # Synthetic values for software verification only.
            page.get_by_label("Frame (0-based), dBm").fill("0,-48\n2,-49\n4,-50\n6,-51")
        if module == "signal":
            if args.qpsk:
                page.get_by_label("Waveform", exact=True).select_option("SDK QPSK")
            page.get_by_label("IQ samples", exact=True).select_option("1024")
        if not summary["runs"]:
            field = page.get_by_label("Rain rate", exact=True)
            field.fill("15")
            field.press("Enter")
            cfg["simulation"]["rainRate"] = 15
        submission = export()
        assert submission["scene"] == cfg and submission["module"] == module
        if module == "signal":
            assert submission["params"]["waveform"] == ("MATLAB LTE" if args.matlab else "SDK QPSK")
        last = status.get_attribute("data-task-id")
        page.get_by_test_id("run").click()
        page.wait_for_function(
            """last=>{const el=document.querySelector('[data-testid="status-bar"]')
        return (el.dataset.taskId && el.dataset.taskId!==last &&
        ['done','failed','cancelled'].includes(el.dataset.jobStatus)) || document.querySelector('[role=alertdialog]')}""",
            arg=last,
            # Cold workers and artifact writes can exceed a minute on a busy CPU.
            timeout=200000,
        )
        assert status.get_attribute("data-job-status") == "done", page.locator("body").inner_text()[
            -600:
        ]
        page.get_by_test_id("replay-link").wait_for()
        blob = checked_download(page, page.locator(".lab-title a[download]"))
        info = check_report(blob, module, cfg)
        (args.out / (module + ".zip")).write_bytes(blob)
        summary["runs"][module] = info
        print("PASS", module, info["id"], info["checks"], flush=True)
        put_json(args.out / "report.json", summary)
        if module in {"city", "ris", "signal"}:
            shot(module)
    assert len({r["binding"] for r in summary["runs"].values()}) == 1
    assert len({r["link"] for r in summary["runs"].values()}) == 1
    page.get_by_test_id("replay-link").click()
    page.locator('button[data-mode="Scene"][aria-current="page"]').wait_for()
    viewport.wait_for()
    assert export() == cfg
    slider = page.locator('.dta-panel input[type="range"]')
    slider.press("End")
    assert slider.input_value() == "7"
    shot("replay")
    assert not errors, errors
    summary["replay"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true")
    waveform = parser.add_mutually_exclusive_group()
    waveform.add_argument("--matlab", action="store_true")
    waveform.add_argument("--qpsk", action="store_true")
    parser.add_argument("--modules", nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.qpsk and not args.local:
        parser.error("Use --qpsk with --local. The browser already uses QPSK.")
    if args.matlab and not args.local:
        parser.error("MATLAB requires --local")
    args.out.mkdir(parents=True, exist_ok=False)
    summary = dict(start=now(), local=args.local, runs={}, errors=[], status="RUNNING")
    try:
        with (
            tempfile.TemporaryDirectory(dir=args.out) as temp,
            hosting(args.local) as url,
            sync_playwright() as pw,
        ):
            channel = (
                os.getenv("STUDIO_CHROME_CHANNEL", "chrome" if os.name == "nt" else "") or None
            )
            browser = pw.chromium.launch(
                channel=channel,
                args=["--enable-webgl", "--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
            )
            page = browser.new_page(
                viewport={"width": 1366, "height": 768}, locale="en-US", accept_downloads=True
            )
            try:
                exercise(page, url, Path(temp).resolve(), args, summary)
            except Exception:
                page.screenshot(path=args.out / "failure.png")
                print(page.locator("body").inner_text()[-640:], flush=True)
                raise
            finally:
                browser.close()
        summary["status"] = "PASS"
    except Exception as exc:
        summary.update(status="FAIL", failure=str(exc)[:1600])
        raise
    finally:
        put_json(args.out / "report.json", dict(summary, finished=now()))
        print(summary["status"], args.out, flush=True)


if __name__ == "__main__":
    main()
