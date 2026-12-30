"""Exercise the installed graph transport, including a concurrent editor and service restart."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import sys
from pathlib import Path

import numpy as np
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

from deeptelecom.experiments import example, run
from deeptelecom.experiments.world import World
from deeptelecom.studio import StudioClient

from .verify_core import ROOT, owner, request


async def exercise(port, report, out, exe=None):
    env = get_default_environment()
    env["PYTHONUTF8"] = "1"
    if exe:
        from .release.verify_desktop import environment

        env = environment(out)
    else:
        env["DT_STUDIO_NATIVE_TOKEN"] = os.environ["DT_STUDIO_NATIVE_TOKEN"]
    params = StdioServerParameters(
        command=str(exe or sys.executable),
        cwd=out if exe else ROOT,
        args=["--mcp", "--check", str(out / "Studio 独立工程")]
        if exe
        else ["-m", "deeptelecom.studio_mcp", "--port", str(port)],
        env=env,
    )
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()
        report["tools"] = [tool.name for tool in (await session.list_tools()).tools]
        assert "studio_experiment" in report["tools"]

        async def cmd(action, *, reject=False, **kwargs):
            reply = await session.call_tool(
                "studio_experiment", {"action": action, "arguments": kwargs}
            )
            if reject:
                assert reply.isError
                return None
            assert not reply.isError, reply.content[0].text[:400]
            return reply.structuredContent or json.loads(reply.content[0].text)

        catalog = await cmd("catalog")
        assert "project_schema" not in catalog
        assert (await cmd("catalog", kind="bits.source"))["available"]
        assert (await cmd("schema", type="scene")) == World.model_json_schema()
        report["sceneSchema"] = True
        report["definitions"] = len(catalog["nodes"])
        document = catalog["example"]
        assert document == example().model_dump(mode="json")
        document["id"] = "lab"
        current = await cmd("save", project=document, revision=0)
        projectId = "lab"
        assert current["revision"] == 1
        pending = await cmd(
            "propose_algorithm",
            projectId=projectId,
            revision=1,
            interface="symbols",
            source="def attenuate(x, gain=0.1): return x*gain",
        )
        assert pending["status"] == "pending_local_review"
        await cmd("approve", projectId=projectId, revision=1, sha256=pending["sha256"], reject=True)
        await cmd("catalog", kind=pending["kind"], projectId=projectId, reject=True)
        report["localReviewRequired"] = True
        first = await cmd("run", projectId=projectId, revision=1)
        spectrum = await cmd(
            "spectrum",
            projectId=projectId,
            runId=first["runId"],
            output="prefix.waveform",
            limit=127,
        )
        assert spectrum["limit"] == 127 and spectrum["frequencyHz"][63] == 0
        report["spectrumBins"] = len(spectrum["powerDb"])
        check = run(example().experiment(), out / "sdk")
        assert {k: {p: a["ref"] for p, a in v.items()} for k, v in check["outputs"].items()} == {
            k: {p: a["ref"] for p, a in v.items()} for k, v in first["outputs"].items()
        }
        report["equalOutputs"] = len(first["outputs"])
        if not exe:

            def editor(action, **args):
                return request(
                    port, "experiments", dict(action=action, projectId=projectId, **args)
                )

            form = editor("get")
            assert (
                form["project"] == current["project"] and form["runs"][0]["runId"] == first["runId"]
            )
            edited = editor(
                "edit", revision=1, edits=[dict(op="configure", id="noise", params={"snr_db": 4.0})]
            )
            assert edited["revision"] == 2
            assert (await cmd("get", projectId=projectId))["project"] == edited["project"]
            report["bidirectional"] = True
        else:
            await cmd(
                "edit",
                projectId=projectId,
                revision=1,
                edits=[dict(op="configure", id="noise", params={"snr_db": 4.0})],
            )
        await cmd("save", project=document, revision=1, reject=True)
        await cmd("run", projectId=projectId, revision=1, reject=True)
        second = await cmd("run", projectId=projectId, revision=2, targets=["ber"])
        assert set(second["cached"]) == {"bits", "mapper", "grid", "ifft", "prefix"}
        assert "evm" not in second["outputs"]
        run_id = second["runId"]

        async def data(node, port, offset=0):
            result = await cmd(
                "query",
                projectId=projectId,
                runId=run_id,
                node=node,
                port=port,
                limit=256,
                offset=offset,
            )
            return np.array(result["values"])

        bits, decisions = [
            np.concatenate([await data(n, "bits", i) for i in range(0, 1024, 256)])
            for n in ("bits", "decide")
        ]
        errors = np.count_nonzero(bits != decisions)
        np.testing.assert_allclose(await data("ber", "metrics"), [errors / 1024, errors, 1024])
        await cmd(
            "query",
            projectId=projectId,
            runId=run_id,
            node="prefix",
            port="waveform",
            limit=257,
            reject=True,
        )
        replay = await cmd("replay", projectId=projectId, runId=run_id)
        assert replay["identical"] and not replay["cached"]
        assert (await cmd("verify", projectId=projectId, runId=run_id))["integrity"] == "PASS"
        assert "ber.metrics" in (await cmd("report", projectId=projectId, runId=run_id))["metrics"]
        report.update(
            revision=2,
            runId=run_id,
            errors=int(errors),
            bits=len(bits),
            cached=second["cached"],
            staleRejected=True,
            oversizeRejected=True,
            replay=replay["runId"],
            identical=True,
        )
        # Approve only a fixed fixture in this test's isolated local profile.
        from deeptelecom.experiments import Workspace
        from deeptelecom.experiments.algorithms import inspect_source, review

        from .backend.job import profile_root

        kit = "extension"
        await cmd("save", project={**document, "id": kit}, revision=0)
        src = "def compress(x, factor=0.1): return x/(1+factor*np.abs(x))"
        tensor = dict(kind="Symbols", unit="1", axes=["symbol"], shape=[512], dtype="complex128")
        contract = dict(inputs={"x": tensor}, outputs={"y": tensor})
        candidate = await cmd(
            "propose_algorithm",
            projectId=kit,
            revision=1,
            source=src,
            interface="tensor",
            contract=contract,
        )
        digest = inspect_source(src, "tensor", contract)["sha256"]
        assert candidate["sha256"] == digest
        asset_root = out / "Studio 独立工程" if exe else ROOT
        # A --check EXE owns the default profile of a new root and strips all inherited profiles.
        store = Workspace(
            profile_root(asset_root, "" if exe else report["profile"]) / "experiments"
        )
        approved = review(store, kit, 1, digest, approve=True)
        assert approved["revision"] == 2
        await cmd(
            "edit",
            projectId=kit,
            revision=2,
            edits=[
                dict(op="add", kind=candidate["kind"], id="custom"),
                dict(op="connect", source="mapper.symbols", target="custom.x"),
            ],
        )
        execution = await cmd("run", projectId=kit, revision=3, targets=["custom"])

        def array(node, port):
            from deeptelecom.experiments.storage import read_array

            return read_array(
                store.directory(kit) / "runs" / execution["runId"], execution["outputs"][node][port]
            )

        x, y = array("mapper", "symbols"), array("custom", "y")
        np.testing.assert_allclose(y, x / (1 + 0.1 * np.abs(x)), atol=1e-13, rtol=0)
        report["tensorExtension"] = dict(
            sha256=digest,
            runId=execution["runId"],
            samples=len(y),
            maxError=float(np.max(abs(y - x / (1 + 0.1 * np.abs(x))))),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--exe", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise ValueError("run without -O")
    folder = args.out.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    profile = "graph-" + secrets.token_hex(6)
    os.environ["DT_STUDIO_NATIVE_TOKEN"] = secrets.token_hex(32)
    report = dict(status="FAIL", profile=profile, physicalValidation="unvalidated")
    try:
        if args.exe:
            asyncio.run(exercise(None, report, folder, args.exe.resolve()))
        else:
            with owner(profile) as port:
                asyncio.run(exercise(port, report, folder))
            with owner(profile) as port:
                latest = StudioClient(port).experiment("get", projectId="lab")
                assert latest["revision"] == 2 and len(latest["runs"]) == 3
                report["restart"] = True
        report["status"] = "PASS"
    finally:
        (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        print(report)


if __name__ == "__main__":
    main()
