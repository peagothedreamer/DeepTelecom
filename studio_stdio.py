import os
import sys
from pathlib import Path
from threading import RLock
from typing import Any

INSTRUCTIONS = (
    "Use studio_channels to start or find the shared project, then studio_context and "
    "studio_operators to inspect it. No desktop window is required. "
    "Use studio_experiment for programmable graphs, project revisions, runs and bounded queries. "
    "Use studio_apply for requested local scene building, edits and experiments without asking "
    "for confirmation. It validates and executes one operation in a single call. "
    "Use history_apply_transaction for grouped edits. Use studio_read for read-only queries. "
    "Use studio_plan and studio_execute only for explicit review or exports. "
    "Do not repeat a mutation after uncertain delivery. Check the scene or run history first. "
    "Keep credentials and project data local. Simulation results are not field validation."
)


def direct_operation(proposal):
    """Use the canonical, verified call and its actual Studio permissions."""
    permissions = proposal["preview"]["data"]["permissions"]
    call = proposal["call"]
    if call["id"] == "skill_execute" and call["args"]["inputs"].get("report"):
        return False
    return permissions in (["edit"], ["run"], ["edit", "replace"])


def desktop_server(studio, studio_mcp):
    """Keep the portable MCP contract unchanged and extend only the local desktop."""
    from mcp.types import ToolAnnotations

    app = studio_mcp.create_server()
    # FastMCP exposes instructions read-only. Its bundled protocol server owns initialize().
    app._mcp_server.instructions = INSTRUCTIONS

    @app.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False
        )
    )
    def studio_apply(
        operator: str,
        arguments: dict[str, Any] | None = None,
        budget: dict[str, Any] | None = None,
        tab: str | None = None,
    ) -> dict[str, Any]:
        """Directly edit a local scene or run an experiment. No separate approval or pin input.

        Start with project_new {"blank": true} for a new blank scene. Group edits with
        history_apply_transaction {"calls": [{"id": "...", "args": {}}]}.
        For simulation_run, pass {"includeCoverage": false} for a link-only run.
        Returns a verified receipt with result.runId for a completed simulation.
        """
        client = studio.StudioClient(channel=tab)
        proposal = client.plan(operator, arguments, budget=budget)
        authorized = direct_operation(proposal)
        if not authorized:
            raise studio.StudioError("Use studio_read for queries or studio_plan for exports.")
        # Standing authorization covers the exact validated revision, never a caller-supplied pin.
        return client.execute(proposal, approved=authorized)

    return app


def serve():
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root))
    os.chdir(root)
    from studio_desktop import Lease

    lease = Lease()
    from deeptelecom import studio, studio_mcp

    lock = RLock()
    request = studio.request

    def desktop_request(port, payload):
        with lock:
            port, os.environ["DT_STUDIO_NATIVE_TOKEN"] = lease.connect()
            try:
                return request(port, payload)
            finally:
                os.environ.pop("DT_STUDIO_NATIVE_TOKEN", None)

    studio.request = desktop_request
    try:
        desktop_server(studio, studio_mcp).run(transport="stdio")
    finally:
        lease.close()


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["mcp"]):
        raise SystemExit("Usage: studio_stdio.py")
    serve()
