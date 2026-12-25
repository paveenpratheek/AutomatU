"""AutomatU's data kept in one file before a new version changes it, and put back
from it (t-4c71602d61).

The data is read from one frozen view, so the servers may go on writing
meanwhile. A backup counts only once it was read back into a database beside
the real one and every table there held the same rows, by number and by
content. That copy is also what a new version is tried on (update.py).

A backup is a zip in the folder backups of AutomatU's own: data.dump, as
Postgres's pg_restore reads it, settings.json, and about.json, which says what
has to be in it.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import urllib.parse
import zipfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from . import localdb, settings, versions

KEPT = 3                       # backups on the disk; the older ones go
LONGEST = 3600                 # seconds
Say = Callable[[str, "float | None"], None]


def _quiet(text: str, bar: float | None = None) -> None:
    pass


def folder() -> Path:
    return settings.home() / "backups"


def kept() -> list[Path]:
    """The backups there are, the newest first: their names begin with when they were made."""
    return sorted(folder().glob("*.zip"), reverse=True)


def about(f: Path) -> dict:
    try:
        with zipfile.ZipFile(f) as z:
            return json.loads(z.read("about.json"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
        raise RuntimeError(f"{f} cannot be read as a backup of AutomatU: {e}") from None


# ------------------------------------------------------------------ one database

def beside(url: str, name: str) -> str:
    """The address of another database of the same server."""
    if "://" in url:
        return urllib.parse.urlunsplit(urllib.parse.urlsplit(url)._replace(path="/" + urllib.parse.quote(name)))
    return make_conninfo(url, dbname=name)


def _named(url: str) -> str:
    at = conninfo_to_dict(url)
    return str(at.get("dbname") or at.get("user"))


def _tool(program: str, url: str, *args: str) -> None:
    """pg_dump or pg_restore. The password goes in the environment: what a program was told is there for others to see."""
    at = conninfo_to_dict(url)
    r = localdb._run(program, "-h", str(at.get("host") or "127.0.0.1"), "-p", str(at.get("port") or 5432), "-U", str(at.get("user")),
                     "-d", str(at.get("dbname") or at.get("user")), "--no-password", *args, timeout=LONGEST,
                     env={**os.environ, "PGPASSWORD": str(at.get("password") or "")})
    if r.returncode:
        raise RuntimeError(" ".join(r.stdout.split())[-400:] or f"{program} ended with {r.returncode}")


def holds(c: psycopg.Connection) -> dict[str, list]:
    """What is in a database: how many rows each table has and one number made of
    all they say, in whatever order, and where each count of its own stands."""
    out: dict[str, list] = {}
    for (t,) in c.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1").fetchall():
        n, sum_ = c.execute(sql.SQL("SELECT count(*), sum(hashtextextended(row_::text, 0)::numeric) FROM {} AS row_").format(sql.Identifier(t))).fetchone()
        out[t] = [n, str(sum_ or 0)]
    for name, last in c.execute("SELECT sequencename, last_value FROM pg_sequences WHERE schemaname = 'public' ORDER BY 1").fetchall():
        out[f"count {name}"] = [last]
    return out


def changed_by(c: psycopg.Connection) -> list[str]:
    """The changes to how the data is kept that were made in it, by name."""
    if c.execute("SELECT to_regclass('public.applied_migrations')").fetchone()[0] is None:
        return []
    return [r[0] for r in c.execute("SELECT name FROM applied_migrations ORDER BY 1")]


def _admin(url: str) -> psycopg.Connection:
    return psycopg.connect(beside(url, "postgres"), autocommit=True, connect_timeout=10)


def drop(url: str, ending: str) -> None:
    """One of the copies made here taken away, never the database itself."""
    if not ending.startswith("_"):
        raise ValueError(ending)
    with _admin(url) as c:
        c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(_named(url) + ending)))


# ------------------------------------------------------------------ making one

def make(say: Say = _quiet, copy: str = "", keep: Path | None = None) -> Path:
    """A backup of the data as it is now, read back and compared. With copy, the
    database it was read back into stays, under the real one's name and that
    ending. keep is one that is about to be put back, which is not to go now."""
    url, now = settings.get("database"), datetime.now()
    name = f"{now:%Y-%m-%d %H.%M.%S} AutomatU {versions.mine()}"
    folder().mkdir(parents=True, exist_ok=True)
    for left in folder().glob("*ing.*"):                                    # from one that was interrupted
        if left.is_dir() and time.time() - left.stat().st_mtime > LONGEST:
            shutil.rmtree(left, ignore_errors=True)
    part = Path(tempfile.mkdtemp(dir=folder(), prefix="making."))
    try:
        dump = part / "data.dump"
        with psycopg.connect(url, connect_timeout=10) as c:
            c.isolation_level, c.read_only = psycopg.IsolationLevel.REPEATABLE_READ, True
            view = c.execute("SELECT pg_export_snapshot()").fetchone()[0]
            say("saving your data", None)
            _tool("pg_dump", url, "--format=custom", "--compress=1", f"--snapshot={view}", f"--file={dump}")
            says = {"automatu": versions.mine(), "made": now.astimezone().isoformat(timespec="seconds"), "database": _named(url),
                    "changes": changed_by(c), "holds": holds(c)}
        whole = part / "whole.zip"
        with zipfile.ZipFile(whole, "w", zipfile.ZIP_STORED) as z:          # the dump is packed already
            z.write(dump, "data.dump")
            if settings.file().is_file():
                z.write(settings.file(), "settings.json")
            z.writestr("about.json", json.dumps(says, indent=1))
        dump.unlink()
        say("reading the backup back", None)
        read_back(whole, copy or "_backup_tried")
        if not copy:
            drop(url, "_backup_tried")
        at = folder() / f"{name}.zip"
        os.replace(whole, at)
    except (OSError, psycopg.Error, zipfile.BadZipFile) as e:
        raise RuntimeError(f"the backup could not be made: {' '.join(str(e).split())}") from None
    finally:
        shutil.rmtree(part, ignore_errors=True)
    _tidy([at, *([keep] if keep else [])])
    return at


def still(f: Path) -> bool:
    """Whether the data is as it was when a backup was made."""
    with psycopg.connect(settings.get("database"), autocommit=True, connect_timeout=10) as c:
        return holds(c) == about(f)["holds"]


def read_back(f: Path, ending: str) -> None:
    """A backup made into a database beside the real one, and compared with what it has to hold."""
    url = settings.get("database")
    there, says = beside(url, _named(url) + ending), about(f)
    drop(url, ending)
    with _admin(url) as c:
        c.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(_named(url) + ending)))
    part = Path(tempfile.mkdtemp(dir=folder(), prefix="reading."))
    try:
        with zipfile.ZipFile(f) as z:
            z.extract("data.dump", part)
        _tool("pg_restore", there, "--exit-on-error", "--no-owner", str(part / "data.dump"))
        with psycopg.connect(there, autocommit=True, connect_timeout=10) as c:
            has = holds(c)
        if has != says["holds"]:
            wrong = sorted(k for k in {*has, *says["holds"]} if has.get(k) != says["holds"].get(k))
            raise RuntimeError(f"the backup does not hold what it should in {', '.join(wrong[:4])}")
    except BaseException:
        drop(url, ending)
        raise
    finally:
        shutil.rmtree(part, ignore_errors=True)


def _tidy(keep: list[Path]) -> None:
    """The last few are kept, and the one /update back would need however old it is."""
    need = {versions.before().get("backup"), *(f.name for f in keep)}
    for f in kept()[KEPT:]:
        if f.name not in need:
            f.unlink(missing_ok=True)


# ------------------------------------------------------------------ putting one back

def put_back(f: Path, say: Say = _quiet) -> None:
    """The data as it was in a backup. It is read back and compared beside the
    data there is, and only then takes its place, both names changed in one step."""
    url = settings.get("database")
    name = _named(url)
    say("reading the backup back", None)
    read_back(f, "_put_back")
    say("putting your data back as it was", None)
    drop(url, "_replaced")
    with _admin(url) as c:
        until = time.monotonic() + 30
        while True:
            try:
                with c.transaction():
                    # Whoever is connected, such as an agent, is cut off and connects again to what is there then.
                    c.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = ANY(%s) AND pid <> pg_backend_pid()", ([name, name + "_put_back"],))
                    c.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(sql.Identifier(name), sql.Identifier(name + "_replaced")))
                    c.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(sql.Identifier(name + "_put_back"), sql.Identifier(name)))
                break
            except psycopg.errors.ObjectInUse:
                if time.monotonic() > until:
                    raise RuntimeError("another program keeps using the database, so your data was left as it is") from None
                time.sleep(0.3)
    drop(url, "_replaced")
