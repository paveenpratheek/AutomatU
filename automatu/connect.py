"""Claude Code and Antigravity given AutomatU, GitX and NoteX (/agents), so an
agent in either can ask them. What an agent is connected to already stays as it
is, also a GitX or a NoteX of its own.

Claude Code is told through its own command, claude mcp add: it writes its
settings file itself all the time, and a change made beside it could be lost, or
lose something of the user's. Antigravity has only its file, which is copied
once before AutomatU first writes to it.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import servers, settings, versions

GIVEN = ("automatu", "gitx", "notex")


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    get: str                                  # where the user gets it, and signs in
    here: Callable[[], bool]
    file: Callable[[], Path]
    add: Callable[[str, list[str]], None]


def command(name: str) -> list[str]:
    """What an agent runs to reach one of the three. For AutomatU it is the
    command the install line made, which stays when versions come and go."""
    if name == "automatu":
        exe = versions.python(versions.base()).with_name("automatu.exe" if sys.platform == "win32" else "automatu")
        return [str(exe), "mcp"] if exe.is_file() else [sys.executable, "-m", "automatu.cli", "mcp"]
    script = Path(settings.get("gitx")) / "mcp" / "server.js" if name == "gitx" else settings.notex() / "engine" / "mcp.js"
    if not script.is_file():
        raise RuntimeError(f"{'GitX' if name == 'gitx' else 'NoteX'} is not on this PC yet: /setup installs it")
    return [servers.program("node") or "node", str(script)]


# ------------------------------------------------------------------ Claude Code

def _claude_file() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"


def _claude() -> str | None:
    at = Path.home() / ".local" / "bin" / ("claude.exe" if sys.platform == "win32" else "claude")
    return shutil.which("claude") or (str(at) if at.is_file() else None)


def _add_to_claude(name: str, cmd: list[str]) -> None:
    r = subprocess.run([_claude(), "mcp", "add", "--scope", "user", name, "--", *cmd], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=60, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    if r.returncode:
        raise RuntimeError(f"Claude Code did not take {name}: {' '.join((r.stderr or r.stdout).split())[-300:]}")


# ------------------------------------------------------------------ Antigravity

def _antigravity_file() -> Path:
    return Path.home() / ".gemini" / "config" / "mcp_config.json"


def _antigravity() -> bool:
    local = os.environ.get("LOCALAPPDATA")
    return bool(shutil.which("agy") or (local and (Path(local) / "agy" / "bin" / "agy.exe").is_file()) or _antigravity_file().is_file())


def _add_to_antigravity(name: str, cmd: list[str]) -> None:
    f = _antigravity_file()
    now = _read(f)
    now.setdefault("mcpServers", {})[name] = {"command": cmd[0], "args": cmd[1:]}
    f.parent.mkdir(parents=True, exist_ok=True)
    kept = f.with_name(f.name + ".before-automatu")
    if f.exists() and not kept.exists():
        shutil.copy2(f, kept)
    fd, tmp = tempfile.mkstemp(dir=f.parent, prefix="mcp_config.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(json.dumps(now, indent=2, ensure_ascii=False) + "\n")
        os.replace(tmp, f)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# ------------------------------------------------------------------ both

AGENTS = (
    Agent("claude", "Claude Code", "claude.com/claude-code", lambda: _claude() is not None, _claude_file, _add_to_claude),
    Agent("antigravity", "Antigravity", "antigravity.google", _antigravity, _antigravity_file, _add_to_antigravity),
)
BY_ID = {a.id: a for a in AGENTS}


def _read(f: Path) -> dict:
    """An agent's settings; none when it has no file yet. One that cannot be
    read is said and left alone: written over, it would lose what it holds."""
    try:
        text = f.read_text(encoding="utf-8-sig")
        got = json.loads(text) if text.strip() else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise RuntimeError(f"its settings in {f} cannot be read, so they are left as they are: {e}") from None
    if not isinstance(got, dict) or not isinstance(got.get("mcpServers", {}), dict):
        raise RuntimeError(f"its settings in {f} are not as expected, so they are left as they are")
    return got


def has(agent: Agent) -> list[str]:
    """Which of the three an agent is connected to, whoever connected it."""
    there = _read(agent.file()).get("mcpServers") or {}
    return [n for n in GIVEN if n in there]


def gone(agent: Agent) -> str:
    """A program or script an agent is told to run for one of the three that is no longer there, or nothing."""
    there = _read(agent.file()).get("mcpServers") or {}
    for name in GIVEN:
        s = there.get(name)
        if isinstance(s, dict) and isinstance(s.get("command"), str):
            for part in (s["command"], *(s.get("args") or [])[:1]):
                if isinstance(part, str) and Path(part).is_absolute() and not Path(part).exists():
                    return part
    return ""


def connect(agent: Agent) -> list[str]:
    """Gives an agent those of the three it does not have, and says which."""
    todo = [(n, command(n)) for n in GIVEN if n not in has(agent)]      # all known before the first is written
    for name, cmd in todo:
        agent.add(name, cmd)
    if lost := [n for n, _ in todo if n not in has(agent)]:
        raise RuntimeError(f"{agent.name} took it, but does not have {', '.join(lost)}")
    return [n for n, _ in todo]
