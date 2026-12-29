"""Connecting AI assistants to the platform's MCP server with one click.

The platform runs on the user's own machine, so it can register its MCP server
with the assistants installed there:

- Claude Desktop reads a JSON settings file. We add one entry to it, keep every
  other setting, and save a copy of the file before the first change.
- Claude Code has a command for it: `claude mcp add`.

Nothing is registered unless the user asks. Connecting an assistant is the act
that allows map data to reach that assistant's provider.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SERVER_NAME = "value-stream-maps"

Runner = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


class AssistantError(Exception):
    """A problem to show to the user in plain words."""


def mcp_available() -> bool:
    return importlib.util.find_spec("mcp") is not None


def server_entry(database_url: str, *, allow_edits: bool, actor: str) -> dict[str, Any]:
    """How an assistant starts the MCP server: this installation's own Python."""
    env = {"VSM_DATABASE_URL": database_url, "VSM_MCP_ACTOR": actor,
           "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    if allow_edits:
        env["VSM_MCP_ALLOW_EDITS"] = "1"
    return {"command": sys.executable, "args": ["-m", "vsm.mcp_server.main"], "env": env}


@dataclass
class Status:
    id: str
    name: str
    installed: bool
    connected: bool
    can_edit: bool | None  # None when the assistant does not tell us
    detail: str
    after_connecting: str


def _default_desktop_config() -> Path:
    override = os.environ.get("VSM_CLAUDE_DESKTOP_CONFIG")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "Claude" / "claude_desktop_config.json"


class ClaudeDesktop:
    id = "claude-desktop"
    name = "Claude Desktop"

    def __init__(self, config: Path | None = None) -> None:
        self.config = config or _default_desktop_config()

    def _read(self) -> dict[str, Any]:
        if not self.config.exists():
            return {}
        try:
            data = json.loads(self.config.read_text(encoding="utf-8") or "{}")
        except ValueError:
            raise AssistantError(
                f"Claude Desktop's settings file could not be read as JSON, so it was left "
                f"untouched: {self.config}") from None
        if not isinstance(data, dict):
            raise AssistantError(f"Claude Desktop's settings file has an unexpected shape: "
                                 f"{self.config}")
        return data

    def _write(self, data: dict[str, Any]) -> None:
        backup = self.config.with_suffix(".json.before-value-stream-maps")
        if self.config.exists() and not backup.exists():
            shutil.copy2(self.config, backup)
        self.config.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def status(self) -> Status:
        installed = self.config.parent.is_dir()
        entry = None
        detail = str(self.config)
        if installed:
            try:
                entry = (self._read().get("mcpServers") or {}).get(SERVER_NAME)
            except AssistantError as exc:
                detail = str(exc)
        else:
            detail = "Claude Desktop was not found on this computer."
        return Status(
            self.id, self.name, installed, entry is not None,
            None if entry is None else (entry.get("env") or {}).get("VSM_MCP_ALLOW_EDITS") == "1",
            detail, "Quit Claude Desktop completely and open it again.")

    def connect(self, entry: dict[str, Any]) -> None:
        if not self.config.parent.is_dir():
            raise AssistantError("Claude Desktop was not found on this computer.")
        data = self._read()
        servers = data.get("mcpServers")
        if not isinstance(servers, dict):
            servers = {}
        servers[SERVER_NAME] = entry
        data["mcpServers"] = servers
        self._write(data)

    def disconnect(self) -> None:
        data = self._read()
        servers = data.get("mcpServers")
        if isinstance(servers, dict) and SERVER_NAME in servers:
            del servers[SERVER_NAME]
            self._write(data)


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    # Read the output as UTF-8 whatever the console code page is, and never fail on it.
    # Run from the home folder, so a project's own .mcp.json does not count as connected.
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60, stdin=subprocess.DEVNULL,
                          cwd=Path.home())


class ClaudeCode:
    id = "claude-code"
    name = "Claude Code"

    def __init__(self, executable: str | None = None, runner: Runner = _run) -> None:
        self.executable = (executable or os.environ.get("VSM_CLAUDE_COMMAND")
                           or shutil.which("claude"))
        if self.executable and not (shutil.which(self.executable)
                                    or Path(self.executable).exists()):
            self.executable = None
        self.runner = runner

    def _claude(self, *args: str) -> subprocess.CompletedProcess[str]:
        if not self.executable:
            raise AssistantError("Claude Code was not found on this computer.")
        try:
            return self.runner([self.executable, "mcp", *args])
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AssistantError(f"Claude Code did not answer: {exc}") from None

    def status(self) -> Status:
        after = "Start a new Claude Code session; type /mcp to check it is connected."
        if not self.executable:
            return Status(self.id, self.name, False, False, None,
                          "Claude Code was not found on this computer.", after)
        try:
            result = self._claude("get", SERVER_NAME)
        except AssistantError as exc:
            return Status(self.id, self.name, True, False, None, str(exc), after)
        connected = result.returncode == 0
        text = (result.stdout or "") + (result.stderr or "")
        return Status(self.id, self.name, True, connected,
                      ("VSM_MCP_ALLOW_EDITS" in text) if connected else None,
                      self.executable, after)

    def connect(self, entry: dict[str, Any]) -> None:
        self._claude("remove", "--scope", "user", SERVER_NAME)  # replace an older entry
        env = [flag for key, value in entry["env"].items() for flag in ("--env", f"{key}={value}")]
        # The name comes first: --env takes several values and would swallow it otherwise.
        result = self._claude("add", SERVER_NAME, "--scope", "user", *env, "--",
                              entry["command"], *entry["args"])
        if result.returncode != 0:
            raise AssistantError("Claude Code refused the connection: "
                                 + (result.stderr or result.stdout or "").strip()[:300])

    def disconnect(self) -> None:
        self._claude("remove", "--scope", "user", SERVER_NAME)


def clients() -> dict[str, ClaudeDesktop | ClaudeCode]:
    return {c.id: c for c in (ClaudeDesktop(), ClaudeCode())}
