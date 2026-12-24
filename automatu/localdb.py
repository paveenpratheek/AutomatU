"""AutomatU's own Postgres, run on this PC without Docker (t-3609e85ad5).

The programs are Postgres 18 with pgvector, from the pixeltable-pgserver
package, and only its programs are used: its Python functions would create the
database with no password (t-9e77bfd3b0). It listens on 127.0.0.1 only.

It is made once, with automatu db create, and from then on starts by itself
when nothing answers at its address (t-24f6dcef86). It runs on after the
program that started it ends, until automatu db stop or the PC shuts down.
With no database made here, nothing in this module does anything: AutomatU
connects to whatever AUTOMATU_DB_URL names, as it always did.
"""
from __future__ import annotations

import importlib.util
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from . import settings

LOCAL = ("127.0.0.1", "localhost", "::1")
LEFT_OUT = "libwinpthread-1.dll"      # postgres.exe asks Windows for it, and its package comes without it (t-ae60cda173)
START_TIMEOUT = 40  # seconds: a start after a crash reads its log back first

# Added to the settings initdb writes. Times come back in UTC, as from any other
# server: initdb would take the PC's own zone, and the same moment would read
# differently. The last two are what keeps a write once it is confirmed, and lets
# the server start again, after a crash (t-dabd3b01cc).
SETTINGS = """
# AutomatU's own settings (automatu/localdb.py)
listen_addresses = '127.0.0.1'
port = {port}
shared_buffers = 64MB
max_connections = 60
log_checkpoints = off
timezone = 'UTC'
wal_sync_method = fsync
io_method = sync
"""


def home() -> Path:
    """Where AutomatU keeps what it makes on this PC."""
    return settings.home()


def data() -> Path:
    return home() / "db"


def log() -> Path:
    return home() / "db.log"


def programs() -> Path | None:
    """The folder of Postgres's programs, or None when the package is not here."""
    spec = importlib.util.find_spec("pixeltable_pgserver")
    for place in (spec.submodule_search_locations or []) if spec else []:
        b = Path(place) / "pginstall18" / "bin"
        if b.is_dir():
            return b
    return None


def made() -> bool:
    return (data() / "PG_VERSION").is_file()


def port() -> int | None:
    """The port the database made here listens on, as its own settings say."""
    try:
        found = re.findall(r"^\s*port\s*=\s*(\d+)", (data() / "postgresql.conf").read_text(encoding="utf-8"), re.M)
    except OSError:
        return None
    return int(found[-1]) if found else None


def serves(url: str) -> bool:
    """Whether url is the address of the database made here."""
    if not made():
        return False
    at = conninfo_to_dict(url)
    return at.get("host") in LOCAL and int(at.get("port") or 5432) == port()


def _env() -> dict[str, str] | None:
    """The environment that makes or starts the server. On Windows it names the
    folder where Git keeps the file postgres.exe lacks, which no ordinary
    window has in its PATH: AutomatU needs Git anyway (t-6700895569)."""
    if sys.platform != "win32" or (programs() or Path()).joinpath(LEFT_OUT).is_file():
        return None
    from . import servers
    if git := servers.program("git"):
        try:
            said = subprocess.run([git, "--exec-path"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()        # Git/mingw64/libexec/git-core
        except (OSError, subprocess.SubprocessError):
            said = ""
        folder = Path(said).parent.parent / "bin"
        if (folder / LEFT_OUT).is_file():
            return {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ.get('PATH', '')}"}
    if any((Path(p) / LEFT_OUT).is_file() for p in os.get_exec_path()):
        return None
    raise RuntimeError(f"AutomatU's own database needs a file that comes with Git for Windows ({LEFT_OUT}), and it was not found: /setup installs Git")


def _run(program: str, *args: str, timeout: float = 60, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """One of Postgres's programs, with no window, holding none of this
    program's handles, and outside its job on Windows: a server started by an
    agent's MCP server must neither keep the agent's pipes open nor end with it."""
    b = programs()
    if b is None:
        raise RuntimeError('Postgres is not installed with AutomatU: pip install "automatu[local]"')
    exe = b / (program + (".exe" if sys.platform == "win32" else ""))
    with tempfile.TemporaryFile() as said:   # a file, not a pipe: the server would hold a pipe open
        how: dict = {"stdin": subprocess.DEVNULL, "stdout": said, "stderr": subprocess.STDOUT, "timeout": timeout, "env": env}
        if sys.platform == "win32":
            quiet = subprocess.CREATE_NO_WINDOW
            try:
                r = subprocess.run([str(exe), *args], creationflags=quiet | subprocess.CREATE_BREAKAWAY_FROM_JOB, **how)
            except PermissionError:          # a job that lets nothing out: started inside it
                r = subprocess.run([str(exe), *args], creationflags=quiet, **how)
        else:
            r = subprocess.run([str(exe), *args], start_new_session=True, **how)
        said.seek(0)
        r.stdout = said.read().decode("utf-8", "replace").strip()
    return r


def running() -> bool:
    return made() and _run("pg_ctl", "-D", str(data()), "status").returncode == 0


@contextmanager
def _alone(until: float):
    """Held by one program at a time while it starts the database, the others
    waiting here: two starts at once are turned away by the log the first one
    holds, at once or after 30 seconds. Let go when its program ends, however
    it ends."""
    with (home() / "db.starting").open("a+b") as f:
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > until:
                    raise RuntimeError("another program is still starting AutomatU's own database: try again in a moment. "
                                       f"Its log is {log()}") from None
                time.sleep(0.2)
        yield


def start() -> None:
    """Starts the database made here and waits until it takes connections.
    Started by several programs at once, it is started once."""
    if not made():
        raise RuntimeError("AutomatU has no database of its own on this PC yet: make it with 'automatu db create'")
    env, until = _env(), time.monotonic() + START_TIMEOUT
    with _alone(until + START_TIMEOUT):
        since = log().stat().st_size if log().exists() else 0
        why, final = "", False
        # Asked, not taken from pg_ctl: just after a crash it can read the old
        # server's 'ready' as the new one's.
        while not _ready(until):
            # However slow the PC, never given up on before it was tried once.
            if final or time.monotonic() > until and (why or running()):
                why = why[-300:] or "it is running but takes no connections"
                raise RuntimeError(f"AutomatU's own database would not start: {why} - its log is {log()}")
            r = _run("pg_ctl", "-D", str(data()), "-l", str(log()), "-w", "-t", str(START_TIMEOUT), "start", timeout=START_TIMEOUT + 20, env=env)
            said = _last_error(since)
            why = said or " ".join(r.stdout.split()) or f"pg_ctl ended with {r.returncode}"
            # Tried again when the server itself said nothing - another start of
            # it, from outside this lock, holds its log - and when it met the old
            # server's lock file or shared memory, still going away after a crash.
            final = bool(r.returncode and said and not re.search("shared memory|lock file", said))
            if r.returncode and not final:
                time.sleep(0.5)


def _last_error(since: int) -> str:
    """The last thing the server said went wrong, in what its log took since
    then: an older line is about something else, and was once given as the
    reason a start had failed."""
    try:
        with log().open("rb") as f:
            f.seek(since)
            said = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    return next((ln for ln in reversed(said) if re.search("FATAL|PANIC", ln)), "")


def _ready(until: float) -> bool:
    """Whether it takes connections, waiting while another program's start of
    it is still on its way."""
    while not _answers():
        if time.monotonic() > until or not running():
            return False
        time.sleep(0.3)
    return True


def stop() -> bool:
    """Stops it, every write kept. False when it was not running."""
    if not running():
        return False
    r = _run("pg_ctl", "-D", str(data()), "-m", "fast", "-w", "stop", timeout=90)
    if r.returncode:
        raise RuntimeError("AutomatU's own database would not stop: " + r.stdout[-300:])
    return True


def listening() -> bool:
    """Whether anything is at its port, told quickly: Windows takes seconds to
    refuse a connection."""
    try:
        socket.create_connection(("127.0.0.1", port()), timeout=0.5).close()
        return True
    except OSError:
        return False


def _answers() -> bool:
    return _run("pg_isready", "-h", "127.0.0.1", "-p", str(port())).returncode == 0


def wake(url: str) -> bool:
    """Starts the database made here if url is its address and nothing there
    takes connections, and waits until it does. True when that was needed."""
    if not serves(url) or (listening() and _answers()):
        return False
    start()
    return True


def check(conn: psycopg.Connection, url: str) -> None:
    """Refuses another Postgres answering at this database's address, such as
    the container it was copied from: AutomatU would go on writing to the old
    copy, and what it wrote would be missing from this one."""
    if not serves(url):
        return
    there = conn.execute("SHOW data_directory").fetchone()[0]
    if os.path.normcase(os.path.abspath(there)) != os.path.normcase(os.path.abspath(data())):
        raise RuntimeError(
            f"another Postgres is answering at 127.0.0.1:{port()}, where AutomatU's own database belongs ({data()}). "
            "Stop it first; if it is the old container, with 'docker stop automatu-pg'.")


def create(url: str) -> Path:
    """Makes the database once, for the user, password, port and name in url,
    and starts it. Refuses a folder that already holds anything. It is made
    whole in db.part, beside its place, and only then renamed: a try that was
    interrupted never leaves half of one that looks finished (t-b70a1f3a9a)."""
    from .setup import patiently
    at = conninfo_to_dict(url)
    user, password, name = at.get("user"), at.get("password"), at.get("dbname")
    if at.get("host") not in LOCAL:
        raise ValueError("AutomatU's own database is only for this PC: AUTOMATU_DB_URL must name 127.0.0.1")
    if not (user and password and name):
        raise ValueError("AUTOMATU_DB_URL must name a user, a password and a database")
    env, d = _env(), data()
    part, secret = d.with_name(d.name + ".part"), d.with_name(d.name + ".part.key")
    d.parent.mkdir(parents=True, exist_ok=True)
    with _alone(time.monotonic() + 2 * START_TIMEOUT):
        if d.exists() and any(d.iterdir()):
            raise ValueError(f"there is already something in {d}, so nothing was made")
        _clear(part)
        try:
            with open(os.open(secret, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                f.write(password)
            r = _run("initdb", "-D", str(part), "-U", user, "--pwfile", str(secret), "--auth", "scram-sha-256", "--encoding", "UTF8",
                     "--locale", "C", "--locale-provider", "builtin", "--builtin-locale", "C.UTF-8", timeout=180, env=env)
        finally:
            secret.unlink(missing_ok=True)
        if r.returncode:
            raise RuntimeError("the database could not be made: " + r.stdout[-400:])
        with (part / "postgresql.conf").open("a", encoding="utf-8") as f:
            f.write(SETTINGS.format(port=int(at.get("port") or 5432)))
        if name != "postgres":
            _add_database(part, url, name, env)
        if d.exists():
            d.rmdir()                           # empty, as looked at above
        patiently(lambda: os.replace(part, d))
    start()
    with psycopg.connect(url, autocommit=True, connect_timeout=5) as c:
        check(c, url)
    return d


def _add_database(part: Path, url: str, name: str, env: dict[str, str] | None) -> None:
    """The database by its name, in the server still being made. That server
    runs on a port of its own for the moment this takes: on the one in url it
    would look like the finished one."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    since = log().stat().st_size if log().exists() else 0
    r = _run("pg_ctl", "-D", str(part), "-l", str(log()), "-o", f"-p {free}", "-w", "-t", str(START_TIMEOUT), "start", timeout=START_TIMEOUT + 20, env=env)
    if r.returncode:
        raise RuntimeError("the database could not be made: " + (_last_error(since) or " ".join(r.stdout.split()))[-400:])
    try:
        with psycopg.connect(url, dbname="postgres", port=free, autocommit=True, connect_timeout=5) as c:
            c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    finally:
        r = _run("pg_ctl", "-D", str(part), "-m", "fast", "-w", "stop", timeout=90)
    if r.returncode:
        raise RuntimeError("the database was made, but would not stop to be put in its place: " + r.stdout[-300:])


def _clear(part: Path) -> None:
    """Takes away what an interrupted try left. Postgres's programs go on for a
    while after the window they were begun in is closed: they are waited for,
    and a server one of them started is stopped."""
    import psutil

    from .setup import patiently, remove
    until, here = time.monotonic() + START_TIMEOUT, os.path.normcase(str(part))

    def busy() -> bool:
        return any((p.info["name"] or "").lower().split(".")[0] in ("initdb", "pg_ctl")
                   and here in (os.path.normcase(a) for a in p.info["cmdline"] or ()) for p in psutil.process_iter(["name", "cmdline"]))
    while busy():
        if time.monotonic() > until:
            raise RuntimeError(f"Postgres is still at work in {part}, from a try that was interrupted: try again in a moment")
        time.sleep(0.3)
    if (part / "postmaster.pid").exists():
        _run("pg_ctl", "-D", str(part), "-m", "immediate", "-w", "stop")
    patiently(lambda: remove(part))
    part.with_name(part.name + ".key").unlink(missing_ok=True)


def how_to_start(url: str) -> str:
    """What to do when nothing answers at url, by whose database it is."""
    if serves(url):
        return f"It is AutomatU's own: 'automatu db start' starts it, and its log is {log()}."
    if conninfo_to_dict(url).get("host") not in LOCAL:
        return "Check that server, or AUTOMATU_DB_URL."
    return ("Make AutomatU's own with 'automatu db create'; or, if yours runs in Docker, start Docker Desktop, "
            "then run 'docker start automatu-pg'.")
