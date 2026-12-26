"""The servers AutomatU runs on, each found, started and stopped from here -
for the terminal and for automatu start, stop and status (t-5699bcc7de).

A server is running when something listens at its port, whoever started it. One
started here goes on after the terminal closes, and is known again by what was
noted as it started; one that something else started, such as ter-manager, is
used as it is, and stopping it is asked about first (t-7af844deb5).

Each is stopped the way it stops itself, so nothing it is writing is cut off:
the database by Postgres's own program, AutomatU, NoteX and RAGX by asking them,
CanvasX Studio once its engines have ended, and GitX and Work Desks' two as they
are, since they save each thing as it changes. Only one that does not go in time
is ended from outside.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

import psutil
from psycopg.conninfo import conninfo_to_dict

from . import settings


@dataclass(frozen=True)
class Server:
    id: str
    does: str
    needs: str = ""       # the server it does not run without
    page: bool = False    # whether it has a page of its own to open
    usual: float = 10     # seconds it usually takes to start


# Work Desks' two, among the servers only where the Python this runs with has
# Work Desks (t-18c804bf17); and what Work Desks calls each, with its usual port.
WORK_DESKS = (
    Server("knowledge", "answers from your canvases", needs="database", usual=8),
    Server("resume", "keeps your resume", needs="database", usual=8),
)
DESKS = {"knowledge": ("knowledge-desk", 7796), "resume": ("resume-maker", 7795)}

SERVERS = (
    Server("database", "keeps the maps", usual=4),
    Server("ollama", "runs the search model", usual=3),
    Server("automatu", "draws the maps", needs="database", page=True, usual=12),
    Server("gitx", "ties decisions to your commits", usual=3),
    Server("studio", "runs the canvas tools", page=True, usual=5),
    Server("notex", "lets agents read and write canvases", needs="studio", usual=6),
    Server("ragx", "answers from your documents", needs="studio", usual=8),
    Server("canvasx", "shows your canvases", needs="studio", page=True, usual=5),
    *(WORK_DESKS if find_spec("workdesks") else ()),
)
BY_ID = {s.id: s for s in SERVERS}
# The letters of the name before its U, in their order. The database has none: it
# runs for AutomatU alone, which starts it, and is seen in /status (t-1073bed735).
LETTERS = tuple(BY_ID[i] for i in ("automatu", "ollama", "gitx", "studio", "notex", "ragx", "canvasx"))
STUDIO_PORTS = {"studio": 7075, "notex": 7781, "ragx": 7780, "canvasx": 9075}
ENGINES = {"notex": "notex", "ragx": "rag"}      # what CanvasX Studio calls its two engines
LONGEST = 90          # seconds a start is waited for
FOR_PYTHON = {"PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "COLUMNS": "200"}       # what they say reaches the log at once, and a line of it stays one line
HERE = ("127.0.0.1", "0.0.0.0", "::1", "::")


class NotHere(RuntimeError):
    """A program a server needs is not on this PC yet."""


# ------------------------------------------------------------------ where each is

def studio_config(at: Path | None = None) -> dict:
    """CanvasX Studio's own settings: those of the one in use, or of the one in this folder."""
    try:
        got = json.loads(((at or Path(settings.get("studio"))) / "studio.config.json").read_text(encoding="utf-8-sig"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def port(id: str) -> int:
    if id == "database":
        return int(conninfo_to_dict(settings.get("database")).get("port") or 5432)
    if id == "ollama":
        return urllib.parse.urlsplit(settings.get("ollama")).port or 11434
    if id == "automatu":
        return int(os.environ.get("AUTOMATU_PORT") or 7790)
    if id == "gitx":
        return int(os.environ.get("GITX_BROKER_PORT") or 7771)       # the name GitX itself reads
    if id in DESKS:
        slug, usual = DESKS[id]
        try:
            from workdesks.config import desk
            return desk(slug).port
        except Exception:                 # settings it cannot read: it says so itself as it starts
            return usual
    named = studio_config().get("ports")
    return int((named if isinstance(named, dict) else {}).get(id) or STUDIO_PORTS[id])


def url(id: str) -> str:
    return f"http://127.0.0.1:{port(id)}"


def studio_data(at: Path | None = None) -> Path:
    """CanvasX Studio's data folder, as its own settings give it."""
    if named := studio_config(at).get("dataDir"):
        return Path(named)
    now, before = Path.home() / "CanvasX Studio", Path.home() / "NoteX Studio"
    return before if before.exists() and not now.exists() else now


def log(id: str) -> Path | None:
    """The file with what a server last said, or None when it keeps none."""
    from . import localdb
    if id == "database":
        return localdb.log()
    if id in ENGINES:
        return studio_data() / "logs" / f"{ENGINES[id]}.log"
    if id == "canvasx":
        return None
    ours = settings.home() / "logs" / f"{id}.log"
    if id == "ollama" and not ours.exists() and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "Ollama" / "server.log"
    return ours


def last_lines(id: str, n: int = 12) -> list[str]:
    f = log(id)
    if f is None:
        return []
    try:
        with f.open("rb") as h:
            h.seek(0, os.SEEK_END)
            h.seek(max(0, h.tell() - 32768))
            return [ln for ln in h.read().decode("utf-8", "replace").splitlines() if ln.strip()][-n:]
    except OSError:
        return []


# ------------------------------------------------------------------ what runs now

@dataclass(frozen=True)
class Seen:
    running: bool = False
    pid: int | None = None
    ours: bool = True     # started from here, or by a server that was; True when it is not running
    by_studio: bool = False   # run by the CanvasX Studio that is running, and gone when it goes


def _connections() -> list:
    try:
        return psutil.net_connections("tcp")
    except psutil.Error as e:           # macOS tells them only to an administrator
        raise RuntimeError(f"this system does not tell AutomatU which ports are in use: {e}") from None


def _listening() -> dict[int, int | None]:
    at: dict[int, int | None] = {}
    for c in _connections():
        if c.status == psutil.CONN_LISTEN and c.laddr.ip in HERE:
            at[c.laddr.port] = c.pid or at.get(c.laddr.port)       # a port is listed once for each kind of address, not always with its program
    return at


def look() -> dict[str, Seen]:
    """Every server as it is now, asked of the system and not of the servers:
    Windows takes seconds to refuse a connection, and this takes a tenth."""
    at, notes = _listening(), _notes()
    studio = at.get(port("studio"))
    out = {}
    for s in SERVERS:
        p = port(s.id)
        if p not in at:
            out[s.id] = Seen()
            continue
        above = _above(at[p])
        ours = _own_database() if s.id == "database" else any(x in notes for x in above)
        out[s.id] = Seen(True, at[p], ours, s.needs == "studio" and studio is not None and any(pid == studio for pid, _ in above))
    return out


def _notes_dir() -> Path:
    return settings.home() / "run"


def _notes() -> set[tuple[int, float]]:
    """The processes started from here, each with when it was made: Windows
    gives a process's number to another one after it ends."""
    out = set()
    for f in _notes_dir().glob("*.json"):
        try:
            n = json.loads(f.read_text(encoding="utf-8"))
            out.add((int(n["pid"]), round(float(n["made"]), 1)))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def _above(pid: int | None) -> list[tuple[int, float]]:
    """A process and those that started it, each with when it was made."""
    if pid is None:
        return []
    try:
        p = psutil.Process(pid)
        return [(x.pid, round(x.create_time(), 1)) for x in (p, *p.parents())]
    except psutil.Error:
        return [(pid, 0.0)]


def _own_database() -> bool:
    """Whether it is AutomatU's own, whichever program started it."""
    from . import localdb
    return localdb.serves(settings.get("database"))


def others_at_the_database(going: Iterable[str] = ()) -> int:
    """How many other programs are connected to it: AutomatU's own server, this
    one and the servers that stop with it are not others."""
    p, seen = port("database"), look()
    mine = {os.getpid(), *(seen[i].pid for i in {"automatu", *going} if seen[i].pid)}
    server = _listening().get(p)
    using = {c.pid for c in _connections() if c.status == psutil.CONN_ESTABLISHED and c.raddr.port == p and c.raddr.ip in HERE and c.pid}
    try:
        served = {server, *(x.pid for x in psutil.Process(server).children(recursive=True))} if server else set()
    except psutil.Error:
        served = {server}
    return len(using - mine - served)


# ------------------------------------------------------------------ starting

def _note(id: str, pid: int) -> None:
    d = _notes_dir()
    d.mkdir(parents=True, exist_ok=True)
    try:
        made = psutil.Process(pid).create_time()
    except psutil.Error:
        return
    (d / f"{id}.json").write_text(json.dumps({"pid": pid, "made": made}), encoding="utf-8")


class _Program:
    """One program by its number, and whether it has ended. On Linux one that
    has ended stays listed until what started it takes note, so being listed
    is not running."""

    def __init__(self, pid: int):
        self.pid = pid
        try:
            self._is = psutil.Process(pid)
        except psutil.Error:
            self._is = None

    def ended(self) -> bool:
        try:
            return self._is is None or not self._is.is_running() or self._is.status() == psutil.STATUS_ZOMBIE
        except psutil.NoSuchProcess:
            return True
        except psutil.Error:
            return False


# Run between this program and a server on Windows, and over once it has started
# it: some programs that show terminals, when a tab is closed, end all that was
# started from it, child by child, and there the server must not be found.
_BETWEEN = """import json, subprocess, sys
cmd, log = json.load(sys.stdin)
quiet = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
with open(log, "ab") as out:
    how = {"stdin": subprocess.DEVNULL, "stdout": out, "stderr": subprocess.STDOUT}
    try:
        p = subprocess.Popen(cmd, creationflags=quiet | subprocess.CREATE_BREAKAWAY_FROM_JOB, **how)
    except PermissionError:                  # a job that lets nothing out: started inside it
        p = subprocess.Popen(cmd, creationflags=quiet, **how)
print(p.pid)
"""


def _launch(id: str, cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> tuple[_Program, int]:
    """A server with no window that nothing ties to this program, so closing the
    terminal does not close it; what it says goes to its log. Gives back where
    its first new line in the log is."""
    f = settings.home() / "logs" / f"{id}.log"
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.exists() and f.stat().st_size > 2_000_000:       # an old log makes room for a new one
        os.replace(f, f.with_suffix(".old.log"))
    f.touch()
    start, how = f.stat().st_size, {"cwd": str(cwd), "env": with_programs(env)}
    if sys.platform == "win32":
        r = subprocess.run([sys.executable, "-I", "-c", _BETWEEN], input=json.dumps([cmd, str(f)]), capture_output=True, text=True, timeout=60,
                           creationflags=subprocess.CREATE_NO_WINDOW, **how)
        if r.returncode:
            raise RuntimeError(f"{id} could not be started: {(r.stderr.strip().splitlines() or ['no reason was given'])[-1]}")
        p = _Program(int(r.stdout))
    else:
        with f.open("ab") as out:
            p = _Program(subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **how).pid)
    _note(id, p.pid)
    return p, start


def _said_since(id: str, start: int) -> str:
    """Why a server that ended did so: the last thing it said."""
    try:
        with (settings.home() / "logs" / f"{id}.log").open("rb") as f:
            f.seek(start)
            lines = [ln.strip() for ln in f.read().decode("utf-8", "replace").splitlines() if ln.strip()]
    except OSError:
        return ""
    return " ".join(lines[-2:])[-400:]


def end_starting(ids: list[str]) -> None:
    """Those of these started from here that do not answer yet, ended: whoever waited for them is gone."""
    at, notes = _listening(), _notes()
    for id in ids:
        try:
            pid = int(json.loads((_notes_dir() / f"{id}.json").read_text(encoding="utf-8"))["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if port(id) not in at and _above(pid)[0] in notes:       # still the program it was when it was noted
            _end(pid)


def _wait_up(id: str, p: _Program | None = None, start: int = 0, longest: float = LONGEST) -> None:
    until = time.monotonic() + longest
    while port(id) not in _listening():
        if p is not None and p.ended():
            raise RuntimeError(f"{id} ended as it started: {_said_since(id, start) or 'it said nothing'}")
        if time.monotonic() > until:
            raise RuntimeError(f"{id} did not answer on port {port(id)} in {longest:.0f} seconds; /logs {id} shows what it said")
        time.sleep(0.25)


def program(name: str) -> str | None:
    """A program on this PC, found also where its installer puts it: a terminal
    open since before the install does not have it in its PATH."""
    if found := shutil.which(name):
        return found
    local, files = os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")
    usual = {"ollama": [Path(local) / "Programs" / "Ollama" / "ollama.exe"], "node": [Path(files) / "nodejs" / "node.exe"],
             "git": [Path(files) / "Git" / "cmd" / "git.exe"]}
    return next((str(p) for p in usual.get(name, []) if sys.platform == "win32" and p.is_file()), None)


def with_programs(more: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for a program started from here, with the folders of Node,
    Git and Ollama in its PATH, also when they were installed since this one began."""
    env = {**os.environ, **(more or {})}
    key = next((k for k in env if k.upper() == "PATH"), "PATH")
    have = env.get(key, "").split(os.pathsep)
    env[key] = os.pathsep.join([*have, *dict.fromkeys(str(Path(p).parent) for n in ("node", "git", "ollama") if (p := program(n)) and str(Path(p).parent) not in have)])
    return env


def programs_in_path() -> None:
    """From here on Git, Node.js and Ollama are found by their names in this
    program too, also when they were installed after its window was opened."""
    os.environ["PATH"] = next(v for k, v in with_programs().items() if k.upper() == "PATH")


def start(id: str) -> None:
    """Starts one server and comes back once it answers. What it needs runs
    already: commands.py sees to that."""
    if port(id) in _listening():
        return
    if id == "database":
        from . import localdb
        if not localdb.made():
            raise NotHere("the database has not been made yet")
        if not localdb.serves(settings.get("database")):
            raise RuntimeError("the settings name a database that is not AutomatU's own, so it is started where it runs")
        localdb.start()
    elif id == "ollama":
        exe = program("ollama")
        if not exe:
            raise NotHere("Ollama is not on this PC yet")
        at = urllib.parse.urlsplit(settings.get("ollama"))
        if at.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise RuntimeError(f"the settings name an Ollama on another computer, {at.hostname}")
        _wait_up(id, *_launch(id, [exe, "serve"], settings.home(), {"OLLAMA_HOST": f"127.0.0.1:{port(id)}"}))
    elif id == "automatu":
        _wait_up(id, *_launch(id, [sys.executable, "-m", "automatu.cli", "serve", "--port", str(port(id))], settings.home(),
                              FOR_PYTHON), longest=600)       # a new version saves the data before it changes it
    elif id in ("gitx", "studio"):
        name, script, *words = {"gitx": ("GitX", "mcp/broker.js"), "studio": ("CanvasX Studio", "studio/start.js", "--no-open")}[id]
        folder, node = Path(settings.get(id)), program("node")
        if not (folder / script).is_file():
            raise NotHere(f"{name} is not on this PC yet")
        if not node:
            raise NotHere("Node.js is not on this PC yet")
        _wait_up(id, *_launch(id, [node, str(folder / script), *words], folder))
    elif id in DESKS:
        from workdesks.config import data_dir
        if not (data_dir() / "secrets" / "tokens.json").is_file():
            raise NotHere("Work Desks has not been set up yet: workdesks init")
        _wait_up(id, *_launch(id, [sys.executable, "-m", "workdesks.cli", "desk", DESKS[id][0]], settings.home(), FOR_PYTHON))
    elif id == "canvasx":
        _wait_up(id, longest=15)       # CanvasX Studio serves it as it starts
    else:
        if _engine(id).get("state") != "starting":
            _studio("POST", f"engines/{ENGINES[id]}/start")
        until = time.monotonic() + LONGEST
        while port(id) not in _listening():
            now = _engine(id)
            if now.get("state") not in ("starting", "running", None):
                raise RuntimeError(f"{id} did not start: {now.get('detail') or now.get('state')}")
            if time.monotonic() > until:
                raise RuntimeError(f"{id} did not answer in {LONGEST} seconds; /logs {id} shows what it said")
            time.sleep(0.5)


def comes_with_studio(id: str) -> bool:
    """Whether CanvasX Studio, as it starts, is starting this one itself: on its
    first run its engines wait for its own setup."""
    return id == "canvasx" or _engine(id).get("state") in ("starting", "running")


def canvases_have_no_folder() -> bool:
    """Whether CanvasX Studio still waits for the user to choose, on its own page, where canvases are kept."""
    seen = look()
    if not seen["studio"].running:
        return False
    if not seen["notex"].running:
        return not comes_with_studio("notex")
    try:
        return not engine_api("notex", "GET", "/api/state").get("workspace", True)
    except RuntimeError:
        return False


# ------------------------------------------------------------------ CanvasX Studio's own controls

def _studio(method: str, route: str) -> dict:
    """One call to CanvasX Studio, as its own page makes it: with the token it
    writes into the page each time it starts."""
    base = url("studio")
    try:
        with urllib.request.urlopen(base + "/", timeout=5) as r:
            found = re.search(r'name="studio-token" content="([^"]+)"', r.read().decode("utf-8", "replace"))
        if not found:
            raise RuntimeError(f"what answers at {base} is not CanvasX Studio")
        req = urllib.request.Request(f"{base}/api/host/{route}", method=method, headers={"x-studio-token": found.group(1)},
                                     data=b"" if method == "POST" else None)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RuntimeError(f"CanvasX Studio did not take the request: {getattr(e, 'reason', e)}") from None


def _engine(id: str) -> dict:
    try:
        return next((e for e in _studio("GET", "status").get("engines", []) if e.get("id") == ENGINES[id]), {})
    except RuntimeError:
        return {}


def engine_api(id: str, method: str, route: str, body: dict | None = None) -> dict:
    """One call to NoteX or RAGX itself, at the address and with the token it wrote as it started."""
    projects = studio_config().get("projects") or {}
    folder = Path(projects.get(ENGINES[id]) or Path(settings.get("studio")) / id)
    try:
        rt = json.loads((folder / "plugin" / "runtime.json").read_text(encoding="utf-8"))
        at = settings.on_this_pc(rt["url"])
        if urllib.parse.urlsplit(at).port != port(id):
            raise ValueError("it runs from another folder than the settings name")
        req = urllib.request.Request(at + route, method=method, data=None if method == "GET" else json.dumps(body or {}).encode(),
                                     headers={"content-type": "application/json", "x-notex-token" if id == "notex" else "x-rag-token": rt["token"]})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read().decode("utf-8"))
            why = why.get("message") or why.get("error") or e.reason
            why = why.get("message") if isinstance(why, dict) else why       # NoteX puts it one deeper
        except (ValueError, AttributeError):
            why = e.reason
        raise RuntimeError(f"{id} said no: {why}") from None
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise RuntimeError(f"{id} did not answer: {getattr(e, 'reason', e)}") from None


# ------------------------------------------------------------------ stopping

def _wait_down(id: str, longest: float, pid: int | None = None) -> bool:
    """Whether a server is gone in time: its port, and with pid the program
    itself, which lets go of its port first and then puts its things away."""
    until, program_ = time.monotonic() + longest, _Program(pid) if pid else None
    while port(id) in _listening() or (program_ and not program_.ended()):
        if time.monotonic() > until:
            return False
        time.sleep(0.2)
    return True


def _end(pid: int | None, with_children: bool = True) -> None:
    """Ends a process from outside, and what it started, children first."""
    if not pid:
        return
    try:
        p = psutil.Process(pid)
        all_ = [*(reversed(p.children(recursive=True)) if with_children else ()), p]
    except psutil.Error:
        return
    for x in all_:
        try:
            x.terminate()
        except psutil.Error:
            continue
    for x in psutil.wait_procs(all_, timeout=5)[1]:
        try:
            x.kill()
        except psutil.Error:
            continue


def _post(address: str, headers: dict[str, str]) -> bool:
    try:
        with urllib.request.urlopen(urllib.request.Request(address, method="POST", data=b"", headers=headers), timeout=5):
            return True
    except (urllib.error.URLError, OSError):
        return False


def _ask_automatu() -> bool:
    try:
        n = json.loads(stop_file(port("automatu")).read_text(encoding="utf-8"))
        return _post(url("automatu") + "/api/stop", {"x-automatu-stop": n["token"]})
    except (OSError, ValueError, KeyError):
        return False


def stop_file(p: int) -> Path:
    """Where the AutomatU at a port leaves the word it stops for."""
    return settings.home() / "run" / f"serve-{p}.stop"


def _ask_engine(id: str, pid: int | None) -> None:
    """NoteX or RAGX: through CanvasX Studio when it runs them, else the way it
    does it, with the address and the token the engine wrote as it started."""
    if port("studio") in _listening():
        try:
            _studio("POST", f"engines/{ENGINES[id]}/stop")
        except RuntimeError:
            pass
        if _wait_down(id, 3, pid):
            return
    try:
        engine_api(id, "POST", "/api/shutdown")
    except RuntimeError:
        pass


def stop(id: str) -> None:
    """Stops one server and comes back once it is gone. What needs it has been
    stopped already, and the user asked where that is due: commands.py sees to both."""
    seen = look()[id]
    if not seen.running:
        return
    if id == "database":
        from . import localdb
        if not localdb.serves(settings.get("database")):
            raise RuntimeError("this database is not AutomatU's own, so it is stopped where it runs")
        localdb.stop()
    elif id == "ollama":
        # Its tray program starts it again as soon as it ends, so that one goes first.
        try:
            for p in psutil.Process(seen.pid).parents() if seen.pid else ():       # with no number psutil takes this program itself
                if p.name().lower() == "ollama app.exe":
                    _end(p.pid, with_children=False)
        except psutil.Error:
            pass
        _end(seen.pid)
    elif id == "automatu":
        if not (_ask_automatu() and _wait_down(id, 20, seen.pid)):
            _end(seen.pid)
    elif id in DESKS:
        _end(seen.pid)                           # with the agent at work there, if one is: what it was given is in the database
    elif id in ("gitx", "studio"):
        _end(seen.pid, with_children=False)      # nothing they hold is unsaved: the studio's engines are stopped by now, and a git GitX runs ends by itself
    elif id == "canvasx":
        if not seen.by_studio:     # another program's, on CanvasX's port
            _end(seen.pid, with_children=False)
    else:
        _ask_engine(id, seen.pid)
        if not _wait_down(id, 12, seen.pid):
            _end(seen.pid)
    if id != "canvasx" and not _wait_down(id, 15):
        raise RuntimeError(f"{id} is still running on port {port(id)}")
    (_notes_dir() / f"{id}.json").unlink(missing_ok=True)
