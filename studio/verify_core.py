"""Headless acceptance through stdio, the attached editor API and a fresh local profile.

Run from the repository root after building studio/core.cjs. No browser is launched.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path

import numpy as np
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

from deeptelecom.config import SceneSpec
from deeptelecom.scenes import write_room
from deeptelecom.studio import StudioClient, StudioError

from .backend.job import ROOT, digest, profile_root
from .backend.runtime_snapshot import frozen, service_command

EDITS = [
    dict(id="scene_add_building", args=dict(id="Office", position=[0, 0, 0], size=[10, 10, 20])),
    dict(id="scene_move_object", args=dict(id="BS-01", position=[-30, 0, 15])),
    dict(
        id="trajectory_set",
        args=dict(id="UE-01", position=[30, -25, 1.5], waypoints=[[30, 25, 1.5]]),
    ),
    dict(id="scene_set_active_link", args=dict(serving="BS-01", receiver="UE-01")),
    dict(
        id="simulation_set_config",
        args=dict(frequencyGHz=3.5, bandwidthMHz=100, duration=10, frames=101, backend="analytic"),
    ),
]


def request(port, path, obj=None, *, expected=200, origin=True):
    host = "127.0.0.1"
    client = HTTPConnection(host, port, timeout=60)
    headers = {"X-Studio": "1", "Content-Type": "application/json"}
    if origin:
        headers["Origin"] = f"http://{host}:{port}"
    try:
        data = None if obj is None else json.dumps(obj).encode()
        client.request("GET" if data is None else "POST", "/api/" + path, data, headers)
        reply = client.getresponse()
        value = json.loads(reply.read())
        assert reply.status == expected, (path, reply.status, str(value)[:200])
        return value
    finally:
        client.close()


@contextmanager
def owner(profile):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with frozen(ROOT) as (_, env):
        env.pop("DT_STUDIO_DESKTOP_PORT", None)
        env.update(DT_STUDIO_NATIVE="agent", DT_STUDIO_PROFILE=profile)
        proc = subprocess.Popen(
            [*service_command(port, False), "--headless"],
            stdin=subprocess.PIPE,
            env=env,
            cwd=ROOT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            deadline = time.monotonic() + 150
            while proc.poll() is None and time.monotonic() < deadline:
                try:
                    channels = StudioClient(port).channels()
                    if channels:
                        assert len(channels) == 1
                        break
                except StudioError:
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError("No registered headless project")
            yield port
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=45)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait()
                raise


def compare(profile, first, second):
    a, b = [profile / "runs" / key for key in [first, second]]
    for path in [a, b]:
        manifest = json.loads((path / "manifest.json").read_bytes())
        assert manifest["physicalValidation"] == "unvalidated"
        assert manifest["device"] == "cpu" and manifest["forceRecompute"]
        for name, file in manifest["files"].items():
            assert digest(path / name) == file["sha256"]
    with np.load(a / "scene-channel.npz") as x, np.load(b / "scene-channel.npz") as y:
        assert set(x.files) == set(y.files)
        for key in x.files:
            np.testing.assert_array_equal(x[key], y[key])
        power = np.mean(np.abs(x["cfr"]) ** 2, axis=2) * 10 ** (x["tx_dbm"] / 10)
        signal = int(x["serving"])
        residual = np.delete(power, signal, axis=1).sum(axis=1) + 10 ** (x["noise_dbm"] / 10)
        sinr = 10 * np.log10(power[:, signal] / residual)
        error = float(np.max(np.abs(sinr - x["sinr_db"])))
        assert len(sinr) == 101 and error < 1e-8 and int(np.argmin(sinr)) == 27
        # Frozen CPU analytical baseline from the pre-graph executable.
        np.testing.assert_allclose(np.min(sinr), 25.719280111331887, rtol=0, atol=1e-8)
        return dict(
            headlessRun=first,
            editorRun=second,
            arraysEqual=len(x.files),
            frames=len(sinr),
            weakestFrame=int(np.argmin(sinr)),
            minSinrDb=float(np.min(sinr)),
            maxSinrErrorDb=error,
        )


async def exercise(port, profile, report, *, reopen=False):
    desktop = port is None
    env = get_default_environment()
    if desktop:
        from .backend.desktop_session import endpoint

        env["DT_STUDIO_PROFILE"] = report["profile"]
        env["DT_STUDIO_TEST_SESSION"] = os.environ["DT_STUDIO_TEST_SESSION"]
        env["PATH"] = os.environ["PATH"]
        arguments = ["-B", "-s", "-X", "utf8", str(ROOT / "studio_stdio.py")]
    else:
        env["DT_STUDIO_NATIVE_TOKEN"] = os.environ["DT_STUDIO_NATIVE_TOKEN"]
        arguments = ["-m", "deeptelecom.studio_mcp", "--port", str(port)]
    env["PYTHONUTF8"] = "1"
    config = StdioServerParameters(
        command=sys.executable,
        args=arguments,
        # MCP hosts choose their own working directory. All paths must resolve
        # against the program's root, even when launched outside that root.
        cwd=ROOT.parent if desktop else ROOT,
        env=env,
    )
    async with stdio_client(config) as (reader, writer), ClientSession(reader, writer) as mcp:
        await mcp.initialize()
        report["tools"] = [tool.name for tool in (await mcp.list_tools()).tools]

        async def call(tool, reject=False, **args):
            data = await mcp.call_tool("studio_" + tool, args)
            if reject:
                assert data.isError
                return None
            assert not data.isError, data.content[0].text[:500]
            return data.structuredContent or json.loads(data.content[0].text)

        async def read(op, **args):
            return (await call("read", operator=op, arguments=args))["data"]

        async def execute(op, **args):
            if desktop and op not in {
                "project_export_config",
                "analysis_export",
                "experiment_export",
                "experiment_report",
            }:
                result = await call("apply", operator=op, arguments=args)
                report.setdefault("direct", []).append(op)
            else:
                proposal = await call("plan", operator=op, arguments=args)
                result = await call("execute", pin=proposal["pin"], approved=True)
            assert result["status"] == "COMPLETED"
            return result["result"]

        channels = (await call("channels"))["channels"]
        assert len(channels) == 1 and channels[0]["mode"] == "agent"
        if desktop:
            assert "studio_apply" in report["tools"]
            port, _ = endpoint()
        status = request(port, "status")
        assert status["native"] and status["sharedCore"] and status["analytic"]
        if reopen:
            assert (await call("context"))["project"]["name"] == "MCP sync"
            assert len(request(port, "jobs")) == report["savedRuns"] == 5
            return
        assert not request(port, "jobs")
        request(port, "project/sync", {}, origin=False, expected=403)
        request(port, "control/connect", {}, expected=403)
        tools = (await call("operators"))["operators"]
        live = (await read("tool_search", limit=256))["items"]
        by_id = {entry["id"]: entry for entry in live}
        assert {t["id"] for t in tools} == set(by_id)
        report["operators"] = [
            {
                **row,
                "available": not by_id[row["id"]].get("reason"),
                "reason": by_id[row["id"]].get("reason"),
            }
            for row in tools
        ]
        report["modules"] = (await read("project_get_capabilities"))["modules"]
        report["skills"] = (await call("skills"))["skills"]
        report["count"] = len(tools)
        with tempfile.TemporaryDirectory(dir=profile) as temporary:
            source = Path(temporary)
            xml = write_room(SceneSpec(id="room"), source)
            with zipfile.ZipFile(profile / "inbox" / "room.zip", "x") as archive:
                archive.write(xml, "scene.xml")
                archive.write(source / "room.ply", "room.ply")
        for denied in ("../room.zip", "copy.xml", "subdir/room.zip", "data:room.zip"):
            await call("import_map", filename=denied, reject=True)
        project = (await call("context"))["project"]
        registered = await call("import_map", filename="room.zip")
        assert (await call("context"))["project"] == project
        loaded = await execute("map_load", source=registered["source"])
        assert loaded["data"]["sha256"] == registered["sha256"]
        roof = await read("map_get_surface_height", x=4, y=1)
        ground = await read("map_get_surface_height", x=4, y=1, below=3)
        assert roof["z"] == 4 and ground["z"] == 0
        report["room"] = dict(roofM=roof["z"], floorM=ground["z"], rejectedInputs=4)
        await execute("project_restore_draft")
        assert (await call("context"))["project"]["id"] == project["id"]
        await execute("project_new", blank=True)
        await execute("history_apply_transaction", calls=EDITS)
        initial = request(port, "project/sync", {})
        doc = initial["state"]["document"]
        assert doc["scene"]["buildings"][0]["id"] == "Office"
        old = await call("plan", operator="project_rename", arguments={"name": "old"})
        doc["scene"]["name"] = "Editor sync"
        update = dict(
            session=initial["session"], revision=initial["revision"], patch={"document": doc}
        )
        accepted = request(port, "project/sync", update)
        assert not accepted["conflict"]
        assert (await call("context"))["project"]["name"] == "Editor sync"
        await call("execute", reject=True, pin=old["pin"], approved=True)
        await execute("project_rename", name="MCP sync")
        stale = request(port, "project/sync", update)
        assert stale["conflict"] and stale["state"]["document"]["scene"]["name"] == "MCP sync"
        report["sync"] = dict(bidirectional=True, stalePlanRejected=True, staleWriteRejected=True)
        run = (await execute("simulation_force_recompute", includeCoverage=False))["runId"]
        assert request(port, "project/sync", {})["state"]["job"] == run
        proof = await read("experiment_verify", runId=run)
        assert proof["physicalValidation"] == "unvalidated"
        report["exports"] = {}
        for op, args in [
            ("project_export_config", dict(scope="document")),
            ("analysis_export", dict(runId=run)),
            ("experiment_export", dict(runId=run)),
            ("experiment_report", dict(runIds=[run], format="html")),
        ]:
            output = await execute(op, **args)
            [ref] = output["artifactReferences"]
            path = (profile / ref).resolve(strict=True)
            assert path.parent == profile / "exports"
            if op == "project_export_config":
                assert json.loads(path.read_bytes())["scene"]["name"] == "MCP sync"
            if op == "analysis_export":
                assert len(path.read_text("utf8").splitlines()) == 102
            if op == "experiment_export":
                with zipfile.ZipFile(path) as archive:
                    assert archive.testzip() is None
                    assert json.loads(archive.read("manifest.json"))["id"] == run
            if op == "experiment_report":
                assert run in path.read_text("utf8") and b"<html" in path.read_bytes()
            report["exports"][op] = dict(bytes=path.stat().st_size, sha256=digest(path))
        payload = request(port, "jobs/" + run + "/request")
        repeat = request(port, "jobs", {**payload, "forceRecompute": True}, expected=202)
        deadline = time.monotonic() + 90
        while repeat["status"] in ("running", "queued") and time.monotonic() < deadline:
            await asyncio.sleep(0.2)
            repeat = request(port, "jobs/" + repeat["id"])
        assert repeat["status"] == "done", repeat.get("error")
        report["comparison"] = compare(profile, run, repeat["id"])
        before = (await call("context"))["scene"]
        positions = [[20, 0, 15], [-30, 10, 15]]
        result = await execute("experiment_optimize", id="BS-01", positions=positions)
        decision = result["data"]["apply"]
        op, choice = decision["id"], decision["args"]
        assert op == "experiment_apply_candidate" and choice["position"] in positions
        assert (await call("context"))["scene"] == before
        adopted = await execute(op, **choice)
        current = await call("context")
        assert current["scene"]["stations"][0]["position"] == choice["position"]
        assert adopted["runId"] == current["result"]["id"] == result["runId"]
        await execute("history_undo")
        restored = await call("context")
        assert restored["scene"] == before
        for invalid in (
            choice,
            {**choice, "revision": restored["project"]["revision"], "position": [2, 9, 19]},
        ):
            plan = await call("plan", operator=op, arguments=invalid)
            await call("execute", reject=True, pin=plan["pin"], approved=True)
            assert (await call("context"))["scene"] == before
        report["candidate"] = dict(
            source=result["runId"],
            evaluated=result["data"]["evaluated"],
            gainDb=result["data"]["gainDb"],
            position=choice["position"],
            adopted=True,
            undo=True,
            staleAndUnverifiedRejected=True,
        )
        report["savedRuns"] = len(request(port, "jobs"))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument(
        "--desktop",
        action="store_true",
        help="Exercise cold-start Windows stdio in the source or desktop package",
    )
    args = cli.parse_args()
    if not __debug__:
        raise RuntimeError("Run without -O")
    profile = "core-" + secrets.token_hex(6)
    folder = profile_root(ROOT, profile)
    report = {"status": "FAIL", "profile": profile, "physicalValidation": "unvalidated"}
    os.environ["DT_STUDIO_NATIVE_TOKEN"] = secrets.token_hex(32)
    try:
        if args.desktop:
            from .backend.desktop_session import endpoint

            os.environ["DT_STUDIO_TEST_SESSION"] = secrets.token_hex(16)
            os.environ["DT_STUDIO_PROFILE"] = profile
            for reopen in (False, True):
                assert endpoint() is None
                asyncio.run(exercise(None, folder, report, reopen=reopen))
                deadline = time.monotonic() + 60
                while endpoint() and time.monotonic() < deadline:
                    time.sleep(0.2)
                assert endpoint() is None
        else:
            with owner(profile) as port:
                asyncio.run(exercise(port, folder, report))
            with owner(profile) as port:
                assert StudioClient(port).context()["project"]["name"] == "MCP sync"
                assert len(request(port, "jobs")) == report["savedRuns"] == 5
        report["restart"] = True
        report["status"] = "PASS"
    finally:
        path = args.out or folder / "acceptance.json"
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        print(path)
        print(report["status"], report.get("comparison"))


if __name__ == "__main__":
    main()
