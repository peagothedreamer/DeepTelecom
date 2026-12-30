"""Local Model Context Protocol adapter for any stdio client.

Run from an environment with deeptelecom[studio-mcp] and DT_STUDIO_NATIVE_TOKEN.
The server has no shell, file reader, arbitrary HTTP endpoint or model provider.
"""

from __future__ import annotations

import argparse
import threading
from typing import Any

from .experiments.service import Action
from .studio import StudioClient, StudioError


def create_server(*, port=8765, channel=None):
    """Bind tools to a specific loopback endpoint. Authentication is inherited from the host."""
    try:
        from mcp.server.fastmcp import FastMCP
        from mcp.types import ToolAnnotations
    except ImportError:
        raise RuntimeError("Install the optional deeptelecom[studio-mcp] dependencies") from None

    app = FastMCP(
        "DeepTelecom Studio",
        log_level="WARNING",
        instructions=(
            "Use studio_channels to select an authorized project. The optional tab argument is "
            "a channel identifier and works without a window. Inspect context and one RF skill or "
            "operator schema. Use studio_read for read-only operators. Changes require studio_plan "
            "followed by explicit approval and studio_execute for the reviewed pin. A later plan "
            "may supersede an earlier preview. Do not retry an operation after an uncertain delivery. "
            "Never expose credentials, send scene data to remote services, or imply field validation."
        ),
    )
    readonly = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
    review = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)
    execute = ToolAnnotations(
        readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False
    )
    proposals: dict[str, dict] = {}
    lock = threading.Lock()

    def client(tab: str | None):
        if channel and tab and tab != channel:
            raise StudioError("This MCP process is bound to another project")
        return StudioClient(port, channel or tab)

    @app.tool(annotations=readonly)
    def studio_channels() -> dict[str, Any]:
        """List authorized project channels and maximum permission modes. No credentials are returned."""
        return {
            "channels": [
                x for x in client(None).channels() if not channel or x["channel"] == channel
            ]
        }

    @app.tool(annotations=readonly)
    def studio_context(tab: str | None = None) -> dict[str, Any]:
        """Read the current project, selection, link, frame, jobs, viewed results and validity."""
        return client(tab).context()

    @app.tool(annotations=execute)
    def studio_experiment(
        action: Action, arguments: dict[str, Any] | None = None, tab: str | None = None
    ) -> dict[str, Any]:
        """Compose headless experiments. No filenames, credentials, arbitrary Python or bulk IQ.

        catalog lists nodes, modes, availability and an example. Add kind for the full contract,
        projectId for registered algorithms, template for its project, compact=false for schemas.
        examples lists local research projects and requirements. With id it returns a project.
        schema {type} returns project, scene (World objects and components), tensor, program or language (supported numeric vocabulary).
        list, get {projectId} return projects and revisions. New main starts at revision 0.
        save {project,revision} creates or replaces an editable project. New IDs use revision 0.
        edit {projectId,experimentId,revision,edits} accepts op add (id,kind,params), configure,
        replace, remove, connect (source,target in node.port syntax), disconnect, bind and unbind.
        validate {projectId,experimentId,targets?} previews execution and resource estimates.
        preflight takes the same fields and stores a ready or blocked receipt without running.
        Use verify_preflight {checkId,sha256} to check the receipt and its archived input.
        run or submit adds revision and optional force. pause/resume/cancel/status use projectId,runId.
        result, verify, report, replay and export use projectId,runId. query adds node,port,
        offset and limit (1..256). Agents can query observations, predictions and prior data.
        Ground truth, labels and future state expose contracts only. Use evaluation nodes for metrics.
        spectrum {projectId,runId,output,offset?,limit?} returns 16..4096 baseband bins.
        estimate_group, group or submit_group take projectId,groupId,revision. group accepts
        optional batchSize. To continue use resume_group or submit_group with groupRunId
        instead of groupId. list_groups {projectId}, group_result / verify_group {projectId,groupRunId}.
        propose_algorithm {projectId,revision,interface,source,contract?} stages a restricted numeric function
        such as def limiter(x,gain=1): return x*gain/(1+abs(x)). Interfaces are waveform,
        symbols, metric (sample mean) or tensor (typed numeric function with a required contract).
        Only a local reviewer can approve the exact digest.
        Observe permission mode. Never retry uncertain writes. All simulations remain unvalidated.
        """
        from .experiments.disclosure import agent_request

        args = dict(arguments or {})
        if action == "catalog":
            args.setdefault("compact", True)
        return agent_request(client(tab).experiment, action, args)

    @app.tool(annotations=review)
    def studio_import_map(filename: str, tab: str | None = None) -> dict[str, Any]:
        """Register one user-staged Bridge ZIP from the project's outputs/studio/inbox folder.

        Pass only its filename. No paths, links, URLs or arbitrary files are accepted.
        An isolated profile has its own inbox. The current project stays unchanged.
        To load the registered map, call map_load with the returned source.
        """
        return client(tab).import_map(filename)

    @app.tool(annotations=readonly)
    def studio_operators(
        operator: str | None = None, category: str | None = None, tab: str | None = None
    ) -> dict[str, Any]:
        """List operator IDs by category, or request the exact input and output schemas of one operator."""
        studio = client(tab)
        if operator:
            return studio.describe(operator)
        return {
            "operators": [
                {k: r[k] for k in ("id", "label", "zh", "permissions", "expensive")}
                for r in studio.tools(category)
            ]
        }

    @app.tool(annotations=readonly)
    def studio_skills(skill: str | None = None, tab: str | None = None) -> dict[str, Any]:
        """List available RF skills or read one contract, including typed inputs and evidence boundaries."""
        return client(tab).skills(skill)

    @app.tool(annotations=readonly)
    def studio_read(
        operator: str, arguments: dict[str, Any] | None = None, tab: str | None = None
    ) -> dict[str, Any]:
        """Execute a read-only operator such as analysis_find_extrema. Supply an explicit archived runId when needed."""
        studio = client(tab)
        return studio.read(operator, arguments)

    @app.tool(annotations=review)
    def studio_plan(
        operator: str,
        arguments: dict[str, Any] | None = None,
        budget: dict[str, Any] | None = None,
        tab: str | None = None,
    ) -> dict[str, Any]:
        """Preflight one structured call. For a multi-edit undo step use history_apply_transaction.
        For a scientific workflow use skill_execute with id and inputs. Show the proposal before execution.
        """
        proposal = client(tab).plan(operator, arguments, budget=budget)
        with lock:
            proposals[proposal["channel"]] = proposal
        return proposal

    @app.tool(annotations=execute)
    def studio_execute(pin: str, approved: bool, tab: str | None = None) -> dict[str, Any]:
        """Consume one preview issued in this MCP process. Set approved only after reviewing the exact plan."""
        if approved is not True:
            raise StudioError("Approval denied")
        with lock:
            proposal = next((x for x in proposals.values() if x["pin"] == pin), None)
            if proposal is None or (tab and tab != proposal["channel"]):
                raise StudioError("Review this proposal in the current session first")
            del proposals[proposal["channel"]]
        return client(proposal["channel"]).execute(proposal, approved=True)

    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--channel", help="Pin this process to one Studio project")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("Choose a valid local Studio port")
    create_server(port=args.port, channel=args.channel).run(transport="stdio")


if __name__ == "__main__":
    main()
