"""AutomatU's workflow put into a project (automatu init), and a small finished
project to look at (automatu init sample).

A project gets the rules for agents in AGENTS.md, GitX's skill, and a canvas of
its own with a plan totem, and is bound to it. Only what is missing is added:
what a project says or holds already stays as it is, and nothing is committed.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from . import servers, settings

STARTER = Path(__file__).resolve().parent / "starter"
MARK = "<!-- automatu: the workflow"
OWNER = "automatu"
SKILL = "gitx-workflow"
SKILLS = (".claude/skills", ".agents/skills")          # Claude Code's folder, and Antigravity's
NOT_NAMES = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.I)     # what Windows calls its own devices
IGNORED = "# GitX: thoughts stay on this PC, the commit links are shared\n.gitx/*\n!.gitx/commits/\n"


@dataclass(frozen=True)
class Step:
    id: str
    said: str                                          # for the question: what it adds
    do: Callable[[], str]                              # does it, and says what came of it


def git(folder: Path, *a: str) -> str:
    r = subprocess.run([servers.program("git") or "git", *a], cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    if r.returncode:
        raise RuntimeError(f"git {a[0]} did not work: {' '.join((r.stderr or r.stdout).split())[-300:]}")
    return r.stdout.strip()


def place(text: str) -> Path:
    """The project's top folder, from what the user typed; the folder they are in when they typed none."""
    at = Path(text.strip().strip('"') or ".").expanduser().resolve()
    if not at.is_dir():
        raise RuntimeError(f"there is no folder {at}")
    try:
        at = Path(git(at, "rev-parse", "--show-toplevel"))
    except RuntimeError:
        pass                                           # not a repository yet
    if at == Path.home() or at == Path(at.anchor):
        raise RuntimeError(f"{at} is not a project's folder: go into the project, or name its folder")
    return at


# ------------------------------------------------------------------ the canvas

def canvases() -> dict[str, dict]:
    """The canvases NoteX has, by name. Raises saying what to do when it has nowhere to keep them yet."""
    if not servers.engine_api("notex", "GET", "/api/state").get("workspace"):
        raise RuntimeError("no folder is chosen for canvases yet: /open canvasx, and choose it there")
    return {f["name"]: f for f in servers.engine_api("notex", "GET", "/api/fabrics").get("fabrics") or []}


def write(script: str) -> None:
    entry = servers.engine_api("notex", "POST", "/api/scripts", {"script": script, "owner": OWNER}).get("entry") or {}
    if entry.get("status") != "written":
        raise RuntimeError(f"NoteX did not write the canvas: {(entry.get('result') or {}).get('message') or entry.get('status')}")


def make_canvas(name: str) -> None:
    """A new, empty canvas that agents may draw on, with its history kept: a box
    the code has moved past is found by when its words last changed. NoteX has
    no call that makes a canvas, so its folder is made as NoteX and CanvasX make
    theirs, and NoteX is asked to take it from there."""
    if not name or name != name.strip(" .") or re.search(r'[\\/:*?"<>|]', name) or NOT_NAMES.match(name):
        raise ValueError(f"a canvas cannot be called {name!r}: Windows gives no folder that name")
    at = Path(servers.engine_api("notex", "GET", "/api/state")["workspace"]) / name
    at.mkdir()                                         # one that is there already is somebody's
    (at / "fabric.json").write_text(json.dumps({"areas": [], "drawings": [], "files": [], "links": [], "totems": []}), encoding="utf-8")
    servers.engine_api("notex", "PUT", f"/api/fabrics/{urllib.parse.quote(name, safe='')}/agent", {"on": True})
    servers.engine_api("notex", "PUT", f"/api/fabrics/{urllib.parse.quote(name, safe='')}/history", {"on": True})


def names_for(folder: Path) -> dict[str, str]:
    name = " ".join(re.sub(r'[\\/:*?"<>|{}]+', " ", folder.name).split()).strip(" .") or "Project"
    return {"name": name, "canvas": name, "plan": f"{name} Build Plan", "works": f"{name}: how it works"}


def filled(file: str, names: dict[str, str]) -> str:
    text = (STARTER / file).read_text(encoding="utf-8")
    for key, value in names.items():
        text = text.replace("{" + key + "}", escape(value, {'"': "&quot;"}) if file.endswith(".xml") else value)
    return text


def _canvas(folder: Path, names: dict[str, str], scripts: list[str]) -> str:
    from .binding import bind
    from .store import migrate
    make_canvas(names["canvas"])
    for script in scripts:
        write(script)
    migrate()
    bind(str(folder), names["canvas"], totem=names["plan"], replace=True)      # only a project deleted and made again is bound already
    return f"{names['canvas']}, with the totem {names['plan']}"


# ------------------------------------------------------------------ what a project lacks

def bound(folder: Path) -> dict | None:
    from .binding import binding_of
    from .store import migrate
    migrate()
    return binding_of(str(folder)) if (folder / ".git").exists() else None


def lacking(folder: Path, scripts: Callable[[dict[str, str]], list[str]] | None = None) -> list[Step]:
    """What automatu init adds to this project, in order; nothing when it has it all."""
    names, now = names_for(folder), bound(folder)
    if now:
        names |= {"canvas": now["canvas"], "plan": now["totem"] or names["plan"]}
    elif names["canvas"] in (have := canvases()):
        names["canvas"] = names["name"] + " Plan"
        if names["canvas"] in have:
            raise RuntimeError(f"there are canvases called {names['name']} and {names['canvas']} already. To use one of them: "
                               f"automatu bind \"{folder}\" \"{names['name']}\" --totem \"the plan's totem\"")
    todo = []
    if not (folder / ".git").exists():
        todo.append(Step("git", "a Git repository", lambda: git(folder, "init", "--quiet") or "made"))
    agents = folder / "AGENTS.md"
    if MARK not in _text(agents):
        todo.append(Step("AGENTS.md", "the rules for agents in AGENTS.md", lambda: _append(agents, filled("agents.md", names), f"# {names['name']}\n\n")))
    named = [f for f in (folder / "CLAUDE.md", folder / "GEMINI.md") if "AGENTS.md" not in _text(f)]     # what each agent reads first
    if named:
        todo.append(Step("CLAUDE.md", f"a line in {' and '.join(f.name for f in named)} that names them", lambda: [_append(f, "@AGENTS.md\n") for f in named][0]))
    where = [folder / s / SKILL for s in SKILLS if not (folder / s / SKILL).exists()]
    if where:
        todo.append(Step("gitx skill", "GitX's skill", lambda: _skill(where)))
    ignore = folder / ".gitignore"
    if ".gitx" not in _text(ignore):
        todo.append(Step(".gitignore", "a rule in .gitignore that keeps the reasons on this PC", lambda: _append(ignore, IGNORED)))
    if not now:
        drawn = scripts(names) if scripts else [filled("canvas.xml", names), filled("works.xml", names)]
        todo.append(Step("canvas", f"a canvas called {names['canvas']}", lambda: _canvas(folder, names, drawn)))
    return todo


def _text(f: Path) -> str:
    return f.read_text(encoding="utf-8-sig", errors="replace") if f.is_file() else ""


def _append(f: Path, text: str, new: str = "") -> str:
    """Text put at the end of a file, in the file's own line ends; a file that is not there begins with new."""
    had = f.read_bytes() if f.is_file() else b""
    end = "\r\n" if b"\r\n" in had else "\n"
    gap = "" if not had else "\n" if had.endswith(b"\n") else "\n\n"
    with f.open("ab") as out:
        out.write(((gap or new) + text).replace("\n", end).encode("utf-8"))
    return "added to it" if had else "made"


def _skill(where: list[Path]) -> str:
    source = Path(settings.get("gitx")) / "skills" / SKILL
    if not source.is_dir():
        raise RuntimeError("GitX is not on this PC yet: /setup installs it")
    for at in where:
        at.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, at)
    return "for Claude Code and Antigravity"
