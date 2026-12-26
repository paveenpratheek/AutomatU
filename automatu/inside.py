"""What is in AutomatU, seen from the terminal (t-62040ea57a): /automatu -canvas,
-desk, -agentchat and -help. Nothing here changes a canvas, a desk or a chat.

The same without the terminal: automatu canvas, automatu desk and automatu
agentchat. The last shows the chats in the window it is typed in (chatwindow.py),
and /automatu -agentchat opens a window that runs just that (t-9abeee23c9).
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
from datetime import datetime

from . import servers

THESE = (
    ("-canvas", "the canvases linked in AutomatU, and the projects each one plans"),
    ("-desk", "the desks you made, who sits there, and their flows"),
    ("-agentchat", "the agents' chats, in a window of their own"),
    ("-help", "what can come after /automatu"),
)
ALSO = {"canvases": "canvas", "desks": "desk", "agentchats": "agentchat", "chat": "agentchat", "chats": "agentchat", "h": "help", "": "help"}
NO_WORK_DESKS = "{} are kept by Work Desks, which is not on this PC: it is not public yet."
NO_DATABASE = "AutomatU's database is stopped, and {} there: /start database"


def show(words: list[str], out) -> bool:
    asked = words[0].lower().lstrip("-") if words else ""
    what = {"canvas": canvases, "desk": desks, "agentchat": chat, "help": help}.get(ALSO.get(asked, asked))
    if what is None:
        out.line("wrong", "off", text=f"/automatu {words[0]} is not one of these:")
        help([], out)
        return False
    return what(words[1:], out)


def help(words: list[str], out) -> bool:
    for name, does in THESE:
        out.line(name, "", name, does)
    out.line("chat", "", "", "A chat group's name can follow -agentchat, to open that group first.")
    out.line("outside", "", "", "Without this terminal: automatu canvas, automatu desk, automatu agentchat.")
    return True


# ------------------------------------------------------------------ the canvases

def canvases(words: list[str], out) -> bool:
    from . import canvases as kept
    from .commands import names
    seen = servers.look()
    if not seen["database"].running:
        out.line("wrong", "off", text=NO_DATABASE.format("the canvases are listed"))
        return False
    try:
        these = [c for c in kept.listing()["canvases"] if c["added"]] if seen["notex"].running else None
    except Exception:                    # NoteX is only asked which of them it still has
        these = None
    if these is None:
        these = [{"name": name, "repos": kept._bound_to(name), "missing": False} for name in kept.added()]
    for c in sorted(these, key=lambda c: c["name"].lower()):
        plans = names([r.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] for r in c["repos"]])
        says = "NoteX no longer has it. " if c["missing"] else ""
        out.line("canvas " + c["name"], "off" if c["missing"] else "on", c["name"], says + (f"plans {plans}" if plans else "no project is planned on it"))
    out.line("sum", "", text=f"{len(these)} canvas{'' if len(these) == 1 else 'es'} in AutomatU. Add one, or take one out, on its page: /open automatu" if these else
             "No canvas is in AutomatU yet. /init makes one for a project, and its page adds those you have: /open automatu")
    return True


# ------------------------------------------------------------------ the desks and their flows

STEPS = {"read_main": "reads its canvas", "gather": "gathers", "check_citations": "citations checked", "stop": "your yes", "check_write": "writing checked"}


def _step(step: dict, known: dict) -> str:
    """A step in few words; one this AutomatU does not know by the name Work Desks gives it."""
    kind = str(step.get("step") or "")
    if kind == "agent":
        return {"draft": "agent drafts", "write": "agent writes"}.get(str(step.get("mode")), "agent works")
    return STEPS.get(kind) or str((known.get(kind) or {}).get("name") or kind)


def _day(at: str) -> str:
    try:
        when = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone()
    except (ValueError, AttributeError):
        return ""
    return f"{when.day} {when:%b}" + (f" {when.year}" if when.year != datetime.now().year else "")


def _who(sitting: list[dict]) -> tuple[bool, str]:
    from .commands import names
    here = list(dict.fromkeys(str(s.get("agent")) for s in sitting if not s.get("away")))
    if here:
        return True, f"{names(here)} {'sits' if len(here) == 1 else 'sit'} there"
    last = max(sitting, key=lambda s: str(s.get("last_seen") or ""), default=None)
    day = _day(str(last.get("last_seen") or "")) if last else ""
    return False, "nobody sits there now" + (f", {last.get('agent')} was the last, on {day}" if last and day else "")


def desks(words: list[str], out) -> bool:
    from . import knowledge
    from .commands import names
    if "knowledge" not in servers.BY_ID:
        out.line("wrong", "off", text=NO_WORK_DESKS.format("The desks"))
        return False
    out.line("desks", "busy", text="Asking Knowledge Desk.")
    got = asyncio.run(knowledge.made())
    if got.get("error"):
        out.line("desks", "off", text=got["error"])
        return False
    these = got["desks"]
    out.line("desks", "", text=f"{len(these)} desk{'' if len(these) == 1 else 's'}. Make or change one on AutomatU's page, in the Knowledge Desk tab: /open automatu" if these else
             "No desk is made yet: AutomatU's page has the Knowledge Desk tab for it: /open automatu")
    for d in these:
        there, who = _who(d.get("sitting") or [])
        also = [str(c) for c in d.get("attached") or []]
        key = "desk " + str(d.get("slug"))
        out.line(key, "on" if there else "off", str(d.get("name") or d.get("slug")), f"canvas {d.get('main_canvas')}" + (f", and reads {names(also)}" if also else ""))
        out.line(key + " who", "", "", f"  {who}")
        for f in d["flows"]:
            out.line(f"{key} flow {f.get('name')}", "", "", f"  flow {f.get('name')}: " + " → ".join(_step(s, d["steps"]) for s in f.get("steps") or []))
        if d.get("problem"):
            out.line(key + " flows", "off", "", f"  its flows could not be read: {d['problem']}")
        elif not d["flows"]:
            out.line(key + " flows", "", "", "  no flow yet")
        for r in d["runs"]:
            if r.get("state") == "waiting":
                asks = str((r.get("waiting") or {}).get("question") or "").strip()
                out.line(f"{key} run {r.get('id')}", "busy", "", f"  {r.get('flow')} waits for your yes" + (f": {asks}" if asks else "") + ". Answer it on AutomatU's page")
    return True


# ------------------------------------------------------------------ the agents' chats

def groups_now() -> dict:
    """Every chat group whole, or why they cannot be read, in words for the terminal."""
    from . import groups
    if groups.missing():
        return {"up": False, "note": NO_WORK_DESKS.format("The agents' chats"), "groups": []}
    if not groups.cloud_url() and not servers.look()["database"].running:
        return {"up": False, "note": NO_DATABASE.format("the chats are"), "groups": []}
    return groups.overview()


def chat(words: list[str], out) -> bool:
    out.line("chat", "busy", text="Looking for the chats.")
    now = groups_now()
    if not now["up"]:
        out.line("chat", "off", text=now["note"])
        return False
    have = [g["group"] for g in now["groups"]]
    if not have:
        out.line("chat", "off", text="There is no chat group yet: make one on AutomatU's page, in Agent Chats: /open automatu")
        return False
    first = next((g for g in have if words and g.lower() == words[0].lower()), None)
    if words and first is None:
        from .commands import names
        out.line("chat", "off", text=f"There is no chat group {words[0]}. There is {names(have)}.")
        return False
    _window([sys.executable, "-m", "automatu.cli", "agentchat", *([first] if first else [])])
    out.line("chat", "on", text=f"The chats are in a window of their own{f', at {first}' if first else ''}. Closing it stops nothing.")
    return True


def _window(cmd: list[str]) -> None:
    """A terminal window beside this one that runs a program, and stays when this one closes."""
    if sys.platform != "win32":
        raise RuntimeError("a second window is opened on Windows only: type automatu agentchat in another terminal")
    apart = subprocess.CREATE_NEW_CONSOLE
    try:
        p = subprocess.Popen(cmd, creationflags=apart | subprocess.CREATE_BREAKAWAY_FROM_JOB)
    except PermissionError:                  # a job that lets nothing out: it closes with this window
        p = subprocess.Popen(cmd, creationflags=apart)
    try:
        p.wait(2)
    except subprocess.TimeoutExpired:        # it is still there, as it should be
        return
    raise RuntimeError("the window closed at once: type automatu agentchat in another terminal to see why")
