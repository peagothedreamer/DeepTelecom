"""Offline project transfer. Executable extensions require local review on the receiving side."""

from __future__ import annotations

import hashlib
import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from zipfile import ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from ..serialization import parse_json
from .algorithms import definition
from .project import Project
from .storage import array_path, canonical, checksum, digest, local, read, read_array, stats
from .tensors import PREFIX, Tensor, verify_contract

MAX_BYTES = 512 << 20
MAX_FILE = (32 << 20) + 16384
MEMBER = re.compile(
    r"(?:manifest\.json|project\.json|(?:algorithms|datasets|tensors)/[0-9a-f]{64}\.(?:json|npy))"
)


def verify_assets(project, root):
    """Reject references from another workspace before they become a project revision."""
    try:
        _files(project, root)
    except (FileNotFoundError, KeyError, TypeError) as exc:
        raise ValueError("missing project assets, use a reviewed portable package") from exc


def _check_array(folder, item):
    array = array_path(folder, item["ref"])
    size = array.stat().st_size
    if type(item["bytes"]) is not int or item["bytes"] != size or size > MAX_FILE:
        raise ValueError("array length differs from the transfer contract")
    expected = stats(read_array(folder, item, materialize=True))
    actual = item["stats"]
    if (
        not isinstance(actual, dict)
        or actual.keys() != expected.keys()
        or any(
            (type(actual[k]) not in (float, int) or not math.isclose(v, actual[k], rel_tol=1e-12))
            if isinstance(v, float)
            else v != actual[k]
            for k, v in expected.items()
        )
    ):
        raise ValueError("array summary differs from the transferred data")
    return array


def _files(project, root):
    """Derive the exact file set from the project references, never from a directory listing."""
    if any(not model.origin.startswith(PREFIX) for model in project.models):
        raise ValueError("detached model assets are not yet portable")
    entries = {}
    for a in project.algorithms:
        definition(root, a)
        entries["algorithms/" + a.sha256 + ".json"] = local(root, "algorithms", a.sha256 + ".json")
    for a in (*project.datasets, *project.models):
        typed = a.origin.startswith(PREFIX)
        directory = "tensors" if typed else "datasets"
        folder = local(root, directory)
        file = local(folder, a.sha256 + ".json")
        if not file.is_file() or file.stat().st_size > 131072:
            raise ValueError(f"{a.id}: missing or oversized asset descriptor")
        meta = read(file)
        identity = (
            (
                meta["id"] == a.id
                and meta["version"] == a.version
                and PREFIX + meta["origin"] == a.origin
                and meta["contract"]["role"] == a.role
            )
            if typed
            else meta["asset"] == a.model_dump(exclude={"sha256"})
        )
        if not identity or digest(meta) != a.sha256:
            raise ValueError(f"{a.id}: asset identity mismatch")
        item = meta["output" if typed else "tensor"]
        if typed:
            tensor = Tensor.model_validate(meta["contract"])
            verify_contract(item, tensor)
            if (tensor.kind == "Model") != (a in project.models):
                raise ValueError("misplaced model or dataset reference")
        else:
            from .learning.datasets import verify_dataset_contract

            verify_dataset_contract(meta, a)
        array = _check_array(folder, item)
        entries[directory + "/" + file.name] = file
        entries[directory + "/" + array.name] = array
    return entries


def pack(ws, pid, revision, out, *, include_data=False):
    if ws.web:
        raise ValueError("package transfer is local only")
    project, current = ws.load(pid)
    if type(revision) is not int or revision != current:
        raise ValueError("stale project revision")
    if (project.datasets or project.models) and include_data is not True:
        raise ValueError("review data rights and explicitly allow including project tensors")
    entries = _files(project, ws.directory(pid))
    payload = canonical(project.model_dump(mode="json"))
    if len(payload) + sum(p.stat().st_size for p in entries.values()) > MAX_BYTES - 1_000_000:
        raise ValueError("project exceeds the portable package budget")
    files = {
        "project.json": hashlib.sha256(payload).hexdigest(),
        **{k: checksum(p) for k, p in entries.items()},
    }
    descriptor = dict(format="deeptelecom-project-v1", id=pid, revision=current, files=files)
    out = Path(out).absolute()
    out.parent.mkdir(exist_ok=True, parents=True)
    # Write through a private temporary file. Publishing with a hard link prevents a silent overwrite.
    with tempfile.TemporaryDirectory(dir=out.parent) as scratch:
        temp = Path(scratch) / "project.zip"
        with ZipFile(temp, "x") as archive:
            archive.writestr(ZipInfo("manifest.json"), canonical(descriptor))
            archive.writestr(ZipInfo("project.json"), payload)
            for name, file in sorted(entries.items()):
                with archive.open(ZipInfo(name), "w") as sink, file.open("rb") as src:
                    shutil.copyfileobj(src, sink)
        if temp.stat().st_size > MAX_BYTES:
            raise ValueError("package too large")
        sha = checksum(temp)
        try:
            os.link(temp, out)
        except FileExistsError:
            raise ValueError("choose a new output path") from None
        except OSError:
            # Some removable drives have no hard links.
            with out.open("xb") as sink, temp.open("rb") as src:
                shutil.copyfileobj(src, sink)
    return dict(projectId=pid, revision=current, files=len(files) + 1, sha256=sha)


def _stage(path, folder, expected):
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("expected a local project package up to 512 MiB")
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
        if expected is not None and sha != expected:
            raise ValueError("review and authorize this exact package digest")
        stream.seek(0)
        with ZipFile(stream) as z:
            files = z.infolist()
            names = set(z.namelist())
            if (
                len(files) > 650
                or len(files) != len(names)
                or {"manifest.json", "project.json"} - names
                or any(
                    not MEMBER.fullmatch(i.filename)
                    or i.compress_type != ZIP_STORED
                    or i.flag_bits & 1
                    or i.file_size > (MAX_FILE if i.filename.endswith(".npy") else 1_400_000)
                    for i in files
                )
            ):
                raise ValueError("unexpected archive layout")
            manifest = parse_json(z.read("manifest.json"))
            if (
                not isinstance(manifest, dict)
                or set(manifest) != {"id", "format", "revision", "files"}
                or type(manifest.get("revision")) is not int
                or manifest["revision"] < 0
                or not isinstance(manifest["files"], dict)
            ):
                raise ValueError("invalid project package manifest or revision")
            if manifest["format"] != "deeptelecom-project-v1" or set(manifest["files"]) != names - {
                "manifest.json"
            }:
                raise ValueError("unexpected archive manifest")
            for member, signature in manifest["files"].items():
                target = local(folder, *member.split("/"))
                target.parent.mkdir(exist_ok=True, parents=True)
                with z.open(member) as src, target.open("xb") as sink:
                    shutil.copyfileobj(src, sink)
                if checksum(target) != signature:
                    raise ValueError(f"package checksum mismatch at {member}")
        stream.seek(0)
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
            raise ValueError("archive changed during import")
    project = Project.load((folder / "project.json").read_bytes())
    if manifest["id"] != project.id or set(_files(project, folder)) != names - {
        "manifest.json",
        "project.json",
    }:
        raise ValueError("project references do not match package")
    return project, sha, manifest


def transfer(path, *, ws=None, authorize_sha256=None):
    """Inspect without installing, or install a reviewed package in an empty project namespace."""
    if ws is not None and (ws.web or not authorize_sha256):
        raise ValueError("local import requires the reviewed package digest")
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        try:
            project, sha, manifest = _stage(Path(path), folder, authorize_sha256)
        except (KeyError, BadZipFile, AttributeError, TypeError) as exc:
            raise ValueError("invalid project package") from exc
        if ws is None:
            return dict(
                project=project.model_dump(mode="json"),
                revision=manifest["revision"],
                sha256=sha,
                algorithms=[
                    read(folder / "algorithms" / (a.sha256 + ".json")) for a in project.algorithms
                ],
            )
        dest = ws.directory(project.id)
        if dest.exists():
            raise ValueError("import requires a new project directory")
        from .workspace import Workspace, exclusive

        ws.root.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=ws.root, prefix=".import-") as staging:
            temporary = Workspace(staging)
            tree = temporary.directory(project.id)
            for member, signature in manifest["files"].items():
                if member == "project.json":
                    continue
                target = local(tree, *member.split("/"))
                target.parent.mkdir(exist_ok=True, parents=True)
                with target.open("xb") as sink, (folder / member).open("rb") as src:
                    shutil.copyfileobj(src, sink)
                if checksum(target) != signature:
                    raise ValueError(f"copy changed at {member}")
            revision = temporary.save(project, 0)
            with exclusive(dest.parent):
                if dest.exists():
                    raise ValueError("import requires a new project directory")
                tree.rename(dest)
        return dict(
            projectId=project.id, sha256=sha, revision=revision, sourceRevision=manifest["revision"]
        )
