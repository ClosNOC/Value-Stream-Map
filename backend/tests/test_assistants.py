"""One-click connection of AI assistants."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from vsm.integration.assistants import (
    SERVER_NAME,
    AssistantError,
    ClaudeCode,
    ClaudeDesktop,
    server_entry,
)

ENTRY = server_entry("sqlite:///C:/data/maps.db", allow_edits=False,
                     actor="ai:claude-desktop")


def test_AC_C14_the_server_entry_uses_this_installations_own_python():
    assert ENTRY["command"] == sys.executable
    assert ENTRY["args"] == ["-m", "vsm.mcp_server.main"]
    assert "VSM_MCP_ALLOW_EDITS" not in ENTRY["env"]
    editing = server_entry("x", allow_edits=True, actor="ai:test")
    assert editing["env"]["VSM_MCP_ALLOW_EDITS"] == "1"


def test_AC_C14_claude_desktop_is_connected_without_losing_other_settings(tmp_path):
    config = tmp_path / "Claude" / "claude_desktop_config.json"
    config.parent.mkdir()
    config.write_text(json.dumps({"theme": "dark", "mcpServers": {"other": {"command": "x"}}}))
    desktop = ClaudeDesktop(config)
    assert desktop.status().installed and not desktop.status().connected

    desktop.connect(ENTRY)
    saved = json.loads(config.read_text())
    assert saved["theme"] == "dark" and saved["mcpServers"]["other"] == {"command": "x"}
    assert saved["mcpServers"][SERVER_NAME] == ENTRY
    status = desktop.status()
    assert status.connected and status.can_edit is False
    backup = config.with_suffix(".json.before-value-stream-maps")
    assert json.loads(backup.read_text())["mcpServers"] == {"other": {"command": "x"}}

    desktop.connect(server_entry("x", allow_edits=True, actor="a"))
    assert desktop.status().can_edit is True
    desktop.disconnect()
    after = json.loads(config.read_text())
    assert SERVER_NAME not in after["mcpServers"] and after["mcpServers"]["other"]
    assert not desktop.status().connected


def test_AC_C14_claude_desktop_creates_the_file_when_the_app_has_none(tmp_path):
    (tmp_path / "Claude").mkdir()
    desktop = ClaudeDesktop(tmp_path / "Claude" / "claude_desktop_config.json")
    desktop.connect(ENTRY)
    assert desktop.status().connected


def test_AC_C14_a_damaged_settings_file_is_left_untouched(tmp_path):
    config = tmp_path / "Claude" / "claude_desktop_config.json"
    config.parent.mkdir()
    config.write_text("{ not json")
    with pytest.raises(AssistantError, match="left untouched"):
        ClaudeDesktop(config).connect(ENTRY)
    assert config.read_text() == "{ not json"


def test_AC_C14_claude_desktop_not_installed_is_reported_not_created(tmp_path):
    desktop = ClaudeDesktop(tmp_path / "Claude" / "claude_desktop_config.json")
    assert not desktop.status().installed
    with pytest.raises(AssistantError, match="not found"):
        desktop.connect(ENTRY)
    assert not (tmp_path / "Claude").exists()


def test_AC_C14_claude_code_is_connected_through_its_own_command():
    calls: list[list[str]] = []
    registered = {"on": False}

    def fake(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        verb = command[2]
        if verb == "add":
            registered["on"] = True
        if verb == "remove":
            registered["on"] = False
        if verb == "get":
            return subprocess.CompletedProcess(command, 0 if registered["on"] else 1,
                                               "VSM_MCP_ALLOW_EDITS=1" if registered["on"] else "", "")
        return subprocess.CompletedProcess(command, 0, "", "")

    code = ClaudeCode(executable=sys.executable, runner=fake)
    assert code.status().installed and not code.status().connected
    code.connect(server_entry("db-url", allow_edits=True, actor="ai:claude-code"))
    add = next(c for c in calls if c[2] == "add")
    # name first, user scope, each variable as its own --env, then the command after "--"
    assert add[3:6] == [SERVER_NAME, "--scope", "user"]
    assert "VSM_DATABASE_URL=db-url" in add and "VSM_MCP_ALLOW_EDITS=1" in add
    assert add[add.index("--") + 1:] == [sys.executable, "-m", "vsm.mcp_server.main"]
    assert code.status().connected and code.status().can_edit is True
    code.disconnect()
    assert not code.status().connected


def test_AC_C14_claude_code_not_installed_is_reported():
    code = ClaudeCode(executable="definitely-not-a-real-command-xyz")
    assert not code.status().installed
    with pytest.raises(AssistantError, match="not found"):
        code.connect(ENTRY)


def test_AC_C14_the_api_lists_assistants_and_connects_one(client, tmp_path, monkeypatch):
    config = tmp_path / "Claude" / "claude_desktop_config.json"
    config.parent.mkdir()
    monkeypatch.setenv("VSM_CLAUDE_DESKTOP_CONFIG", str(config))
    monkeypatch.setenv("VSM_CLAUDE_COMMAND", "definitely-not-a-real-command-xyz")

    listed = client.get("/api/assistants").json()
    assert listed["available"] is True
    by_id = {c["id"]: c for c in listed["clients"]}
    assert by_id["claude-desktop"]["installed"] and not by_id["claude-desktop"]["connected"]
    assert not by_id["claude-code"]["installed"]
    assert SERVER_NAME in listed["manual"]["mcpServers"]

    r = client.post("/api/assistants/claude-desktop/connect", json={"allow_edits": True})
    assert r.status_code == 200 and r.json()["connected"] and r.json()["can_edit"]
    entry = json.loads(config.read_text())["mcpServers"][SERVER_NAME]
    assert entry["env"]["VSM_MCP_ACTOR"] == "ai:claude-desktop"
    assert "maps.db" in entry["env"]["VSM_DATABASE_URL"]  # the same database the app uses
    audit = client.get("/api/audit").json()[0]
    assert audit["operation"] == "connect_assistant" and audit["detail"] == {"allow_edits": True}

    assert client.post("/api/assistants/claude-code/connect", json={}).status_code == 422
    assert client.post("/api/assistants/nope/connect", json={}).status_code == 404
    off = client.post("/api/assistants/claude-desktop/disconnect")
    assert off.status_code == 200 and not off.json()["connected"]


def test_AC_C14_the_connected_command_really_starts_the_server(store):
    """The exact command written into an assistant's settings answers an MCP client."""
    import asyncio
    import os

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    entry = server_entry(store.engine.url.render_as_string(hide_password=False),
                         allow_edits=False, actor="ai:test")
    params = StdioServerParameters(command=entry["command"], args=entry["args"],
                                   env={**os.environ, **entry["env"]})

    async def talk():
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            return {t.name for t in (await session.list_tools()).tools}

    assert "get_company_overview" in asyncio.run(talk())


def test_AC_C14_claude_codes_output_is_read_whatever_its_encoding():
    """Regression: on Windows the command's output is not in the console code page."""
    code = ClaudeCode(executable=sys.executable,
                      runner=lambda c: subprocess.CompletedProcess(c, 1, None, None))
    assert not code.status().connected
    real = ClaudeCode(executable=sys.executable)
    # Run a real process that prints bytes invalid in cp1252; the status check must not fail.
    real.runner = lambda c: __import__("vsm.integration.assistants", fromlist=["_run"])._run(
        [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'ok \\x8f \\xe2\\x9c\\x93'); sys.exit(1)"])
    assert not real.status().connected
