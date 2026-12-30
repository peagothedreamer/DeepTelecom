"""Check a Git index or source archive before distribution. Never print matched values."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
BLOCKED = set(
    ".env .venv node_modules .local outputs build dist .codex .ssh __pycache__ private runs secrets .cache runtime".split()
)
BINARY = set(
    ".pyc .mat .npz .npy .ply .blend .pfx .pem .key .h5 .db .dll .exe .zip .nupkg .log .tar .whl .cjs".split()
)
RULES = {
    "local path": r"(?i)(?:[a-z]:[\\/]+(?:Users|Desktop|Documents and Settings)[\\/]|/(?:Users|home)/[\w.-]+/)",
    "private key": r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
    "credential": r"(?:sk-[a-zA-Z0-9_-]{24,}|gh[pousr]_[a-zA-Z0-9]{34,}|github_pat_[A-Za-z0-9_]{44,}|AKIA[A-Z0-9]{16})",
    "embedded password": r"(?i)https?://[^/\s:@]+:[^/\s@]+@",
    "merge conflict": r"(?m)^(?:<{7} |>{7} )",
}


def source_files(include_new=False):
    if not (ROOT / ".git").exists():
        # A ZIP may be extracted inside an unrelated Git checkout.
        generated = {".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}
        for base, dirs, files in ROOT.walk():
            dirs[:] = [d for d in dirs if d not in generated and not d.endswith(".egg-info")]
            for name in files:
                yield (base / name).relative_to(ROOT).as_posix()
        return
    records = subprocess.check_output(["git", "ls-files", "--stage", "-z"], cwd=ROOT)
    # Working-tree mode includes replacements that have not yet been staged.
    deleted = set()
    if include_new:
        deleted = set(
            subprocess.check_output(["git", "ls-files", "--deleted", "-z"], cwd=ROOT)
            .decode()
            .split("\0")
        )
    for entry in records.decode().split("\0"):
        if not entry:
            continue
        meta, name = entry.split("\t", 1)
        if not meta.startswith(("100644 ", "100755 ")):
            raise ValueError("Unexpected index entry: " + name)
        if name not in deleted:
            yield name
    if include_new:
        others = subprocess.check_output(
            ["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=ROOT
        )
        yield from filter(None, others.decode().split("\0"))


def verify(names):
    problems = []
    for name in sorted(names):
        path = ROOT / name
        if (
            set(name.lower().split("/")) & BLOCKED
            or path.name.startswith(".env")
            or path.suffix.lower() in BINARY
            or path.resolve() != path
            or not path.is_file()
        ):
            problems.append((name, "local or nonregular file"))
            continue
        if path.stat().st_size > 5_000_000:
            problems.append((name, "oversized file"))
        if name in {"docs/studio.png", "docs/experiment.png"}:
            continue
        try:
            text = path.read_text("utf-8-sig")
        except UnicodeDecodeError:
            problems.append((name, "unexpected binary"))
            continue
        for rule, pattern in RULES.items():
            if re.search(pattern, text):
                problems.append((name, rule))
        if name.endswith(".md"):
            for ref in re.findall(r"\]\(([^\s)]+)\)", text):
                if ref.startswith(("https://", "http://", "#", "mailto:")):
                    continue
                target = (path.parent / unquote(ref.split("#", 1)[0])).resolve()
                if not target.is_relative_to(ROOT):
                    problems.append((name, "external file link"))
                    continue
                key = target.relative_to(ROOT).as_posix()
                if key not in names and not any(n.startswith(key + "/") for n in names):
                    problems.append((name, "missing link " + ref))
    if json.loads((ROOT / "studio/backend/material-database.json").read_bytes())["materials"]:
        problems.append(("material-database.json", "external reference table"))
    return problems


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-new", action="store_true")
    options = parser.parse_args()
    names = set(source_files(options.include_new))
    if "LICENSE" not in names or "README.md" not in names:
        raise SystemExit("Missing project notices or README")
    issues = verify(names)
    print(f"{len(names)} files, {len(issues)} findings")
    for path, reason in issues:
        print(path, reason)
    raise SystemExit(bool(issues))
