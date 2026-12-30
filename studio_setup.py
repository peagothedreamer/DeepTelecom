"""Register the bundled MCP adapter on explicit desktop request. Never handle model keys."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

NAME = "deeptelecom"
ROOT = Path(__file__).resolve().parent
CLIENTS = {"codex", "cursor", "claude"}


def connection(root=ROOT):
    return {
        "command": str(root / "runtime/python.exe"),
        "args": ["-B", "-s", "-X", "utf8", str(root / "studio_stdio.py")],
    }


def codex_text(config):
    command = json.dumps(config["command"], ensure_ascii=False)
    args = json.dumps(config["args"], ensure_ascii=False)
    return (
        f"[mcp_servers.{NAME}]\ncommand = {command}\nargs = {args}\n"
        "startup_timeout_sec = 180\ntool_timeout_sec = 600\n"
    )


def _unique(pairs):
    keys = dict(pairs)
    if len(keys) != len(pairs):
        raise ValueError("Duplicate JSON settings. Merge the MCP entry manually.")
    return keys


def _merge(client, original, config):
    if client == "codex":
        obj = tomllib.loads(original)
        existing = obj.get("mcp_servers", {}).get(NAME)
        if existing is None:
            text = original + ("\n\n" if original else "") + codex_text(config)
            assert tomllib.loads(text)["mcp_servers"][NAME]["command"] == config["command"]
            return text
        if all(existing.get(key) == value for key, value in config.items()):
            return original
        if _managed(existing):
            # Upgrade the two path fields only. Keep user limits, tool policies and comments.
            rows = original.splitlines(keepends=True)
            active = False
            for index, row in enumerate(rows):
                if row.lstrip().startswith("["):
                    active = row.strip() == f"[mcp_servers.{NAME}]"
                key = row.partition("=")[0].strip()
                if active and key in config:
                    # A hash inside a quoted path is data. Preserve only actual TOML comments.
                    for boundary in [i for i, char in enumerate(row) if char == "#"] + [len(row)]:
                        part = row[:boundary].rstrip()
                        try:
                            value = tomllib.loads(part)
                        except tomllib.TOMLDecodeError:
                            continue
                        if value != {key: existing[key]}:
                            raise ValueError("Ambiguous MCP configuration")
                        rows[index] = (
                            row.partition("=")[0]
                            + "= "
                            + json.dumps(config[key], ensure_ascii=False)
                            + row[len(part) :]
                        )
                        break
            revised = "".join(rows)
            existing.update(config)
            if tomllib.loads(revised) == obj:
                return revised
    elif client == "cursor":
        obj = json.loads(original, object_pairs_hook=_unique) if original else {}
        servers = obj.setdefault("mcpServers", {})
        existing = servers.get(NAME)
        if existing == config:
            return original
        if NAME not in servers or (set(existing) == set(config) and _managed(existing)):
            servers[NAME] = config
            return json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    raise ValueError("A different deeptelecom entry exists. Merge the displayed settings manually.")


def _managed(config):
    if not isinstance(config, dict) or not isinstance(config.get("command"), str):
        return False
    root = Path(config["command"]).parent.parent
    if not root.is_absolute() or Path(config["command"]) != root / "runtime/python.exe":
        return False
    return config.get("args") in (
        connection(root)["args"],
        ["-B", "-s", str(root / "studio_codex.py"), "mcp"],
    )


def update(client, path, config):
    """Parse and check first. An invalid or concurrently changed file stays untouched."""
    if path.resolve() != path or (path.exists() and path.stat().st_nlink != 1):
        raise ValueError("Linked settings must be configured manually.")
    before = path.read_bytes() if path.exists() else None
    original = (before or b"").decode("utf-8-sig")
    text = _merge(client, original, config)
    if text == original:
        return "unchanged"
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as new:
        new.write(text.encode("utf8"))
    temp = Path(new.name)
    try:
        if (path.read_bytes() if path.exists() else None) != before:
            raise ValueError("Settings changed while registering. Try again.")
        if before is None:
            # On Windows rename refuses an existing target.
            temp.rename(path)
        else:
            temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return "registered"


def register(client):
    config = connection()
    if not Path(config["command"]).is_file() or not Path(config["args"][-1]).is_file():
        raise FileNotFoundError("Missing local MCP runtime")
    if client == "cursor":
        return update(client, Path.home() / ".cursor/mcp.json", config)
    if client == "codex":
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").absolute()
        return update(client, home / "config.toml", config)
    if client != "claude":
        raise ValueError("Unsupported client")
    cli = shutil.which("claude.exe") or shutil.which("claude.cmd")
    if not cli:
        return "missing"
    args = [cli, "mcp", "add", "--scope", "user", "--transport", "stdio", NAME, "--"]
    args += [config["command"], *config["args"]]
    if cli.lower().endswith(".cmd") and any(c in "".join(args) for c in '\r\n"%&!^<>|'):
        return "manual"
    status = subprocess.run(
        args,
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=25,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return "registered" if status.returncode == 0 else "manual"


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CLIENTS | {"show"}:
        raise SystemExit("Usage: studio_setup.py show|codex|cursor|claude")
    if sys.argv[1] == "show":
        print(json.dumps({"mcpServers": {NAME: connection()}}, ensure_ascii=False, indent=2))
    else:
        try:
            print(register(sys.argv[1]))
        except (
            OSError,
            ValueError,
            TypeError,
            AttributeError,
            KeyError,
            IndexError,
            subprocess.SubprocessError,
        ):
            print("manual")
