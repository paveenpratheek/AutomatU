"""/update for real, on a PC of the test's own: a first version as the install
line leaves it, a place that gives out releases as GitHub does, and a database
made here. Every version is this source with another number; what makes it a good
or a bad one is changed in it.

Every server has a port of the test's own, looked at before the first one
starts, and only the three it starts are stopped, each by its name: the servers
of whoever runs this are never asked, stopped or started (t-75101e2fda)."""
from __future__ import annotations

import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import venv
import zipfile
from pathlib import Path

import psutil
import pytest

from automatu import localdb, servers, update, versions
from test_servers import free_ports
from test_setup import git

ROOT = Path(__file__).parents[1]
ENTRY = "import sys; from automatu.versions import main; sys.exit(main())"      # what the command automatu runs
OURS = ("database", "automatu", "gitx")                                         # the servers the test starts

# Stands in for uv, as far as AutomatU asks it anything.
UV = '''
import io, sys, urllib.request, venv, zipfile
from pathlib import Path
if sys.argv[1] == "venv":
    venv.create(sys.argv[-1])
else:
    at = Path(sys.argv[sys.argv.index("--python") + 1]).parents[1] / "Lib" / "site-packages"
    zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(sys.argv[-1].split(" @ ")[1]).read())).extractall(at)
    (at / "others.pth").write_text(OTHERS)
'''


# ------------------------------------------------------------------ what needs no PC

def test_versions_are_compared_as_numbers():
    assert versions.number("0.10.0") > versions.number("0.9.9") and versions.number("1.0") == versions.number("1.0.0")


def test_what_worked_before_is_what_nothing_was_said_against(monkeypatch):
    from automatu import doctor
    monkeypatch.setattr(doctor, "checks", lambda: iter([("gitx", False, "without its packages"), ("ollama", None, "stopped"), ("gitx", True, "answers"), ("database", True, "answers")]))
    assert update._working() == ["database"] and update._not_working(["gitx", "database"]) == {"gitx": "without its packages"}


def test_a_version_that_is_asked_ends_with_the_one_that_asks():
    asks = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    asked = subprocess.Popen([sys.executable, "-c", f"import time; from automatu import update; update._ends_with({asks.pid}); print('waits', flush=True); time.sleep(60)"],
                             cwd=ROOT, stdout=subprocess.PIPE, text=True)
    assert asked.stdout.readline() == "waits\n" and asked.poll() is None
    asks.kill()
    asks.wait(15)                     # Linux lists a program that has ended until its end is asked for
    assert asked.wait(15) == 1


def test_what_is_new_is_told_in_a_few_plain_lines():
    notes = ("## AutomatU 0.2.0\r\n\r\nWords before.\r\n\r\n### What is new\r\n\r\n* **/update** brings the [newest](https://example.com) version\r\n"
             "- `status` is faster\r\n\r\n### Install\r\n\r\nnot this")
    assert update.news(notes) == ["- /update brings the newest version", "- status is faster"]
    assert update.news("Just a line.\n\n## Install\nnot this") == ["Just a line."] and update.news("") == []


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATU_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("AUTOMATU_SETTINGS", str(tmp_path / "home" / "settings.json"))
    return tmp_path / "home"


def installed(at: Path, version: str) -> Path:
    exe = versions.python(at)
    exe.parent.mkdir(parents=True)
    exe.touch()
    d = at / ("Lib/site-packages" if sys.platform == "win32" else "lib/python3.12/site-packages") / f"automatu-{version}.dist-info"
    d.mkdir(parents=True)
    (d / "RECORD").touch()
    return at


def test_the_command_starts_the_version_chosen_until_the_install_line_is_run_again(home, tmp_path, monkeypatch):
    first = installed(tmp_path / "tool", "1.0")
    monkeypatch.setattr(sys, "prefix", str(first))
    assert versions.in_use() == first and versions.before() == {} and versions.news() == ""
    second = installed(home / "versions" / "1.1", "1.1")
    versions.choose("1.1", second, {"version": "1.0", "folder": str(first), "backup": "a.zip", "changed": True, "apps": {}})
    assert versions.in_use() == second and versions.before()["version"] == "1.0"
    monkeypatch.setattr(sys, "prefix", str(second))
    assert versions.base() == first and versions.in_use() == second
    assert versions.news() == "AutomatU 1.1 is in use. /update back returns to 1.0." and versions.news() == "", "said once"
    versions.choose("1.1", second, {"version": "1.0", "folder": str(first), "backup": "a.zip", "changed": True, "apps": {}})
    versions.waited(["/start all", "/status"])
    assert versions.news().endswith("returns to 1.0. Not run yet: /start all, /status.") and "waited" not in versions._read(), "what was typed while the update worked is not lost in silence"
    with pytest.raises(RuntimeError, match="in use"):
        versions.remove(second)
    monkeypatch.setattr(sys, "prefix", str(first))
    f = next(first.rglob("RECORD"))
    os.utime(f, (time.time() + 60, time.time() + 60))
    assert versions.in_use() == first and versions.before() == {}, "what the install line brought last is in use"


def test_a_version_whose_folder_is_gone_leaves_the_first_one_in_use(home, tmp_path, monkeypatch):
    first = installed(tmp_path / "tool", "1.0")
    monkeypatch.setattr(sys, "prefix", str(first))
    versions.choose("1.1", installed(home / "versions" / "1.1", "1.1"), None)
    shutil.rmtree(home / "versions" / "1.1")
    assert versions.in_use() == first


def test_only_the_version_in_use_and_the_one_before_are_kept(home, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(installed(tmp_path / "tool", "1.0")))
    old, was, now = (installed(home / "versions" / v, v) for v in ("1.1", "1.2", "1.3"))
    versions.choose("1.3", now, {"version": "1.2", "folder": str(was), "backup": "", "changed": False, "apps": {}})
    versions.tidy()
    assert sorted(p.name for p in versions.folder().iterdir()) == ["1.2", "1.3"] and not old.exists()


def test_an_automatu_that_runs_from_its_source_is_left_to_git(home):
    said = []

    class Out:
        def line(self, key, mark="", name="", text="", bar=None):
            said.append((mark, text))
    assert versions.source() == ROOT and update.update([], Out())
    assert f'version = "{versions.mine()}"' in (ROOT / "pyproject.toml").read_text(), "not the one pip noted long ago"
    assert said == [("on", f"AutomatU runs from its source here, in {ROOT}, so Git brings a new version. Nothing was changed.")]


# ------------------------------------------------------------------ the PC

real = pytest.mark.skipif(sys.platform != "win32" or localdb.programs() is None or not servers.program("node"),
                          reason="it needs Windows, Postgres's programs and Node.js")


class Releases:
    """What GitHub gives out: the newest version's name and words, and each version as a zip."""

    def __init__(self):
        self.newest, self.zips, me = "", {}, self

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                newest = {"tag_name": f"v{me.newest}", "body": f"## What is new\n- All of {me.newest}"}
                body = json.dumps(newest).encode() if self.path == "/latest" else me.zips[self.path.removeprefix("/v").removesuffix(".zip")]
                self.send_response(200)
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.at = f"http://127.0.0.1:{self.server.server_port}"


class PC:
    def __init__(self, root: Path):
        self.root, self.releases = root, Releases()
        self.home, self.tool = root / "home", root / "uv tools" / "automatu"
        # What AutomatU needs is taken from where this runs, after the version's own.
        self.others = "".join(f"import site; site.addsitedir({p!r})\n" for p in sys.path if p.endswith("site-packages"))
        self.others += "import sys; sys.modules['workdesks'] = None\n"          # a release does not have it, also where the tests run beside it
        self.ports = dict(zip(("database", "ollama", "automatu", "gitx", "studio", "notex", "ragx", "canvasx"), free_ports(8)))
        self._make_gitx()
        user, has, studio = root / "user", root / "has", root / "studio folder"
        for d in (user, has, studio, self.home):
            d.mkdir()
        (has / "uv.py").write_text(UV.replace("OTHERS", repr(self.others)))
        (has / "uv.cmd").write_text(f'@"{sys.executable}" "{has / "uv.py"}" %*\n')
        # CanvasX Studio is in a folder of the user's own, which also gives its ports: nothing runs there.
        (studio / "studio.config.json").write_text(json.dumps({"ports": {k: self.ports[k] for k in ("studio", "notex", "ragx", "canvasx")}, "dataDir": str(root / "data")}))
        (self.home / "settings.json").write_text(json.dumps({
            "database": f"postgresql://automatu:test@127.0.0.1:{self.ports['database']}/automatu", "ollama": f"http://127.0.0.1:{self.ports['ollama']}", "studio": str(studio)}))
        keep = {k: v for k, v in os.environ.items() if not k.startswith(("AUTOMATU_", "GITX_", "UV_")) and k not in ("OLLAMA_URL", "PYTHONPATH", "NOTEX_RUNTIME")}
        self.env = {**keep, "AUTOMATU_HOME": str(self.home), "AUTOMATU_PORT": str(self.ports["automatu"]), "GITX_BROKER_PORT": str(self.ports["gitx"]),
                    "AUTOMATU_RELEASES": self.releases.at, "USERPROFILE": str(user), "CLAUDE_CONFIG_DIR": str(user), "PATH": f"{has}{os.pathsep}{os.environ['PATH']}",
                    "PYTHONUTF8": "1", "TERMANAGER_URL": "http://127.0.0.1:9"}
        venv.create(self.tool)
        lib = self.tool / "Lib" / "site-packages"
        zipfile.ZipFile(io.BytesIO(self.version("1.0", "1.0.0"))).extractall(lib)
        (lib / "others.pth").write_text(self.others)
        (self.tool / "uv-receipt.toml").touch()
        said = json.loads(self.runs("import json; from automatu import servers; print(json.dumps({s.id: servers.port(s.id) for s in servers.SERVERS}))"))
        assert said == self.ports, "a server would be looked for at a port that is not the test's own"

    def _make_gitx(self) -> None:
        """A GitX with two versions, given out as GitHub does."""
        at = self.gitx = self.root / "from" / "gitx"
        (at / "mcp").mkdir(parents=True)
        shutil.copy(Path(__file__).parent / "stand_in_gitx.js", at / "mcp" / "broker.js")
        (at / "mcp" / "server.js").write_text("")
        (at / ".gitignore").write_text("node_modules/\n.gitx/\n")
        needs, ws = {"ws": "file:ws.tgz"}, json.dumps({"name": "ws", "version": "1.0.0"}).encode()       # its one package comes with it: nothing is asked of the internet
        with tarfile.open(at / "ws.tgz", "w:gz") as z:
            said = tarfile.TarInfo("package/package.json")
            said.size = len(ws)
            z.addfile(said, io.BytesIO(ws))
        (at / "package-lock.json").write_text(json.dumps({"name": "gitx", "version": "1.0.0", "lockfileVersion": 3, "packages": {
            "": {"name": "gitx", "version": "1.0.0", "dependencies": needs}, "node_modules/ws": {"version": "1.0.0", "resolved": "file:ws.tgz"}}}))
        git(at, "init", "--quiet")
        git(at, "config", "uploadpack.allowAnySHA1InWant", "true")
        self.gitx_at = {}
        for v in ("1.0.0", "2.0.0"):
            (at / "package.json").write_text(json.dumps({"name": "gitx", "version": "1.0.0", "type": "module", "description": v, "dependencies": needs}))
            git(at, "add", "-A")
            git(at, "commit", "--quiet", "-m", v)
            self.gitx_at[v] = git(at, "rev-parse", "HEAD")

    def version(self, v: str, gitx: str, migration: str = "", **changed: str) -> bytes:
        """This source as a version, with a change to how the data is kept, or lines put at the end of one of its files."""
        changed["setup"] = f"GITX = ({self.gitx.as_uri()!r}, {self.gitx_at[gitx]!r})"
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for d, to in ((ROOT / "automatu", "automatu"), (ROOT / "web", "automatu/web")):
                for f in d.rglob("*"):
                    if f.is_file() and not {"__pycache__", "node_modules"} & set(f.parts):
                        more = f"\n{changed[f.stem]}\n".encode() if to == "automatu" and f.suffix == ".py" and f.parent == d and f.stem in changed else b""
                        z.writestr(f"{to}/{f.relative_to(d).as_posix()}", f.read_bytes() + more)
            if migration:
                z.writestr("automatu/migrations/900-later.sql", migration)
            z.writestr(f"automatu-{v}.dist-info/METADATA", f"Metadata-Version: 2.1\nName: automatu\nVersion: {v}\n")
        return out.getvalue()

    def release(self, v: str, *a, **k) -> None:
        self.releases.newest, self.releases.zips[v] = v, self.version(v, *a, **k)

    def start(self, *words: str) -> subprocess.Popen:
        return subprocess.Popen([str(self.tool / "Scripts" / "python.exe"), "-P", "-c", ENTRY, *words], env=self.env, cwd=self.root, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8")

    def typed(self, *words: str, code: int = 0) -> str:
        p = self.start(*words)
        said = p.communicate(timeout=300)[0]
        assert p.returncode == code, said
        return " ".join(said.split())

    def runs(self, code: str) -> str:
        """Asked in the first version's own Python."""
        r = subprocess.run([str(self.tool / "Scripts" / "python.exe"), "-P", "-c", code], env=self.env, cwd=self.root, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout.strip()

    def data(self) -> str:
        return self.runs("import psycopg; from automatu import backup, settings\n"
                         "with psycopg.connect(settings.get('database'), autocommit=True) as c: print(backup.holds(c))")

    def jobs(self) -> str:
        """The cards' jobs, or nothing while the database is stopped or changing hands."""
        import psycopg
        try:
            with psycopg.connect(f"postgresql://automatu:test@127.0.0.1:{self.ports['database']}/automatu", connect_timeout=3) as c:
                return str(c.execute("SELECT job FROM plan_card").fetchall())
        except psycopg.Error:
            return ""

    def card(self, job: str) -> None:
        self.runs(f"from automatu import planner; from automatu.models import LibraryCard\nplanner.add_cards([LibraryCard(project='Made up', job={job!r}, method='by hand')])")

    def up(self) -> set[str]:
        said = self.typed("status")
        return {w for w in self.ports if f"■ {w} running" in said}

    def gitx_is(self) -> str:
        try:
            return json.loads((self.home / "apps" / "gitx" / "package.json").read_text())["description"]
        except OSError:
            return ""


@pytest.fixture(scope="module")
def pc(tmp_path_factory):
    pc = PC(tmp_path_factory.mktemp("a pc"))
    try:
        pc.typed("db", "create")
        pc.runs("from automatu import settings, setup, store; setup.get_gitx(lambda *a: None, settings.apps() / 'gitx'); store.migrate()")
        (pc.home / "apps" / "gitx" / ".gitx").mkdir()
        (pc.home / "apps" / "gitx" / ".gitx" / "mine.txt").write_text("of the user")
        pc.card("first")
        pc.typed("start", "automatu", "gitx")
        assert pc.up() == set(OURS)
        yield pc
    finally:
        pc.typed("stop", *OURS, "--yes")
        pc.releases.server.shutdown()


@real
def test_nothing_newer_changes_nothing(pc):
    pc.release("1.0", "1.0.0")
    assert "You have the newest version, 1.0." in pc.typed("update")
    assert "There is no earlier version to go back to." in pc.typed("update", "back", code=1)
    pc.release("1.1", "1.0.0")
    assert "Nobody answered" in pc.typed("update", code=1) and not (pc.home / "versions").exists() and not (pc.home / "backups").exists()


@real
def test_a_version_that_loses_something_is_found_out_on_the_copy(pc):
    pc.release("1.1", "1.0.0", migration="DELETE FROM plan_card;")
    had = pc.data()
    said = pc.typed("update", "--yes", code=1)
    assert "Nothing was changed, and 1.0 goes on as before: on a copy of your data 1.1 does not find the same cards" in said, said
    assert "stopping" not in said and pc.data() == had and pc.up() == set(OURS)
    assert not any((pc.home / "versions").iterdir()) and len(list((pc.home / "backups").iterdir())) == 1, "the backup is kept"


@real
def test_a_version_that_does_not_start_gives_everything_back(pc):
    pc.release("1.2", "2.0.0", migration="UPDATE plan_card SET job = 'spoiled';", serve="raise SystemExit('broken on purpose')")
    had = pc.data()
    said = pc.typed("update", "--yes", code=1)
    assert "AutomatU 1.2 did not work here: automatu did not start: automatu ended as it started: broken on purpose" in said, said
    assert said.endswith("AutomatU 1.0 is back, with your data as it was."), said
    assert pc.data() == had and pc.up() == set(OURS) and pc.gitx_is() == "1.0.0"
    assert not any((pc.home / "versions").iterdir()) and [p.name for p in (pc.home / "apps").iterdir()] == ["gitx"]


@real
def test_a_stop_half_way_is_put_right_when_automatu_is_next_opened(pc):
    pc.release("1.3", "2.0.0", migration="UPDATE plan_card SET job = 'spoiled';", doctor="import time; time.sleep(600)")
    had, p = pc.data(), pc.start("update", "--yes")
    threading.Thread(target=p.stdout.read, daemon=True).start()
    until, log = time.monotonic() + 240, pc.home / "update.json"
    while not (pc.gitx_is() == "2.0.0" and "spoiled" in pc.jobs()):
        assert p.poll() is None and time.monotonic() < until, "it never came to where the new version has the data"
        time.sleep(1)
    below = [*psutil.Process(p.pid).children(recursive=True), psutil.Process(p.pid)]       # what this test started
    asked = [x for x in below if "automatu.update" in x.cmdline()]
    psutil.Process(json.loads(log.read_text())["pid"]).kill()        # as when its window is closed
    assert asked and not psutil.wait_procs(asked, 15)[1], "the new version does not work on alone"
    for x in below:                                                  # and as when the PC goes off
        try:
            x.kill()
        except psutil.NoSuchProcess:
            pass
    p.wait()
    new = subprocess.run([str(versions.python(pc.home / "versions" / "1.3")), "-P", "-m", "automatu.cli", "status"], env=pc.env, cwd=pc.root, capture_output=True, text=True)
    assert new.returncode == 1 and "was interrupted. Type automatu" in new.stderr and log.exists(), "one that is not in use yet leaves it to the one that is"
    said = pc.typed("status")
    assert "The change to AutomatU 1.3 was interrupted. Putting everything back as it was." in said and "AutomatU 1.0 is as it was before." in said, said
    assert pc.data() == had and pc.up() == set(OURS) and pc.gitx_is() == "1.0.0"
    assert not any("1.3" in " ".join(x.info["cmdline"] or ()) for x in psutil.process_iter(["cmdline"]) if str(pc.root) in " ".join(x.info["cmdline"] or ())), "nothing of it runs on"
    assert not log.exists() and "interrupted" not in pc.typed("status") and not any((pc.home / "versions").iterdir())


@real
def test_a_good_version_takes_over_and_the_one_before_can_come_back(pc):
    pc.release("1.4", "2.0.0", migration="ALTER TABLE plan_card ADD COLUMN later text NOT NULL DEFAULT 'new here';")
    had = pc.data()
    said = pc.typed("update", "--yes")
    for part in ("AutomatU 1.4 is out. You have 1.0.", "- All of 1.4", "read back and compared", "1.4 finds all of your data", "stays as it is, in a folder of your own",
                 "changed over, with its settings", "everything that worked still works", "AutomatU 1.4 is in use. /update back returns to 1.0."):
        assert part in said, said
    assert pc.up() == set(OURS) and pc.gitx_is() == "2.0.0"
    assert "new here" in pc.runs("from automatu.store import db; print(db().execute('SELECT later FROM plan_card').fetchone())")
    assert (pc.home / "apps" / "gitx" / ".gitx" / "mine.txt").read_text() == "of the user"
    server = psutil.Process(servers._listening()[pc.ports["automatu"]])
    assert any(str(pc.home / "versions" / "1.4") in p.exe() for p in (server, *server.parents())), "the new version is the one that serves"
    assert "You have the newest version, 1.4." in pc.typed("update")

    pc.card("second")
    since = pc.data()
    said = pc.typed("update", "back", "--yes")
    assert "AutomatU 1.0 is back. What you did since" in said, said
    assert pc.data() == had != since and pc.up() == set(OURS) and pc.gitx_is() == "1.0.0"
    kept = sorted((pc.home / "backups").glob("*.zip"))
    assert len(kept) == 3 and "AutomatU 1.4" in kept[-1].name, "the last three, and what was done since is the newest"
    with zipfile.ZipFile(kept[-1]) as z:
        assert json.loads(z.read("about.json"))["holds"]["plan_card"][0] == 2
