"""Whether each part of AutomatU works, not only whether it is there (automatu
doctor). It asks each one to do a little of what it is for, starts nothing and
changes nothing; what is stopped is said as stopped, not as broken.
"""
from __future__ import annotations

import asyncio
import json
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path

from . import commands, connect, servers, setup

Found = tuple[str, bool | None, str]          # what, whether it works - None when it is not in use - and what is said


def _asked(name: str, ask: Callable[[], str]) -> Found:
    try:
        return name, True, ask()
    except Exception as e:                    # whatever is wrong with one part, the others are still looked at
        return name, False, " ".join(str(e).split())[:300] or type(e).__name__


def _database() -> str:
    from .store import db
    version = db().execute("SHOW server_version").fetchone()[0]
    return f"Postgres {version.split()[0]} answers, and is AutomatU's"


def _model() -> str:
    from .embed import embed_model, embed_texts
    return f"{embed_model()} turned a sentence into {len(embed_texts(['does the search model work'])[0])} numbers"


def _gitx() -> str:
    with urllib.request.urlopen(servers.url("gitx") + "/health", timeout=10) as r:
        said = json.load(r)
    if said.get("service") != "gitx-broker":
        raise RuntimeError(f"what answers on port {servers.port('gitx')} is not GitX")
    return f"it watches the project {said['activeRepoName']}"


def _notex() -> str:
    from .project import canvases
    n = len(canvases())
    return f"it sees {n} canvas{'' if n == 1 else 'es'}"


def _ragx() -> str:
    docs = len(servers.engine_api("ragx", "GET", "/api/docs").get("docs") or [])
    return f"it has read {docs} document{'' if docs == 1 else 's'}"


def _knowledge() -> str:
    from .knowledge import overview
    said = asyncio.run(overview())
    if not said["up"]:
        raise RuntimeError(said["note"])
    n = len(said["canvases"])
    return f"it answers from {n} canvas{'' if n == 1 else 'es'}"


def _resume() -> str:
    with urllib.request.urlopen(servers.url("resume") + "/.well-known/agent-card.json", timeout=10) as r:
        return f"{json.load(r)['name']} answers"


def _tools(name: str) -> str:
    """The MCP server an agent would start, started, asked for its tools and closed."""
    from .repotools import offered
    cmd = connect.command(name)
    return f"it offers agents {len(offered(cmd[0], cmd[1:], {}, str(Path.home())))} tools"


def _agent(a: connect.Agent) -> Found:
    if not a.here():
        return a.name, None, f"not on this PC: {a.get}"
    try:
        has = connect.has(a)
        gone = connect.gone(a)
    except RuntimeError as e:
        return a.name, False, str(e)
    if not has:
        return a.name, None, f"not connected: /agents {a.id}"
    if lacks := [n for n in connect.GIVEN if n not in has]:
        return a.name, False, f"does not have {commands.names(lacks)}: /agents {a.id}"
    if gone:
        return a.name, False, f"is told to run {gone}, which is not there: connect it again"
    return a.name, True, "has automatu, gitx and notex"


def _projects(notex: bool) -> Iterator[Found]:
    from .binding import all_bindings
    have = None
    for b in all_bindings():
        name = b["repo"].rsplit("/", 1)[-1]
        if not Path(b["repo"]).is_dir():
            yield name, False, f"its folder {b['repo']} is gone"
            continue
        if notex and have is None:
            from .project import canvases
            have = canvases()
        if have is not None and b["canvas"] not in have:
            yield name, False, f"its canvas {b['canvas']} is gone"
        elif have is not None and not (have[b["canvas"]].get("history") or {}).get("on"):
            yield name, False, f"NoteX keeps no history of its canvas {b['canvas']}, so boxes the code has moved past are not found: switch Keep history on for it on NoteX's page"
        else:
            yield name, True, f"planned on the canvas {b['canvas']}"


def checks() -> Iterator[Found]:
    """Each part looked at in turn, so each can be said as it is known."""
    lacking = set()
    for p in setup.parts():
        here, said = p.look()
        if not here:
            lacking.add(p.id)
            yield p.id, False, f"{said or 'not on this PC'}: /setup"
    seen = servers.look()
    asks = {"database": _database, "ollama": _model, "gitx": _gitx, "notex": _notex, "ragx": _ragx, "knowledge": _knowledge, "resume": _resume}
    for s in servers.SERVERS:
        if not seen[s.id].running:
            if s.id not in lacking:            # it is said already, and starting it is not what helps
                yield s.id, None, f"stopped: /start {s.id}"
        else:
            yield _asked(s.id, asks[s.id]) if s.id in asks else (s.id, True, f"answers on port {servers.port(s.id)}")
    for name in connect.GIVEN:
        yield _asked(f"{name} mcp", lambda: _tools(name))
    for a in connect.AGENTS:
        yield _agent(a)
    if seen["database"].running:
        try:
            yield from _projects(seen["notex"].running)
        except Exception as e:
            yield "projects", False, " ".join(str(e).split())[:300]
