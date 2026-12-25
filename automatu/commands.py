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

from . import connect, servers, settings, setup, versions
from .servers import BY_ID, SERVERS, Seen

IDS = [s.id for s in SERVERS]
WIDE = 17             # the column of names in a list
FAILS = (RuntimeError, OSError, ValueError, subprocess.SubprocessError, psycopg.Error)


class Out(Protocol):
    def line(self, key: str, mark: str = "", name: str = "", text: str = "", bar: float | None = None) -> None:
        """Writes a line, or the one with this key over. mark is on, off, busy or
        nothing; bar draws how far it is, from 0 to 1."""

    def ask(self, question: str) -> bool: ...

    def moving(self, id: str, how: str) -> None:
        """A server is starting or stopping, or, with nothing, is done with it."""

    def next(self, typed: str) -> None:
        """What the user is likely to want now, put on the line for them."""

    def reopen(self) -> None:
        """Another version is in use from here on: the terminal opens again as that one."""


@dataclass(frozen=True)
class Command:
    name: str
    does: str
    run: Callable[[list[str], Out], bool] | None = None    # None: the terminal's own
    about: str = ""                                        # what it is told: server, model, agent, folder, version or nothing
    alone: bool = False                                    # it changes things, so never beside another such
    typed: str = ""                                        # its name without the terminal, where automatu has another by that name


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

CHOOSE = "CanvasX Studio is new here: /open studio, and choose the folder your canvases are kept in."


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
    done = _start_these(todo, out)
    if "studio" in todo and servers.canvases_have_no_folder():
        out.line("first", "off", text=CHOOSE)
        out.next("/open studio")
    return done


def _going(want: list[str], seen: dict[str, Seen]) -> list[str]:
    """What stops, in the order it has to: what needs a server before it, and
    CanvasX, which CanvasX Studio serves itself, with it."""
    if "canvasx" in want and seen["canvasx"].by_studio and "studio" not in want:
        want = [*want, "studio"]
    all_ = {i for w in want for i in (w, *_under(w, seen)) if seen[i].running}
    return [i for i in ("ragx", "notex", "studio", "canvasx", "gitx", "automatu", "ollama", "database") if i in all_]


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


# ------------------------------------------------------------------ setup and the search model

def _size(mb: int) -> str:
    return f"{mb / 1000:.1f} GB" if mb >= 1000 else f"{mb} MB"


def set_up(words: list[str], out: Out) -> bool:
    """Everything AutomatU needs, looked for one by one, and what is missing
    installed after a yes."""
    if words:
        out.line("wrong", "off", text="/setup takes no words: it looks at everything AutomatU needs.")
        return False
    todo, have = [], set()
    for p in setup.parts():
        out.line(p.id, "busy", p.id, "looking")
        here, said = p.look()
        out.line(p.id, "on" if here else "off", p.id, said or ("here" if here else "not on this PC"))
        have.update([p.id] if here else [])
        todo += [] if here else [p]
    if not todo:
        out.line("end", "on", text="Everything is here.")
        return True
    mb = sum(p.mb for p in todo)
    if mb and setup.room() < 3 * mb:           # what is downloaded takes more room once it is unpacked
        out.line("end", "off", text=f"There is not enough room: {_size(3 * mb)} is needed and {_size(setup.room())} is free where {settings.home()} is.")
        return False
    said = f"Install {names([p.id for p in todo])}?" + (f" That downloads about {_size(mb)}." if mb else "")
    if licences := [p.id for p in todo if p.winget]:
        said += f" {names(licences)} {'comes' if len(licences) == 1 else 'come'} from Windows' own installer, and a yes accepts {'its licence' if len(licences) == 1 else 'their licences'}."
    if not out.ask(said):
        out.line("end", "off", text="Nothing was installed.")
        return False
    for p in todo:
        if lacking := [n for n in p.needs if n not in have]:
            out.line(p.id, "off", p.id, f"waits for {names(lacking)}")
            continue
        try:
            p.install(lambda text, bar=None: out.line(p.id, "busy", p.id, text, bar))
            servers.programs_in_path()
            here, now = p.look()
        except FAILS as e:
            here, now = False, " ".join(str(e).split())
        out.line(p.id, "on" if here else "off", p.id, now or ("here" if here else "it was installed, but is not found; close this window, open a new one and try /setup again"))
        have.update([p.id] if here else [])
    if len(have) < len(setup.parts()):
        out.line("end", "off", text="Not everything is here yet. /setup again goes on from here.")
        return False
    out.line("end", "on", text="Everything is here. /start all starts the servers and lights the name.")
    out.next("/start all")
    return True


def model(words: list[str], out: Out) -> bool:
    """The search model RAGX reads documents with. AutomatU's own is not a choice."""
    ragx = servers.look()["ragx"].running
    now = servers.engine_api("ragx", "GET", "/api/settings").get("model") if ragx else None
    now = now or setup.ragx_model()
    if not words:
        out.line("own", "on", "automatu", f"uses {setup.OWN_MODEL}, the model it is tuned for")
        out.line("head", text="For ragx, type /model and one of these:")
        for name, does, mb in setup.MODELS:
            is_here = setup.downloaded(name)
            said = ", in use" + ("" if is_here else ", not downloaded yet") if name == now else ", downloaded" if is_here else ""
            out.line(name, "on" if name == now else "off", "", f"{name:<25}{does}, {_size(mb)}{said}")
        return True
    want = words[0]
    if want not in setup.MB or len(words) > 1:
        out.line("wrong", "off", text=f"There is no model called {' '.join(words)} here. They are {names(list(setup.MB))}.")
        return False
    if not ragx:
        out.line("wrong", "off", text="ragx keeps the choice itself, and it is stopped. /start ragx first.")
        return False
    if want == now and setup.downloaded(want):
        out.line("done", "on", text=f"ragx already uses {want}.")
        return True
    docs = len(servers.engine_api("ragx", "GET", "/api/docs").get("docs") or [])
    if docs and want != now and not out.ask(f"ragx has {docs} document{'' if docs == 1 else 's'} read with {now}, and reads {'it' if docs == 1 else 'them all'} again with {want}, which can take a while. Change it?"):
        out.line("left", "on", text=f"ragx goes on with {now}.")
        return False
    if not setup.downloaded(want):
        setup.download(want, lambda text, bar=None: out.line("get", "busy", "", f"{want} {text}", bar))
        out.line("get", "on", "", f"{want} is downloaded")
    stale = servers.engine_api("ragx", "PUT", "/api/settings", {"embedModel": want}).get("stale")
    settings.save(ragx_model=want)
    if stale:
        servers.engine_api("ragx", "POST", "/api/reembed")
    out.line("done", "on", text=f"ragx uses {want}" + (" and is reading your documents again with it." if stale else "."))
    return True


def agents(words: list[str], out: Out) -> bool:
    """Claude Code and Antigravity: what each is connected to, or connecting the one named."""
    if len(words) > 1 or words and words[0] not in connect.BY_ID:
        out.line("wrong", "off", text=f"There is no agent called {' '.join(words)}. They are {names(list(connect.BY_ID))}.")
        return False
    if not words:
        out.line("head", text="Type /agents and a name to connect it. Its other connections stay as they are.")
        for a in connect.AGENTS:
            try:
                has = connect.has(a) if a.here() else []
                lacks = [n for n in connect.GIVEN if n not in has]
                text = f"not on this PC: {a.get}" if not a.here() else "not connected" if not has else f"has {names(has)}" + (f", not {names(lacks)}" if lacks else "")
                out.line(a.id, "on" if a.here() and not lacks else "off", a.name, text)
            except RuntimeError as e:
                out.line(a.id, "off", a.name, str(e))
        return True
    a = connect.BY_ID[words[0]]
    if not a.here():
        out.line(a.id, "off", a.name, f"is not on this PC. Get it from {a.get} and sign in there, then /agents {a.id} again.")
        return False
    out.line(a.id, "busy", a.name, "connecting")
    try:
        new = connect.connect(a)
    except RuntimeError as e:
        out.line(a.id, "off", a.name, str(e))
        return False
    out.line(a.id, "on", a.name, f"has {names(list(connect.GIVEN))}" + (f"; {names(new)} from its next conversation" if new else " already"))
    return True


# ------------------------------------------------------------------ a project, and whether all of it works

def init(words: list[str], out: Out) -> bool:
    """The workflow put into a project, or the sample project made."""
    from . import project, sample
    if servers.canvases_have_no_folder():
        out.line("wrong", "off", text=CHOOSE)
        out.next("/open studio")
        return False
    if not servers.look()["notex"].running:
        out.line("wrong", "off", text="The project's canvas is made through notex, and it is stopped. /start notex first.")
        return False
    say = lambda key, mark, text: out.line(key, mark, key, text)
    if words == ["sample"]:
        if not servers.look()["ollama"].running:
            out.line("wrong", "off", text="The sample's map needs ollama, and it is stopped. /start ollama first.")
            return False
        made = sample.make(say)
        behind = " One box is behind its code, as it would be after a change nobody wrote down." if made["map"] and made["map"]["behind"] else ""
        out.line("end", "on", text=f"{sample.NAME} is {'in' if made['map'] else 'there already, in'} {made['folder']}. /open automatu shows its map.{behind}")
        out.next("/open automatu")
        return True
    folder = project.place(" ".join(words))
    todo = project.lacking(folder)
    if not todo:
        out.line("end", "on", text=f"{folder} has it all already.")
        return True
    if not out.ask(f"Put the workflow into {folder}? It adds {names([s.said for s in todo])}. What is there already stays as it is."):
        out.line("end", "off", text="Nothing was added.")
        return False
    for step in todo:
        say(step.id, "busy", "adding")
        try:
            say(step.id, "on", step.do())
        except FAILS as e:
            say(step.id, "off", " ".join(str(e).split()))
            out.line("end", "off", text="Not all of it was added. The same command again adds the rest.")
            return False
    out.line("end", "on", text="Ready. Tell your agent in that folder: read AGENTS.md, then plan the first part on the canvas.")
    return True


def doctor(words: list[str], out: Out) -> bool:
    """Whether each part works, one line each as it is known."""
    from . import doctor as doctors
    if words:
        out.line("wrong", "off", text="/doctor takes no words: it looks at every part.")
        return False
    bad, stopped = [], []
    out.line("end", "busy", text="Looking at each part.")
    for name, works, said in doctors.checks():
        out.line(name, "on" if works else "off", name, said)
        if works is False:
            bad.append(name)
        elif works is None:
            stopped.append(name)
    if bad:
        out.line("sum", "off", text=f"{names(bad)} {'needs' if len(bad) == 1 else 'need'} a look: what to do is beside {'it' if len(bad) == 1 else 'each'}.")
    else:
        out.line("sum", "on", text="Everything that runs works." + (f" Not in use: {names(stopped)}." if stopped else ""))
    return not bad


def update(words: list[str], out: Out) -> bool:
    """The newest version, tried on a copy of the data first, or the one before it."""
    from . import update as updates
    return updates.update(words, out)


COMMANDS = (
    Command("start", "start a server, or all of them", start, "server", True),
    Command("stop", "stop a server, or all of them", stop, "server", True),
    Command("restart", "stop a server and start it again", restart, "server", True),
    Command("open", "open its page in your browser", open_page, "server"),
    Command("logs", "show what a server last said", logs, "server"),
    Command("status", "list every server and its port", status),
    Command("setup", "check and install what AutomatU needs", set_up, alone=True),
    Command("model", "choose the search model", model, "model", True),
    Command("agents", "connect Claude Code or Antigravity", agents, "agent", True, "connect"),
    Command("init", "put the workflow into a project", init, "folder", True),
    Command("doctor", "check that every part works", doctor),
    Command("update", "bring the newest AutomatU, or go back", update, "version", True),
    Command("clear", "empty this screen"),
    Command("quit", "close this window; the servers keep running"),
)
BY_NAME = {c.name: c for c in COMMANDS}


def parse(text: str) -> tuple[str, list[str]]:
    words = text.strip().removeprefix("/").split()
    name = words[0].lower() if words else ""
    asked = BY_NAME.get(name)
    return name, words[1:] if asked and asked.about == "folder" else [w.lower() for w in words[1:]]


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
    more: bool = False    # it still has to be told which one


def options(typed: str, seen: dict[str, Seen]) -> list[Option]:
    """What the line can go on to: the commands that begin so, then the servers
    a command can be about as things are now."""
    if not typed.startswith("/"):
        return []
    verb, gap, rest = typed[1:].partition(" ")
    if not gap:
        return [Option("/" + c.name, c.does, f"/{c.name}" + (" " if c.about else ""), bool(c.about)) for c in COMMANDS if c.name.startswith(verb.lower())]
    c = BY_NAME.get(verb.lower())
    if c is None or not c.about:
        return []
    if c.about == "model":
        return [Option(name, f"{does}, {_size(mb)}", f"/model {name}") for name, does, mb in setup.MODELS if name.startswith(rest.strip().lower())]
    if c.about == "folder":
        return [Option("sample", "make a small finished project to look at", "/init sample")] if "sample".startswith(rest.strip().lower()) else []
    if c.about == "version":
        these = [Option("newest", "bring the newest version; your data is saved first", "/update newest")]
        if was := versions.before():
            these.append(Option("back", f"return to {was['version']}", "/update back"))
        return [o for o in these if o.name.startswith(rest.strip().lower())]
    if c.about == "agent":
        return [Option(a.id, f"connect {a.name}", f"/agents {a.id}") for a in connect.AGENTS if a.id.startswith(rest.strip().lower())]
    fit = {"start": lambda s: not seen[s.id].running, "open": lambda s: s.page and seen[s.id].running, "logs": lambda s: s.id != "canvasx"}
    these = [s for s in SERVERS if fit.get(c.name, lambda s: seen[s.id].running)(s)]
    out = [Option(s.id, s.does, f"/{c.name} {s.id}") for s in these]
    if c.name in ("start", "stop", "restart") and len(these) > 1:
        every = Option("all", f"every {'stopped' if c.name == 'start' else 'running'} server", f"/{c.name} all")
        out = [every, *out] if c.name == "start" else [*out, every]
    return [o for o in out if o.name.startswith(rest.strip().lower())]


# ------------------------------------------------------------------ typed as automatu start, with no terminal

class Lines:
    """An Out that prints: a line once for each thing it says, and a bar only as it passes a quarter."""
    marks = {"on": "■", "off": "□", "busy": "·", "": " "}

    def __init__(self, yes: bool = False):
        self.yes = yes
        self.last: dict[str, tuple] = {}

    def line(self, key: str, mark: str = "", name: str = "", text: str = "", bar: float | None = None) -> None:
        quarter = None if bar is None else int(bar * 4)
        if self.last.get(key) == (mark, text, quarter):
            return
        self.last[key] = (mark, text, quarter)
        text += f" {quarter * 25}%" if quarter else ""
        print(f"{self.marks[mark]} {name + ' ':<{WIDE}}{text}" if name else f"{self.marks[mark]} {text}", flush=True)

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

    def next(self, typed: str) -> None:
        pass

    def reopen(self) -> None:
        pass
