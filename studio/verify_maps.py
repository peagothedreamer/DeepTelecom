"""Exercise Studio's geographic Scene editor against a real loopback build.

python -m studio.verify_maps [--url http://127.0.0.1:8765/] [--out DIR] [--run]
Omit --url to serve a local build on a temporary port. --allow-missing checks
the import prompt for unavailable sites and records explicit skips in CI.
Automatic solves are blocked. --run permits one Munich CPU line-of-sight preview.
Run with Chromium or STUDIO_CHROME_CHANNEL. Pillow is needed for pixel checks
only when at least one local map is available.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import tempfile
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from playwright.sync_api import expect, sync_playwright

from .backend.geography import read_triangles
from .backend.job import ROOT, configure_cpu, digest, now, put_json

SITES = {"zijingang": "Zijingang", "munich": "Munich"}
TOOLS = {
    "bs": ("Base station", "stations", 24),
    "ue": ("User equipment", "receivers", 1.5),
    "ris": ("RIS panel", "panels", 8),
    "uav": ("UAV", "receivers", 40),
}
WAIT = 150_000


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def local_url(value):
    parts = urlsplit(value)
    if (
        parts.scheme != "http"
        or parts.hostname not in {"127.0.0.1", "localhost"}
        or not parts.port
        or parts.username is not None
        or parts.password is not None
        or parts.path not in {"", "/"}
        or parts.query
        or parts.fragment
    ):
        raise argparse.ArgumentTypeError("Expected an HTTP loopback root URL and explicit port")
    return f"http://{parts.hostname}:{parts.port}/"


@contextmanager
def serve(args):
    if args.url:
        yield args.url
        return
    from .backend import server

    configure_cpu()
    prior = server.DIST
    dist = (args.dist or prior).resolve(strict=True)
    require((dist / "index.html").is_file(), "Build Studio before running this check")
    server.DIST = dist
    try:
        with server.ThreadingHTTPServer(("127.0.0.1", args.port), server.Handler) as service:
            thread = threading.Thread(target=service.serve_forever, daemon=True)
            thread.start()
            try:
                yield f"http://127.0.0.1:{service.server_port}/"
            finally:
                service.shutdown()
                thread.join(5)
                if args.run:
                    server.shutdown_workers()
    finally:
        server.DIST = prior


def pixel_changes(a, b):
    require(a.shape == b.shape, "Viewport changed size")
    return int(np.count_nonzero(np.max(np.abs(a - b), axis=2) > 12))


def center(locator):
    box = locator.bounding_box()
    require(box is not None, "Expected visible element")
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def verify_meshes(page, url, asset, out):
    """Independently parse each served PLY. Keep only faces near the work area."""
    box = asset["bounds"]
    low = np.full(3, np.inf)
    high = -low
    center = np.asarray(asset["map"]["center"])
    radius = asset["map"]["extent"] * 2
    inventory = []
    local = []
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp) / "check.ply"
        for layer in asset["meshes"]:
            key = layer["url"]
            require(re.fullmatch(r"/api/maps/[a-f0-9]{64}/mesh/\d+", key), "Unexpected mesh URL")
            reply = page.request.get(url + key[1:], max_redirects=0, timeout=WAIT)
            try:
                require(reply.ok, f"Mesh response {reply.status}")
                path.write_bytes(reply.body())
            finally:
                reply.dispose()
            require(digest(path) == layer["sha256"], "Mesh content differs from preview digest")
            xyz, indices = read_triangles(path)
            inventory.append(
                dict(
                    label=layer["label"],
                    sha256=layer["sha256"],
                    vertices=len(xyz),
                    triangles=len(indices),
                )
            )
            for start in range(0, len(indices), 65536):
                faces = xyz[indices[start : start + 65536]]
                lo, hi = faces.min(axis=1), faces.max(axis=1)
                low = np.minimum(low, lo.min(axis=0))
                high = np.maximum(high, hi.max(axis=0))
                keep = ((lo[:, :2] <= center + radius) & (hi[:, :2] >= center - radius)).all(axis=1)
                if keep.any():
                    local.append(faces[keep])
    require(inventory and local, "No geographic faces at the active location")
    np.testing.assert_allclose([low, high], [box["min"], box["max"]], atol=0.01, rtol=0)
    return inventory, np.concatenate(local).astype(np.float64)


def roof(faces, x, y):
    """Top-down intersection independent of the Three.js picker."""
    a, b, c = faces.transpose(1, 0, 2)
    ux, uy = (b - a)[:, :2].T
    vx, vy = (c - a)[:, :2].T
    dx, dy = x - a[:, 0], y - a[:, 1]
    det = ux * vy - uy * vx
    valid = np.abs(det) > 1e-10
    u = np.divide(dx * vy - dy * vx, det, out=np.zeros_like(det), where=valid)
    v = np.divide(ux * dy - uy * dx, det, out=np.zeros_like(det), where=valid)
    inside = valid & (u >= -1e-7) & (v >= -1e-7) & (u + v <= 1 + 1e-7)
    if not inside.any():
        return None
    return float((a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2]))[inside].max())


class Audit:
    def __init__(self, page, url, out, report):
        self.page = page
        self.url = url
        self.out = out
        self.report = report
        self.view = page.locator(".dt-viewport")
        self.canvas = self.view.locator("canvas")
        self.meshes = []
        self.pending = None
        self.allow_run = False
        page.set_default_timeout(30_000)
        page.on("pageerror", lambda err: report["errors"].append(str(err)[:400]))
        page.on("response", self.observe)
        page.route("**/*", self.guard)

    def guard(self, route):
        req = route.request
        path = urlsplit(req.url).path
        if req.url.startswith(self.url):
            if req.method == "GET":
                return route.continue_()
            if req.method == "POST" and path == "/api/maps/prepare":
                return route.continue_()
            if self.allow_run and req.method == "POST" and path == "/api/jobs":
                self.allow_run = False
                payload = req.post_data_json
                if payload == self.pending:
                    self.report["submissions"] += 1
                    return route.continue_()
        self.report["errors"].append("Unexpected request " + req.method + " " + path[:150])
        return route.abort()

    def observe(self, response):
        path = urlsplit(response.url).path
        if response.status >= 400:
            self.report["errors"].append([response.status, path])
        if path.startswith("/api/maps/") and "/mesh/" in path:
            self.meshes.append(path)

    def save(self):
        put_json(self.out / "report.json", self.report)

    def wait(self):
        self.page.evaluate(
            "() => new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok())))"
        )

    def shot(self, name):
        self.wait()
        path = self.out / (name + ".png")
        self.page.screenshot(path=path, animations="disabled", timeout=60_000)
        self.report["screenshots"][path.name] = digest(path)
        self.save()

    def pixels(self):
        from PIL import Image

        self.wait()
        data = self.canvas.screenshot(animations="disabled", timeout=45_000)
        return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.int16)

    def config(self):
        inspector = self.page.locator(".inspector")
        inspector.get_by_role("button", name="Config", exact=True).click()
        value = json.loads(inspector.locator("pre.code-text").text_content())
        inspector.get_by_role("button", name="Properties", exact=True).click()
        return value

    def field(self, name, value):
        control = self.page.get_by_label(name, exact=True)
        control.fill(str(value))
        control.press("Enter")
        require(
            math.isclose(float(control.input_value()), value, abs_tol=0.001), f"Rejected {name}"
        )

    def key(self, key):
        self.canvas.focus()
        self.page.keyboard.press(key)
        self.wait()

    def coverage(self):
        self.page.locator(".stage-bar .view-name").click()
        self.page.locator(".view-menu").get_by_text("Frame coverage", exact=True).click()
        self.wait()

    def overlay(self, name, on):
        trigger = self.page.get_by_test_id("overlays")
        trigger.click()
        button = self.page.locator(f'[data-overlay="{name}"]')
        expect(button).to_have_attribute("aria-checked", str(not on).lower())
        button.click()
        expect(button).to_have_attribute("aria-checked", str(on).lower())
        trigger.click()
        self.wait()

    def start(self):
        page = self.page
        with page.expect_response(self.url + "api/maps", timeout=WAIT) as choices:
            index = page.goto(self.url + "?autorun=0", wait_until="domcontentloaded", timeout=WAIT)
        require(index.ok and choices.value.ok, "Could not read the served app and map catalog")
        self.report["indexSha256"] = hashlib.sha256(index.body()).hexdigest()
        expect(page.locator(".app")).to_have_attribute("data-running", "no")
        expect(self.view).to_have_attribute("data-projection", "3d")
        expect(page.get_by_test_id("project-name")).to_have_text("Urban Canyon")
        page.evaluate("document.fonts.ready")
        return {item["kind"]: item for item in choices.value.json() if item["kind"] in SITES}

    def unavailable(self, kind):
        self.page.get_by_test_id("projects").click()
        button = self.page.get_by_test_id("map-" + kind)
        expect(button).to_contain_text("Import")
        button.click()
        dialog = self.page.locator("dialog .map-dialog")
        expect(dialog).to_contain_text(SITES[kind])
        expect(dialog).to_contain_text("Map unavailable")
        expect(dialog.get_by_text("Import ZIP", exact=True)).to_be_visible()
        self.shot(kind + "-unavailable")
        self.page.keyboard.press("Escape")
        self.report["skips"][kind] = "No local map. The UI correctly offered an import."

    def open(self, kind, previous=None):
        page = self.page
        page.get_by_test_id("projects").click()
        option = page.get_by_test_id("map-" + kind)
        expect(option).to_be_enabled()
        expect(option).to_contain_text(SITES[kind])
        start = len(self.meshes)
        with page.expect_response(self.url + "api/maps/prepare", timeout=WAIT) as prepared:
            option.click()
        response = prepared.value
        require(response.ok, f"Map preparation failed ({response.status})")
        asset = response.json()
        spec = asset["map"]
        require(
            spec["source"] == SITES[kind] and spec["material"] == "Original",
            "Unexpected map source or material",
        )
        expect(page.get_by_test_id("project-name")).to_have_text(SITES[kind])
        page.wait_for_function(
            """sha=>{
          const m=document.querySelector('.dt-viewport').dataset
          return m.mapState==='error' || m.mapSha256===sha && m.mapState==='ready'
        }""",
            arg=spec["sha256"],
            timeout=WAIT,
        )
        expect(self.view).to_have_attribute("data-map-state", "ready")
        expect(self.view).to_have_attribute("data-map-sha256", spec["sha256"])
        expect(self.view).to_have_attribute("data-map-material", spec["material"])
        expect(self.view).to_have_attribute("data-map-meshes", str(len(asset["meshes"])))
        expect(self.canvas).to_be_visible()
        expect(page.locator(".coverage-legend")).to_have_count(0)
        paths = [layer["url"] for layer in asset["meshes"]]
        require(
            paths and sorted(self.meshes[start:]) == sorted(paths),
            "Missing or repeated PLY request",
        )
        config = self.config()
        require(not config["buildings"], "Synthetic blocks in the real scene")
        if previous:
            require(previous == config, "Switching maps lost or leaked a draft")
            self.shot(kind + "-restored")
            return
        require(config["map"] == spec, "Editor changed the prepared geographic reference")
        require(
            [n["position"] for n in config["stations"]] == asset["tx_m"]
            and [n["position"] for n in config["receivers"]] == asset["rx_m"]
            and all(not n["waypoints"] for n in config["receivers"]),
            "Wrong initial station layout",
        )
        self.shot(kind + "-initial")
        inventory, faces = verify_meshes(page, self.url, asset, self.out)
        count = sum(item["triangles"] for item in inventory)
        expect(self.view).to_have_attribute("data-map-triangles", str(count))
        row = dict(
            source=SITES[kind],
            sha256=spec["sha256"],
            materials=inventory,
            triangles=count,
            generatedLayout=asset["generatedLayout"],
            stations=len(asset["tx_m"]),
            receivers=len(asset["rx_m"]),
        )
        self.report["sites"][kind] = row
        print("LOADED", SITES[kind], len(inventory), "meshes", count, "triangles", flush=True)
        return config, faces, row

    def navigate(self, kind, row):
        initial = self.pixels()
        require(float(initial.std(axis=(0, 1)).max()) > 8, "Blank map on load")
        origin = self.view.locator("[data-origin]")
        expect(origin).to_be_visible()

        def scale():
            measure = self.page.locator(".view-measure > div")
            meters = float(measure.inner_text().split()[0])
            return meters / measure.locator("i").bounding_box()["width"]

        first = scale()
        self.key("Home")
        all_scale = scale()
        all_view = self.pixels()
        self.shot(kind + "-all")
        self.key("f")
        focused = scale()
        expect(origin).to_be_visible()
        self.shot(kind + "-focus")
        self.coverage()
        region = scale()
        self.key("7")
        expect(self.page.get_by_test_id("view-text")).to_contain_text("Top Orthographic")
        changes = pixel_changes(initial, all_view)
        require(
            all_scale > max(first, region) * 1.2 and region > focused and changes > 2500,
            ("View commands did not reframe the map", first, all_scale, focused, region, changes),
        )
        row["navigation"] = dict(
            initial=first, home=all_scale, focus=focused, coverage=region, changedPixels=changes
        )
        self.shot(kind + "-top")

    def deploy(self, tool, before, faces, offset, row):
        label, group, lift = TOOLS[tool]
        page = self.page
        self.key("Shift+a")
        page.locator(".add-menu").get_by_text(label, exact=True).click()
        expect(self.view).to_have_attribute("data-tool", tool)
        middle = center(self.canvas)
        cursor = page.locator(".view-measure > span")
        # A top orthographic placement has an independently checkable elevation.
        for i in (0, 9, -9, 17, -17):
            px = round(middle[0] + offset[0] + i)
            py = round(middle[1] + offset[1] + i)
            page.mouse.move(px, py)
            values = re.fullmatch(r"X ([-\d.]+)\s+Y ([-\d.]+) m", cursor.inner_text())
            if not values:
                continue
            x, y = map(float, values.groups())
            z = roof(faces, x, y)
            if z is not None and all(
                abs(roof(faces, x + dx, y + dy) - z) < 0.1
                if roof(faces, x + dx, y + dy) is not None
                else False
                for dx, dy in [(-0.1, 0), (0.1, 0), (0, -0.1), (0, 0.1)]
            ):
                break
        else:
            raise AssertionError(f"No supported point for {tool}")
        page.mouse.click(px, py)
        expect(self.view).to_have_attribute("data-tool", "select")
        config = self.config()
        require(len(config[group]) == len(before[group]) + 1, "Placement did not add one device")
        node = config[group][-1]
        key = node["id"]
        require(key.startswith(tool.upper() + "-"), "Unexpected device ID")
        if tool in {"ue", "uav"}:
            require(node["kind"] == tool and config["receiver"] == key, "Wrong active receiver")
        expected = {**before, group: [*before[group], node]}
        if group == "receivers":
            expected["receiver"] = key
        require(expected == config, "Adding a device mutated other scene parameters")
        expect(page.locator(".object-head strong")).to_have_text(key)
        expect(self.view.locator("[data-origin]")).to_be_visible()
        np.testing.assert_allclose(node["position"], [x, y, z + lift], rtol=0, atol=0.12)
        row.setdefault("placements", {})[tool] = dict(
            id=key, enu=node["position"], surface=z, lift=lift
        )
        return config

    def move(self, kind, config, faces, row):
        page = self.page
        old = config["receivers"][-1]
        x, y = center(self.view.locator("[data-origin]"))
        page.mouse.move(x, y)
        page.mouse.down()
        try:
            page.mouse.move(x + 24, y - 19, steps=5)
        finally:
            page.mouse.up()
        after = self.config()
        moved = after["receivers"][-1]
        require(
            moved["id"] == old["id"] and math.dist(moved["position"][:2], old["position"][:2]) > 1,
            "UAV did not move over the mesh",
        )
        x, y, z = moved["position"]
        base = roof(faces, x, y)
        require(
            base is not None and abs(base + 40 - z) < 0.17,
            "Drag did not preserve altitude above the surface",
        )
        self.key("Control+z")
        require(self.config() == config, "Undo did not restore placement")
        self.key("Control+Shift+z")
        require(self.config() == after, "Redo changed the draft")
        page.get_by_role("button", name="Add waypoint", exact=True).click()
        self.field("Waypoint 1 Y", round(y + 12, 1))
        self.field("Waypoint 1 Z", round(z + 3, 1))
        path = self.config()
        node = path["receivers"][-1]
        require(len(node["waypoints"]) == 1, "Missing trajectory waypoint")
        np.testing.assert_allclose(node["waypoints"][0], [x + 10, y + 12, z + 3], rtol=0, atol=0.06)
        self.shot(kind + "-trajectory")
        self.page.locator(".leaf-row").filter(has_text=path["serving"]).locator(".leaf").click()
        hidden = self.pixels()
        self.overlay("trajectories", True)
        shown = self.pixels()
        changed = pixel_changes(hidden, shown)
        require(changed > 3, "Toggling the trajectory layer had no visible effect")
        self.overlay("trajectories", False)
        self.page.locator(".leaf-row").filter(has_text=node["id"]).locator(".leaf").click()
        row["trajectory"] = dict(
            id=node["id"],
            fromENU=old["position"],
            startENU=node["position"],
            waypointENU=node["waypoints"][0],
            changedPixels=changed,
        )
        return path

    def edit(self, kind):
        config, faces, row = self.open(kind)
        start = len(self.meshes)
        self.navigate(kind, row)
        for tool, offset in zip(TOOLS, [(-58, -36), (-37, 49), (61, 38), (45, -37)], strict=True):
            config = self.deploy(tool, config, faces, offset, row)
        self.shot(kind + "-devices")
        config = self.move(kind, config, faces, row)
        site = config["map"]
        self.page.locator(".tree-row.environment").click()
        east = round(site["center"][0]) + 3
        north = round(site["center"][1]) - 2
        width = 2 * max(32, round(site["extent"]) - 6)
        self.field("Centre X", east)
        self.field("Centre Y", north)
        self.field("Width", width)
        self.shot(kind + "-coverage-settings")
        changed = self.config()
        require(
            changed == {**config, "map": {**site, "center": [east, north], "extent": width / 2}},
            "Coverage settings changed device positions or map identity",
        )
        self.coverage()
        self.shot(kind + "-edited")
        self.canvas.focus()
        with self.page.expect_download() as saved:
            self.page.keyboard.press("Control+s")
        data = saved.value.path().read_bytes()
        require(json.loads(data) == changed, "Downloaded configuration differs from the editor")
        row.update(
            region=changed["map"],
            configSha256=hashlib.sha256(data).hexdigest(),
            meshReloads=len(self.meshes) - start,
        )
        require(row["meshReloads"] == 0, "Editing reloaded unchanged geometry")
        print("PASS", SITES[kind], "deployment, trajectory, undo, region, export", flush=True)
        self.save()
        return changed

    def preview(self, edited):
        page = self.page
        page.locator(".tree-row.environment").click()
        page.get_by_test_id("model-quality").select_option("preview")
        page.get_by_label("Coverage grid", exact=True).select_option("16")
        page.get_by_test_id("active-serving").select_option(edited["stations"][-1]["id"])
        self.field("Frames", 8)
        config = self.config()
        sim = config["simulation"]
        require(
            config["map"]["source"] == "Munich"
            and config["map"] == edited["map"]
            and sim["backend"] == "analytic"
            and sim.get("device", "cpu") == "cpu"
            and sim["reflectionOrder"] == 0
            and sim.get("coverageMode", "direct") == "direct"
            and sim["gridSize"] == 16
            and sim["frames"] == 8,
            "Refusing a non-preview or unexpected simulation",
        )
        self.pending = {"module": "scene", "params": config}
        self.allow_run = True
        with page.expect_response(
            lambda r: r.url == self.url + "api/jobs" and r.request.method == "POST"
        ) as sent:
            page.get_by_test_id("run").click()
        response = sent.value
        require(response.ok, "Munich preview submission failed")
        key = response.json()["id"]
        print("RUN", key, flush=True)
        self.report["preview"] = {"id": key}
        self.save()
        page.wait_for_function(
            """id=> {
            const app=document.querySelector('.app')
            return document.querySelector('.error-copy') || (app.dataset.running==='no' && app.dataset.sceneResultId===id)
        }""",
            arg=key,
            timeout=WAIT,
        )
        expect(page.locator("dialog[open]")).to_have_count(0)
        expect(page.locator(".app")).to_have_attribute("data-scene-result-id", key)

        def receipt(endpoint=""):
            res = page.request.get(self.url + "api/jobs/" + key + endpoint, timeout=30_000)
            require(res.ok, "Could not read " + endpoint)
            return res.json()

        job = receipt()
        result = receipt("/result")
        actual = receipt("/request")["params"]
        manifest = receipt("/manifest")
        require(
            job["status"] == "done"
            and job["module"] == "scene"
            and manifest["id"] == result["id"] == key
            and job["physicalValidation"] == "unvalidated"
            and result["backend"] == "analytic",
            "Unexpected solver or validation state",
        )
        require(
            all(
                config[k] == actual[k]
                for k in ("stations", "receivers", "panels", "map", "receiver", "serving")
            ),
            "Job did not use the edited devices",
        )
        site = config["map"]
        require(
            result["map"] == site and result["mapBinding"]["sourceSha256"] == site["sha256"],
            "Result refers to another map",
        )
        grid = result["coverage"]
        require(
            grid["size"] == 16
            and len(grid["values"]) == 256
            and grid["mode"] == "direct"
            and grid["center"] == site["center"]
            and grid["extent"] == site["extent"]
            and grid["groundZ"] == site["groundZ"]
            and grid["planeZ"] == site["groundZ"] + 1.5,
            "Coverage not tied to the selected ENU plane",
        )
        valid = [x for x in grid["values"] if x is not None]
        require(
            valid
            and all(math.isfinite(x) for x in valid)
            and len(valid) == grid["detectedCells"] <= grid["sampledCells"],
            "Coverage masks or received power values are inconsistent",
        )
        frames = result["frames"]
        flight = actual["receivers"][-1]
        require(
            len(frames) == len(result["times"]) == 8 and flight["id"] == actual["receiver"],
            "Missing animated receiver",
        )
        target = np.linspace(flight["position"], flight["waypoints"][0], 8)
        np.testing.assert_allclose(
            [frame["position"] for frame in frames], target, rtol=0, atol=1e-4
        )
        require(any(frame["paths"] for frame in frames), "Active trajectory has no paths")
        expect(page.locator(".coverage-legend")).to_be_visible()
        self.coverage()
        self.key("7")
        self.page.locator(".leaf-row").filter(has_text=flight["id"]).locator(".leaf").click()
        ruler = page.locator(".dta-ruler input")
        expect(ruler).to_have_attribute("max", "7")
        ruler.press("Home")
        expect(ruler).to_have_value("0")
        self.wait()
        start = center(self.view.locator("[data-origin]"))
        self.shot("munich-frame-0")
        ruler.press("End")
        expect(ruler).to_have_value("7")
        self.wait()
        end = center(self.view.locator("[data-origin]"))
        require(math.dist(start, end) > 3, "Timeline did not move the aircraft")
        self.shot("munich-frame-7")
        covered = self.pixels()
        self.overlay("coverage", False)
        expect(page.locator(".coverage-legend")).to_have_count(0)
        bare = self.pixels()
        # Ignore the legend and controls. The pixels inside the projected
        # coverage region itself must change when the layer is toggled.
        diff = pixel_changes(covered[80:-90, 110:-110], bare[80:-90, 110:-110])
        require(diff > 100, "Heatmap was not rendered")
        self.shot("munich-bare")
        self.overlay("coverage", True)
        self.report["preview"].update(
            backend=result["backend"],
            frames=len(frames),
            detected=len(valid),
            sampled=grid["sampledCells"],
            coveragePixels=diff,
            movementPixels=math.dist(start, end),
            paths=sum(len(f["paths"]) for f in frames),
            manifestSha256=job["manifestSha256"],
            physicalValidation=job["physicalValidation"],
        )
        self.save()

    def exercise(self, args):
        catalog = self.start()
        require(set(catalog) == set(SITES), "Missing geographic catalog entry")
        drafts = {}
        for kind in SITES:
            item = catalog[kind]
            if not item["available"]:
                self.unavailable(kind)
                require(args.allow_missing, f"Missing {kind} map, use --allow-missing for CI only")
                print("SKIP", SITES[kind], self.report["skips"][kind], flush=True)
            else:
                drafts[kind] = self.edit(kind)
        if len(drafts) == 2:
            require(
                drafts["zijingang"]["map"]["sha256"] != drafts["munich"]["map"]["sha256"],
                "Both projects identify the same map",
            )
            for kind in SITES:
                self.open(kind, previous=drafts[kind])
            self.report["draftsRestored"] = list(drafts)
        if args.run:
            require("munich" in drafts, "--run requires Munich")
            self.preview(drafts["munich"])
        require(
            self.report["submissions"] == int(args.run) and not self.report["errors"],
            self.report["errors"],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", type=local_url)
    parser.add_argument(
        "--dist", type=Path, help="Serve this existing local build instead of studio/dist"
    )
    parser.add_argument(
        "--port", type=int, default=0, help="Loopback port for the temporary service"
    )
    parser.add_argument("--run", action="store_true", help="Run one Munich CPU direct-path preview")
    parser.add_argument(
        "--allow-missing",
        action="store_true",
        help="Check import prompts and record absent sites as skips",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "outputs/studio" / datetime.now(UTC).strftime("maps-%Y%m%dT%H%M%SZ"),
    )
    args = parser.parse_args()
    if args.url and (args.port or args.dist):
        parser.error("Choose --url or local --port/--dist")
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    require(not any(out.iterdir()), "Select an empty evidence directory")
    report = dict(
        start=now(),
        scriptSha256=digest(Path(__file__)),
        status="RUNNING",
        sites={},
        screenshots={},
        errors=[],
        submissions=0,
        skips={},
        requestedRun=args.run,
        autorun=False,
    )
    print(out, flush=True)
    try:
        with serve(args) as url, sync_playwright() as runtime:
            report["url"] = url
            channel = (
                os.getenv("STUDIO_CHROME_CHANNEL", "chrome" if os.name == "nt" else "") or None
            )
            browser = runtime.chromium.launch(
                channel=channel,
                headless=True,
                args=["--enable-webgl", "--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
            )
            report["browser"] = browser.version
            page = browser.new_page(
                viewport={"width": 1536, "height": 960},
                accept_downloads=True,
                device_scale_factor=1,
                locale="en-US",
                service_workers="block",
            )
            audit = Audit(page, url, out, report)
            try:
                audit.exercise(args)
            except Exception:
                audit.shot("failure")
                raise
            finally:
                browser.close()
        report["status"] = (
            "PASS" if not report["skips"] else ("PASS_WITH_SKIPS" if report["sites"] else "SKIP")
        )
    except Exception as exc:
        report.update(status="FAIL", failure=str(exc)[:1200])
        raise
    finally:
        report["finished"] = now()
        put_json(out / "report.json", report)
        print(report["status"], out / "report.json", flush=True)


if __name__ == "__main__":
    main()
