"""Tests that need the store run against a database of their own, made fresh for
each test session, never the store's real one (t-bee1ba60cb), on the same
server: AutomatU's own, started if it is not running, or the container."""
import os
import tempfile

import psycopg
import pytest

from automatu import settings

# The tests know nothing of this PC's own settings, but for where the database
# they share the server of is kept.
OWN = settings.home()
os.environ["AUTOMATU_SETTINGS"] = os.path.join(tempfile.mkdtemp(prefix="automatu-tests-"), "settings.json")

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
