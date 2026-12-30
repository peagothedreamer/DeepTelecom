"""Run Studio jobs directly, through the resident supervisor, or by explicit replay."""

import argparse
import os
import sys
import traceback
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from .catalog import job_path, normalize, workflow
from .job import Job, JobCancelled, configure_cpu, digest, new_job, read_json
from .modules import requires_coverage


def resident(connection):
    """Own the SDK and its native runtime, separately from the HTTP process."""
    from .cache import environment, key_digest
    from .environment import clear_credentials

    clear_credentials()
    if os.name != "nt":
        os.setsid()
    configure_cpu()
    try:
        # Import the SDK before accepting work. Do not initialize an RT device here.
        import deeptelecom

        connection.send(("ready", os.getpid(), deeptelecom.__version__, key_digest(environment())))
        while True:
            message = connection.recv()
            if message is None:
                return
            if message == "preload":
                from .solver import preload_presets

                connection.send(("presets", preload_presets()))
                continue
            folder, keep = message
            path = Path(folder)
            with (
                (path / "worker.log").open("x", encoding="utf8", buffering=1) as log,
                redirect_stdout(log),
                redirect_stderr(log),
            ):
                code = execute(path, managed=True)
            retire = (
                not keep or code != 0 or read_json(path / "state.json").get("recycleWorker", False)
            )
            connection.send(("finished", path.name, code, retire))
            if retire:
                return
    except EOFError:
        return
    finally:
        connection.close()


def execute(path, *, managed=False, on_update=None):
    configure_cpu()
    job = Job(path, on_update=on_update)
    if job.state["status"] != ("running" if managed else "queued"):
        raise ValueError("Existing execution. Use --replay with the ID to create a new run.")
    try:
        job.check_cancelled()
        if sys.platform == "emscripten":
            job.update(executionMode="browser")
        else:
            job.update(workerPid=os.getpid())
        job.progress(None, "Validating inputs")
        if job.state.get("requestSha256") != digest(path / "request.json"):
            raise ValueError("Request changed after submission")
        request = normalize(read_json(path / "request.json"), browser=sys.platform == "emscripten")
        module, params = request["module"], request["params"]
        scene = request.get("scene")
        if module != job.state["module"] or job.state.get("device", "cpu") != (scene or params).get(
            "simulation", {}
        ).get("device", "cpu"):
            raise ValueError("Changed request or execution device")
        if managed and job.state["runtimeKey"] != job.runtime_key:
            raise RuntimeError("Worker dependencies changed after preloading")
        job.update(runtimeKey=job.runtime_key)
        job.log(f"Standalone command: python -m studio.backend.worker {path.name}")
        job.log(f"Replay with python -m studio.backend.worker --replay {path.name}")
        if module == "scene" or scene is not None:
            from .solver import solve

            if job.state.get("device") == "gpu":
                from .device_gate import require_gpu

                job.progress(None, "Checking GPU availability")
                info = require_gpu()
                if managed and job.device_identity != info["identity"]:
                    raise RuntimeError("GPU changed after the server preflight")
                job.device_identity = info["identity"]
                job.write("gpu-preflight.json", info)
                job.update(deviceIdentity=job.device_identity)
            source = scene or params
            coverage = request.get("includeCoverage", requires_coverage(module))
            result = solve(
                source,
                job.progress,
                job=job,
                force_recompute=job.force_recompute,
                include_coverage=coverage,
            )
            job.progress(
                None, "Verifying channel and coverage" if coverage else "Verifying channel"
            )
            result.update(
                id=path.name,
                name=source["name"] if scene else request["name"],
                physicalValidation="unvalidated",
            )
            frames = source["simulation"]["frames"]
            job.check(
                "Channel frames",
                all(
                    len(result[key]) == frames for key in ("frames", "times", "sinrDb", "dopplerHz")
                ),
                str(frames),
            )
            if coverage:
                size = result["coverage"]["size"]
                job.check(
                    "Map sample count",
                    len(result["coverage"]["values"]) == size**2,
                    f"{size} × {size}",
                )
            else:
                job.check(
                    "Coverage not requested",
                    not result["coverageRequested"]
                    and "coverage" not in result
                    and "coverageSha256" not in result,
                )
            job.check(
                "Frequency bins",
                bool(result["frequenciesMHz"])
                and all(len(f["cfrDb"]) == len(result["frequenciesMHz"]) for f in result["frames"]),
                str(len(result["frequenciesMHz"])),
            )
        if module != "scene":
            if scene is not None:
                from . import linked

                job.write("linked-channel.json", result)
                result = linked.analyze(job, module, scene, params, result)
            elif module == "native":
                from .native import run

                result = run(job, params)
            else:
                result = workflow(module).run(job, params)
            result.update(
                id=path.name,
                name=request["name"],
                physicalValidation="unvalidated",
                checks=job.checks,
                module=module,
            )
        if job.recycle:
            job.update(recycleWorker=True)
        job.finish(result, managed=managed)
    except JobCancelled:
        job.cancel()
        return 2
    except Exception as exc:
        job.fail(exc)
        traceback.print_exc()
        return 1
    return 0


def replay_request(key):
    """Reuse verified inputs for completed jobs and permit retry of a failed request."""
    from .server import status, verified_run

    path = job_path(key)
    state = status(path)
    if state["status"] == "failed" and "manifestSha256" not in state:
        # Failed runs have no completed receipt. Validate their inputs as a new request.
        request = normalize(read_json(path / "request.json"))
        if request["module"] != state["module"]:
            raise ValueError("Failed request does not match the experiment")
        return request
    if state["status"] != "done":
        raise ValueError("Only completed or failed runs can be replayed")
    request, _ = verified_run(path)
    if "scene" in request and not requires_coverage(request["module"]):
        # Earlier linked runs always included a grid. Preserve that output only
        # after verified_run has checked the historical channel and its receipt.
        channel = read_json(path / "linked-channel.json")
        if "coverageRequested" not in channel and "coverage" in channel:
            request["includeCoverage"] = True
    if request["module"] == "city" and "scene" not in request:
        from .geography import replay_coordinates

        params = request["params"]
        params["coordinates"] = replay_coordinates(
            params["source"],
            read_json(path / "scene.json"),
            read_json(path / "station-layout.json"),
        )
    return normalize(request)


def main():
    configure_cpu()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?")
    parser.add_argument(
        "--force-recompute", action="store_true", help="Bypass layer reuse for --smoke"
    )
    parser.add_argument("--smoke", help="Run a module with its default inputs")
    parser.add_argument("--replay", help="Recompute an archived configuration in a new directory")
    args = parser.parse_args()
    if args.smoke:
        path = new_job(normalize({"module": args.smoke}), force_recompute=args.force_recompute)
    elif args.replay:
        try:
            original = replay_request(args.replay)
        except (OSError, KeyError, TypeError, ValueError, SyntaxError) as exc:
            parser.error(f"Cannot replay run: {exc}")
        path = new_job(original, force_recompute=True)
    elif args.id:
        path = job_path(args.id)
    else:
        parser.error("Choose an ID, --smoke, or --replay")
    print(path.name, flush=True)
    status = execute(path)
    print(read_json(path / "state.json"), flush=True)
    return status


if __name__ == "__main__":
    sys.exit(main())
