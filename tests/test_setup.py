"""Setup and the choice of the search model (t-5699bcc7de), with made-up
repositories, a stand-in for Ollama and RAGX, and no installer of Windows' run."""
from __future__ import annotations

import http.server
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from automatu import commands, place, servers, settings, setup


class Out:
    def __init__(self, yes=True, folders=()):
        self.yes, self.lines, self.asked, self.bars, self.typed = yes, {}, [], [], ""
        self.folders, self.started_from = list(folders), []

    def line(self, key, mark="", name="", text="", bar=None):
        self.lines[key] = (mark, text)
        if bar is not None:
            self.bars.append(bar)

    def ask(self, question, other=None):
        self.asked.append(question)
        return self.yes(question) if callable(self.yes) else self.yes

    def folder(self, question, start):
        self.asked.append(question)
        self.started_from.append(start)
        given = self.folders.pop(0)
        return start if given is None else str(given)

    def moving(self, id, how):
        pass

    def next(self, typed):
        self.typed = typed


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A PC with nothing of AutomatU's on it."""
    monkeypatch.setenv("AUTOMATU_SETTINGS", str(tmp_path / "home" / "settings.json"))
    monkeypatch.setenv("OLLAMA_MODELS", str(tmp_path / "models"))
    for name in ("AUTOMATU_HOME", "GITX_DIR", "AUTOMATU_STUDIO", "AUTOMATU_DB_URL", "OLLAMA_URL"):
        monkeypatch.delenv(name, raising=False)
    for name in ("USERPROFILE", "HOME"):               # nothing of the PC the tests run on is found
        monkeypatch.setenv(name, str(tmp_path / "user"))
    for name in ("CLAUDE_CONFIG_DIR", "OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(place, "_start_link", lambda: "")
    settings.save(home=str(tmp_path / "home"))
    monkeypatch.setattr(servers, "_listening", lambda: {})
    return monkeypatch


def git(folder: Path, *a: str) -> str:
    return subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "protocol.file.allow=always", *a], cwd=folder,
                          capture_output=True, text=True, check=True).stdout.strip()


def repository(folder: Path, files: dict[str, str]) -> tuple[str, str]:
    """A repository with an earlier and a later commit: setup must fetch the earlier."""
    folder.mkdir(parents=True)
    git(folder, "init", "--quiet")
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    git(folder, "add", "-A")
    git(folder, "commit", "--quiet", "-m", "tried")
    commit = git(folder, "rev-parse", "HEAD")
    (folder / "later.txt").write_text("not tried yet")
    git(folder, "add", "-A")
    git(folder, "commit", "--quiet", "-m", "later")
    git(folder, "config", "uploadpack.allowAnySHA1InWant", "true")       # as GitHub has it
    return folder.as_uri(), commit


# ------------------------------------------------------------------ what is here

def part(id):
    return next(p for p in setup.parts() if p.id == id)


def test_a_new_pc_has_nothing_and_the_parts_come_in_an_order_that_works(pc):
    pc.setattr(servers, "program", lambda name: None)
    seen = setup.missing()
    assert [p.id for p, _, _ in seen] == ["git", "node.js", "ollama", "gitx", "canvasx studio", "database", "bge-m3", "embeddinggemma-2"]
    assert not any(here for _, here, _ in seen)
    before = set()
    for p, _, _ in seen:
        assert set(p.needs) <= before
        before.add(p.id)


def test_a_node_too_old_for_canvasx_studio_is_said_so(pc):
    pc.setattr(setup, "_version", lambda name: "20.11.1")
    assert setup._node() == (False, "20.11.1 is too old: 24 or newer is needed")
    pc.setattr(setup, "_version", lambda name: "26.1.0")
    assert setup._node() == (True, "26.1.0")


def test_a_model_is_found_where_ollama_keeps_it_while_ollama_is_stopped(pc, tmp_path):
    assert not setup.downloaded("bge-m3")
    f = tmp_path / "models" / "manifests" / "registry.ollama.ai" / "library" / "bge-m3" / "latest"
    f.parent.mkdir(parents=True)
    f.write_text("{}")
    assert setup.downloaded("bge-m3") and not setup.downloaded("embeddinggemma-2:440m")


def test_the_versions_fetched_are_whole_commit_ids():
    for url, commit in (setup.GITX, setup.STUDIO):
        assert url.startswith("https://github.com/") and len(commit) == 40 and int(commit, 16)


# ------------------------------------------------------------------ installing

def test_setup_asks_once_and_one_that_fails_holds_back_only_what_needs_it(pc):
    here, done = set(), []

    def one(id, mb, needs=(), fails=False, winget=False):
        def install(say):
            say("working", 0.5)
            if fails:
                raise RuntimeError("no  connection\nto it")
            done.append(id)
            here.add(id)
        return setup.Part(id, mb, lambda: (id in here, "1.0" if id in here else ""), install, needs, winget)
    all_ = (one("git", 75, winget=True), one("node.js", 37, fails=True, winget=True), one("gitx", 5, ("git", "node.js")), one("database", 0))
    pc.setattr(setup, "parts", lambda: all_)
    out = Out(yes=False)
    assert not commands.run("/setup", out) and not done
    assert out.asked == ["Install git, node.js, gitx and database? That downloads about 117 MB. git and node.js come from Windows' own installer, and a yes accepts their licences."]
    out = Out()
    assert not commands.run("/setup", out) and done == ["git", "database"] and out.bars == [0.5] * 3
    assert out.lines["node.js"] == ("off", "no connection to it") and out.lines["gitx"] == ("off", "waits for node.js")
    assert out.lines["git"] == ("on", "1.0") and "goes on from here" in out.lines["end"][1] and not out.typed
    here |= {"node.js", "gitx"}
    out = Out()
    assert commands.run("/setup", out) and not out.asked and out.lines["end"] == ("on", "Everything is here.")
    here.remove("gitx")
    assert commands.run("/setup", out) and out.typed == "/open canvasx", "where the canvases are kept is still to be chosen"


def test_setup_stops_before_the_disk_is_full(pc):
    pc.setattr(setup, "parts", lambda: (setup.Part("ollama", 2000, lambda: (False, ""), lambda say: pytest.fail("installed"),),))
    pc.setattr(setup, "room", lambda: 5000)
    out = Out()
    assert not commands.run("/setup", out) and not out.asked
    assert out.lines["end"][1].startswith("There is not enough room: 6.0 GB is needed and 5.0 GB is free")


def test_gitx_is_fetched_at_its_commit_and_moved_in_whole(pc, tmp_path):
    repo = repository(tmp_path / "from" / "gitx", {"mcp/server.js": "", "package.json": '{"version": "1.2.3"}'})
    pc.setattr(setup, "GITX", repo)
    at, ran = Path(settings.get("gitx")), []
    assert at == tmp_path / "home" / "apps" / "gitx"
    pc.setattr(setup, "_npm", lambda folder, say, doing: (_ for _ in ()).throw(RuntimeError("npm had no connection")))
    with pytest.raises(RuntimeError, match="no connection"):
        part("gitx").install(lambda *a: None)
    assert not setup.waiting("gitx") and setup._gitx() == (False, ""), "half of it is never taken for GitX"
    pc.setattr(setup, "_npm", lambda folder, say, doing: (ran.append(folder), (folder / "node_modules" / "ws").mkdir(parents=True)))
    part("gitx").install(lambda *a: None)
    assert [f.name for f in place.downloads().iterdir()] == ["gitx"], "the half that was there is gone"
    assert not at.exists() and setup._gitx() == (False, "downloaded, and not in its place yet") and part("gitx").mb == 0
    part("gitx").install(lambda *a: None)
    assert len(ran) == 1, "what is downloaded is not downloaded again"
    part("gitx").put(lambda *a: None)
    assert setup._gitx() == (True, "1.2.3") and not (at / "later.txt").exists() and not place.downloads().exists()
    with pytest.raises(RuntimeError, match="holds something else"):
        part("gitx").install(lambda *a: None)


def test_canvasx_studio_is_fetched_with_what_comes_in_it(pc, tmp_path):
    inner = {f: repository(tmp_path / "from" / f, {"engine/cli.js": "", "index.html": ""}) for f in ("notex", "ragx")}
    outer = tmp_path / "from" / "studio"
    outer.mkdir()
    git(outer, "init", "--quiet")
    for f, (url, commit) in inner.items():
        git(outer, "submodule", "--quiet", "add", url, f)
        git(outer / f, "checkout", "--quiet", commit)
    (outer / "studio").mkdir()
    (outer / "studio" / "start.js").write_text("")
    git(outer, "add", "-A")
    git(outer, "commit", "--quiet", "-m", "studio")
    git(outer, "config", "uploadpack.allowAnySHA1InWant", "true")
    pc.setattr(setup, "STUDIO", (outer.as_uri(), git(outer, "rev-parse", "HEAD")))
    pc.setenv("GIT_CONFIG_COUNT", "1")                 # these made-up ones are folders, which Git asks to be allowed
    pc.setenv("GIT_CONFIG_KEY_0", "protocol.file.allow")
    pc.setenv("GIT_CONFIG_VALUE_0", "always")
    marks = {"ragx": "pdfjs-dist", "notex": "yjs"}
    pc.setattr(setup, "_npm", lambda folder, say, doing: (folder / "node_modules" / marks[folder.name]).mkdir(parents=True))
    said = []
    part("canvasx studio").install(lambda text, bar=None: said.append(text))
    part("canvasx studio").put(lambda *a: None)
    at = Path(settings.get("studio"))
    assert setup._studio()[0] and (at / "ragx" / "engine" / "cli.js").is_file() and not (at / "notex" / "later.txt").exists()
    assert list(dict.fromkeys(said)) == ["downloading", "downloading NoteX, RAGX and CanvasX"]
    assert git(at / "ragx", "rev-parse", "HEAD") == inner["ragx"][1], "its parts still know where they belong after the move"


def test_a_new_database_gets_a_password_of_its_own_kept_in_the_settings(pc):
    from automatu import localdb
    made = []
    pc.setattr(localdb, "programs", lambda: Path("."))
    pc.setattr(localdb, "create", made.append)
    part("database").put(lambda *a: None)
    url = settings.get("database")
    assert made == [url] and url.endswith("@127.0.0.1:5433/automatu") and len(url.split(":")[2].split("@")[0]) >= 32
    part("database").put(lambda *a: None)
    assert made == [url, url], "a database the settings name already keeps its address and password"


def test_what_setup_makes_is_known_at_once_in_the_window_it_ran_in(pc):
    """The terminal is open from before /setup until after /init sample."""
    from automatu import embed, localdb, store
    asked = []
    pc.setattr(localdb, "programs", lambda: Path("."))
    pc.setattr(localdb, "create", lambda url: None)
    pc.setattr(store, "_connect", lambda url: asked.append(url) or (_ for _ in ()).throw(RuntimeError("asked")))
    pc.setattr(store, "_local", threading.local())
    part("database").put(lambda *a: None)
    with pytest.raises(RuntimeError, match="asked"):
        store.db()
    assert asked == [settings.get("database")] and "automatu:automatu@" not in asked[0]
    settings.save(model="another-model")
    assert embed.embed_model() == "another-model"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' installers leave an open window's PATH as it was")
def test_a_program_setup_installs_is_found_by_its_name_afterwards(pc, tmp_path):
    pc.setenv("PATH", str(tmp_path / "nothing"))
    pc.setenv("ProgramFiles", str(tmp_path))
    pc.setenv("LOCALAPPDATA", str(tmp_path))
    node = tmp_path / "nodejs" / "node.exe"

    def install(say):
        node.parent.mkdir()
        node.write_bytes(b"")
    pc.setattr(setup, "parts", lambda: (setup.Part("node.js", 0, lambda: (node.exists(), ""), install),))
    assert shutil.which("node") is None and commands.run("/setup", Out())
    assert Path(shutil.which("node")) == node


def test_a_program_that_fails_says_its_last_words_and_a_percentage_moves_the_bar(pc):
    said = []
    code = "import sys\nfor n in (10, 60): sys.stderr.write(f'Receiving objects: {n}% (1/2)\\r')\nprint('\\n\u2588\u2588\\nfatal: it broke'); sys.exit(3)"
    with pytest.raises(RuntimeError, match="fatal: it broke"):
        setup._run([sys.executable, "-X", "utf8", "-c", code], lambda text, bar=None: said.append((text, bar)), "fetching", bar="Receiving objects:")
    assert said == [("fetching", None), ("fetching", 0.1), ("fetching", 0.6)]
    with pytest.raises(RuntimeError, match="did not finish"):
        setup._run([sys.executable, "-c", "import time; time.sleep(30)"], lambda *a: None, "waiting", longest=0.5)


# ------------------------------------------------------------------ the search model

@pytest.fixture
def ragx(pc, tmp_path):
    """Ollama and RAGX in one stand-in, which keeps what it was asked."""
    has, asked, state = {"bge-m3:latest"}, [], {"model": "embeddinggemma-2:440m", "docs": 0}

    class H(http.server.BaseHTTPRequestHandler):
        def reply(self, body, code=200):
            self.send_response(code)
            self.end_headers()
            self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

        def do_GET(self):
            if self.path == "/api/tags":
                return self.reply({"models": [{"name": n} for n in has]})
            assert self.headers["x-rag-token"] == "word"
            self.reply({"/api/settings": {"model": state["model"]}, "/api/docs": {"docs": [{}] * state["docs"]}}[self.path])

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])) or b"{}")
            asked.append((self.path, body))
            if self.path != "/api/pull":
                return self.reply({})
            if body["model"] == "nomic-embed-text":
                return self.reply(b'{"error": "no room"}\n')
            steps = [{"status": "pulling manifest"}, *({"digest": "a", "total": 671e6, "completed": 671e6 * n / 4} for n in range(5)), {"status": "success"}]
            has.add(body["model"])
            self.reply("".join(json.dumps(s) + "\n" for s in steps).encode())

        def do_PUT(self):
            state["model"] = json.loads(self.rfile.read(int(self.headers["content-length"])))["embedModel"]
            asked.append((self.path, state["model"]))
            self.reply({"stale": state["docs"]})

        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    port = s.server_port
    studio = tmp_path / "studio"
    (studio / "ragx" / "plugin").mkdir(parents=True)
    (studio / "studio.config.json").write_text(json.dumps({"ports": {"ragx": port}}))
    (studio / "ragx" / "plugin" / "runtime.json").write_text(json.dumps({"url": f"http://127.0.0.1:{port}", "token": "word"}))
    settings.save(studio=str(studio), ollama=f"http://127.0.0.1:{port}")
    pc.setattr(servers, "_listening", lambda: {port: None})
    yield type("Ragx", (), {"has": has, "asked": asked, "state": state, "pc": pc})
    s.shutdown()
    s.server_close()


def test_the_models_are_listed_with_which_is_in_use_and_here(ragx):
    out = Out()
    assert commands.run("/model", out)
    assert out.lines["own"][1] == "uses bge-m3, the model it is tuned for"
    assert out.lines["embeddinggemma-2:440m"] == ("on", "embeddinggemma-2:440m    text and figures, 671 MB, in use, not downloaded yet")
    assert out.lines["bge-m3"][1].endswith("1.2 GB, downloaded")
    assert [o.name for o in commands.options("/model n", servers.look())] == ["nomic-embed-text-v2-moe", "nomic-embed-text"]


def test_choosing_a_model_downloads_it_and_ragx_reads_its_documents_again(ragx):
    ragx.state["docs"] = 3
    out = Out(yes=False)
    assert not commands.run("/model embeddinggemma-2:740m", out) and not ragx.asked
    assert "has 3 documents read with embeddinggemma-2:440m" in out.asked[0]
    out = Out()
    assert commands.run("/model embeddinggemma-2:740m", out)
    assert [a[0] for a in ragx.asked] == ["/api/pull", "/api/settings", "/api/reembed"]
    assert out.bars == sorted(out.bars) and out.lines["done"][1] == "ragx uses embeddinggemma-2:740m and is reading your documents again with it."
    assert setup.ragx_model() == "embeddinggemma-2:740m" and "embeddinggemma-2" in [p.id for p in setup.parts()]
    out = Out()
    assert commands.run("/model embeddinggemma-2:740m", out) and out.lines["done"][1] == "ragx already uses embeddinggemma-2:740m."


def test_with_ragx_on_automatus_own_model_nothing_more_is_needed(ragx):
    out = Out()
    assert commands.run("/model bge-m3", out) and not out.asked and [a[0] for a in ragx.asked] == ["/api/settings"]
    assert [p.id for p in setup.parts()][-1] == "bge-m3"


def test_a_model_that_cannot_be_had_leaves_ragx_as_it_was(ragx):
    out = Out()
    assert not commands.run("/model nomic-embed-text", out) and out.lines["failed"][1] == "Ollama could not download it: no room"
    assert ragx.state["model"] == "embeddinggemma-2:440m"
    assert not commands.run("/model gpt", out) and out.lines["wrong"][1].startswith("There is no model called gpt here.")
    ragx.pc.setattr(servers, "_listening", lambda: {})
    assert not commands.run("/model bge-m3", out) and "/start ragx first" in out.lines["wrong"][1]
