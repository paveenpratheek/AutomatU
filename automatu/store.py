"""AutomatU's metadata store: Postgres with pgvector - its own (localdb.py), or
any other AUTOMATU_DB_URL names (docker-compose.yml) - through psycopg. It holds what AutomatU itself makes - bindings, embeddings, placements
and map snapshots - and never the code, commits, thoughts or canvas text they are
about, which stay in GitX and on the canvas (t-8e84306eed).

The schema is the files in automatu/migrations/, applied once each, in name order,
so each table arrives with the code that uses it (t-4f6e9e91e5). They are part of
the package, so an installed AutomatU - the Cloud Run image - carries them too.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

from . import localdb

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
DB_URL = os.environ.get("AUTOMATU_DB_URL", "postgresql://automatu:automatu@127.0.0.1:5433/automatu")
CONNECT_TIMEOUT = 5  # seconds: a database that is not running is reported, not waited on

_local = threading.local()


def db() -> psycopg.Connection:
    """This thread's connection, made on first use, so FastAPI's request threads
    never share one. Autocommit: each statement stands alone unless a caller
    opens a transaction block (t-3d55dc2ad0). AutomatU's own database is started
    first when it is not running (t-24f6dcef86)."""
    conn = getattr(_local, "conn", None)
    if conn is None or conn.closed:
        url = os.environ.get("AUTOMATU_DB_URL", DB_URL)
        try:
            conn = _connect(url)
        except psycopg.OperationalError as e:
            # Said plainly instead of waiting on a server that is not there (t-7dc873ddb6).
            where = url.rsplit("@", 1)[-1].split("/", 1)[0]
            raise RuntimeError(
                f"AutomatU's database is not answering at {where}. {localdb.how_to_start(url)} "
                f"({str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__})") from e
        try:
            localdb.check(conn, url)
        except BaseException:
            conn.close()
            raise
        try:
            register_vector(conn)
        except psycopg.ProgrammingError:
            pass  # the vector type is made by the first migration; registered again after it
        _local.conn = conn
    return conn


def _connect(url: str) -> psycopg.Connection:
    own = localdb.serves(url)
    if own and not localdb.listening():
        localdb.wake(url)
    try:
        return psycopg.connect(url, autocommit=True, connect_timeout=CONNECT_TIMEOUT)
    except psycopg.OperationalError:
        if not own:
            raise
        localdb.wake(url)       # still coming up, or going down after a crash: waited for, then asked again
    return psycopg.connect(url, autocommit=True, connect_timeout=CONNECT_TIMEOUT)


def close() -> None:
    conn = getattr(_local, "conn", None)
    if conn is not None and not conn.closed:
        conn.close()
    _local.conn = None


def migrate() -> list[str]:
    """Applies every migration not yet applied, each in its own transaction, and
    returns the names it applied."""
    files = sorted(MIGRATIONS.glob("*.sql"))
    if not files:
        # An install without them once applied nothing and started on an empty
        # database, failing later on a missing vector type.
        raise RuntimeError("AutomatU's migrations are missing: no .sql files in " + str(MIGRATIONS))
    conn = db()
    conn.execute("CREATE TABLE IF NOT EXISTS applied_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
    done = {r[0] for r in conn.execute("SELECT name FROM applied_migrations")}
    applied = []
    for f in files:
        if f.name in done:
            continue
        try:
            with conn.transaction():
                conn.execute(f.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO applied_migrations (name) VALUES (%s)", (f.name,))
        except psycopg.Error as e:
            raise RuntimeError("migration " + f.name + " failed: " + str(e)) from e
        applied.append(f.name)
    register_vector(conn)
    return applied
