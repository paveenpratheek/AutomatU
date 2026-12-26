"""Servers really started and stopped (t-7af844deb5): stand-ins for CanvasX
Studio and GitX, a database and an AutomatU of the tests' own, and Ollama with an empty
folder, all on free ports. This PC's own are never touched."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

from automatu import commands, doctor, localdb, servers, store

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


def free_ports(n: int) -> list[int]:
    held = [socket.socket() for _ in range(n)]
    for s in held:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in held]
    for s in held:
        s.close()
    return ports


class Said:
    def __init__(self):
        self.lines, self.asked, self.typed = {}, [], ""

    def line(self, key, mark="", name="", text="", bar=None):
        self.lines[key] = (mark, text)

    def ask(self, question, other=None):
        self.asked.append(question)
        return True

    def moving(self, id, how):
        pass

    def next(self, typed):
        self.typed = typed


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A PC of the tests' own, in a folder with a space in its name."""
    root = tmp_path / "a pc"
    studio = root / "studio folder"
    (studio / "studio").mkdir(parents=True)
    (studio / "package.json").write_text('{"type": "module"}')
    shutil.copy(Path(__file__).parent / "stand_in_studio.js", studio / "studio" / "start.js")
    gitx = root / "gitx folder"
    (gitx / "mcp").mkdir(parents=True)
    (gitx / "package.json").write_text('{"type": "module"}')
    shutil.copy(Path(__file__).parent / "stand_in_gitx.js", gitx / "mcp" / "broker.js")
    names = ("database", "ollama", "automatu", "gitx", "studio", "notex", "ragx", "canvasx")
    at = dict(zip(names, free_ports(8)))
    (studio / "studio.config.json").write_text(json.dumps({"ports": {k: at[k] for k in names[4:]}, "dataDir": str(root / "data")}))
    (root / "settings.json").write_text(json.dumps({"studio": str(studio), "gitx": str(gitx), "ollama": f"http://127.0.0.1:{at['ollama']}",
                                                    "database": f"postgresql://automatu:test@127.0.0.1:{at['database']}/automatu"}))
    monkeypatch.setenv("AUTOMATU_SETTINGS", str(root / "settings.json"))
    monkeypatch.setenv("AUTOMATU_HOME", str(root / "home"))
    monkeypatch.setenv("AUTOMATU_PORT", str(at["automatu"]))
    monkeypatch.setenv("GITX_BROKER_PORT", str(at["gitx"]))
    for name in ("AUTOMATU_DB_URL", "OLLAMA_URL", "GITX_DIR"):
        monkeypatch.delenv(name, raising=False)
    assert {k: servers.port(k) for k in names} == at, "the settings of this test, not of this PC"
    monkeypatch.root = root
    yield monkeypatch
    for id in ("ragx", "notex", "studio", "gitx", "automatu", "ollama"):
        servers._end(servers._listening().get(at[id]))


def running() -> set[str]:
    return {id for id, s in servers.look().items() if s.running}


@needs_node
def test_canvasx_studio_and_its_engines_started_from_the_command_line_go_on_after_it(pc):
    done = subprocess.run([sys.executable, "-m", "automatu.cli", "start", "studio"], capture_output=True, text=True, encoding="utf-8",
                          timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"■ ragx running on port {servers.port('ragx')}" in " ".join(done.stdout.split())
    seen = servers.look()
    assert running() == {"studio", "notex", "ragx", "canvasx"}
    assert all(s.ours for s in seen.values()), "known again as started from here, by another run of AutomatU"
    assert [id for id, s in seen.items() if s.by_studio] == ["notex", "ragx", "canvasx"]
    assert servers.last_lines("studio") == ["the stand-in is up"]
    out = Said()
    assert commands.run("/stop ragx", out) and not out.asked and running() == {"studio", "notex", "canvasx"}
    assert commands.run("/start ragx", out) and running() == {"studio", "notex", "ragx", "canvasx"}
    assert commands.run("/restart notex", out) and "ragx" in running() and "notex" in running()
    assert commands.run("/stop studio", out) and out.asked == ["notex, ragx and canvasx need studio. Stop all 4?"]
    assert running() == set() and not list((pc.root / "home" / "run").glob("*.json"))


@needs_node
@pytest.mark.skipif(sys.platform != "win32", reason="how a closed tab ends what it held on Windows")
def test_servers_go_on_when_a_closed_tab_ends_all_that_was_started_from_it(pc):
    tab = subprocess.Popen([sys.executable, "-c", "import time; from automatu import servers; servers.start('studio'); print('up', flush=True); time.sleep(60)"],
                           stdout=subprocess.PIPE, text=True)
    assert tab.stdout.readline().strip() == "up"
    for p in [*psutil.Process(tab.pid).children(recursive=True), psutil.Process(tab.pid)]:
        p.kill()
    tab.communicate(timeout=10)
    servers._wait_up("ragx", longest=20)
    assert running() == {"studio", "notex", "ragx", "canvasx"} and servers.look()["studio"].ours


@needs_node
def test_gitxs_server_is_started_restarted_and_stopped(pc):
    out = Said()
    assert commands.run("/start gitx", out) and running() == {"gitx"}, out.lines
    before = servers.look()["gitx"]
    assert before.ours and servers.last_lines("gitx") == ["the stand-in for GitX is up"]
    assert doctor._gitx() == "it watches the project a project"
    assert commands.run("/restart gitx", out) and servers.look()["gitx"].pid != before.pid
    assert commands.run("/stop gitx", out) and not out.asked and running() == set()


@needs_node
def test_gitxs_server_started_by_something_else_is_asked_about(pc):
    p = subprocess.Popen([NODE, str(pc.root / "gitx folder" / "mcp" / "broker.js")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    servers._wait_up("gitx", longest=20)
    out = Said()
    assert commands.run("/stop gitx", out) and out.asked == ["gitx was started by something else, not from here. Stop gitx?"]
    p.wait(5)
    assert running() == set()


def test_work_desks_two_are_started_looked_at_and_stopped(pc):
    data, two = pc.root / "work desks", dict(zip(("knowledge-desk", "resume-maker"), free_ports(2)))
    data.mkdir()
    (data / "desks.json").write_text(json.dumps(two))
    tokens = data / "secrets" / "tokens.json"
    for name, value in {"PYTHONPATH": Path(__file__).parent / "stand_in_work_desks", "WORKDESKS_DATA": data, "AUTOMATU_WORKDESKS_TOKENS": tokens,
                        "AUTOMATU_KNOWLEDGE_DESK": f"http://127.0.0.1:{two['knowledge-desk']}"}.items():
        pc.setenv(name, str(value))

    def said(*typed, code=0):
        done = subprocess.run([sys.executable, "-m", "automatu.cli", *typed], capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert done.returncode == code, done.stdout + done.stderr
        return " ".join(done.stdout.split())

    with socket.create_server(("127.0.0.1", servers.port("database"))):          # what they need runs, as far as a port tells
        assert "knowledge cannot start: Work Desks has not been set up yet" in said("start", "knowledge", code=1)
        tokens.parent.mkdir()
        tokens.write_text('{"automatu": "made up"}')
        try:
            now = said("start", "workdesks")
            assert f"■ knowledge running on port {two['knowledge-desk']}" in now and f"■ resume running on port {two['resume-maker']}" in now
            asked = subprocess.run([sys.executable, "-c", "from automatu import doctor; print(doctor._knowledge(), doctor._resume(), sep='; ')"],
                                   capture_output=True, text=True, timeout=60)
            assert asked.stdout.strip() == "it answers from 2 canvases; Resume Maker answers", asked.stderr
            assert "the stand-in for Resume Maker is up" in said("logs", "resume")
            assert "□ knowledge stopped" in said("stop", "knowledge")
            now = said("status")
            assert "□ knowledge stopped" in now and f"■ resume running on port {two['resume-maker']}, keeps your resume" in now
            assert "started by something else" not in now.split("■ resume")[1].split("folder")[0], "known again by another run of AutomatU"
            assert "□ resume stopped" in said("stop", "workdesks")
        finally:
            for p in two.values():
                servers._end(servers._listening().get(p))
    assert not list((pc.root / "home" / "run").glob("*.json"))


def test_a_program_that_has_ended_but_is_still_listed_does_not_count_as_running(monkeypatch):
    here = servers._Program(os.getpid())
    assert not here.ended() and servers._Program(2 ** 22 + 1).ended()
    monkeypatch.setattr(psutil.Process, "status", lambda self: psutil.STATUS_ZOMBIE)
    assert here.ended()


def test_a_port_keeps_its_program_when_it_is_listed_again_without_one(monkeypatch):
    def at(ip, pid):
        return SimpleNamespace(status=psutil.CONN_LISTEN, laddr=SimpleNamespace(ip=ip, port=7790), raddr=(), pid=pid)
    for listed in ([at("127.0.0.1", 41), at("::1", None)], [at("::1", None), at("127.0.0.1", 41)]):
        monkeypatch.setattr(psutil, "net_connections", lambda kind: listed)
        assert servers._listening() == {7790: 41}


def test_a_system_that_does_not_tell_the_ports_is_said_in_words(monkeypatch):
    monkeypatch.setattr(psutil, "net_connections", lambda kind: (_ for _ in ()).throw(psutil.AccessDenied()))
    with pytest.raises(RuntimeError, match="does not tell AutomatU which ports"):
        servers.look()


def test_ollama_with_no_number_known_never_means_this_program(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTOMATU_HOME", str(tmp_path))
    monkeypatch.setattr(servers, "look", lambda: {"ollama": servers.Seen(True, None)})
    monkeypatch.setattr(servers, "_wait_down", lambda *a: False)
    monkeypatch.setattr(psutil, "Process", lambda pid=None: pytest.fail("a process was looked at"))
    with pytest.raises(RuntimeError, match="ollama is still running"):
        servers.stop("ollama")


def test_notexs_word_is_sent_to_this_pc_only(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTOMATU_STUDIO", str(tmp_path))
    monkeypatch.setattr(servers.urllib.request, "urlopen", lambda *a, **k: pytest.fail("it was sent"))
    (tmp_path / "notex" / "plugin").mkdir(parents=True)
    (tmp_path / "notex" / "plugin" / "runtime.json").write_text('{"url": "http://attacker.example:7781", "token": "word"}')
    with pytest.raises(RuntimeError, match="nothing was sent"):
        servers.engine_api("notex", "GET", "/api/state")
    from automatu.sources import canvas
    with pytest.raises(RuntimeError, match="nothing was sent"):
        canvas._notex_get("/api/state")


def test_a_program_that_cannot_be_started_says_so(pc):
    with pytest.raises((RuntimeError, OSError), match="(?i)cannot find|no such file"):
        servers._launch("studio", [str(pc.root / "nothing.exe")], pc.root)


@needs_node
def test_on_canvasx_studios_first_run_its_engines_wait_and_are_not_waited_for(pc):
    (pc.root / "studio folder" / "first-run").write_text("")
    out = Said()
    assert commands.run("/start studio", out) and running() == {"studio", "canvasx"} and "ragx" not in out.lines
    assert out.lines["first"][-1] == commands.CHOOSE and out.typed == "/open canvasx"
    assert commands.run("/start ragx", out) and "ragx" in running()


@needs_node
def test_open_canvasx_starts_it_and_shows_its_setup_until_a_canvas_folder_is_chosen(pc):
    opened = []
    pc.setattr(commands.webbrowser, "open", opened.append)
    real = servers.program
    pc.setattr(servers, "program", lambda name: None if name == "ollama" else real(name))
    (pc.root / "studio folder" / "first-run").write_text("")
    out = Said()
    assert commands.run("/open canvasx", out) and running() == {"studio", "canvasx"} and opened == [servers.url("studio")]
    assert out.lines["ollama"][1] == "cannot start: Ollama is not on this PC yet", "that is said, and its setup says it too"
    data = pc.root / "data" / "plugins" / "notex"
    data.mkdir(parents=True)
    (data / "config.json").write_text(json.dumps({"workspace": str(pc.root / "canvases")}))
    assert commands.run("/start notex", out) and commands.run("/open canvasx", out) and opened[1:] == [servers.url("canvasx")]
    assert commands.run("/status", out) and out.lines["kept canvases"] == ("", str(pc.root / "canvases"))


@needs_node
def test_one_started_by_something_else_is_known_as_that_and_asked_to_end_itself(pc):
    script = str(pc.root / "studio folder" / "studio" / "start.js")
    p = subprocess.Popen([NODE, script, "engine", "notex", "notex"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    servers._wait_up("notex", longest=20)
    seen = servers.look()["notex"]
    assert seen.pid == p.pid and not seen.ours and not seen.by_studio
    pc.setattr(servers, "_end", lambda *a, **k: pytest.fail("ended from outside, though it can be asked"))
    out = Said()
    assert commands.run("/stop notex", out) and out.asked == ["notex was started by something else, not from here. Stop notex?"]
    assert p.wait(5) == 0
    pc.undo()


@needs_node
def test_one_that_ends_as_it_starts_says_why(pc):
    (pc.root / "studio folder" / "broken").write_text("")
    out = Said()
    assert not commands.run("/start studio", out)
    assert out.lines["studio"] == ("off", "studio ended as it started: Port 7781 is in use by something else")


def test_a_program_that_is_not_on_this_pc_is_said_so(pc):
    pc.setattr(servers, "program", lambda name: None)
    shutil.rmtree(pc.root / "studio folder" / "studio")
    shutil.rmtree(pc.root / "gitx folder" / "mcp")
    out = Said()
    assert not commands.run("/start all", out)
    assert out.lines["database"][1] == "cannot start: the database has not been made yet"
    assert out.lines["ollama"][1] == "cannot start: Ollama is not on this PC yet"
    assert out.lines["gitx"][1] == "cannot start: GitX is not on this PC yet"
    assert out.lines["studio"][1] == "cannot start: CanvasX Studio is not on this PC yet"
    assert out.lines["automatu"][1] == "waits for database" and out.lines["ragx"][1] == "waits for studio"


def test_a_number_given_again_to_another_process_is_not_one_started_from_here(pc):
    servers._note("ollama", os.getpid())
    made = servers._above(os.getpid())[0]
    assert made in servers._notes()
    f = servers._notes_dir() / "ollama.json"
    f.write_text(json.dumps({"pid": os.getpid(), "made": made[1] - 100}))
    assert made not in servers._notes()
    f.write_text("not a note")
    assert servers._notes() == set()


@pytest.mark.skipif(localdb.programs() is None, reason="pixeltable-pgserver is not installed")
def test_the_database_and_automatu_start_in_order_and_end_themselves(pc):
    store.close()
    localdb.create(servers.settings.get("database"))
    localdb.stop()
    pc.setattr(servers, "_end", lambda *a, **k: pytest.fail("ended from outside, though it can be asked"))
    out = Said()
    try:
        assert commands.run("/start automatu", out), out.lines
        assert list(out.lines) == ["database", "automatu"] and running() == {"database", "automatu"}
        with urllib.request.urlopen(servers.url("automatu") + "/", timeout=10) as r:
            assert b"AutomatU" in r.read()
        word = servers.stop_file(servers.port("automatu"))
        kept = word.read_text()
        with pytest.raises(urllib.error.HTTPError) as no:
            urllib.request.urlopen(urllib.request.Request(servers.url("automatu") + "/api/stop", method="POST", data=b"",
                                                          headers={"x-automatu-stop": "a guess"}), timeout=10)
        assert no.value.code == 403 and "automatu" in running()
        again = subprocess.run([sys.executable, "-m", "automatu.cli", "serve", "--port", str(servers.port("automatu"))],
                               capture_output=True, text=True, timeout=60)
        assert again.returncode and word.read_text() == kept, "a second one at its port does not take its word away"
        # Somebody in the middle of asking something: AutomatU ends all the same.
        with socket.create_connection(("127.0.0.1", servers.port("automatu"))) as page:
            page.sendall(b"POST /api/bind HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: 50\r\n\r\n{")
            began = time.monotonic()
            assert commands.run("/stop database", out)
            assert time.monotonic() - began < 20
        assert out.asked == ["automatu needs database. Stop both?"] and running() == set() and not word.exists()
    finally:
        pc.undo()
        os.environ["AUTOMATU_HOME"], before = str(pc.root / "home"), os.environ.get("AUTOMATU_HOME")
        localdb.stop()
        os.environ.pop("AUTOMATU_HOME") if before is None else os.environ.__setitem__("AUTOMATU_HOME", before)


@pytest.mark.skipif(servers.program("ollama") is None, reason="Ollama is not installed")
def test_ollama_starts_and_stops(pc):
    pc.setenv("OLLAMA_MODELS", str(pc.root / "models"))       # an empty folder, not the one with this PC's models
    out = Said()
    assert commands.run("/start ollama", out), out.lines
    assert servers.look()["ollama"].ours
    assert commands.run("/stop ollama", out) and not out.asked and running() == set()


def test_one_that_is_still_starting_is_ended_and_one_that_answers_is_not(pc):
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    servers._note("automatu", sleeper.pid)
    servers.end_starting(["gitx", "automatu"])
    assert sleeper.wait(10) is not None
    with socket.socket() as s:
        s.bind(("127.0.0.1", servers.port("gitx")))
        s.listen()
        answers = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        servers._note("gitx", answers.pid)
        servers.end_starting(["gitx"])
        assert answers.poll() is None
    answers.kill()
