import json
import tomllib

import pytest


@pytest.mark.parametrize("client", ["codex", "cursor"])
def test_client_registration_preserves_existing_config(tmp_path, client):
    import studio_setup as setup

    target = tmp_path / "settings"
    target.write_text("# user\nkeep = 1\n" if client == "codex" else '{"keep": 1}', "utf8")
    for name in ("initial", "升级 02"):
        info = setup.connection(tmp_path / name)
        assert setup.update(client, target, info) == "registered"
        assert setup.update(client, target, info) == "unchanged"
        original = target.read_text("utf8")
        settings = tomllib.loads(original) if client == "codex" else json.loads(original)
        entry = settings["mcp_servers" if client == "codex" else "mcpServers"]["deeptelecom"]
        assert settings["keep"] == 1 and entry["args"] == info["args"]
        if client == "codex":
            assert original.startswith("# user")
            assert entry["startup_timeout_sec"] == 180 and entry["tool_timeout_sec"] == 600
    target.write_text(original.replace("studio_stdio.py", "someone_else.py"), "utf8")
    before = target.read_bytes()
    with pytest.raises(ValueError, match="different deeptelecom"):
        setup.update(client, target, setup.connection(tmp_path / "other"))
    assert before == target.read_bytes()
