"""AutomatU's own Postgres (t-3609e85ad5), made for real in a temporary folder on
a free port: never the user's own database, and never its port."""
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import psycopg
import pytest

from automatu import localdb, store

pytestmark = pytest.mark.skipif(localdb.programs() is None, reason="pixeltable-pgserver is not installed")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ordinary_path() -> str:
    """The PATH of an ordinary window on Windows, which has none of Git's inner folders."""
    if sys.platform != "win32":
        return os.environ["PATH"]
    return os.pathsep.join([r"C:\Windows\System32", r"C:\Windows", str(Path(shutil.which("node") or sys.executable).parent)])


@pytest.fixture(scope="module")
def own(tmp_path_factory):
    """A database of its own under a folder with a space in its name, as the
    user's folders have, made and run with the PATH of an ordinary window."""
    before = {k: os.environ.get(k) for k in ("AUTOMATU_HOME", "AUTOMATU_DB_URL", "PATH")}
    os.environ["PATH"] = ordinary_path()
    store.close()
    os.environ["AUTOMATU_HOME"] = str(tmp_path_factory.mktemp("own db"))
    url = os.environ["AUTOMATU_DB_URL"] = f"postgresql://automatu:test@127.0.0.1:{free_port()}/automatu"
    try:
        localdb.create(url)
        yield url
    finally:
        store.close()
        localdb.stop()
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def test_it_is_made_with_a_password_and_takes_every_migration(own):
    assert store.migrate()
    assert store.db().execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
    assert localdb.port() == int(own.rsplit(":", 1)[1].split("/")[0])
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(own.replace(":test@", ":wrong@"), connect_timeout=5)
    kept = dict(store.db().execute("SELECT name, setting FROM pg_settings WHERE name IN "
                                   "('listen_addresses','wal_sync_method','io_method','fsync','TimeZone')").fetchall())
    assert kept == {"TimeZone": "UTC", "listen_addresses": "127.0.0.1", "wal_sync_method": "fsync", "io_method": "sync", "fsync": "on"}


def test_older_data_is_saved_before_a_new_version_changes_it_and_without_that_it_is_left_alone(own, monkeypatch, tmp_path):
    from automatu import backup
    shutil.copytree(store.MIGRATIONS, tmp_path / "later")
    (tmp_path / "later" / "900-later.sql").write_text("CREATE TABLE later (n int); INSERT INTO later VALUES (1);")
    monkeypatch.setattr(store, "MIGRATIONS", tmp_path / "later")
    monkeypatch.setattr(backup, "make", lambda: (_ for _ in ()).throw(RuntimeError("the disk is full")))
    is_there = lambda: store.db().execute("SELECT to_regclass('later') IS NOT NULL").fetchone()[0]
    with pytest.raises(RuntimeError, match="the disk is full"):
        store.migrate()
    assert not is_there()
    monkeypatch.undo()
    monkeypatch.setattr(store, "MIGRATIONS", tmp_path / "later")
    assert store.migrate() == ["900-later.sql"] and is_there() and store.migrate() == [] and not backup.still(backup.kept()[0])
    [kept] = backup.kept()
    assert "900-later.sql" not in backup.about(kept)["changes"] and "later" not in backup.about(kept)["holds"]
    store.close()
    from automatu import cli
    assert cli.main(["db", "restore", str(kept)]) == 0 and len(backup.kept()) == 2
    assert not is_there() and backup.still(kept) and store.db().execute("SELECT count(*) FROM pg_database WHERE datname LIKE 'automatu%'").fetchone()[0] == 1


def test_a_backup_that_does_not_read_back_the_same_is_not_one(own):
    import json
    import zipfile

    from automatu import backup
    store.migrate()
    kept = backup.make()
    with zipfile.ZipFile(kept) as z:
        dump, about = z.read("data.dump"), json.loads(z.read("about.json"))
    about["holds"]["binding"][0] += 1
    with zipfile.ZipFile(kept, "w") as z:
        z.writestr("data.dump", dump)
        z.writestr("about.json", json.dumps(about))
    store.close()
    with pytest.raises(RuntimeError, match="does not hold what it should in binding"):
        backup.put_back(kept)
    kept.write_bytes(kept.read_bytes()[:-400])
    with pytest.raises(RuntimeError, match="cannot be read as a backup"):
        backup.put_back(kept)
    assert store.db().execute("SELECT count(*) FROM applied_migrations").fetchone()[0], "the data there is stays when a backup is no good"


@pytest.mark.skipif(sys.platform != "win32", reason="only its package for Windows lacks a file")
def test_without_git_it_is_said_what_is_missing_and_nothing_is_made(own, monkeypatch, tmp_path):
    from automatu import servers
    monkeypatch.setattr(servers, "program", lambda name: None)
    monkeypatch.setenv("AUTOMATU_HOME", str(tmp_path / "new"))
    with pytest.raises(RuntimeError, match="comes with Git for Windows"):
        localdb.create(own)
    assert not (tmp_path / "new").exists()


@pytest.mark.parametrize("reached", ["PG_VERSION", "postmaster.opts"])       # as its files are written, and as its server first runs
def test_interrupted_it_never_looks_finished_and_the_next_try_begins_again(monkeypatch, tmp_path, reached):
    home, url = tmp_path / "a home", f"postgresql://automatu:test@127.0.0.1:{free_port()}/automatu"
    monkeypatch.setenv("AUTOMATU_HOME", str(home))
    monkeypatch.setenv("PATH", ordinary_path())
    window = subprocess.Popen([sys.executable, "-c", "import sys; from automatu import localdb; localdb.create(sys.argv[1])", url])
    until = time.monotonic() + 60
    while not (home / "db.part" / reached).exists():
        assert window.poll() is None and time.monotonic() < until
        time.sleep(0.02)
    window.kill()                    # as the X of its window does: what Postgres had begun goes on by itself
    window.wait()
    assert not localdb.made() and not (home / "db").exists()
    try:
        localdb.create(url)
        with psycopg.connect(url, connect_timeout=5) as c:
            assert c.execute("SELECT current_database()").fetchone() == ("automatu",)
        assert sorted(f.name for f in home.iterdir()) == ["db", "db.log", "db.starting"], "nothing is left of the first try"
    finally:
        localdb.stop()


def test_a_folder_that_holds_anything_is_never_made_over(own):
    with pytest.raises(ValueError, match="nothing was made"):
        localdb.create(own)


def test_stopped_it_starts_by_itself_on_the_next_question_and_holds_what_was_written(own):
    store.db().execute("CREATE TABLE kept (i int)")
    store.db().execute("INSERT INTO kept VALUES (7)")
    store.close()
    assert localdb.stop() is True
    assert localdb.running() is False and localdb.stop() is False
    assert store.db().execute("SELECT i FROM kept").fetchone() == (7,)


def test_killed_it_comes_back_with_every_confirmed_write(own):
    c = store.db()
    c.execute("CREATE TABLE written (i int)")
    for i in range(300):
        c.execute("INSERT INTO written VALUES (%s)", (i,))
    pid = int((localdb.data() / "postmaster.pid").read_text().split()[0])
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, check=True)
    else:
        os.kill(pid, 9)
    store.close()
    assert store.db().execute("SELECT count(*) FROM written").fetchone() == (300,)


def test_two_programs_starting_it_at_once_both_find_it_up(own):
    store.close()
    localdb.stop()
    wrong = []

    def go():
        try:
            localdb.start()
            psycopg.connect(own, connect_timeout=5).close()
        except Exception as e:      # said by the test, not lost in the thread
            wrong.append(e)
    both = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in both]
    [t.join(90) for t in both]
    assert wrong == []


BUSY = "waiting for server to start....The process cannot access the file because it is being used by another process.\n stopped waiting"


def test_after_a_restart_programs_starting_it_together_all_find_it_up(own):
    """As when the PC is restarted and Claude and AutomatU's page open in the
    same moment: the server was ended, not stopped, and left its old lock file."""
    ask = "import psycopg, sys; from automatu import localdb; localdb.start(); psycopg.connect(sys.argv[1], connect_timeout=5).close(); print('up')"
    for gap in (0.0, 0.1):
        store.close()
        pid = (localdb.data() / "postmaster.pid").read_text().split()[0]
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, check=True)
        else:
            os.kill(int(pid), 9)
        programs = []
        for _ in range(3):
            programs.append(subprocess.Popen([sys.executable, "-c", ask, own], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                             text=True, cwd=Path(localdb.__file__).parent.parent))
            time.sleep(gap)
        assert [p.communicate(timeout=90)[0].strip()[-300:] for p in programs] == ["up"] * 3


def test_a_start_that_met_another_ones_waits_for_it(own, monkeypatch):
    """The other program holds the log, and has not written its lock file yet."""
    store.close()
    localdb.stop()
    real, starts = localdb._run, []

    def run(program, *args, **how):
        if args[-1:] == ("start",):
            starts.append(1)
            if len(starts) == 1:
                return subprocess.CompletedProcess(args, 1, BUSY)
        return real(program, *args, **how)
    monkeypatch.setattr(localdb, "_run", run)
    localdb.start()
    psycopg.connect(own, connect_timeout=5).close()


def test_a_start_that_fails_gives_its_own_reason_not_an_old_line_of_the_log(own, monkeypatch):
    store.close()
    localdb.stop()
    for tries in range(50):                 # Windows can hold the log a moment after the last program using it has ended
        try:
            with localdb.log().open("a", encoding="utf-8") as f:
                f.write('2026-12-22 13:45:03.211 IST [3640] FATAL:  database "long_gone" does not exist\n')
            break
        except PermissionError:
            if tries == 49:
                raise
            time.sleep(0.2)
    real = localdb._run
    monkeypatch.setattr(localdb, "START_TIMEOUT", 2)
    monkeypatch.setattr(localdb, "_run", lambda program, *args, **how:
                        subprocess.CompletedProcess(args, 1, BUSY) if args[-1:] == ("start",) else real(program, *args, **how))
    with pytest.raises(RuntimeError, match="being used by another process") as e:
        localdb.start()
    assert "long_gone" not in str(e.value)


def test_starting_it_while_it_runs_returns_at_once(own):
    localdb.start()
    began = time.monotonic()
    localdb.start()
    assert time.monotonic() - began < 10       # the log it holds once kept a second start waiting for 30 s


def test_it_outlives_the_program_that_started_it_and_holds_none_of_its_pipes(own):
    store.close()
    localdb.stop()
    r = subprocess.run([sys.executable, "-c", "from automatu import store; store.db(); print('up')"], capture_output=True,
                       text=True, timeout=60, cwd=Path(localdb.__file__).parent.parent)      # returns only once its pipes close
    assert r.stdout.strip() == "up", r.stderr
    assert localdb.running()


def test_another_postgres_at_its_address_is_refused(own, monkeypatch, tmp_path):
    """The container it was copied from, started again, would take AutomatU's
    writes and leave its own database behind."""
    conf = localdb.data() / "postgresql.conf"
    elsewhere = tmp_path / "db"
    elsewhere.mkdir()
    (elsewhere / "PG_VERSION").write_text("18")
    (elsewhere / "postgresql.conf").write_text(conf.read_text(encoding="utf-8"), encoding="utf-8")
    store.close()
    monkeypatch.setenv("AUTOMATU_HOME", str(tmp_path))
    with pytest.raises(RuntimeError, match="another Postgres is answering"):
        store.db()
    store.close()


def test_with_no_database_made_here_any_postgres_is_used_as_before(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTOMATU_HOME", str(tmp_path))
    url = f"postgresql://automatu:automatu@127.0.0.1:{free_port()}/automatu"
    assert localdb.serves(url) is False and localdb.wake(url) is False
    monkeypatch.setenv("AUTOMATU_DB_URL", url)
    store.close()
    with pytest.raises(RuntimeError, match="automatu db create.*docker start automatu-pg"):
        store.db()
    assert "Check that server" in localdb.how_to_start("postgresql://a:pass@example.com:5432/x")
