"""Tests that need the store run against a database of their own, made fresh for
each test session, never the store's real one (t-bee1ba60cb), on the same
server: AutomatU's own, started if it is not running, or the container."""
import importlib.util
import os
import tempfile

import psycopg
import pytest

from automatu import settings

# The tests know nothing of this PC's own settings, but for where the database
# they share the server of is kept.
OWN = settings.home()
os.environ["AUTOMATU_SETTINGS"] = os.path.join(tempfile.mkdtemp(prefix="automatu-tests-"), "settings.json")

# Work Desks' two servers are named only where it is installed, which is looked
# at once. The tests are the same on every PC: without the two, but for those
# that put them in.
with pytest.MonkeyPatch.context() as here:
    find = importlib.util.find_spec
    here.setattr(importlib.util, "find_spec", lambda name, package=None: None if name == "workdesks" else find(name, package))
    from automatu import servers

ADMIN = "postgresql://automatu:automatu@127.0.0.1:5433/automatu"
TEST_DB = os.environ.get("AUTOMATU_TEST_DB", "automatu_test")   # another name lets parts of the suite run side by side


@pytest.fixture(scope="session")
def store():
    from automatu import localdb
    with pytest.MonkeyPatch.context() as here:
        here.setenv("AUTOMATU_HOME", str(OWN))
        localdb.wake(ADMIN)
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB}")
        admin.execute(f"CREATE DATABASE {TEST_DB}")
    os.environ["AUTOMATU_DB_URL"] = f"postgresql://automatu:automatu@127.0.0.1:5433/{TEST_DB}"
    from automatu import store as s
    s.close()
    s.migrate()
    yield s
    s.close()


@pytest.fixture
def work_desks(monkeypatch):
    """Work Desks' two among the servers, as on a PC that has Work Desks."""
    from automatu import commands, terminal
    everyone = (*servers.SERVERS, *servers.WORK_DESKS)
    for m in (servers, commands, terminal):
        monkeypatch.setattr(m, "SERVERS", everyone)
    monkeypatch.setattr(commands, "IDS", [s.id for s in everyone])
    for s in servers.WORK_DESKS:
        monkeypatch.setitem(servers.BY_ID, s.id, s)
    return everyone
