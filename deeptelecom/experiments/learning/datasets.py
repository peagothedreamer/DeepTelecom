"""Trusted local import. Experiments can only name digest-bound project assets."""

from __future__ import annotations

import hashlib
import io
import math
import re
import zipfile
from dataclasses import replace
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import Field

from ..contracts import Definition, Params, Port, Spec
from ..project import Asset, Id, Name, Project
from ..storage import (
    array_path,
    canonical,
    checksum,
    digest,
    local,
    read,
    read_array,
    save_array,
    store,
)

FEATURES = Port("Features", "1", ("row", "feature"))
TRUTH = Port("Labels", "1", ("row", "target"), "ground_truth")
TRAIN = replace(TRUTH, role="train_label")
TEST = replace(TRUTH, role="test_label")
READERS = {
    "features": FEATURES,
    "targets": TRUTH,
    "train_labels": TRAIN,
    "test_labels": TEST,
}
MAX_BYTES = 32 << 20
MAX_COLUMNS = 128
PARTITIONS = {"ground_truth": "full", "train_label": "train", "test_label": "test"}


class DatasetRef(Params):
    asset: Id = Field(description="Authorized project dataset ID")


class Layout(Params):
    cohort: Name
    partition: Literal["full", "train", "test"]
    columns: list[Name] = Field(min_length=1, max_length=MAX_COLUMNS)
    fs: float | None = Field(default=None, gt=0)
    fc: float | None = Field(default=None, gt=0)
    quantity: dict[Id, Name | float | int | bool] = Field(default_factory=dict, max_length=16)
    t0: float = 0
    frame: Name = "local"
    time_reference: Name = "project_start"


def _source(origin):
    if not isinstance(origin, str) or not re.fullmatch(r"[\w][\w .+()@-]{0,119}", origin):
        raise ValueError("use a source identifier without paths, URLs or credentials")


def _contract(asset, shape, layout, source_hash, key):
    port = next((port for port in READERS.values() if port.role == asset.role), None)
    if not port:
        raise ValueError("unsupported dataset information role")
    _source(asset.origin)
    if (
        len(shape) != 2
        or any(type(n) is not int or n <= 0 for n in shape)
        or math.prod(shape) * 8 > MAX_BYTES
        or not re.fullmatch("[0-9a-f]{64}", source_hash)
        or (key is not None and not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}", key))
    ):
        raise ValueError("invalid dataset shape or source metadata")
    if len(layout.columns) != shape[1] or len(set(layout.columns)) != len(layout.columns):
        raise ValueError("specify distinct names for every column")
    if layout.fs is None and layout.t0:
        raise ValueError("indexed data cannot have a time offset")
    if PARTITIONS.get(asset.role, layout.partition) != layout.partition:
        raise ValueError("partition contradicts label role")
    spec = Spec(
        port.kind,
        port.unit,
        port.axes,
        tuple(shape),
        "float64",
        asset.role,
        fs=layout.fs,
        fc=layout.fc,
        t0=layout.t0,
        frame=layout.frame,
        time_reference=layout.time_reference,
        normalization="dimensionless numeric values as supplied",
        attrs=dict(
            cohort=layout.cohort,
            partition=layout.partition,
            columns=layout.columns,
            quantity=layout.quantity,
            source_sha256=source_hash,
            key=key,
            origin=asset.origin,
            version=asset.version,
        ),
    )
    spec.validate()
    if len(canonical(spec.metadata())) > 30000:
        raise ValueError("column metadata exceeds dataset limits")
    return spec


def verify_dataset_contract(record: dict, asset: Asset) -> Spec:
    """Rebuild a transferred dataset descriptor using the same rules as local import."""
    try:
        if (
            set(record) != {"asset", "tensor"}
            or digest(record) != asset.sha256
            or record["asset"] != asset.model_dump(exclude={"sha256"})
        ):
            raise ValueError("dataset identity or checksum mismatch")
        item = record["tensor"]
        attrs = item["attrs"]
        layout = Layout.model_validate(
            {k: attrs[k] if k in attrs else item[k] for k in Layout.model_fields}
        )
        spec = _contract(asset, item["shape"], layout, attrs["source_sha256"], attrs["key"])
        if canonical(item) != canonical(
            dict(spec.metadata(), **{k: item[k] for k in ("stats", "ref", "bytes")})
        ):
            raise ValueError("dataset data and physical contract disagree")
        return spec
    except (TypeError, KeyError, AttributeError) as exc:
        raise ValueError("malformed dataset descriptor") from exc


def _descriptor(root, asset):
    folder = local(Path(root), "datasets")
    path = local(folder, asset.sha256 + ".json")
    if not path.is_file() or path.stat().st_size > 32768:
        raise ValueError("missing or oversized dataset manifest")
    record = read(path)
    spec = verify_dataset_contract(record, asset)
    return folder, record["tensor"], spec


def _check_partitions(project, root, extra=None):
    """One source member cannot simultaneously be held out and used for fitting."""
    from ..tensors import PREFIX

    seen = {}

    def include(asset_id, spec):
        attrs = spec.attrs
        key = attrs["source_sha256"], attrs["key"]
        partition = attrs["partition"]
        entry = seen.setdefault(key, {"parts": {}, "roles": {}})
        parts, roles = entry["parts"], entry["roles"]
        if partition in ("train", "test"):
            other = "test" if partition == "train" else "train"
            if other in parts:
                raise ValueError(
                    f"{asset_id} and {parts[other]} reuse one source for train and test"
                )
            parts[partition] = asset_id
        for role, previous in roles.items():
            if spec.role != role and {"train_label", "test_label"}.intersection((spec.role, role)):
                raise ValueError(
                    f"{asset_id} and {previous} assign conflicting roles to one label source"
                )
        roles[spec.role] = asset_id

    for asset in project.datasets:
        if not asset.origin.startswith(PREFIX):
            include(asset.id, _descriptor(root, asset)[2])
    if extra:
        include(*extra)


def _numeric(raw, key):
    if key is not None:
        if not isinstance(key, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}", key):
            raise ValueError("select one named NPZ array")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            files = archive.infolist()
            if len(files) > 128 or len(files) != len(set(archive.namelist())):
                raise ValueError("too many or duplicate NPZ entries")
            if any(
                not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}\.npy", x.filename)
                or x.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                or x.flag_bits & 1
                for x in files
            ):
                raise ValueError("expected plain NPY members")
            if (
                sum(x.file_size for x in files) > MAX_BYTES
                or key + ".npy" not in archive.namelist()
            ):
                raise ValueError("oversized NPZ or unknown key")
            raw = archive.read(key + ".npy")
    buf = io.BytesIO(raw)
    fmt = np.lib.format
    version = fmt.read_magic(buf)
    if version not in {(1, 0), (2, 0)}:
        raise ValueError("unsupported NPY version")
    header = fmt.read_array_header_1_0 if version == (1, 0) else fmt.read_array_header_2_0
    shape, _, dtype = header(buf)
    count = math.prod(shape)
    if (
        len(shape) not in (1, 2)
        or min(shape) <= 0
        or (len(shape) == 2 and shape[1] > MAX_COLUMNS)
        or dtype.kind not in "fiu"
        or dtype.itemsize > 8
        or count * 8 > MAX_BYTES
        or buf.tell() + count * dtype.itemsize != len(raw)
    ):
        raise ValueError("expected a bounded, real numeric vector or matrix")
    buf.seek(0)
    a = np.load(buf, allow_pickle=False)
    if not np.isfinite(a).all() or (
        dtype.kind in "iu" and (int(a.min()) < -(2**53) or int(a.max()) > 2**53)
    ):
        raise ValueError("non-finite or inexact float64 conversion")
    return np.ascontiguousarray(a.reshape(shape[0], -1), dtype=np.float64)


def import_dataset(
    project: Project,
    root: Path,
    path: Path,
    *,
    asset_id: str,
    origin: str,
    role: str,
    version: str = "1",
    key: str | None = None,
    cohort: str = "main",
    partition: str | None = None,
    columns: list[str] | None = None,
    fs: float | None = None,
    fc: float | None = None,
    quantity: dict[str, str | float | int | bool] | None = None,
    t0: float = 0.0,
    frame: str = "local",
    time_reference: str = "project_start",
) -> Asset:
    """Attach one authorized, dimensionless array to a project and return its asset.

    Pass workspace.directory(project.id) as root. A row is an indexed sample unless
    fs (rows per second) is given. Pre-split features must declare train or test.
    fc binds a carrier in Hz. quantity binds per-array conventions such as tap
    spacing or gain reference. Never put samples, labels or paths in metadata.
    Use a descriptive source identifier in origin, never a private file path.
    """
    port = next((port for port in READERS.values() if port.role == role), None)
    if not port:
        raise ValueError("unsupported dataset information role")
    _source(origin)
    if len(project.datasets) >= 256 or any(
        a.id == asset_id for a in (*project.datasets, *project.models)
    ):
        raise ValueError("project dataset limit or duplicate ID")
    required = PARTITIONS.get(role)
    path = Path(path)
    if path.suffix.lower() != (".npz" if key is not None else ".npy") or not path.is_file():
        raise ValueError("expected NPY or NPZ with an explicit key")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("dataset exceeds local 32 MiB import limit")
    try:
        values = _numeric(raw, key)
    except (zipfile.BadZipFile, EOFError, OSError) as exc:
        raise ValueError("invalid numeric archive") from exc
    layout = Layout(
        cohort=cohort,
        partition=(required or "full") if partition is None else partition,
        columns=columns
        if columns is not None
        else [f"{port.axes[1]}_{i}" for i in range(values.shape[1])],
        fs=fs,
        fc=fc,
        quantity={} if quantity is None else quantity,
        t0=t0,
        frame=frame,
        time_reference=time_reference,
    )
    info = dict(id=asset_id, name=asset_id, origin=origin, version=version, role=role)
    asset = Asset(**info, sha256=hashlib.sha256(raw).hexdigest())
    spec = _contract(asset, values.shape, layout, asset.sha256, key)
    _check_partitions(project, root, (asset_id, spec))
    folder = local(Path(root), "datasets")
    folder.mkdir(parents=True, exist_ok=True)
    item = save_array(folder, values, spec)
    manifest = dict(asset=info, tensor=item)
    asset = asset.model_copy(update={"sha256": digest(manifest)})
    store(local(folder, asset.sha256 + ".json"), manifest)
    project.datasets.append(asset)
    return asset


def _reader(name, port, project, root):
    output = "features" if port == FEATURES else "labels"

    def resolve(p):
        if project is None or root is None:
            raise ValueError("requires a local workspace with an imported dataset")
        asset = next((a for a in project.datasets if a.id == p.asset), None)
        if asset is None or asset.role != port.role:
            raise ValueError(f"requires a registered {port.role} asset")
        asset = Asset.model_validate(asset.model_dump())
        folder, item, spec = _descriptor(root, asset)
        return folder, item, asset, spec

    def infer(p, inputs):
        folder, item, asset, spec = resolve(p)
        path = array_path(folder, item["ref"])
        if (
            not path.is_file()
            or path.stat().st_size != item["bytes"]
            or checksum(path) != item["ref"][7:]
        ):
            raise ValueError("dataset tensor checksum mismatch")
        return {output: replace(spec, attrs=spec.attrs | dict(asset=asset.id, sha256=asset.sha256))}

    def compute(p, inputs, ctx):
        folder, item, asset, _ = resolve(p)
        if asset.sha256 != ctx.outputs[output].attrs["sha256"]:
            raise ValueError("dataset changed after validation")
        return {output: read_array(folder, item)}

    return Definition(
        "dataset." + name,
        name.replace("_", " ").title(),
        "Dataset",
        DatasetRef,
        {},
        {output: port},
        infer,
        compute,
        purpose="source",
        implementation="builtin",
        assumptions=("Local dimensionless numeric array with declared information role.",),
    )


def readers(project, root):
    if project is not None and root is not None:
        _check_partitions(project, root)
    return [_reader(name, port, project, root) for name, port in READERS.items()]
