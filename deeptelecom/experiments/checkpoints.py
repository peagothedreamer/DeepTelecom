"""Atomic study checkpoints. A committed row is pinned to a complete engine receipt."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

from .storage import checked_id, digest, local, manifest_at, now, read, store, verify


def _path(root, group_run_id):
    return local(root, "studies", checked_id(group_run_id) + ".json")


@contextmanager
def writer(root, group_run_id, *, creating):
    """Only one process may advance a given study. Editors and readers remain live."""
    path = _path(root, group_run_id)
    path.parent.mkdir(exist_ok=True, parents=True)
    with local(path.parent, group_run_id + ".lock").open("a+b") as file:
        try:
            if os.name == "nt":
                import msvcrt

                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("study is already running") from None
        if creating and path.exists():
            raise ValueError("duplicate study identity")
        yield


def checkpoint(root, result, elapsed):
    result.update(elapsed=elapsed, updated=now())
    result.pop("sha256", None)
    result["sha256"] = digest(result)
    store(_path(root, result["groupRunId"]), result)


def seal(row):
    return {**row, "rowSha256": digest(row)}


def load_group(root, group_run_id, *, project_id=None, expected_sha256=None):
    path = _path(root, group_run_id)
    if not path.is_file():
        raise ValueError("unknown study run")
    doc = read(path)
    if doc.get("groupRunId") != group_run_id or (
        project_id is not None and doc.get("projectId") != project_id
    ):
        raise ValueError("study identity mismatch")
    seen = set()
    for collection in ("rows", "failures", "interruptions"):
        for row in doc.get(collection, []):
            key = row.get("planKey")
            if digest({k: v for k, v in row.items() if k != "rowSha256"}) != row.get("rowSha256"):
                raise ValueError(f"study row checksum mismatch at {key} run {row.get('runId')}")
            if collection != "interruptions":
                if key in seen:
                    raise ValueError("duplicate committed plan key")
                seen.add(key)
    signature = doc.pop("sha256", None)
    if digest(doc) != signature or (expected_sha256 is not None and signature != expected_sha256):
        raise ValueError("study checksum mismatch")
    if doc.get("format") != 1 or sorted(
        r["position"] for r in doc["rows"] + doc["failures"]
    ) != list(range(len(seen))):
        raise ValueError("invalid study ledger")
    return {**doc, "sha256": signature}


def verify_group(root: Path, group_run_id: str, *, project_id=None, expected_sha256=None):
    """Check the ledger and every array, identifying the specific broken run."""
    doc = load_group(root, group_run_id, project_id=project_id, expected_sha256=expected_sha256)
    count = 0
    for row in doc["rows"]:
        try:
            directory = local(root, "runs", checked_id(row["runId"]))
            count += verify(directory, row["sha256"])["arrays"]
            m = manifest_at(directory, row["sha256"])
            if (
                m["projectId"] != doc["projectId"]
                or m["revision"] != doc["revision"]
                or m["experimentId"] != doc["group"]["experimentId"]
                or digest(m["project"]) != row["variantSha256"]
                or m["environment"] != doc["environment"]
            ):
                raise ValueError("study execution mismatch")
        except (ValueError, OSError, KeyError, TypeError) as exc:
            message = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            raise ValueError(f"study plan {row['planKey']} run {row['runId']}: {message}") from exc
    return dict(
        groupRunId=group_run_id,
        integrity="PASS",
        arrays=count,
        committed=len(doc["rows"]),
        sha256=doc["sha256"],
        status=doc["status"],
    )


def list_groups(root, pid):
    folder = local(root, "studies")
    entries = sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    groups = []
    for path in entries[:64]:
        try:
            doc = load_group(root, path.stem, project_id=pid)
            groups.append(
                dict(
                    groupRunId=path.stem,
                    groupId=doc["group"]["id"],
                    revision=doc["revision"],
                    status=doc["status"],
                    updated=doc["updated"],
                    committed=len(doc["rows"]),
                    runs=doc["estimates"]["runs"],
                )
            )
        except (OSError, KeyError, TypeError, ValueError):
            # Keep legacy summaries and damaged archives, never treat either as resumable.
            groups.append(
                dict(
                    groupRunId=path.stem,
                    groupId="",
                    revision=-1,
                    status="unverified",
                    updated="",
                    committed=0,
                    runs=0,
                )
            )
    return {"groups": groups}
