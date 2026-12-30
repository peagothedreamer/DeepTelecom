"""Check the desktop workbench using an isolated local project and real CPU results."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from playwright.sync_api import expect, sync_playwright


def radio_check(scene, data):
    """Use geometry and reported carrier taps to recalculate delay, CFR power and SINR."""
    cfg = scene["simulation"]
    noise = 1.380649e-23 * 290 * cfg["bandwidthMHz"] * 1e9 * 10 ** (cfg["noiseFigureDb"] / 10)
    assert abs(10 * math.log10(noise) - data["noiseDbm"]) < 1e-8
    tx = next(t for t in scene["stations"] if t["id"] == scene["serving"])
    offsets = (np.asarray(data["frequenciesMHz"]) - cfg["frequencyGHz"] * 1000) * 1e6
    length_err, frequency_err, sinr_err, power_err = [], [], [], []
    for k, f in enumerate(data["frames"]):
        taps = np.zeros(len(offsets), np.complex128)
        for ray in f["paths"]:
            path = ray["points"]
            length = sum(math.dist(a, b) for a, b in zip(path, path[1:], strict=False))
            tau = ray["delayNs"] * 1e-9
            length_err.append(abs(length - tau * 299792458))
            taps += 10 ** (ray["gainDb"] / 20) * np.exp(
                1j * (ray["phaseRad"] - 2 * np.pi * offsets * tau)
            )
        if not f["detected"]:
            continue
        power = float(10 * np.log10(np.mean(abs(taps) ** 2)) + tx["powerDbm"])
        power_err.append(abs(power - f["powerDbm"]))
        frequency_err.append(float(abs(20 * np.log10(abs(taps)) - f["cfrDb"]).max()))
        expected = power - 10 * math.log10(10 ** (data["interferenceDbm"][k] / 10) + noise)
        sinr_err.append(abs(expected - data["sinrDb"][k]))
    assert max(length_err) < 0.001, max(length_err)
    assert max(power_err) < 1e-6 and max(frequency_err) < 1e-5 and max(sinr_err) < 1e-6
    return {
        "backend": data["backend"],
        "frames": len(data["frames"]),
        "max_path_mismatch_mm": max(length_err) * 1000,
        "max_power_error_db": max(power_err),
        "max_cfr_error_db": max(frequency_err),
        "max_sinr_error_db": max(sinr_err),
        "active_paths_at_62": len(data["frames"][62]["paths"]),
    }


def exercise(page, url, out, report):
    from .backend.job import read_json
    from .backend.server import artifact, job_path

    errors = report["errors"]
    test = page.get_by_test_id
    loc = page.locator
    press = page.keyboard.press
    page.set_default_timeout(30000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def route(r):
        parsed = urlsplit(r.request.url)
        if parsed.scheme in ("http", "https") and (
            parsed.netloc != urlsplit(url).netloc
            or (r.request.method != "GET" and parsed.path != "/api/jobs")
        ):
            errors.append(parsed.path)
            r.abort()
        else:
            r.continue_()

    def shot(name):
        page.mouse.move(2, 2)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(440)
        page.screenshot(path=out / f"{name}.png", animations="disabled")

    def workspace(name):
        loc(f'button[data-mode="{name}"]').click()
        expect(loc(".app")).to_have_attribute("data-mode", name)

    def size(width, height):
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(250)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        bounds = {}
        for selector in (".project-btn", ".modes", ".header-tools", ".status-history"):
            box = loc(selector).bounding_box()
            assert box and box["x"] >= 0 and box["x"] + box["width"] <= width + 1, (selector, box)
            bounds[selector] = box
        project, nav, tools = (bounds[key] for key in (".project-btn", ".modes", ".header-tools"))
        assert abs(nav["x"] + nav["width"] / 2 - width / 2) <= 1, bounds
        assert project["x"] + project["width"] <= tools["x"], bounds
        if nav["y"] < project["y"] + project["height"]:
            assert project["x"] + project["width"] <= nav["x"], bounds
            assert nav["x"] + nav["width"] <= tools["x"], bounds

    def language(zh):
        loc("#toggle-settings").click()
        loc(".settings-menu").get_by_text("简体中文" if zh else "English", exact=True).click()
        expect(loc("html")).to_have_attribute("lang", "zh-CN" if zh else "en")

    page.route("**/*", route)
    with page.expect_response(url + "api/jobs", timeout=120000):
        page.goto(url + "?autorun=0", timeout=120000)
    expect(test("run")).to_be_enabled()
    expect(loc(".dt-viewport")).to_have_attribute("data-projection", "3d")
    expect(loc(".dta-panel.timeline-only")).to_be_visible()
    navigation = page.get_by_role("navigation", name="Workspace")
    expect(navigation.get_by_role("button")).to_have_count(3)
    expect(navigation.locator("svg")).to_have_count(0)
    expect(navigation.locator('[aria-current="page"]')).to_have_text("Scene")
    initial_width = loc(".canvas-wrap").bounding_box()["width"]
    press("Control+.")
    expect(page.get_by_role("dialog")).to_have_count(0)
    assert loc(".canvas-wrap").bounding_box()["width"] == initial_width
    press("F3")
    test("command-query").fill("viewport_focus")
    expect(loc('[data-command-id="viewport_focus"]')).to_be_visible()
    press("Escape")
    expect(test("command-search")).to_have_count(0)
    loc('[data-menu-trigger="compute"]').click()
    test("menu-model-quality").select_option("preview")
    expect(test("menu-scene-device")).to_be_disabled()
    press("Escape")
    expect(loc(".stage-solver")).to_have_text("Analytic")
    report["viewport"] = loc(".canvas-wrap").bounding_box()
    shot("draft")
    for key, selector in (("t", ".scene-tree"), ("n", ".inspector")):
        press(key)
        expect(loc(selector)).to_have_count(0)
        loc(".collapsed-panel").click()
        expect(loc(selector)).to_be_visible()
    tree = loc(".splitter.left")
    dock = loc(".splitter.right")
    for splitter, axis, key in ((tree, "horizontal", "ArrowUp"), (dock, "vertical", "ArrowRight")):
        expect(splitter).to_have_attribute("aria-orientation", axis)
        before = int(splitter.get_attribute("aria-valuenow"))
        splitter.press(key)
        expect(splitter).to_have_attribute("aria-valuenow", str(before - 8))
        splitter.press("Enter")
        expect(splitter).to_have_attribute("aria-valuenow", str(before))
    workspace("Simulate")
    modules = loc("[data-module]").evaluate_all("els => els.map(e => e.dataset.module)")
    assert set(modules) == {
        "city",
        "ris",
        "uav",
        "isac",
        "weather",
        "signal",
        "antenna",
        "calibration",
        "dataset",
        "reproduce",
        "native",
    }
    report["modules"] = modules
    expect(test("run")).to_have_count(1)
    expect(page.get_by_role("button", name="Run", exact=True)).to_have_count(1)
    shot("simulate")
    workspace("Scene")
    with page.expect_response(
        lambda r: r.url == url + "api/jobs" and r.request.method == "POST"
    ) as response:
        test("run").click()
    request = response.value.json()
    assert request["module"] == "scene" and request["device"] == "cpu"
    run_id = request["id"]
    report["runId"] = run_id
    expect(test("status-bar")).to_have_attribute("data-job-status", "done", timeout=180000)
    expect(loc(".coverage-legend")).to_be_visible()
    expect(loc(".dta-panel.timeline-only")).to_have_count(0)
    expect(loc(".dta-body svg")).to_be_visible()
    folder = job_path(run_id)
    scene = read_json(artifact(folder, "request.json"))["params"]
    data = read_json(artifact(folder, "result.json"))
    assert scene["simulation"]["backend"] == "analytic"
    assert data["physicalValidation"] == "unvalidated"
    report["radio"] = radio_check(scene, data)
    report["grid"] = data["coverage"]["size"]
    expect(loc(".flash")).to_have_count(0)
    size(1600, 1000)
    shot("urban-canyon")
    test("overlays").click()
    for key in ("labels", "trajectories"):
        toggle = loc(f'[data-overlay="{key}"]')
        if toggle.get_attribute("aria-checked") != "true":
            toggle.click()
    press("Escape")
    shot("urban-canyon-links")
    language(True)
    shot("urban-canyon-zh")
    report["layouts"] = []
    for zh in (True, False):
        if not zh:
            language(False)
        for width, height in ((1440, 900), (1024, 720), (800, 660), (390, 844), (320, 580)):
            size(width, height)
            if width >= 950:
                tree_box = loc(".scene-tree").bounding_box()
                prop_box = loc(".inspector").bounding_box()
                view = loc(".main-pane").bounding_box()
                assert tree_box["x"] == prop_box["x"] >= view["width"]
                assert tree_box["y"] + tree_box["height"] <= prop_box["y"]
            else:
                for side in ("left", "right"):
                    button = loc(".drawer-bar .reopen." + side)
                    button.click()
                    expect(loc(f".{side}-pane")).to_be_visible()
                    button.click()
                    expect(loc(f".{side}-pane")).to_have_count(0)
            lang = "zh" if zh else "en"
            report["layouts"].append([lang, width, height])
            shot(f"layout-{lang}-{width}")
    size(1440, 900)
    loc(".status-history").click()
    expect(loc(".app")).to_have_attribute("data-mode", "Analyze")
    loc(f'.history-entry[data-job="{run_id}"]').click()
    expect(test("replay-scene")).to_be_visible()
    shot("analysis")
    test("replay-scene").click()
    expect(test("replay-bar")).to_be_visible()
    expect(test("run")).to_be_disabled()
    test("return-draft").click()
    expect(test("run")).to_be_enabled()
    test("projects").click()
    page.get_by_role("button", name="Rename scene", exact=True).click()
    name = "Urban Canyon · " + "长项目名称 " * 10 + "5G"
    field = page.get_by_role("textbox", name="Scene name")
    field.fill(name)
    field.press("Enter")
    expect(test("project-name")).to_have_text(name)
    for width in (1440, 1024, 860, 756, 755, 360, 320):
        size(width, 720)
        assert test("project-name").evaluate("el => el.scrollWidth > el.clientWidth")
    report["longName"] = True
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dist", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    os.environ.setdefault("DT_STUDIO_PROFILE", "layout-review")
    from .verify_maps import serve

    args.url, args.port, args.run = None, 0, True
    report = {"status": "FAIL", "errors": []}
    try:
        with serve(args) as url, sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel=os.getenv("STUDIO_CHROME_CHANNEL", "chrome" if os.name == "nt" else "")
                or None,
                args=["--enable-webgl", "--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
            )
            page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
            try:
                exercise(page, url, args.out, report)
            except Exception as exc:
                report["failure"] = str(exc)[:1200]
                page.screenshot(path=args.out / "failure.png")
                raise
            finally:
                browser.close()
            report["status"] = "PASS"
    finally:
        (args.out / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", "utf8"
        )
        print(report["status"], args.out, flush=True)


if __name__ == "__main__":
    main()
