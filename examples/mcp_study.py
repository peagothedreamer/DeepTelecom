"""Use the same stdio entry as Windows clients in a fresh project profile."""

import argparse
import asyncio
import json
import secrets
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def study(margin=False):
    if sys.platform != "win32":
        raise SystemExit("For portable stdio validation use python -m studio.verify_core")
    profile = "demo-" + secrets.token_hex(6)
    server = StdioServerParameters(
        command=sys.executable,
        args=["-B", "-s", "-X", "utf8", str(ROOT / "studio_stdio.py")],
        cwd=ROOT,
        env={**get_default_environment(), "DT_STUDIO_PROFILE": profile},
    )
    async with stdio_client(server) as streams, ClientSession(*streams) as client:
        await client.initialize()

        async def call(tool, **values):
            response = await client.call_tool("studio_" + tool, values)
            if response.isError:
                raise RuntimeError(response.content[0].text)
            return response.structuredContent or json.loads(response.content[0].text)

        async def apply(operator, **arguments):
            receipt = await call("apply", operator=operator, arguments=arguments)
            if receipt["status"] != "COMPLETED":
                raise RuntimeError(receipt["status"])
            return receipt["result"]

        async def read(operator, **arguments):
            return (await call("read", operator=operator, arguments=arguments))["data"]

        modules = (await read("research_list_modules", linked=True))["modules"]
        ids = [item["id"] for item in modules if not item.get("unavailable")]
        if margin and "link_margin" not in ids:
            raise SystemExit("Create link_margin first. See DEVELOPMENT.md.")
        await apply("project_new", blank=True)
        await apply("simulation_set_config", frames=8, backend="analytic", frequencyGHz=3.5)
        if margin:
            result = await apply(
                "research_run",
                module="link_margin",
                linked=True,
                params={"target": 10.0},
                force=True,
            )
        else:
            result = await apply("simulation_force_recompute", includeCoverage=False)
        run = result["runId"]
        await read("experiment_verify", runId=run)
        folder = ROOT / "outputs/studio/profiles" / profile / "runs" / run
        data = json.loads((folder / "result.json").read_bytes())
        if data["physicalValidation"] != "unvalidated":
            raise ValueError("Unexpected physical validation status")
        if margin:
            linked = json.loads((folder / "linked-channel.json").read_bytes())
            values = data["series"][0]["y"]
            if values != [point - 10 for point in linked["sinrDb"]]:
                raise ValueError("Link margin differs from the archived SINR")
        else:
            values = data["sinrDb"]
        if len(values) != 8:
            raise ValueError("Expected eight archived frames")
        print(
            json.dumps(
                dict(
                    profile=profile,
                    modules=ids,
                    runId=run,
                    metric="marginDb" if margin else "sinrDb",
                    samples=values,
                    physicalValidation="unvalidated",
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--margin", action="store_true")
    asyncio.run(study(cli.parse_args().margin))
