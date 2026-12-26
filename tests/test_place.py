"""Where things go on a PC: a GitX and a CanvasX Studio that are there already are
found and used, and the rest is downloaded first and then moved into the folder
the user chooses (t-547c8e3503, t-609cfc1dee). Made-up programs in made-up
folders; nothing of the PC the tests run on is looked at."""
from __future__ import annotations

import errno
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from automatu import commands, place, servers, settings, setup
from test_setup import Out, pc, repository       # noqa: F401  (pc is a fixture)

WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="Windows' drives and folders")


@pytest.fixture
def new_pc(pc, tmp_path):       # noqa: F811
    """A PC on which nobody has said where anything goes."""
    pc.delenv("AUTOMATU_SETTINGS")
    pc.setattr(place, "LONGEST", 400)               # a test's own folder has a long name
    assert settings.home() == tmp_path / "user" / ".automatu" and not settings.home().exists()
    return pc


def make_gitx(at: Path) -> Path:
    (at / "mcp").mkdir(parents=True)
    (at / "mcp" / "server.js").write_text("")
    (at / "node_modules" / "ws").mkdir(parents=True)
    (at / "package.json").write_text('{"version": "3.2.1"}')
    return at


def make_studio(at: Path, data: Path, canvases: Path | None = None, own_data: bool = False) -> Path:
    """A CanvasX Studio as its own setup leaves it: where its data is, it knows itself when that is not the usual folder."""
    for f in ("studio/start.js", "studio/launch.js", "ragx/engine/cli.js", "notex/engine/cli.js", "notex/engine/mcp.js"):
        (at / f).parent.mkdir(parents=True, exist_ok=True)
        (at / f).write_text("")
    (at / "ragx" / "node_modules" / "pdfjs-dist").mkdir(parents=True)
    (at / "notex" / "node_modules" / "yjs").mkdir(parents=True)
    (at / "package.json").write_text('{"version": "4.0.0"}')
    (at / "studio.config.json").write_text(json.dumps({"dataDir": str(data)} if own_data else {}))
    if canvases:
        (data / "plugins" / "notex").mkdir(parents=True)
        (data / "plugins" / "notex" / "config.json").write_text(json.dumps({"workspace": str(canvases), "ragx": str(at / "ragx" / "plugin")}))
    return at


def with_downloads(pc, *ids: str) -> None:       # noqa: F811
    """GitX and CanvasX Studio come from nowhere, at once, and the database is a file."""
    from automatu import localdb
    makes = {"gitx": lambda at: make_gitx(at), "studio": lambda at: make_studio(at, Path.home() / "CanvasX Studio")}
    pc.setattr(setup, "get_gitx", lambda say, at: (say("downloading", 0.5), makes["gitx"](at)))
    pc.setattr(setup, "get_studio", lambda say, at: (say("downloading", 0.5), makes["studio"](at)))
    pc.setattr(setup, "commit_of", lambda at: {"gitx": setup.GITX, "studio": setup.STUDIO}[at.name][1])
    pc.setattr(localdb, "programs", lambda: Path("."))

    def create(url):
        (localdb.data()).mkdir(parents=True)
        (localdb.data() / "PG_VERSION").write_text("18")
    pc.setattr(localdb, "create", create)
    kept = setup.parts
    pc.setattr(setup, "parts", lambda: tuple(p if p.id in ("gitx", "canvasx studio", "database") else setup.Part(p.id, 0, lambda: (True, "1.0")) for p in kept()))


# ------------------------------------------------------------------ one that is here already

def test_a_canvasx_studio_is_found_by_what_notex_was_told_while_nothing_runs(new_pc, tmp_path):
    assert place.found("studio") is None and place.found("gitx") is None and setup._studio() == (False, "")
    at = make_studio(tmp_path / "Programs" / "My Studio", Path.home() / "CanvasX Studio", tmp_path / "Canvases")
    assert place.found("studio") == at and setup._studio() == (False, f"found in {at}")
    assert place.canvases(at) == str(tmp_path / "Canvases")
    shutil.rmtree(at)
    assert place.found("studio") is None, "the folder it names is not there any more"


def test_one_whose_data_is_in_a_folder_of_its_own_is_found_by_its_start_link(new_pc, tmp_path):
    """The one whose canvases would be lost: only its own settings know where its data is."""
    at = make_studio(tmp_path / "My Studio", tmp_path / "Data", tmp_path / "Canvases", own_data=True)
    assert place.found("studio") is None
    new_pc.setattr(place, "_start_link", lambda: f'"C:\\node.exe" "{at / "studio" / "launch.js"}" "%1"')
    assert place.found("studio") == at and place.canvases(at) == str(tmp_path / "Canvases") and place.canvases() == ""
    settings.save(studio=str(at))
    assert place.canvases() == str(tmp_path / "Canvases") and not place.studio_is_new()


def test_what_an_agent_is_told_to_run_names_the_folder_in_all_projects_or_in_one(new_pc, tmp_path):
    gitx = make_gitx(tmp_path / "GitX")
    studio = make_studio(tmp_path / "Studio", tmp_path / "Data", own_data=True)
    told = lambda script: {"command": "node", "args": [str(script)]}
    Path.home().mkdir()
    (Path.home() / ".claude.json").write_text(json.dumps({"mcpServers": {"gitx": {"type": "http", "url": "http://127.0.0.1"}},
                                                         "projects": {"/a": {"mcpServers": {"gitx": told(gitx / "mcp" / "server.js")}}, "/b": None}}))
    assert place.found("gitx") == gitx and place.found("studio") is None
    f = Path.home() / ".gemini" / "config" / "mcp_config.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"mcpServers": {"notex": told(studio / "notex" / "engine" / "mcp.js")}}))
    assert place.found("studio") == studio
    f.write_text("{ not settings")
    assert place.found("studio") is None and place.found("gitx") == gitx, "one that cannot be read is passed over"


def test_one_that_runs_is_found_by_the_words_it_was_started_with(new_pc, tmp_path):
    at = make_gitx(tmp_path / "GitX")

    class Runs:
        def __init__(self, pid):
            assert pid == 7

        def cmdline(self):
            return ["node", "mcp/broker.js"]

        def cwd(self):
            return str(at)
    new_pc.setattr(servers, "_listening", lambda: {servers.port("gitx"): 7})
    new_pc.setattr(place.psutil, "Process", Runs)
    assert place.found("gitx") == at


def test_setup_uses_the_ones_that_are_here_and_leaves_them_as_they_are(new_pc, tmp_path):
    with_downloads(new_pc)
    new_pc.setattr(setup, "fetch", lambda id, say: pytest.fail("downloaded"))
    studio = make_studio(tmp_path / "Studio", tmp_path / "Data", tmp_path / "Canvases", own_data=True)
    gitx = make_gitx(tmp_path / "GitX")
    new_pc.setattr(place, "found", {"studio": studio, "gitx": gitx}.get)
    before = sorted((p, p.stat().st_mtime_ns) for p in (*studio.rglob("*"), *gitx.rglob("*")))
    out = Out(folders=[tmp_path / "AutomatU"])
    assert commands.run("/setup", out)
    assert out.asked[:2] == [f"GitX is on this PC already, in {gitx}. Use it? Nothing of it is downloaded, moved or changed.",
                             f"CanvasX Studio is on this PC already, in {studio}, with your canvases in {tmp_path / 'Canvases'}. Use it? Nothing of it is downloaded, moved or changed."]
    assert out.asked[2] == "Install database?" and out.asked[3].startswith("Which folder should AutomatU's own files go in?")
    assert (settings.get("gitx"), settings.get("studio")) == (str(gitx), str(studio))
    assert sorted((p, p.stat().st_mtime_ns) for p in (*studio.rglob("*"), *gitx.rglob("*"))) == before
    assert out.typed == "/start all", "its own setup was done long ago"
    out = Out()
    commands.run("/status", out)
    assert out.lines["kept gitx"] == ("", str(gitx)) and out.lines["kept studio"] == ("", str(studio)) and out.lines["kept canvases"] == ("", str(tmp_path / "Canvases"))
    assert out.lines["kept home"] == ("", f"{tmp_path / 'AutomatU'}, with AutomatU's own files")


def test_a_no_brings_one_of_automatus_own_and_says_that_only_one_can_run(new_pc, tmp_path):
    with_downloads(new_pc)
    there = make_gitx(tmp_path / "GitX")
    new_pc.setattr(place, "found", {"gitx": there}.get)
    out = Out(yes=lambda q: "already" not in q, folders=[None])
    assert commands.run("/setup", out) and "Only one of the two" in out.lines["own gitx"][1]
    assert Path(settings.get("gitx")) == settings.home() / "apps" / "gitx" and setup._gitx()[0] and there.is_dir()


def test_one_that_was_not_found_can_be_pointed_to(new_pc, tmp_path):
    with_downloads(new_pc)
    studio = make_studio(tmp_path / "Mine" / "Studio", tmp_path / "Data", tmp_path / "Canvases", own_data=True)
    answers = iter(["h", True])
    out = Out(yes=lambda q: next(answers), folders=[tmp_path, tmp_path / "Mine", None])
    assert commands.run("/setup", out)
    assert out.asked[2].startswith(f"Neither of them is in {tmp_path}.") and settings.get("studio") == str(studio)
    assert out.asked[3].startswith("Install gitx and database?"), "it goes on with what is still missing"
    assert setup._gitx()[0] and out.typed == "/start all"


# ------------------------------------------------------------------ the folder for everything

def test_everything_is_downloaded_first_and_then_moved_to_the_folder_chosen(new_pc, tmp_path):
    with_downloads(new_pc)
    at, seen = tmp_path / "A folder" / "AutomatU", []

    class Asked(Out):
        def folder(self, question, start):
            seen.append((sorted(f.name for f in place.downloads().iterdir()), settings.named("home"), start))
            return super().folder(question, start)
    out = Asked(folders=[f'"{at}"'])
    assert commands.run("/setup", out)
    assert seen == [(["gitx", "studio"], False, str(tmp_path / "user" / ".automatu"))], "both were there before it asked"
    assert out.asked[1] == "The downloads are done. Which folder should GitX, CanvasX Studio and AutomatU's own files go in?"
    assert settings.home() == at and sorted(f.name for f in at.iterdir()) == ["apps", "db"] and sorted(f.name for f in (at / "apps").iterdir()) == ["canvasx-studio", "gitx"]
    assert [f.name for f in (tmp_path / "user" / ".automatu").iterdir()] == ["settings.json"], "nothing is left where it waited"
    assert out.typed == "/open canvasx" and "/open canvasx" in out.lines["end"][1]
    out = Out()
    assert commands.run("/setup", out) and not out.asked and out.lines["end"] == ("on", "Everything is here.")


def test_without_a_folder_nothing_moves_and_the_next_setup_asks_again_without_downloading(new_pc, tmp_path):
    with_downloads(new_pc)
    out = Out(folders=[""])
    assert not commands.run("/setup", out) and "asks for the folder" in out.lines["end"][1] and not settings.named("home")
    for get in ("get_gitx", "get_studio"):
        new_pc.setattr(setup, get, lambda say, at: pytest.fail("downloaded twice"))
    out = Out(folders=[None])
    assert commands.run("/setup", out) and "That downloads" not in out.asked[0]
    assert settings.home() == tmp_path / "user" / ".automatu" and settings.named("home") and setup._studio()[0]


def test_a_folder_with_other_things_in_it_gets_one_of_automatus_own_after_a_look_at_it(new_pc, tmp_path):
    with_downloads(new_pc)
    (tmp_path / "Programs" / "another").mkdir(parents=True)
    out = Out(folders=["Programs", tmp_path / "Programs", None])
    assert commands.run("/setup", out)
    assert "Give the whole folder, such as" in out.asked[2] and out.started_from[1] == "Programs"
    assert "has other things in it" in out.asked[3] and out.started_from[2] == str(tmp_path / "Programs" / "AutomatU")
    assert settings.home() == tmp_path / "Programs" / "AutomatU"


def test_where_automatu_has_something_already_it_is_not_asked(new_pc, tmp_path):
    with_downloads(new_pc)
    home = tmp_path / "user" / ".automatu"
    for f in ("logs/ollama.log", "run/1.json", "apps/gitx.part/x", "downloads/gitx.part/x"):
        (home / f).parent.mkdir(parents=True)
        (home / f).write_text("")
    assert not place.settled(), "none of that would be missed"
    make_gitx(home / "apps" / "gitx")
    assert place.settled()
    out = Out()
    assert commands.run("/setup", out) and len(out.asked) == 1 and settings.home() == home and (home / "apps" / "canvasx-studio").is_dir()


def test_what_was_started_from_here_goes_on_from_the_new_folder(new_pc, tmp_path):
    """Setup starts Ollama to download the models, and knows it by a note in AutomatU's folder."""
    with_downloads(new_pc)
    did = []
    up = {"ollama": True}
    new_pc.setattr(servers, "look", lambda: {i: servers.Seen(up.get(i, False), 5, True) for i in commands.IDS})
    new_pc.setattr(servers, "stop", lambda id: did.append(("stop", id, settings.home().name)))
    new_pc.setattr(servers, "start", lambda id: did.append(("start", id, settings.home().name)))
    assert commands.run("/setup", Out(folders=[tmp_path / "New"]))
    assert did == [("stop", "ollama", ".automatu"), ("start", "ollama", "New")]


def test_a_drive_that_is_not_there_is_said_and_nothing_is_made_elsewhere(new_pc):
    gone = Path("Q:/AutomatU") if sys.platform == "win32" else None
    if gone is None or Path("Q:/").exists():
        pytest.skip("needs a drive letter that is free")
    settings.save(home=str(gone))
    out = Out()
    assert not commands.run("/setup", out) and "the drive Q:\\ is not there now" in out.lines["end"][1] and not out.asked


@WINDOWS
def test_a_folder_the_database_is_not_safe_in_is_refused_with_the_reason(new_pc, tmp_path):
    kind = {"C": (3, "NTFS"), "E": (3, "exFAT"), "F": (2, "NTFS"), "N": (4, "NTFS"), "X": (1, "")}
    new_pc.setattr(place, "_drive", lambda at: kind[at.anchor[0]])
    new_pc.setattr(place, "LONGEST", 100)
    new_pc.setenv("OneDrive", r"C:\Users\someone\OneDrive")

    def why(at: str) -> str:
        with pytest.raises(ValueError) as e:
            place.meant(place.typed(at))
        return str(e.value)
    assert "formatted as exFAT" in why(r"E:\AutomatU") and "can be taken out" in why(r"F:\AutomatU") and "a network drive" in why(r"N:\AutomatU")
    assert why("X:") == "There is no drive X: on this PC."
    with new_pc.context() as m:
        m.setattr(Path, "stat", lambda *a, **k: pytest.fail("the other computer was asked"))
        assert "on another computer" in why(r"\\nas\share\AutomatU")
    assert "in OneDrive" in why(r"C:\Users\someone\OneDrive\AutomatU") and "Windows' own place" in why(os.path.join(os.environ["ProgramFiles"], "AutomatU"))
    assert "too long" in why("C:\\" + "x" * 100)


def test_a_folder_that_cannot_be_used_is_not_left_behind(new_pc, tmp_path):
    new_pc.setattr(place, "_drive", lambda at: (3, "NTFS"))
    with pytest.raises(ValueError, match="not enough room"):
        place.meant(tmp_path / "a" / "b", need=10**18)
    assert not (tmp_path / "a").exists() and place.meant(tmp_path / "a" / "b") == tmp_path / "a" / "b" and not (tmp_path / "a").exists()
    (tmp_path / "f").write_text("")
    with pytest.raises(ValueError, match="is a file"):
        place.meant(tmp_path / "f")
    (tmp_path / "old" / "db").mkdir(parents=True)
    (tmp_path / "old" / "db" / "PG_VERSION").write_text("18")
    with pytest.raises(ValueError, match="another AutomatU"):
        place.meant(tmp_path / "old")
    (tmp_path / "full" / "AutomatU" / "x").mkdir(parents=True)
    with pytest.raises(ValueError, match="give a new name"):
        place.meant(tmp_path / "full")


# ------------------------------------------------------------------ to another drive

def another_drive(pc, but: Path) -> None:       # noqa: F811
    """os.replace as it is between two drives, out of the folder where downloads wait."""
    real = os.replace

    def replace(a, b):
        if Path(a).is_relative_to(but) and not Path(b).is_relative_to(but):
            raise OSError(errno.EXDEV, "another drive")
        real(a, b)
    pc.setattr(os, "replace", replace)


def test_to_another_drive_it_is_copied_whole_before_the_download_goes(new_pc, tmp_path):
    come, at, bars = place.downloads() / "gitx", tmp_path / "D" / "apps" / "gitx", []
    make_gitx(come)
    for n in range(120):
        (come / "node_modules" / "ws" / f"{n}.js").write_text(str(n))
    os.chmod(come / "node_modules" / "ws" / "0.js", 0o444)                 # as Git's own files are
    another_drive(new_pc, place.downloads())
    copy = shutil.copy2

    def stops(a, b):
        if Path(a).name == "77.js":
            raise OSError(errno.ENOSPC, "No space left on device")
        return copy(a, b)
    new_pc.setattr(shutil, "copy2", stops)
    with pytest.raises(RuntimeError, match="could not be copied"):
        place.move(come, at, lambda *a: None)
    assert not at.exists() and not at.with_name("gitx.part").exists() and len(list(come.rglob("*.js"))) == 121, "the download is still whole"
    new_pc.setattr(shutil, "copy2", copy)
    (at.with_name("gitx.part")).mkdir(parents=True)                         # as a PC that went off half way leaves it
    (at.with_name("gitx.part") / "half").write_text("")
    place.move(come, at, lambda text, bar=None: bars.append(bar))
    assert not come.exists() and len(list(at.rglob("*.js"))) == 121 and not (at / "half").exists() and not at.with_name("gitx.part").exists()
    assert [b for b in bars if b] and all(0 < b <= 1 for b in bars if b)
