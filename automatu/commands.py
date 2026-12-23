"""The commands of AutomatU's terminal, the same ones typed as automatu start or
automatu stop ragx (t-5699bcc7de). Each says what it does line by line to an
Out: the terminal draws the lines over as they change, the command line prints
them. A command that would stop something others use, or something that was not
started from here, asks first (t-7af844deb5).
"""
from __future__ import annotations

import subprocess
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import psycopg

from . import servers
from .servers import BY_ID, SERVERS, Seen

IDS = [s.id for s in SERVERS]
FAILS = (RuntimeError, OSError, ValueError, subprocess.SubprocessError, psycopg.Error)


class Out(Protocol):
    def line(self, key: str, mark: str = "", name: str = "", text: str = "") -> None:
        """Writes a line, or the one with this key over. mark is on, off, busy or nothing."""

    def ask(self, question: str) -> bool: ...

    def moving(self, id: str, how: str) -> None:
        """A server is starting or stopping, or, with nothing, is done with it."""


@dataclass(frozen=True)
class Command:
    name: str
    does: str
    run: Callable[[list[str], Out], bool] | None = None    # None: the terminal's own
    servers: bool = False                                  # whether it is told which server


def names(ids: list[str]) -> str:
    return ids[0] if len(ids) == 1 else ", ".join(ids[:-1]) + " and " + ids[-1] if ids else ""


# ------------------------------------------------------------------ which servers

def _named(words: list[str], out: Out) -> list[str] | None:
    """The servers named, every one for all or for none named; None after
    saying that one of them is not a server."""
    if not words or "all" in words:
        return list(IDS)
    if wrong := [w for w in words if w not in BY_ID]:
        out.line("wrong", "off", text=f"There is no server called {wrong[0]}. They are {names(IDS)}.")
        return None
    return [i for i in IDS if i in words]


def _under(id: str, seen: dict[str, Seen]) -> list[str]:
    """The running servers that go when this one does. NoteX and RAGX started
    by something else go on without CanvasX Studio."""
    return [s.id for s in SERVERS if s.needs == id and seen[s.id].running and (id != "studio" or seen[s.id].by_studio)]


# ------------------------------------------------------------------ start, stop, restart

def _one(id: str, how: str, do: Callable[[str], None], done: Callable[[], str], out: Out) -> bool:
    """One server started or stopped, said as it goes."""
    out.moving(id, how)
    out.line(id, "busy", id, how)
    try:
        do(id)
    except servers.NotHere as e:
        out.line(id, "off", id, f"cannot start: {e}")
        return False
    except FAILS as e:
        out.line(id, "off", id, " ".join(str(e).split()))
        return False
    finally:
        out.moving(id, "")
    out.line(id, "on" if how == "starting" else "off", id, done())
    return True


def _start_these(ids: list[str], out: Out) -> bool:
    todo, failed = list(ids), set()
    while todo:
        id = todo.pop(0)
        if BY_ID[id].needs in failed:
            failed.add(id)
            out.line(id, "off", id, f"waits for {BY_ID[id].needs}")
            continue
        if not _one(id, "starting", servers.start, lambda: f"running on port {servers.port(id)}", out):
            failed.add(id)
        elif id == "studio":
            # What CanvasX Studio starts itself is said too, though nobody named it.
            along = [i for i in ("notex", "ragx", "canvasx") if i in todo or servers.comes_with_studio(i)]
            for i in along:
                out.moving(i, "starting")
            todo = along + [i for i in todo if i not in along]
    return not failed


def start(words: list[str], out: Out) -> bool:
    want = _named(words, out)
    if want is None:
        return False
    seen = servers.look()
    want = [i for i in IDS if i in want or any(BY_ID[w].needs == i for w in want)]
    todo = [i for i in want if not seen[i].running]
    if not todo:
        everything = not words or "all" in words
        out.line("done", "on", text="Everything is already running." if everything else f"{names(words)} {'is' if len(words) == 1 else 'are'} already running.")
        return True
    return _start_these(todo, out)


def _going(want: list[str], seen: dict[str, Seen]) -> list[str]:
    """What stops, in the order it has to: what needs a server before it, and
    CanvasX, which CanvasX Studio serves itself, with it."""
    if "canvasx" in want and seen["canvasx"].by_studio and "studio" not in want:
        want = [*want, "studio"]
    all_ = {i for w in want for i in (w, *_under(w, seen)) if seen[i].running}
    return [i for i in ("ragx", "notex", "studio", "canvasx", "automatu", "ollama", "database") if i in all_]


def _question(want: list[str], going: list[str], seen: dict[str, Seen], everything: bool) -> str:
    """What to ask before stopping these, or nothing when nobody else minds."""
    said = []
    if not everything:
        if "canvasx" in want and seen["canvasx"].by_studio and "studio" not in want:
            said.append("CanvasX is served by studio, so they stop together.")
            want = [*want, "studio"]
        for w in want:
            if under := [i for i in _under(w, seen) if i not in want]:
                said.append(f"{names(under)} {'needs' if len(under) == 1 else 'need'} {w}.")
    if foreign := [i for i in going if not seen[i].ours]:
        said.append(f"{names(foreign)} {'was' if len(foreign) == 1 else 'were'} started by something else, not from here.")
    if "database" in going and (n := servers.others_at_the_database()):
        said.append(f"{n} other {'program is' if n == 1 else 'programs are'} using the database.")
    if not said and not (everything and len(going) > 1):
        return ""
    how_many = {1: f"Stop {going[0]}?", 2: "Stop both?"}.get(len(going), f"Stop all {len(going)}?")
    return " ".join([*said, how_many])


def _stop_these(going: list[str], out: Out) -> bool:
    ok = True
    for id in going:
        ok = _one(id, "stopping", servers.stop, lambda: "stopped", out) and ok
    return ok


def stop(words: list[str], out: Out) -> bool:
    want = _named(words, out)
    if want is None:
        return False
    seen, everything = servers.look(), not words or "all" in words
    going = _going(want, seen)
    if not going:
        out.line("done", "off", text="Nothing is running." if everything else f"{names(want)} {'is' if len(want) == 1 else 'are'} not running.")
        return True
    if (q := _question(want, going, seen, everything)) and not out.ask(q):
        out.line("left", "on", text="Left running.")
        return False
    return _stop_these(going, out)


def restart(words: list[str], out: Out) -> bool:
    """Stops and starts again what runs; one that was stopped is started."""
    want = _named(words, out)
    if want is None:
        return False
    seen = servers.look()
    going = _going(want, seen)
    # Those that need it come back with it, so only what was not started from here is asked about.
    if foreign := [i for i in going if not seen[i].ours]:
        if not out.ask(f"{names(foreign)} {'was' if len(foreign) == 1 else 'were'} started by something else, not from here. Restart anyway?"):
            out.line("left", "on", text="Left running.")
            return False
    if not _stop_these(going, out):
        return False
    back = [i for i in IDS if i in going or i in want or any(BY_ID[w].needs == i and not seen[i].running for w in want)]
    return _start_these([i for i in back if not servers.look()[i].running], out)


# ------------------------------------------------------------------ open, logs, status

def open_page(words: list[str], out: Out) -> bool:
    pages = [s.id for s in SERVERS if s.page]
    if len(words) != 1 or words[0] not in BY_ID:
        out.line("which", "off", text=f"Say which one: {names(pages)[::-1].replace(' and '[::-1], ' or '[::-1], 1)[::-1]}.")
        return False
    id = words[0]
    if id not in pages:
        out.line("which", "off", text=f"{id} has no page of its own.")
        return False
    if not servers.look()[id].running:
        out.line("which", "off", text=f"{id} is stopped. /start {id} first.")
        return False
    webbrowser.open(servers.url(id))
    out.line("open", "on", text=f"Opened {servers.url(id)} in your browser.")
    return True


def logs(words: list[str], out: Out) -> bool:
    if len(words) != 1 or words[0] not in BY_ID:
        out.line("which", "off", text="Say which one, for example /logs automatu.")
        return False
    id = words[0]
    if id == "canvasx":
        out.line("which", text="CanvasX is served by studio, which says what it does: /logs studio.")
        return True
    said = servers.last_lines(id)
    for n, ln in enumerate(said):
        out.line(f"log {n}", text=ln)
    out.line("where", text=f"All of it is in {servers.log(id)}" if said else f"{id} has said nothing yet.")
    return True


def status(words: list[str], out: Out) -> bool:
    seen = servers.look()
    for s in SERVERS:
        now = seen[s.id]
        text = f"running on port {servers.port(s.id)}, {s.does}" + ("" if now.ours else "; started by something else") if now.running else "stopped"
        out.line(s.id, "on" if now.running else "off", s.id, text)
    return True


COMMANDS = (
    Command("start", "start a server, or all of them", start, True),
    Command("stop", "stop a server, or all of them", stop, True),
    Command("restart", "stop a server and start it again", restart, True),
    Command("open", "open its page in your browser", open_page, True),
    Command("logs", "show what a server last said", logs, True),
    Command("status", "list every server and its port", status),
    Command("clear", "empty this screen"),
    Command("quit", "close this window; the servers keep running"),
)
BY_NAME = {c.name: c for c in COMMANDS}


def parse(text: str) -> tuple[str, list[str]]:
    words = text.strip().removeprefix("/").lower().split()
    return (words[0], words[1:]) if words else ("", [])


def run(text: str, out: Out) -> bool:
    """Runs what was typed, with or without its slash. True when all of it was done."""
    name, words = parse(text)
    command = BY_NAME.get(name)
    if command is None or command.run is None:
        out.line("wrong", "off", text=f"/{name} is not a command. Type / to see them all.")
        return False
    try:
        return command.run(words, out)
    except FAILS as e:
        out.line("failed", "off", text=" ".join(str(e).split()))
        return False


# ------------------------------------------------------------------ what can be typed next

@dataclass(frozen=True)
class Option:
    name: str
    does: str
    fill: str             # what the line becomes
    more: bool = False    # it still has to be told which server


def options(typed: str, seen: dict[str, Seen]) -> list[Option]:
    """What the line can go on to: the commands that begin so, then the servers
    a command can be about as things are now."""
    if not typed.startswith("/"):
        return []
    verb, gap, rest = typed[1:].partition(" ")
    if not gap:
        return [Option("/" + c.name, c.does, f"/{c.name}" + (" " if c.servers else ""), c.servers) for c in COMMANDS if c.name.startswith(verb.lower())]
    c = BY_NAME.get(verb.lower())
    if c is None or not c.servers:
        return []
    fit = {"start": lambda s: not seen[s.id].running, "open": lambda s: s.page and seen[s.id].running, "logs": lambda s: s.id != "canvasx"}
    these = [s for s in SERVERS if fit.get(c.name, lambda s: seen[s.id].running)(s)]
    out = [Option(s.id, s.does, f"/{c.name} {s.id}") for s in these]
    if c.name in ("start", "stop", "restart") and len(these) > 1:
        every = Option("all", f"every {'stopped' if c.name == 'start' else 'running'} server", f"/{c.name} all")
        out = [every, *out] if c.name == "start" else [*out, every]
    return [o for o in out if o.name.startswith(rest.strip().lower())]


# ------------------------------------------------------------------ typed as automatu start, with no terminal

class Lines:
    """An Out that prints: each line once as it starts and once as it ends."""
    marks = {"on": "■", "off": "□", "busy": "·", "": " "}

    def __init__(self, yes: bool = False):
        self.yes = yes

    def line(self, key: str, mark: str = "", name: str = "", text: str = "") -> None:
        print(f"{self.marks[mark]} {name + ' ':<11}{text}" if name else f"{self.marks[mark]} {text}", flush=True)

    def ask(self, question: str) -> bool:
        if self.yes:
            return True
        try:
            return input(f"  {question} [y/N] ").strip().lower() in ("y", "yes")
        except EOFError:         # nobody to answer
            print("\n  Nobody answered; add --yes to say yes.")
            return False

    def moving(self, id: str, how: str) -> None:
        pass
