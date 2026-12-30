"""Verify the built visual editor and the static Generate route against real SDK runs."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import io
import json
import os
import re
import secrets
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, contextmanager
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

import numpy as np
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client
from playwright.sync_api import expect, sync_playwright

from deeptelecom.experiments import example
from deeptelecom.experiments.storage import manifest_at, query, read_array, verify
from deeptelecom.studio import StudioClient, StudioError

from .verify_core import ROOT, owner
from .verify_pages import PREFIX, SITE, StaticFiles


@contextmanager
def serve(pages):
    if pages:
        with ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticFiles, directory=SITE)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                yield f"http://127.0.0.1:{server.server_port}{PREFIX}", None
            finally:
                server.shutdown()
    else:
        os.environ["DT_STUDIO_NATIVE_TOKEN"] = secrets.token_hex(32)
        os.environ["DT_STUDIO_PROFILE"] = "editor-" + secrets.token_hex(6)
        with owner(os.environ["DT_STUDIO_PROFILE"]) as port:
            yield f"http://127.0.0.1:{port}/", StudioClient(port)


def export_and_replay(page, out, *, ofdm=True):
    out.mkdir(exist_ok=True)
    with page.expect_download() as downloaded:
        page.get_by_test_id("export-graph").click()
    path = out / "project.json"
    downloaded.value.save_as(path)
    p = json.loads(path.read_bytes())
    if ofdm:
        assert p == example().model_dump(mode="json")
    raw = subprocess.check_output(
        [
            sys.executable,
            "-m",
            "deeptelecom",
            "experiment",
            "run",
            str(path),
            "--experiment",
            "main",
            "--out",
            str(out / "run"),
        ],
        cwd=ROOT,
    )
    result = json.loads(raw)
    folder = out / "run" / "runs" / result["runId"]
    assert verify(folder)["integrity"] == "PASS"
    return folder


def compare_archive(page, out, folder):
    """Compare every browser tensor with an independently executed CLI project."""
    with page.expect_download(timeout=60000) as event:
        page.get_by_test_id("download-results").click()
    path = out / "results.zip"
    event.value.save_as(path)
    result = manifest_at(folder)
    checked = {}
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        run_id = event.value.suggested_filename.removesuffix(".zip")
        assert re.fullmatch("[a-f0-9]{32}", run_id)
        unpacked = out / run_id
        unpacked.mkdir()
        root = run_id + "/"

        def get(name):
            return archive.read(root + name)

        integrity = json.loads(get("manifest.json"))
        assert integrity["runId"] == root[:-1]
        (unpacked / "manifest.json").write_bytes(get("manifest.json"))
        for key, digest in integrity["files"].items():
            assert re.fullmatch(r"[A-Za-z0-9_-]+\.[a-z0-9]+", key)
            data = get(key)
            assert hashlib.sha256(data).hexdigest() == digest
            (unpacked / key).write_bytes(data)
        assert json.loads(get("project.json")) == json.loads((out / "project.json").read_bytes())
        record = json.loads(get("run.json"))
        assert record["outputs"].keys() == result["outputs"].keys()
        for node, ports in record["outputs"].items():
            assert ports.keys() == result["outputs"][node].keys()
            for port, meta in ports.items():
                ref = meta["ref"].removeprefix("sha256:")
                source = get(ref + ".npy")
                assert hashlib.sha256(source).hexdigest() == ref
                actual = np.load(io.BytesIO(source), allow_pickle=False)
                expected = read_array(folder, result["outputs"][node][port])
                assert actual.shape == expected.shape and actual.dtype == expected.dtype
                if actual.dtype.kind in "bui":
                    np.testing.assert_array_equal(actual, expected)
                else:
                    np.testing.assert_allclose(actual, expected, rtol=1e-9, atol=1e-12)
                checked[f"{node}.{port}"] = dict(
                    shape=list(actual.shape),
                    maxError=float(np.max(np.abs(actual.astype(complex) - expected), initial=0)),
                )
    command = [
        sys.executable,
        "-m",
        "deeptelecom",
        "experiment",
        "reproduce",
        str(unpacked),
        "--out",
        str(out / "reproduced"),
    ]
    process = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, check=False)
    repeat = json.loads(process.stdout)
    repeat.pop("folder", None)
    (out / "reproduce.json").write_text(json.dumps(repeat, indent=2), encoding="utf-8")
    assert process.returncode == 0 and repeat["status"] == "PASS" and repeat["sameConfiguration"]
    assert checked.keys() == repeat["outputs"].keys()
    return dict(tensors=checked, bytes=path.stat().st_size, manifest=True, cliReproduced=True)


@asynccontextmanager
async def agent(port):
    env = get_default_environment()
    env["DT_STUDIO_NATIVE_TOKEN"] = os.environ["DT_STUDIO_NATIVE_TOKEN"]
    env["PYTHONUTF8"] = "1"
    params = StdioServerParameters(
        command=sys.executable,
        cwd=ROOT,
        args=["-m", "deeptelecom.studio_mcp", "--port", str(port)],
        env=env,
    )
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()

        async def call(action, **kwargs):
            reply = await session.call_tool(
                "studio_experiment",
                {"action": action, "arguments": {"projectId": "main", **kwargs}},
            )
            assert not reply.isError, reply.content[0].text[:300]
            return reply.structuredContent or json.loads(reply.content[0].text)

        yield call


async def agent_edit(port, expected, new):
    async with agent(port) as call:
        current = await call("get")
        assert noise_value(current) == expected
        edited = await call(
            "edit",
            revision=current["revision"],
            experimentId="main",
            edits=[dict(op="configure", id="noise", params={"snr_db": new})],
        )
        return edited["revision"]


def check_review(page, client, report, out):
    """Only authorize a fixed test expression in this run's isolated profile."""
    from studio.backend.job import profile_root

    tid = page.get_by_test_id
    profile = os.environ["DT_STUDIO_PROFILE"]
    assert re.fullmatch(r"editor-[0-9a-f]{12}", profile)
    workspace = profile_root(ROOT, profile) / "experiments"
    expect(tid("graph")).to_have_attribute("data-dirty", "false")
    pid = tid("graph").get_attribute("data-project-id")
    rev = int(tid("graph").get_attribute("data-revision"))
    accept = "def scale(x, gain=0.5): return x * gain\n"
    reject = "def other(x, factor=0.2): return x * factor\n"
    yes = hashlib.sha256(accept.encode()).hexdigest()
    no = hashlib.sha256(("symbols\0" + reject).encode()).hexdigest()

    async def stage(*items):
        digests = []
        async with agent(client.port) as call:
            for code, kind, options in items:
                response = await call(
                    "propose_algorithm",
                    projectId=pid,
                    revision=rev,
                    source=code,
                    interface=kind,
                    **options,
                )
                assert response["status"] == "pending_local_review"
                digests.append(response["sha256"])
        return digests

    with ThreadPoolExecutor(max_workers=1) as executor:
        items = [(accept, "waveform", {}), (reject, "symbols", {})]
        assert executor.submit(asyncio.run, stage(*items)).result(timeout=60) == [yes, no]
    tid("review-algorithms").click()
    dialog = tid("algorithm-review")
    listing = dialog.get_by_label("Proposal", exact=True)
    expect(listing).to_be_visible(timeout=30000)
    assert not tid("approve-proposal").count() and not tid("reject-proposal").count()

    def decide(code, decision, digest, tensor=False):
        listing.select_option(digest)
        expect(tid("algorithm-sha")).to_have_text(digest)
        assert tid("algorithm-source").text_content() == code
        if tensor:
            fields = dialog.locator(".contract-ports")
            expect(fields).to_contain_text("observation")
            expect(fields).to_contain_text("complex128 · [1]")
            expect(fields).to_contain_text("symbol × 512")
            dialog.locator("details summary").click()
            expect(tid("algorithm-contract")).to_be_visible()
            contract_text = tid("algorithm-contract").text_content()
            contract = json.loads(contract_text)
            assert contract["outputs"]["y"]["role"] == "observation"
            assert contract["outputs"]["y"]["unit"] == "1"
            assert contract["inputs"]["x"]["shape"] == [512]
            text = "tensor\0" + contract_text + "\0" + code
            assert hashlib.sha256(text.encode()).hexdigest() == digest
            page.screenshot(path=out / "tensor-contract.png")
            dialog.locator("details summary").click()
        else:
            assert tid("algorithm-contract").count() == 0
        dialog.get_by_label("Local command", exact=True).select_option(decision)
        expect(tid("algorithm-command")).to_contain_text(
            f"--project-id {pid} --revision {rev} --sha256 {digest}"
        )
        if decision == "approve":
            page.screenshot(path=out / ("tensor-review.png" if tensor else "review.png"))
        subprocess.run(
            [
                sys.executable,
                "-m",
                "deeptelecom",
                "experiment",
                decision,
                "--workspace",
                str(workspace),
                "--project-id",
                pid,
                "--revision",
                str(rev),
                "--sha256",
                digest,
            ],
            check=True,
            cwd=ROOT,
            stdout=subprocess.PIPE,
        )

    decide(reject, "reject", no)
    decide(accept, "approve", yes)
    expect(tid("graph")).to_have_attribute("data-revision", str(rev + 1), timeout=30000)
    expect(dialog).to_contain_text("Project changed")
    dialog.get_by_title("Refresh proposals", exact=True).click()
    expect(dialog).to_contain_text("No pending algorithms")
    page.keyboard.press("Escape")
    assert page.locator('[data-add-kind="project.other"]').count() == 0
    page.locator('[data-add-kind="project.scale"]').click()
    page.get_by_label("project_scale.waveform", exact=True).select_option("prefix.waveform")
    gain = page.locator('[data-param="gain"] input')
    expect(gain).to_have_value("0.5")
    gain.fill("0.25")
    gain.press("Enter")
    tid("run-selection").click()
    tid("graph-result").wait_for(timeout=60000)
    run = tid("graph-result").get_attribute("title")

    def waveform(node):
        return np.array(
            client.experiment(
                "query", projectId=pid, runId=run, node=node, port="waveform", offset=0, limit=128
            )["values"]
        )

    np.testing.assert_array_equal(waveform("project_scale"), 0.25 * waveform("prefix"))
    page.screenshot(path=out / "project-algorithm.png")
    report["proposal"] = {
        "mcpProposed": True,
        "readOnlyBrowser": True,
        "approvedByTestCLI": yes,
        "rejectedByTestCLI": no,
        "runId": run,
        "samples": 128,
        "gain": 0.25,
    }

    expect(tid("graph")).to_have_attribute("data-dirty", "false")
    rev = int(tid("graph").get_attribute("data-revision"))
    code = "def twice(x, gain=2.0): return gain*x"
    symbols = dict(kind="Symbols", axes=["symbol"], unit="1", shape=[512], dtype="complex128")
    contract = dict(inputs={"x": symbols}, outputs={"y": symbols})
    with ThreadPoolExecutor(max_workers=1) as executor:
        task = stage((code, "tensor", {"contract": contract}))
        (digest,) = executor.submit(asyncio.run, task).result(timeout=60)
    tid("review-algorithms").click()
    expect(listing).to_be_visible(timeout=30000)
    assert not tid("approve-proposal").count() and not tid("reject-proposal").count()
    decide(code, "approve", digest, tensor=True)
    expect(tid("graph")).to_have_attribute("data-revision", str(rev + 1), timeout=30000)
    page.keyboard.press("Escape")
    page.locator('[data-add-kind="project.twice"]').click()
    page.get_by_label("project_twice.x", exact=True).select_option("mapper.symbols")
    expect(gain).to_have_value("2")
    tid("run-selection").click()
    tid("graph-result").wait_for(timeout=60000)
    tensor_run = tid("graph-result").get_attribute("title")
    assert tensor_run != run
    for offset in range(0, 512, 128):

        def read(node, port, offset=offset):
            result = client.experiment(
                "query",
                projectId=pid,
                runId=tensor_run,
                node=node,
                port=port,
                offset=offset,
                limit=128,
            )
            assert result["shape"] == [512] and len(result["values"]) == 128
            return np.array(result["values"])

        np.testing.assert_array_equal(read("project_twice", "y"), 2 * read("mapper", "symbols"))
    page.screenshot(path=out / "tensor-algorithm.png")
    report["tensorProposal"] = {"digest": digest, "runId": tensor_run, "symbols": 512, "gain": 2.0}
    page.locator('.graph-primary [title="Project settings"]').click()
    page.get_by_role("button", name="Local assets · 2", exact=True).click()
    assets = tid("project-assets")
    entry = assets.locator('[data-asset-id="twice"]')
    entry.locator("summary").click()
    expect(entry).to_contain_text(digest)
    revision = int(tid("graph").get_attribute("data-revision"))
    pack = tid("pack-instructions")
    pack.locator("summary").click()
    expect(pack).to_contain_text(f"--project-id {pid} --revision {revision} --out project.zip")
    expect(pack).not_to_contain_text("--include-data")
    pack.scroll_into_view_if_needed()
    page.screenshot(path=out / "asset-references.png")
    with page.expect_download() as saved:
        tid("export-graph").click()
    document = out / "references.json"
    saved.value.save_as(document)
    descriptors = json.loads(document.read_bytes())["algorithms"]
    assert {item["sha256"] for item in descriptors} == {yes, digest}
    before = client.experiment("list")
    tid("projects").click()
    expect(page.get_by_text("Copy requires packaged assets", exact=True)).to_be_disabled()
    with page.expect_file_chooser() as chooser:
        page.get_by_text("Import project", exact=True).click()
    chooser.value.set_files(document)
    expect(page.locator(".graph-error")).to_contain_text("only asset references")
    assert client.experiment("list") == before
    page.get_by_title("Dismiss", exact=True).click()
    report["localAssets"] = {
        "algorithms": len(descriptors),
        "blockedReferenceImport": True,
        "revision": revision,
    }


def check_examples(page, client, report, out):
    tid = page.get_by_test_id
    original = client.experiment("get", projectId="main")
    official = client.experiment("examples")["examples"]
    expected = {item["id"]: item for item in official}
    assert "radio_radar" in expected and "radio_lte_sionna" in expected
    tid("show-examples").click()
    library = tid("example-library")
    rows = library.locator("[data-example-id]")
    expect(rows).to_have_count(len(official), timeout=30000)
    assert {row.get_attribute("data-example-id") for row in rows.all()} == set(expected)
    page.screenshot(path=out / "examples.png")
    term = library.get_by_label("Find examples", exact=True)
    term.fill("MATLAB Sionna")
    deps = library.locator('[data-example-id="radio_lte_sionna"]')
    expect(deps).to_be_visible()
    for requirement in ["LTE Toolbox", "MATLAB", "Sionna RT"]:
        expect(deps).to_contain_text(requirement)
    page.screenshot(path=out / "requirements.png")
    term.fill("")
    library.get_by_label("Example category", exact=True).select_option("Sensing")
    example = expected["radio_radar"]
    expect(rows).to_have_count(sum(item["category"] == "Sensing" for item in official))
    button = library.locator('[data-example-id="radio_radar"]')
    button.click()
    library.wait_for(state="hidden", timeout=30000)
    expect(page.locator("[data-node]")).to_have_count(example["nodes"])
    pid = tid("graph").get_attribute("data-project-id")
    assert pid != "main"
    studio = client.experiment("get", projectId=pid)
    source = client.experiment("examples", id="radio_radar")["project"]
    assert studio["project"] == {**source, "id": pid} and not studio["runs"]
    assert client.experiment("get", projectId="main")["project"] == original["project"]
    tid("validate-graph").click()
    tid("graph-estimate").wait_for(timeout=30000)
    tid("run").click()
    tid("graph-result").wait_for(timeout=90000)
    rid = tid("graph-result").get_attribute("title")
    outputs = client.experiment("result", projectId=pid, runId=rid)["outputs"]
    assert outputs["rd"]["cube"]["kind"] == "RadarCube"
    assert outputs["truth"]["targets"]["role"] == "ground_truth"
    reader = evaluation_reader(page, client, pid, rid, report.setdefault("radar", {}))
    metrics = reader("match", "metrics")
    assert len(metrics) > 0 and np.isfinite(metrics).all()
    report["radar"].update(
        {
            "projectId": pid,
            "runId": rid,
            "shape": outputs["rd"]["cube"]["shape"],
            "metrics": metrics,
            "examples": len(expected),
            "requires": expected["radio_lte_sionna"]["requirements"],
            "originalPreserved": True,
        }
    )
    page.screenshot(path=out / "radar-editor.png")
    tid("graph-result").click()
    tid("output-picker").select_option("match.metrics")
    expect(tid("metric-table").locator("b")).to_have_count(len(metrics))
    page.screenshot(path=out / "radar-metrics.png")
    tid("output-picker").select_option("rd.cube")
    expect(tid("raster-ready")).to_have_attribute("data-mask", "", timeout=30000)
    page.get_by_label("Detection mask", exact=True).select_option("search.mask")
    expect(tid("raster-ready")).to_have_attribute("data-mask", "search.mask", timeout=30000)
    wait_map(page)
    page.screenshot(path=out / "radar-map.png")
    with page.expect_download() as export:
        tid("raster-export").click()
    path = out / "range-doppler.json"
    export.value.save_as(path)
    preview = json.loads(path.read_bytes())
    assert preview["runId"] == rid and preview["geometry"] == "monostatic"
    assert preview["mask"] == "search.mask" and preview["output"] == "rd.cube"
    folder = profile_run(pid, rid)
    assert verify(folder)["integrity"] == "PASS"
    meta = manifest_at(folder)["outputs"]
    radar = meta["rd"]["cube"]
    cube = read_array(folder, radar)
    mask = read_array(folder, meta["search"]["mask"])
    tx = read_array(folder, meta["grid"]["grid"])
    rx = read_array(folder, meta["fft"]["grid"])
    assert tx.shape == rx.shape == cube.shape and np.all(np.abs(tx) > 0)
    assert radar["attrs"]["window"] == "boxcar" and max(cube.shape) <= 256
    d, r = cube.shape
    # Evaluate the two Fourier sums directly, including signed subcarrier order.
    phase_r = np.exp(2j * np.pi * np.outer(np.arange(r) - r // 2, np.arange(r)) / r)
    phase_d = np.exp(-2j * np.pi * np.outer(np.arange(d) - d // 2, np.arange(d)) / d)
    direct = phase_d @ (rx / tx) @ phase_r / (r * d)
    np.testing.assert_allclose(direct, cube, atol=1e-12, rtol=1e-9)
    power = 20 * np.log10(np.maximum(1e-15, np.abs(cube)))
    np.testing.assert_allclose(preview["powerDb"], power, atol=1e-11, rtol=1e-12)
    attrs = radar["attrs"]
    ranges = np.arange(r) * attrs["range_bin_m"]
    speeds = (np.arange(d) - d // 2) * attrs["velocity_per_bin_m_s"]
    np.testing.assert_allclose(preview["rangeM"], ranges)
    np.testing.assert_allclose(preview["velocityMps"], speeds)
    np.testing.assert_allclose(
        preview["dopplerHz"], (np.arange(d) - d // 2) * attrs["doppler_bin_hz"]
    )
    assert 0 < int(mask.sum()) == preview["totalDetections"] == len(preview["detections"])
    expected_hits = sorted((ranges[x], speeds[y], power[y, x]) for y, x in np.argwhere(mask))
    actual_hits = sorted(
        (hit["rangeM"], hit["velocityMps"], hit["powerDb"]) for hit in preview["detections"]
    )
    np.testing.assert_allclose(actual_hits, expected_hits)
    page.get_by_label("Vertical axis", exact=True).select_option("hz")
    wait_map(page)
    page.screenshot(path=out / "radar-doppler.png")
    tid("toggle-raster").click()
    expect(tid("metric-table").locator("b")).to_have_count(r)
    tid("output-picker").select_option("search.mask")
    row = int(np.argwhere(mask)[0, 0])
    index = page.locator('[data-tensor-axis="doppler"] input')
    index.fill(str(row))
    index.press("Enter")
    flags = [str(bool(v)).lower() for v in mask[row]]
    assert set(flags) == {"false", "true"}
    expect(tid("metric-table").locator("b")).to_have_text(flags)
    page.screenshot(path=out / "boolean-mask.png")
    report["radar"]["booleanRow"] = {"bin": row, "count": len(flags), "true": flags.count("true")}
    report["radar"].update(
        {
            "directDftMaxError": float(np.abs(cube - direct).max()),
            "maskCrossings": actual_hits,
            "gridVerified": True,
        }
    )
    page.locator('button[data-mode="Simulate"]').click()

    tid("show-examples").click()
    library.locator('[data-example-id="radio_ambiguity"]').click()
    library.wait_for(state="hidden", timeout=30000)
    pid = tid("graph").get_attribute("data-project-id")
    tid("run").click()
    tid("graph-result").wait_for(timeout=120000)
    second = tid("graph-result").get_attribute("title")
    tid("graph-result").click()
    tid("output-picker").select_option("bi_caf.cube")
    expect(tid("raster-ready")).to_contain_text("excess path")
    expect(page.get_by_label("Vertical axis", exact=True)).to_contain_text("Excess path rate (m/s)")
    masks = page.get_by_label("Detection mask", exact=True)
    expect(masks).not_to_contain_text("mono_cfar.mask")
    masks.select_option("bi_cfar.mask")
    expect(tid("raster-ready")).to_have_attribute("data-mask", "bi_cfar.mask")
    wait_map(page)
    page.screenshot(path=out / "bistatic.png")
    with page.expect_download() as export:
        tid("raster-export").click()
    path = out / "bistatic.json"
    export.value.save_as(path)
    second_map = json.loads(path.read_bytes())
    assert second_map["geometry"] == "bistatic" and second_map["runId"] == second
    outputs = manifest_at(profile_run(pid, second))["outputs"]
    bi = outputs["bi_caf"]["cube"]
    mono = outputs["mono_caf"]["cube"]
    np.testing.assert_allclose(bi["attrs"]["range_bin_m"], 2 * mono["attrs"]["range_bin_m"])
    assert second_map["totalDetections"] > 0
    report["bistatic"] = {
        "runId": second,
        "mask": second_map["mask"],
        "geometry": second_map["geometry"],
        "rangeReference": second_map["rangeReference"],
        "detections": second_map["detections"],
    }
    page.locator('button[data-mode="Simulate"]').click()


def check_transfer(page, client, report, out):
    """Import our own two-revision package and compare an actual cache hit with a bypass."""
    from deeptelecom.experiments.workspace import Workspace
    from studio.backend.job import profile_root

    profile = os.environ["DT_STUDIO_PROFILE"]
    assert re.fullmatch(r"editor-[0-9a-f]{12}", profile)
    workspace = profile_root(ROOT, profile) / "experiments"
    src = Workspace(out / "package-source")
    pid = "handoff_demo"
    p = example().model_copy(update={"id": pid, "name": "Portable QPSK"})
    assert src.save(p, 0) == 1
    project = p.model_copy(update={"name": "Portable QPSK 2"})
    assert src.save(project, 1) == 2
    document = project.model_dump(mode="json")
    archive = out / "transfer.zip"

    def cli(*args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-m", "deeptelecom", "experiment", *map(str, args)], cwd=ROOT
            )
        )

    packed = cli(
        "pack", "--workspace", src.root, "--project-id", pid, "--revision", 2, "--out", archive
    )
    review = cli("inspect-package", archive)
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert sha == packed["sha256"] == review["sha256"]
    assert review["project"] == document and not review["algorithms"] and not document["datasets"]
    imported = cli("unpack", archive, "--workspace", workspace, "--authorize-sha256", sha)
    assert imported == dict(sha256=sha, projectId=pid, sourceRevision=2, revision=1)
    assert client.experiment("get", projectId=pid)["project"] == document
    tid = page.get_by_test_id
    tid("projects").click()
    page.locator(".projects-menu button").filter(has_text=pid).click()
    expect(tid("graph")).to_have_attribute("data-project-id", pid, timeout=30000)
    expect(tid("graph")).to_have_attribute("data-revision", "1")
    expect(tid("experiment-picker")).to_have_value("main")
    manifests = []
    for force in (False, False, True):
        if force:
            page.locator("#toggle-run").click()
            tid("force-recompute").wait_for()
            page.screenshot(path=out / "force-menu.png")
            tid("force-recompute").click()
        else:
            tid("run").click()
        if manifests:
            expect(tid("graph-result")).not_to_have_attribute(
                "title", manifests[-1]["runId"], timeout=30000
            )
        tid("graph-result").wait_for(timeout=90000)
        rid = tid("graph-result").get_attribute("title")
        assert rid not in {m["runId"] for m in manifests}
        folder = profile_run(pid, rid)
        assert verify(folder)["integrity"] == "PASS"
        m = manifest_at(folder)
        assert m["runId"] == rid and m["projectId"] == pid and m["experimentId"] == "main"
        assert m["revision"] == 1 and m["version"] == 1 and m["project"] == document
        assert m["forceRecompute"] is force and m["status"] == "completed"
        if manifests:
            assert m["outputs"] == manifests[0]["outputs"]
        manifests.append(m)
    cold, warm, fresh = manifests
    assert not cold["cached"] and set(warm["cached"]) == set(warm["nodes"])
    assert not fresh["cached"] and not any(v.get("cached_from") for v in fresh["nodes"].values())
    tid("graph-result").click()
    expect(tid("cached-nodes")).to_have_text("0")
    expect(tid("result-project")).to_have_text(pid + " · r1")
    expect(page.get_by_text("Forced · Cached nodes", exact=True)).to_be_visible()
    page.screenshot(path=out / "force-result.png")
    page.locator('button[data-mode="Simulate"]').click()
    report["transfer"] = {
        **imported,
        "runIds": [m["runId"] for m in manifests],
        "cached": [len(m["cached"]) for m in manifests],
        "manifestVersion": fresh["version"],
        "projectVersion": fresh["project"]["version"],
        "experimentId": fresh["experimentId"],
        "forceRecompute": fresh["forceRecompute"],
        "identicalOutputReferences": True,
    }


def check_frame(page, client, report, out):
    tid = page.get_by_test_id
    tid("show-examples").click()
    library = tid("example-library")
    library.locator('[data-example-id="optical_world"]').click()
    library.wait_for(state="hidden", timeout=30000)
    pid = tid("graph").get_attribute("data-project-id")
    page.reload()
    expect(tid("graph")).to_have_attribute("data-project-id", pid, timeout=30000)
    assert (
        client.experiment("get", projectId=pid)["project"]["experiments"][0]["scene"] == "crossing"
    )
    shots = []
    for width in (91, 541):
        if width > 512:
            page.locator('[data-node="camera"] .graph-node-title').click()
            field = page.locator('[data-param="width"] input')
            field.fill(str(width))
            field.press("Enter")
        tid("run").click()
        tid("graph-result").wait_for(timeout=120000)
        rid = tid("graph-result").get_attribute("title")
        tid("graph-result").click()
        tid("output-picker").select_option("camera.pixels")
        frame = tid("frame-view")
        expect(frame).to_have_attribute("data-frame", "0", timeout=20000)
        source = profile_run(pid, rid)
        signals = manifest_at(source)["outputs"]["camera"]
        images = read_array(source, signals["pixels"])
        time = read_array(source, signals["time"])
        assert images.shape[2] == width and time[0] == 0.025
        n = int(np.argmin(np.abs(time - 0.5)))
        if width == 91:
            assert (images[0] > 160).sum() > 0 and (images[n] > 160).sum() == 0
        step = (width + 511) // 512
        selected = [0, len(time) - 1, n] if width == 91 else [0]
        for index in selected:
            if index:
                field = page.get_by_label("Frame", exact=True)
                field.fill(str(index))
                field.press("Enter")
            expect(frame).to_have_attribute("data-frame", str(index), timeout=20000)
            displayed = float(tid("exposure-time").inner_text().removesuffix(" s"))
            np.testing.assert_allclose(displayed, time[index], atol=1e-10)
            samples = images[index, ::step, ::step]
            canvas = frame.locator("canvas")
            rgba = canvas.evaluate(
                "(c)=>Array.from(c.getContext('2d').getImageData(0,0,c.width,c.height).data)"
            )
            rendered = np.array(rgba).reshape((*samples.shape, 4))
            for color in range(3):
                np.testing.assert_array_equal(rendered[:, :, color], samples)
            assert np.all(rendered[:, :, 3] == 255)
            shots.append(
                {
                    "runId": rid,
                    "frame": index,
                    "timeS": displayed,
                    "stride": step,
                    "checkedPixels": int(samples.size),
                }
            )
            page.screenshot(path=out / f"camera-{width}-{index}.png")
        with page.expect_download() as png:
            tid("frame-export").click()
        path = out / f"frame-{width}.png"
        png.value.save_as(path)
        header = path.read_bytes()[:24]
        assert header[:8] == bytes.fromhex("89504e470d0a1a0a")
        assert [int.from_bytes(header[start : start + 4], "big") for start in (16, 20)] == list(
            samples.shape[::-1]
        )
        if width == 91:
            canvas.click()
            expect(tid("metric-table").locator("b")).to_have_count(width)
            values = np.array(
                [int(s) for s in tid("metric-table").locator("b").all_text_contents()]
            )
            np.testing.assert_array_equal(values, images[n, images.shape[1] // 2])
            tid("toggle-frame").click()
            expect(frame).to_have_attribute("data-frame", str(n))
        page.locator('button[data-mode="Simulate"]').click()
    report["optical"] = {
        "frames": shots,
        "reloadProject": pid,
        "pixelToTensor": True,
        "imageExport": True,
    }


def wait_map(page):
    chart = page.locator(".graph-results .plot-area")
    expect(chart).to_have_attribute("aria-busy", "false", timeout=30000)
    # A visible axis and scatter overlay can precede the last painted heatmap row.
    page.wait_for_function(
        """() => [...document.querySelectorAll('.graph-results .plot-area canvas')].some((canvas)=>{
        const ctx=canvas.getContext('2d')
        if (!ctx || !canvas.width || !canvas.height) return false
        for(const x of [0.2,0.4,0.6,0.75]) for(const y of [0.16,0.27,0.45,0.57,0.75]){
            const [r,g,b,a]=ctx.getImageData(Math.floor(x*canvas.width),Math.floor(y*canvas.height),1,1).data
            if(a<150||r+g+b<135)return false
        }
        return true
    })""",
        timeout=20000,
    )


def profile_run(pid, rid):
    from deeptelecom.experiments.workspace import Workspace
    from studio.backend.job import profile_root

    profile = os.environ["DT_STUDIO_PROFILE"]
    assert re.fullmatch(r"editor-[0-9a-f]{12}", profile)
    assert re.fullmatch(r"[0-9a-f]{32}", rid)
    return Workspace(profile_root(ROOT, profile) / "experiments").directory(pid) / "runs" / rid


def noise_value(record):
    return next(
        n["params"]["snr_db"]
        for n in record["project"]["experiments"][0]["nodes"]
        if n["id"] == "noise"
    )


def check_spectrum(page, folder, report, out):
    """Use a direct DFT on a non-power-of-two slice, independent of SDK FFT code."""
    tid = page.get_by_test_id
    tid("toggle-spectrum").click()
    for label, value in [("Window length", 127), ("First sample", 19)]:
        field = page.get_by_label(label, exact=True)
        field.fill(str(value))
        field.press("Enter")
        expect(tid("spectrum-export")).to_be_enabled(timeout=15000)
    expect(tid("spectrum-ready")).to_have_attribute("data-offset", "19")
    expect(tid("spectrum-ready")).to_have_attribute("data-limit", "127")
    page.locator(".graph-results canvas,.graph-results svg:not(.lucide)").first.wait_for()
    page.screenshot(path=out / "spectrum.png")
    with page.expect_download() as event:
        tid("spectrum-export").click()
    event.value.save_as(out / "spectrum.json")
    data = json.loads((out / "spectrum.json").read_bytes())["series"][0]
    assert data["window"] == "hann" and data["offset"] == 19 and data["limit"] == 127
    meta = manifest_at(folder)["outputs"]["prefix"]["waveform"]
    assert data["sampleRateHz"] == meta["fs"]
    x = read_array(folder, meta)[19:146]
    n = len(x)
    indices = np.arange(n)
    bins = indices - n // 2
    weights = np.sin(np.pi * indices / (n - 1)) ** 2
    transform = np.exp(-2j * np.pi * np.outer(bins, indices) / n) @ (x * weights)
    power = np.abs(transform) ** 2 / (n * np.sum(weights**2))
    expected = 10 * np.log10(np.maximum(power, 1e-30))
    np.testing.assert_allclose(data["frequencyHz"], bins * meta["fs"] / n, rtol=1e-12)
    np.testing.assert_allclose(data["powerDb"], expected, rtol=0, atol=1e-8)
    np.testing.assert_allclose(
        np.sum(10 ** (np.asarray(data["powerDb"]) / 10)),
        np.average(np.abs(x) ** 2, weights=weights**2),
        rtol=1e-12,
    )
    report["spectrum"] = {
        "offset": 19,
        "samples": n,
        "directDftMaxErrorDb": float(np.max(np.abs(expected - data["powerDb"]))),
    }
    tid("toggle-spectrum").click()


def check_sync(page, client, report, out):
    tid = page.get_by_test_id
    page.locator('[data-node="noise"] .graph-node-title').click()
    snr = page.locator('[data-param="snr_db"] input')
    with ThreadPoolExecutor(max_workers=1) as executor:
        next_revision = executor.submit(asyncio.run, agent_edit(client.port, 4, 6)).result(
            timeout=60
        )
        expect(tid("graph")).to_have_attribute("data-revision", str(next_revision), timeout=15000)
        expect(snr).to_have_value("6")
        snr.fill("7")
        remote = executor.submit(asyncio.run, agent_edit(client.port, 6, -2)).result(timeout=60)
        with page.expect_response(
            lambda r: (
                r.url.endswith("/api/experiments")
                and r.request.post_data_json.get("action") == "catalog"
            )
        ):
            pass
        expect(snr).to_have_value("7")
        snr.press("Enter")
        notice = page.locator(".graph-error")
        expect(notice).to_contain_text("draft")
        page.screenshot(path=out / "concurrent.png")
        notice.get_by_text("Save a copy").click()
        expect(tid("graph")).not_to_have_attribute("data-project-id", "main")
        new_id = tid("graph").get_attribute("data-project-id")
        assert noise_value(client.experiment("get", projectId=new_id)) == 7
        original = client.experiment("get", projectId="main")
        assert original["revision"] == remote and noise_value(original) == -2
        report["mcp"] = {
            "readDesktop": 4,
            "applied": 6,
            "conflictKept": 7,
            "original": -2,
            "revision": remote,
        }


def check_study(page, report, out):
    tid = page.get_by_test_id
    tid("open-groups").click()
    tid("new-study").click()
    tid("add-axis").select_option("noise.snr_db")
    page.get_by_label("noise.snr_db", exact=True).fill("[-4,2,8]")
    runs = page.get_by_label("Repeats", exact=True)
    runs.fill("2")
    runs.press("Enter")
    tid("estimate-study").click()
    expect(tid("study-estimate")).to_contain_text("6 runs", timeout=30000)
    tid("study-mode").select_option("batch")
    count = page.get_by_label("New runs", exact=True)
    count.fill("2")
    count.press("Enter")
    tid("run-study").click()
    expect(tid("study-results")).to_have_attribute("data-status", "paused", timeout=90000)
    group_run = tid("study-results").get_attribute("data-group-run")
    tid("verify-group").click()
    expect(tid("study-integrity")).to_contain_text("PASS", timeout=30000)
    page.screenshot(path=out / "checkpoint.png")
    with page.expect_download() as event:
        tid("study-results").get_by_text("Export", exact=True).click()
    event.value.save_as(out / "checkpoint.json")
    initial = json.loads((out / "checkpoint.json").read_bytes())
    assert len(initial["rows"]) == 2 and initial["group"]["axis_order"] == ["noise.snr_db"]
    pid = tid("graph").get_attribute("data-project-id")
    page.reload()
    expect(tid("graph")).to_have_attribute("data-project-id", pid, timeout=30000)
    tid("open-groups").click()
    tid("study-history").select_option(group_run)
    expect(tid("study-results")).to_have_attribute("data-status", "paused", timeout=15000)
    expect(tid("study-mode")).to_have_value("background")
    tid("resume-study").click()
    expect(tid("study-results")).to_have_attribute("data-status", "completed", timeout=90000)
    assert tid("study-results").get_attribute("data-group-run") == group_run
    tid("verify-group").click()
    expect(tid("study-integrity")).to_contain_text("PASS", timeout=30000)
    with page.expect_download() as event:
        tid("study-results").get_by_text("Export", exact=True).click()
    path = out / "study.json"
    event.value.save_as(path)
    data = json.loads(path.read_bytes())
    assert len(data["rows"]) == 6 and len(data["candidates"]) == 3 and not data["failures"]
    assert data["rows"][:2] == initial["rows"]
    assert len({r["runId"] for r in data["rows"]}) == 6
    seeds = [{r["seed"] for r in data["rows"] if r["candidate"] == i} for i in range(3)]
    assert len(seeds[0]) == 2 and seeds[0] == seeds[1] == seeds[2]
    for c in data["candidates"]:
        points = [r["value"] for r in data["rows"] if r["candidate"] == c["candidate"]]
        np.testing.assert_allclose(np.mean(points), c["value"])
    assert data["best"]["value"] == min(c["value"] for c in data["candidates"])
    report["study"] = {
        "restored": group_run,
        "preserved": 2,
        "verified": tid("study-integrity").inner_text(),
        "rows": 6,
        "pairedSeeds": True,
        "best": data["best"]["params"],
        "values": [c["value"] for c in data["candidates"]],
    }
    page.screenshot(path=out / "study.png")
    for chart, name in (("convergence", "convergence"), ("0", "cdf")):
        tid("study-plot").select_option(chart)
        chart_element = tid("study-results").locator("canvas,svg:not(.lucide)").first
        chart_element.wait_for()
        chart_element.scroll_into_view_if_needed()
        expect(chart_element).to_be_in_viewport(ratio=0.8)
        page.screenshot(path=out / (name + ".png"))
    report["study"]["charts"] = ["convergence", "cdf"]
    page.keyboard.press("Escape")
    tid("study-results").wait_for(state="hidden")


def check_scene(page, client, report, out):
    tid = page.get_by_test_id
    tid("graph-canvas").click(position={"x": 8, "y": 14})
    tid("capture-scene").click()
    page.locator('[data-node="link"] .graph-node-title').click()
    tones = page.locator('[data-param="tones"] input')
    tones.fill("81")
    tones.press("Enter")
    tid("run").click()
    page.locator('[data-testid="graph-result"],.graph-error').first.wait_for(timeout=90000)
    assert page.locator(".graph-error").count() == 0
    pid = tid("graph").get_attribute("data-project-id")
    rid = tid("graph-result").get_attribute("title")
    result = client.experiment("result", projectId=pid, runId=rid)
    project = client.experiment("get", projectId=pid)["project"]
    scene = project["scenes"][-1]["data"]
    shape = result["outputs"]["link"]["cfr"]["shape"]
    assert shape == [
        scene["simulation"]["frames"],
        len(scene["receivers"]),
        len(scene["stations"]),
        81,
    ]
    report["scene"] = {"shape": shape, "runId": rid, "format": project["scenes"][-1]["format"]}
    page.screenshot(path=out / "scene-links.png")
    tid("experiment-picker").select_option("main")


def evaluation_reader(page, client, pid, rid, record):
    """Check role redaction over the agent channel, evaluate independently in the local UI."""
    result = client.experiment("result", projectId=pid, runId=rid)
    denied = record["agentDenied"] = []
    origin = f"http://127.0.0.1:{client.port}"
    assert page.url.startswith(origin + "/")

    def read(node, port, offset=0, limit=256):
        args = dict(projectId=pid, runId=rid, node=node, port=port, offset=offset, limit=limit)
        meta = result["outputs"][node][port]
        if meta["role"] in ("observation", "prior", "prediction"):
            return client.experiment("query", **args)["values"]
        assert "stats" not in meta and "attrs" not in meta
        try:
            client.experiment("query", **args)
        except StudioError as err:
            assert "Agent query requires" in str(err)
        else:
            raise AssertionError(f"Unexpected agent disclosure of {node}.{port}")
        if f"{node}.{port}" not in denied:
            denied.append(f"{node}.{port}")
        result_page = page.request.post(
            origin + "/api/experiments",
            headers={"Origin": origin, "X-Studio": "1"},
            data={"action": "query", **args},
        )
        assert result_page.ok
        values = result_page.json()
        assert values["ref"] == meta["ref"]
        return values["values"]

    return read


def check_feedback(page, client, report, out):
    tid = page.get_by_test_id
    tid("projects").click()
    with page.expect_file_chooser() as chooser:
        page.get_by_text("Import project", exact=True).click()
    chooser.value.set_files(ROOT / "examples/feedback.json")
    expect(tid("graph")).to_have_attribute("data-project-id", "feedback", timeout=20000)
    expect(tid("experiment-picker")).to_have_value("main")
    if not tid("schedule-mode").count():
        page.get_by_role("button", name="Execution schedule", exact=True).click()
    expect(tid("schedule-mode")).to_have_value("event")
    first = client.experiment("get", projectId="feedback")
    assert first["project"]["version"] == 1 and first["project"]["experiments"][0]["id"] == "main"
    page.locator('[data-node="link"] .graph-node-title').click()
    expect(page.get_by_label("Clock", exact=True)).to_have_value("channel")
    delay = page.locator('[data-delay="link.command"] input')
    expect(delay).to_have_value("1")
    delay.fill("0")
    delay.press("Enter")
    tid("validate-graph").click()
    expect(page.locator(".graph-error")).to_contain_text("zero-delay cycle")
    expect(page.locator('[data-invalid="true"]')).to_have_count(2)
    delay.fill("2")
    delay.press("Enter")
    tid("validate-graph").click()
    tid("graph-estimate").wait_for()
    tid("run").click()
    tid("graph-result").wait_for(timeout=60000)
    run = tid("graph-result").get_attribute("title")

    record = {}
    read = evaluation_reader(page, client, "feedback", run, record)

    def vector(node, port):
        return np.array(read(node, port))

    link = vector("link", "time_s")
    control = vector("power", "time_s")
    queue = vector("queue", "time_s")
    action = vector("power", "action")
    power = vector("link", "power")
    np.testing.assert_allclose(link, np.arange(201) / 100)
    np.testing.assert_allclose(control, np.arange(67) * 0.03)
    np.testing.assert_allclose(
        queue, first["project"]["experiments"][0]["schedule"]["events"]["queue"]
    )
    np.testing.assert_allclose(power[:2], 0)
    np.testing.assert_allclose(power[2:], action[np.arange(199) // 3])
    np.testing.assert_allclose(vector("link", "range"), np.hypot(80, -30 + 20 * link))
    assert {"link.power", "link.range"} <= set(record["agentDenied"])
    report["feedback"] = {
        **record,
        "defaultFields": True,
        "zeroDelayRejected": True,
        "delay": 2,
        "runId": run,
        "ticks": [len(link), len(control), len(queue)],
        "independentMotionAndPower": True,
    }
    page.screenshot(path=out / "feedback.png")
    tid("graph-result").click()
    tid("output-picker").select_option("queue.sent")
    table = tid("metric-table")
    expect(table.locator("span")).to_have_count(len(queue))
    displayed = [float(x.removesuffix(" s")) for x in table.locator("span").all_text_contents()]
    np.testing.assert_allclose(displayed, queue)
    report["feedback"]["displayedEventTimes"] = displayed
    page.screenshot(path=out / "feedback-times.png")
    page.locator('button[data-mode="Simulate"]').click()
    tid("graph-canvas").click(position={"x": 8, "y": 14})
    tid("schedule-mode").select_option("stream")
    steps = page.get_by_label("Steps", exact=True)
    steps.fill("30000")
    steps.press("Enter")
    tid("run").click()
    job = tid("active-job")
    job.wait_for()
    task = job.get_attribute("data-job-id")
    job.get_by_title("Pause", exact=True).click()
    expect(job).to_have_attribute("data-status", "paused", timeout=20000)
    page.reload()
    expect(job).to_have_attribute("data-job-id", task, timeout=30000)
    expect(job).to_have_attribute("data-status", "paused")
    page.screenshot(path=out / "resumed-view.png")
    job.get_by_title("Resume", exact=True).click()
    expect(job).to_have_attribute("data-status", "running", timeout=20000)
    job.get_by_title("Cancel", exact=True).click()
    job.wait_for(state="hidden")
    status = client.experiment("status", projectId="feedback", runId=task)
    assert status["status"] == "cancelled"
    report["lifecycle"] = {
        "stream": task,
        "paused": True,
        "reattached": True,
        "resumed": True,
        "cancelled": True,
    }


def check_components(page, client, report, out, template="traffic"):
    tid = page.get_by_test_id
    traffic = template == "traffic"

    def entity(name):
        return page.locator(f'[data-entity="{name}"]')

    def vector(path, index, value):
        field = page.locator(f'[data-vector="{path}"] input').nth(index)
        field.fill(str(value))
        field.press("Enter")

    def set_number(name, value):
        field = page.get_by_label(name, exact=True)
        field.fill(str(value))
        field.press("Enter")

    if client:
        tid("projects").click()
        with page.expect_file_chooser() as chooser:
            page.get_by_text("Import project", exact=True).click()
        chooser.value.set_files(ROOT / "examples" / ("mobile.json" if traffic else "uav_ris.json"))
        expect(tid("graph")).to_have_attribute("data-project-id", template, timeout=30000)
        page.locator('button[data-mode="Scene"]').click()
    else:
        tid("graph-template").select_option(template)
    page.locator('[data-testid="object-view"],.graph-error').first.wait_for(timeout=30000)
    assert page.locator(".graph-error").count() == 0, page.locator(".graph-error").all_inner_texts()
    tid("object-view").locator("canvas").wait_for()
    tid("scene-settings").click()
    set_number("Carrier (GHz)", 3.8)
    if traffic:
        page.locator('[data-active="receiver"]').select_option("vehicle")
        entity("base").click()
        tid("add-component").select_option("antenna")
        set_number("Columns", 2)
        page.screenshot(path=out / "antenna.png")
        entity("vehicle").click()
        for part in ["motion", "geometry", "receiver", "radar"]:
            expect(page.locator(f'[data-component="{part}"]')).to_be_visible()
        label = page.locator('[data-object-label="vehicle"]')
        expect(label).to_have_attribute("data-enu", "0.00000,-16.00000,1.80000")
        expect(tid("scene-clock")).to_have_attribute("max", "160")
        tid("scene-clock").fill("80")
        expect(label).to_have_attribute("data-enu", "0.00000,0.00000,1.80000")
        vector("motion.0", 1, 18)
        expect(label).to_have_attribute("data-enu", "0.00000,1.00000,1.80000")
        rect = label.bounding_box()
        x, y = rect["x"] + 10, rect["y"] + 8
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 60, y + 42, steps=4)
        page.mouse.up()
        expect(label).not_to_have_attribute("data-enu", "0.00000,1.00000,1.80000")

        def xy(path):
            return np.array(
                [
                    float(el.input_value())
                    for el in page.locator(f'[data-vector="{path}"] input').all()
                ]
            )

        np.testing.assert_allclose(xy("motion.0") - xy("transform.position"), [0, 34, 0])
        page.get_by_title("Undo", exact=True).click()
        expect(label).to_have_attribute("data-enu", "0.00000,1.00000,1.80000")
        report["pathDragAndUndo"] = True
        vector("geometry.size", 0, 2.5)
        expect(label).to_have_attribute("data-enu", "0.00000,1.00000,1.80000")
        tid("add-object").click()
        tid("add-component").select_option("sensor")
        set_number("Range (m)", 48)
        expect(entity("object")).to_contain_text("Range")
        page.get_by_title("Delete object", exact=True).click()
        expect(entity("object")).to_have_count(0)
        entity("vehicle").click()
    else:
        entity("panel").click()
        set_number("Phase (°)", 14)
        set_number("Columns", 10)
        page.screenshot(path=out / "ris.png")
        entity("drone").click()
        vector("motion.0", 2, 19)
        expect(tid("scene-clock")).to_have_attribute("max", "80")
        tid("scene-clock").fill("40")
        label = page.locator('[data-object-label="drone"]')
    position = list(map(float, label.get_attribute("data-enu").split(",")))
    expect(tid("graph")).to_have_attribute("data-dirty", "false", timeout=15000)
    tid("validate-graph").click()
    page.locator('[data-testid="graph-estimate"],.graph-error').first.wait_for(timeout=30000)
    assert page.locator(".graph-error").count() == 0, page.locator(".graph-error").all_inner_texts()
    page.screenshot(path=out / ("components.png" if traffic else "uav.png"))
    tid("run").click()
    page.locator('[data-testid="graph-result"],.graph-error').first.wait_for(timeout=120000)
    assert page.locator(".graph-error").count() == 0, page.locator(".graph-error").all_inner_texts()
    run_id = tid("graph-result").get_attribute("title")
    page.screenshot(path=out / (template + "-result.png"))
    page.locator('button[data-mode="Simulate"]').click()
    case = out / template
    folder = export_and_replay(page, case, ofdm=False)
    project = json.loads((case / "project.json").read_bytes())
    world = project["scenes"][0]["data"]
    assert world["frequencyGHz"] == 3.8
    bodies = {o["id"]: o for o in world["objects"]}
    record = manifest_at(folder)
    shape = record["outputs"]["link"]["cfr"]["shape"]
    assert shape == ([321, 2, 2, 129] if traffic else [81, 1, 1, 97])
    case_report = {
        "runId": run_id,
        "cfr": shape,
        "position": position,
        "carrierGHz": world["frequencyGHz"],
    }
    report[template] = case_report
    read = evaluation_reader(page, client, template, run_id, case_report) if client else None

    def values(node, port, offset, limit):
        args = dict(node=node, port=port, offset=offset, limit=limit)
        expected = query(folder, **args)["values"]
        if read:
            actual = read(**args)
            np.testing.assert_allclose(actual, expected)
        return np.array(expected)

    if traffic:
        assert bodies["vehicle"]["geometry"]["size"][0] == 2.5
        assert bodies["base"]["antenna"]["array"]["columns"] == 2
        assert world["receiver"] == "vehicle"
        np.testing.assert_allclose(values("link", "trajectory", 160 * 6 + 3, 3), position)
        np.testing.assert_allclose(values("radar", "truth", 160 * 7, 3), position)
        if client:
            assert "radar.truth" in case_report["agentDenied"]
        valid, reading = values("radar", "observations", 32 * 2, 2)
        assert valid == 1
        np.testing.assert_allclose(reading, np.hypot(20, 1))
        case_report["rangeMetres"] = reading
        case_report["arrayColumns"] = 2
    else:
        assert bodies["panel"]["ris"]["columns"] == 10
        assert bodies["panel"]["ris"]["phaseDeg"] == 14
        np.testing.assert_allclose(values("link", "trajectory", 40 * 3, 3), position, atol=6e-6)
        case_report["panel"] = bodies["panel"]["ris"]
    if client:
        assert client.experiment("get", projectId=template)["project"] == project
    tid("graph-result").click()
    tid("output-picker").select_option("link.cfr")
    frame = 160 if traffic else 40
    receiver = 1 if traffic else 0
    expect(page.locator('[data-tensor-axis="receiver"] select')).to_have_value(str(receiver))
    set_number("Frame", frame)
    expect(tid("tensor-time")).to_have_text("1.6 s" if traffic else "2 s")
    page.locator('[data-tensor-axis="station"] select').select_option("1" if traffic else "0")
    station = 1 if traffic else 0
    cells = tid("metric-table").locator("b")

    def compare_bins(start, n):
        expect(tid("metric-table").locator("span").first).to_have_text(
            f"[{frame}, {receiver}, {station}, {start}]"
        )
        expect(cells).to_have_count(n)
        samples = np.array(
            [list(map(float, pair.split(", "))) for pair in cells.all_text_contents()]
        )
        offset = ((frame * shape[1] + receiver) * shape[2] + station) * shape[3] + start
        np.testing.assert_allclose(samples, values("link", "cfr", offset, n), rtol=2e-6, atol=1e-12)

    compare_bins(0, min(128, shape[3]))
    page.locator(".graph-results canvas,.graph-results svg:not(.lucide)").first.wait_for()
    page.screenshot(path=out / (template + "-cfr.png"))
    if traffic:
        page.get_by_title("Next page", exact=True).click()
        compare_bins(128, 1)
        page.get_by_title("Previous page", exact=True).click()
        compare_bins(0, 128)
        tid("output-picker").select_option("link.paths")
        expect(tid("metric-table").locator("span")).to_have_text(
            ["gain_real", "gain_imag", "delay_s", "doppler_hz", "valid", "kind"]
        )
        expect(tid("metric-table").locator("small")).to_have_text(
            ["1", "1", "s", "Hz", "1", "enum"]
        )
        assert not page.locator(".graph-results .science-plot").count()
        page.screenshot(path=out / "mixed-port.png")
    case_report["selectedCfr"] = {
        "frame": frame,
        "receiver": receiver,
        "station": station,
        "bins": shape[3],
    }
    if not client:
        case_report["archive"] = compare_archive(page, case, folder)
    page.locator('button[data-mode="Simulate"]').click()


def check_canvas(page, report, out):
    tid = page.get_by_test_id

    def node(key):
        return page.locator(f'[data-node="{key}"] .graph-node-title')

    def socket(key, end):
        return page.locator(f'[data-socket="{key}"][data-end="{end}"]')

    node("evm").click()
    page.get_by_label("evm.estimate", exact=True).select_option("")
    expect(page.locator("path[data-target]")).to_have_count(11)
    tid("validate-graph").click()
    expect(page.locator('[data-node="evm"]')).to_have_attribute("data-invalid", "true")
    page.screenshot(path=out / "disconnected.png")
    socket("data.symbols", "source").click()
    socket("evm.estimate", "target").click()
    expect(page.locator("path[data-target]")).to_have_count(12)
    tid("validate-graph").click()
    tid("graph-estimate").wait_for()
    report["locationAndRewire"] = True
    tid("new-experiment").click()
    expect(page.locator("[data-node]")).to_have_count(0)
    page.keyboard.press("F3")
    expect(tid("node-search")).to_be_focused()
    tid("node-search").fill("bits.source")
    page.locator('[data-add-kind="bits.source"]').drag_to(
        tid("graph-canvas"), target_position={"x": 168, "y": 180}
    )
    node("bits_source").wait_for()
    tid("node-search").fill("mod.qam")
    page.locator('[data-add-kind="mod.qam"]').drag_to(
        tid("graph-canvas"), target_position={"x": 560, "y": 180}
    )
    node("mod_qam").wait_for()
    socket("bits_source.bits", "source").drag_to(socket("mod_qam.bits", "target"))
    expect(page.locator("path[data-target]")).to_have_count(1)
    node("bits_source").click()
    node("mod_qam").click(modifiers=["Shift"])
    page.get_by_title("Group selection", exact=True).click()
    expect(page.locator("[data-group]")).to_have_count(1)
    tid("graph-canvas").press("Delete")
    expect(page.locator("[data-node]")).to_have_count(0)
    page.keyboard.press("Control+z")
    expect(page.locator("[data-node]")).to_have_count(2)
    page.keyboard.press("Control+y")
    expect(page.locator("[data-node]")).to_have_count(0)
    page.keyboard.press("Control+z")
    tid("validate-graph").click()
    tid("graph-estimate").wait_for()
    tid("run").click()
    tid("graph-result").wait_for(timeout=60000)
    page.screenshot(path=out / "from-scratch.png")
    report["created"] = {
        "nodes": 2,
        "dragDrop": True,
        "wire": True,
        "group": True,
        "undoRedo": True,
        "runId": tid("graph-result").get_attribute("title"),
    }
    tid("node-search").fill("")
    tid("experiment-picker").select_option("main")
    expect(page.locator("[data-node]")).to_have_count(11)


def exercise(page, url, client, out, report):
    tid = page.get_by_test_id

    def shot(name):
        page.screenshot(path=out / (name + ".png"))

    def mode(name):
        page.locator(f'button[data-mode="{name}"]').click()

    def node(key):
        return page.locator(f'[data-node="{key}"] .graph-node-title')

    if client:
        page.goto(url + "?autorun=0")
        mode("Simulate")
        tid("reference-scope").wait_for()
        tid("open-graph").click()
    else:
        page.goto(url + "?generate=1")
    page.locator('[data-node="noise"],.graph-error').first.wait_for(timeout=90000)
    assert page.locator(".graph-error").count() == 0
    expect(page.locator("[data-node]")).to_have_count(11)
    expect(page.locator("path[data-target]")).to_have_count(12)
    report["components"] = page.locator("[data-add-kind]").count()
    assert report["components"] >= 11
    if not client:
        catalog = json.loads((SITE / "experiments.json").read_bytes())
        assert set(
            page.locator("[data-add-kind]").evaluate_all("els=>els.map(el=>el.dataset.addKind)")
        ) == set(catalog["web_kinds"])
        assert tid("capture-scene").count() == 1
        assert tid("review-algorithms").count() == 0
        assert tid("show-examples").count() == 0
        assert (
            "python -m deeptelecom experiment run project.json"
            in page.locator(".graph-cli").inner_text()
        )
        report["webWhitelist"] = True
    tid("validate-graph").click()
    tid("graph-estimate").wait_for()
    report["estimate"] = tid("graph-estimate").inner_text()
    node("noise").click()
    shot("editor")
    folder = export_and_replay(page, out)
    report["cliVerified"] = True
    tid("run").click()
    page.locator('[data-testid="graph-result"],.graph-error').first.wait_for(timeout=90000)
    assert page.locator(".graph-error").count() == 0
    run_id = tid("graph-result").get_attribute("title")
    report["runId"] = run_id
    tid("graph-result").click()
    picker = tid("output-picker")
    picker.wait_for()
    for name in ["ber.metrics", "evm.metrics", "prefix.waveform"]:
        picker.select_option(name)
        block, port = name.split(".")
        actual = query(folder, block, port, limit=128)["values"]
        expect(tid("metric-table").locator("b")).to_have_count(len(actual))
        values = tid("metric-table").locator("b").all_text_contents()
        values = [list(map(float, x.split(", "))) if ", " in x else float(x) for x in values]
        np.testing.assert_allclose(values, actual, rtol=2e-6, atol=2e-8)
        report[name] = values if len(values) < 10 else dict(compared=len(values))
    page.locator(".graph-details button").first.click()
    expect(page.locator(".graph-details [role=status]")).to_contain_text("PASS")
    page.locator(".graph-results canvas,.graph-results svg:not(.lucide)").first.wait_for()
    shot("analysis")
    if client:
        check_spectrum(page, folder, report, out)
    else:
        assert not tid("toggle-spectrum").count()
    page.get_by_title("Next page", exact=True).click()
    expect(tid("metric-table").locator("span").first).to_have_text("128")
    if not client:
        report["archive"] = compare_archive(page, out, folder)
    report["verified"] = True
    mode("Simulate")
    node("noise").click()
    snr = page.locator('[data-param="snr_db"] input')
    snr.fill("4")
    snr.press("Enter")
    expect(tid("graph")).to_have_attribute("data-dirty", "false")
    expect(snr).to_have_value("4")
    node("ber").click()
    tid("run-selection").click()
    tid("graph-result").wait_for(timeout=60000)
    second = tid("graph-result").get_attribute("title")
    assert second != run_id
    report["partialRun"] = second
    tid("graph-result").click()
    tid("output-picker").select_option("ber.metrics")
    tid("compare-run").select_option(run_id)
    expect(tid("metric-table")).to_have_attribute("data-paired", "true", timeout=20000)
    original = list(map(float, tid("metric-table").locator("code").all_text_contents()))
    np.testing.assert_allclose(original, report["ber.metrics"])
    shot("comparison")
    report["comparedRuns"] = True
    mode("Simulate")
    if client:
        result = client.experiment("result", projectId="main", runId=second)
        assert set(result["cached"]) == {"bits", "mapper", "grid", "ifft", "prefix"}
        assert "evm" not in result["outputs"]
        report["cached"] = result["cached"]
        check_sync(page, client, report, out)
        check_study(page, report, out)
        check_scene(page, client, report, out)
    check_canvas(page, report, out)
    if client:
        check_review(page, client, report, out)
        check_transfer(page, client, report, out)
        check_feedback(page, client, report, out)
        check_examples(page, client, report, out)
        check_frame(page, client, report, out)
    for name in ["traffic", "uavris"]:
        check_components(page, client, report, out, name)
    page.locator("#toggle-settings").click()
    page.get_by_text("简体中文", exact=True).click()
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator(".drawer-bar")).to_contain_text("组件库")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot("narrow")
    page.locator(".drawer-bar .left").click()
    tid("node-search").fill("比特源")
    expect(page.locator("[data-add-kind]")).to_have_count(1)
    shot("drawer")
    page.locator(".drawer-bar .left").click()
    page.locator('button[data-mode="Scene"]').click()
    tid("object-view").locator("canvas").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot("narrow-scene")
    page.locator(".drawer-bar .left").click()
    page.locator('[data-entity="drone"]').click()
    expect(page.locator('[data-vector="motion.0"]')).to_be_visible()
    shot("narrow-properties")
    report["narrowZh"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pages", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise ValueError("run without -O")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    report = {
        "status": "FAIL",
        "surface": "pages" if args.pages else "local",
        "physicalValidation": "unvalidated",
        "errors": [],
    }
    try:
        with serve(args.pages) as (url, client), sync_playwright() as pw:
            channel = (
                os.getenv("STUDIO_CHROME_CHANNEL", "chrome" if os.name == "nt" else "") or None
            )
            browser = pw.chromium.launch(
                headless=True,
                channel=channel,
                args=["--enable-webgl", "--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
            )
            page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
            page.set_default_timeout(18000)

            def guard(route):
                req = route.request
                if urlsplit(req.url).scheme in {"http", "https"} and (
                    not req.url.startswith(url)
                    or args.pages
                    and (req.method != "GET" or "/api/" in req.url)
                ):
                    report["errors"].append("Unexpected request: " + req.url.split("?")[0])
                    route.abort()
                else:
                    route.continue_()

            page.route("**/*", guard)
            page.on("pageerror", lambda e: report["errors"].append(str(e)))
            page.on(
                "console",
                lambda msg: print(msg.text[:400], flush=True) if msg.type == "error" else None,
            )
            try:
                exercise(page, url, client, out, report)
                assert not report["errors"], report["errors"]
                report["status"] = "PASS"
            except Exception:
                page.screenshot(path=out / "failure.png")
                print(page.locator("body").inner_text()[:1200], flush=True)
                raise
            finally:
                browser.close()
    finally:
        (out / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
        )
        print(report)


if __name__ == "__main__":
    main()
