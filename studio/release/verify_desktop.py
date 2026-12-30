"""Exercise the packaged EXE in an isolated Windows project and a real embedded window."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import shutil
import socket
import subprocess
import time
import tomllib
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from studio.verify_core import EDITS, compare, request

from .build_desktop import MANIFEST, digest


def environment(out):
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in {
            "SYSTEMROOT",
            "WINDIR",
            "COMSPEC",
            "PATHEXT",
            "PROCESSOR_ARCHITECTURE",
            "NUMBER_OF_PROCESSORS",
            "PROGRAMFILES",
            "PROGRAMFILES(X86)",
            "PROGRAMDATA",
        }
    }
    windows = Path(env["SYSTEMROOT"])
    env["PATH"] = os.pathsep.join([str(windows / "System32"), str(windows)])
    assert not shutil.which("npm.cmd", path=env["PATH"])
    for key in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP", "CODEX_HOME"):
        directory = out / key.lower()
        directory.mkdir()
        env[key] = str(directory)
    env["TMP"] = env["TEMP"]
    env["DT_STUDIO_TEST_SESSION"] = secrets.token_hex(16)
    return env


def check_installed(root):
    manifest = json.loads((root / MANIFEST).read_bytes())
    assert manifest["edition"] == "windows-x64"
    assert not manifest["publicationAuthorized"] and manifest["physicalValidation"] == "unvalidated"
    files = manifest["sha256"]
    assert {
        "runtime/node.exe",
        "runtime/node-LICENSE.txt",
        "runtime/python.exe",
        "runtime/webview2/WebView2Loader.dll",
        "runtime/webview2/LICENSE.txt",
        "runtime/webview2/Microsoft.Web.WebView2.WinForms.dll",
        "studio/dist/index.html",
        "studio/core.cjs",
        "studio/src/App.tsx",
        "studio/src/DesktopControl.tsx",
        "studio/build_core.mjs",
        "studio/backend/desktop_session.py",
        "studio_stdio.py",
        "studio_desktop.py",
        "studio_setup.py",
        "Rebuild-UI.cmd",
    } <= files.keys()
    for name, expected in files.items():
        path = root / name
        assert path.resolve(strict=True) == path and path.is_relative_to(root)
        assert digest(path) == expected, name
        assert not {"node_modules", "outputs", ".env", "private", "secrets"}.intersection(
            name.split("/")
        )
    return len(files) + 1


def check_settings(root, env):
    """Exercise only the temporary accounts created by this test, with no client CLI on PATH."""
    profile = Path(env["USERPROFILE"])
    codex = Path(env["CODEX_HOME"]) / "config.toml"
    cursor = profile / ".cursor/mcp.json"
    assert codex.parent.parent == cursor.parents[2] == root.parent
    cmd = [root / "runtime/python.exe", "-B", "-s", "-X", "utf8", root / "studio_setup.py"]

    def run(name):
        return subprocess.check_output(
            [*cmd, name],
            cwd=root,
            env=env,
            encoding="utf-8",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=40,
        ).strip()

    server = json.loads(run("show"))["mcpServers"]["deeptelecom"]
    assert Path(server["command"]).resolve() == root / "runtime/python.exe"
    assert server["args"][-1] == str(root / "studio_stdio.py")
    codex.write_text("# existing setting\n[custom]\nkeep = true\n", encoding="utf8")
    cursor.parent.mkdir()
    cursor.write_text('{"mcpServers":{"existing":{"command":"existing"}}}', encoding="utf8")
    for client in ("codex", "cursor"):
        assert run(client) == "registered"
        assert run(client) == "unchanged"
    contents = tomllib.loads(codex.read_text("utf8"))
    assert (
        contents["custom"]["keep"]
        and contents["mcp_servers"]["deeptelecom"]["args"] == server["args"]
    )
    entries = json.loads(cursor.read_bytes())["mcpServers"]
    assert entries["existing"]["command"] == "existing" and entries["deeptelecom"] == server
    for client, path in (("cursor", cursor), ("codex", codex)):
        path.write_bytes(b"[ invalid")
        assert run(client) == "manual" and path.read_bytes() == b"[ invalid"
    assert run("claude") == "missing"
    # Record the Windows CLI arguments without invoking an installed client or service.
    (profile / "record.py").write_text(
        "import json, sys\nfrom pathlib import Path\n"
        'Path(__file__).with_suffix(".json").write_text(json.dumps(sys.argv[1:]), "utf8")\n',
        encoding="utf8",
    )
    (profile / "claude.cmd").write_bytes(
        b'@echo off\r\n"%CD%\\runtime\\python.exe" -B -s -X utf8 "%USERPROFILE%\\record.py" %*\r\n'
    )
    env["PATH"] = str(profile) + os.pathsep + env["PATH"]
    try:
        assert run("claude") == "registered"
        assert json.loads((profile / "record.json").read_bytes()) == [
            "mcp",
            "add",
            "--scope",
            "user",
            "--transport",
            "stdio",
            "deeptelecom",
            "--",
            server["command"],
            *server["args"],
        ]
    finally:
        env["PATH"] = env["PATH"].split(os.pathsep, 1)[1]
    return server


@asynccontextmanager
async def client(exe, root, env, *, installed=None):
    args = ["--mcp", "--check", str(root)]
    config = StdioServerParameters(
        command=installed["command"] if installed else str(exe),
        args=installed["args"] if installed else args,
        env=env,
        cwd=root.parent,
    )
    with (root.parent / "stdio.log").open("a", encoding="utf8") as log:
        async with (
            stdio_client(config, errlog=log) as (reader, writer),
            ClientSession(reader, writer) as session,
        ):
            await session.initialize()
            tools = [item.name for item in (await session.list_tools()).tools]
            assert {
                "studio_channels",
                "studio_context",
                "studio_operators",
                "studio_skills",
                "studio_import_map",
                "studio_apply",
                "studio_read",
                "studio_plan",
                "studio_execute",
            } <= set(tools)

            async def call(operation, **kwargs):
                value = await session.call_tool("studio_" + operation, kwargs)
                if value.isError:
                    raise RuntimeError(value.content[0].text[:500])
                return value.structuredContent or json.loads(value.content[0].text)

            yield call, tools


@asynccontextmanager
async def window(exe, root, env, phase, report):
    signal = root / "outputs/desktop-check.json"
    close = root / "outputs/desktop-close"
    assert not signal.exists() and not close.exists()
    start = time.monotonic()
    with (root.parent / f"{phase}.log").open("xb") as log:
        owner = subprocess.Popen(
            [exe, "--check", root],
            cwd=root.parent,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            while time.monotonic() - start < 215:
                if owner.poll() is not None:
                    raise RuntimeError(f"Window exited {owner.returncode}. See {phase}.log")
                try:
                    data = json.loads(signal.read_text("utf-8-sig"))
                    break
                except (FileNotFoundError, PermissionError, json.JSONDecodeError):
                    await asyncio.sleep(0.2)
            else:
                raise TimeoutError("Desktop startup timed out")
            url = urlparse(data["url"])
            assert url.hostname == "127.0.0.1" and data["webview"] and data["mcpSettings"]
            assert data["algorithmReview"] is True
            request(
                url.port,
                "experiments/algorithms",
                {"action": "approve", "projectId": "main", "revision": 0, "sha256": "0" * 64},
                expected=403,
            )
            status = request(url.port, "status")
            assert status["analytic"] and status["native"] and status["sharedCore"]
            assert status["sdkVersion"] == data["sdkVersion"]
            assert request(url.port, "control/status") == {"enabled": True, "connected": 1}
            request(url.port, "control/cli", {"action": "channels"}, expected=403, origin=False)
            report[phase] = dict(
                seconds=round(time.monotonic() - start, 2),
                webview=data["webview"],
                mcpSettings=True,
                algorithmReview=True,
                externalApprovalDenied=True,
            )
            for name in ("window", "settings"):
                image = root / f"outputs/desktop-{name}.png"
                assert image.read_bytes().startswith(b"\x89PNG") and image.stat().st_size > 5000
                shutil.copyfile(image, root.parent / f"{phase}-{name}.png")
            yield url.port
            assert owner.poll() is None
            close.touch(exist_ok=False)
            assert await asyncio.to_thread(owner.wait, 45) == 0
            signal.rename(root.parent / f"{phase}.json")
            close.rename(root.parent / f"{phase}.closed")
        finally:
            if owner.poll() is None:
                owner.terminate()
                owner.wait(timeout=15)


async def stopped(port):
    for _ in range(150):
        with socket.socket() as probe:
            probe.settimeout(1)
            if probe.connect_ex(("127.0.0.1", port)) != 0:
                return
        await asyncio.sleep(0.2)
    raise TimeoutError("Studio service still running after final owner closed")


async def exercise(exe, out, report):
    env = environment(out)
    root = out / "独立 项目"
    backend = root / "outputs/studio"
    start = time.monotonic()
    async with client(exe, root, env) as (call, tools):
        report["tools"] = tools
        channels = (await call("channels"))["channels"]
        assert len(channels) == 1
        assert not (root / "outputs/WebView2").exists()
        report["headlessSeconds"] = round(time.monotonic() - start, 2)
        print("PASS cold start without window", report["headlessSeconds"], flush=True)
        report["files"] = check_installed(root)
        server = check_settings(root, env)
        report["registration"] = {
            "codex": "isolated file",
            "cursor": "isolated file",
            "claude": "isolated CLI argument recorder and unavailable fallback",
        }

        async def apply(operator, **arguments):
            receipt = await call("apply", operator=operator, arguments=arguments)
            assert receipt["status"] == "COMPLETED" and receipt["result"]["success"]
            return receipt["result"]

        await apply("project_new", blank=True)
        await apply("history_apply_transaction", calls=EDITS)
        await apply("project_rename", name="Desktop acceptance")
        run = (await apply("simulation_force_recompute", includeCoverage=False))["runId"]
        assert (await call("context"))["project"]["name"] == "Desktop acceptance"
        assert not (root / "outputs/WebView2").exists()
        print("PASS headless experiment", run, flush=True)
        async with window(exe, root, env, "attached", report) as port:
            assert len(request(port, "jobs")) == 1
            snapshot = request(port, "project/sync", {})
            assert snapshot["state"]["document"]["scene"]["name"] == "Desktop acceptance"
            async with client(exe, root, env, installed=server) as (peer, peer_tools):
                assert peer_tools == tools
                assert (await peer("channels"))["channels"] == channels
                await peer("apply", operator="project_rename", arguments={"name": "Shared project"})
                assert (await call("context"))["project"]["name"] == "Shared project"
            report["sharedProject"] = True
            await asyncio.sleep(1)
            (root / "outputs/desktop-probe").touch(exist_ok=False)
            evidence = root / "outputs/desktop-probe.json"
            for _ in range(100):
                try:
                    viewport = json.loads(evidence.read_bytes())
                    break
                except (FileNotFoundError, PermissionError, json.JSONDecodeError):
                    await asyncio.sleep(0.15)
            else:
                raise TimeoutError("WebView2 did not report its project state")
            (root / "outputs/desktop-probe").rename(out / "desktop-probe.done")
            assert viewport["name"] == "Shared project", viewport
            for _ in range(30):
                if (await call("context"))["viewport"]["snap"] != viewport["before"]:
                    break
                await asyncio.sleep(0.2)
            else:
                raise AssertionError("Desktop grid snap change did not reach MCP")
            await apply("viewport_set_snap", enabled=viewport["before"])
            report["bidirectionalUi"] = True
            payload = request(port, "jobs/" + run + "/request")
            repeat = request(port, "jobs", {**payload, "forceRecompute": True}, expected=202)
            deadline = time.monotonic() + 120
            while repeat["status"] in ("running", "queued") and time.monotonic() < deadline:
                await asyncio.sleep(0.2)
                repeat = request(port, "jobs/" + repeat["id"])
            assert repeat["status"] == "done", repeat.get("error")
            report["comparison"] = compare(backend, run, repeat["id"])
            print("PASS standalone and editor API comparison", report["comparison"], flush=True)
        assert (await call("channels"))["channels"] == channels
        await apply("project_rename", name="After closing Studio")
        report["survivesWindowClose"] = True
    await stopped(port)
    report["lastOwnerShutdown"] = True
    async with window(exe, root, env, "restart", report) as port:
        bundle = request(port, "project/sync", {})
        assert bundle["state"]["document"]["scene"]["name"] == "After closing Studio"
        assert len(request(port, "jobs")) == 2
        async with client(exe, root, env, installed=server) as (peer, _):
            assert (await peer("context"))["project"]["name"] == "After closing Studio"
        assert request(port, "control/status")["connected"] == 1
    await stopped(port)
    report["restartPersisted"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if os.name != "nt" or not __debug__:
        raise RuntimeError("Use Windows x64 and Python without -O.")
    exe, out = args.exe.resolve(), args.out.resolve()
    if "outputs" not in [p.lower() for p in out.parts]:
        parser.error("Choose a new directory under outputs/")
    out.mkdir(parents=True)
    pin = digest(exe)
    assert exe.with_suffix(".exe.sha256").read_text("ascii").strip() == f"{pin}  {exe.name}"
    report = dict(status="FAIL", physicalValidation="unvalidated", published=False, exeSha256=pin)
    try:
        asyncio.run(asyncio.wait_for(exercise(exe, out, report), timeout=800))
        report["status"] = "PASS"
    except BaseException as error:
        while isinstance(error, BaseExceptionGroup):
            error = error.exceptions[0]
        report["error"] = f"{type(error).__name__}: {error}"[:500]
        raise
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        print(report["status"], out / "report.json")


if __name__ == "__main__":
    main()
