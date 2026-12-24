"""AutomatU's settings file, and that the package holds what an installed AutomatU needs."""
import json
import re
import subprocess
import sys
import tomllib
from fnmatch import fnmatch
from pathlib import Path

import pytest

from automatu import settings

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """A PC with nothing set: a user's folder of its own, and none of these variables."""
    for name in (*settings.ENV.values(), "AUTOMATU_SETTINGS"):
        if name:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    return tmp_path


def test_with_no_file_everything_is_under_one_folder_of_the_users_own(pc):
    mine = pc / ".automatu"
    assert settings.file() == mine / "settings.json" and settings.home() == mine
    assert settings.get("model") == "bge-m3" and settings.get("workdesks_tokens") == "" and settings.get("calibrate") == {}
    assert Path(settings.get("gitx")) == mine / "apps" / "gitx"
    assert Path(settings.get("notex_runtime")) == mine / "apps" / "canvasx-studio" / "notex" / "plugin" / "runtime.json"
    assert Path(settings.get("desk_agents")) == mine / "desk-agents"
    assert not mine.exists(), "asking makes nothing"


def test_the_file_names_other_folders_and_the_environment_goes_before_it(pc, monkeypatch):
    settings.save(home=str(pc / "data"), gitx="D:/GitX")
    assert settings.file() == pc / ".automatu" / "settings.json", "the file stays where it is found"
    assert settings.home() == pc / "data" and settings.get("gitx") == "D:/GitX"
    assert Path(settings.get("desk_agents")) == pc / "data" / "desk-agents"
    monkeypatch.setenv("GITX_DIR", "D:/another")
    assert settings.get("gitx") == "D:/another"


def test_notex_is_found_where_canvasx_studio_says_it_runs_it(pc):
    studio = pc / "studio"
    studio.mkdir()
    settings.save(studio=str(studio))
    assert Path(settings.get("notex_runtime")) == studio / "notex" / "plugin" / "runtime.json"
    (studio / "studio.config.json").write_text(json.dumps({"projects": {"notex": str(pc / "NoteX")}}), encoding="utf-8")
    assert Path(settings.get("notex_runtime")) == pc / "NoteX" / "plugin" / "runtime.json"
    (studio / "studio.config.json").write_text("{ not json", encoding="utf-8")
    assert Path(settings.get("notex_runtime")) == studio / "notex" / "plugin" / "runtime.json"


def test_saving_keeps_the_other_settings_and_takes_out_what_is_none(pc):
    settings.file().parent.mkdir()
    settings.file().write_text('{"gitx": "D:/GitX", "from a newer version": 1}', encoding="utf-8")
    settings.save(model="other")
    assert settings.read() == {"gitx": "D:/GitX", "from a newer version": 1, "model": "other"}
    settings.save(model=None)
    assert settings.get("model") == "bge-m3"
    with pytest.raises(ValueError, match="modle"):
        settings.save(modle="x")
    assert [f.name for f in settings.file().parent.iterdir()] == ["settings.json"]


@pytest.mark.parametrize("words, said", [('{"home": "D:/x"', "cannot be read"), ('["home"]', "not a list"), ('{"home": 7}', "home is not text"),
                                         ('{"calibrate": "D:/x"}', "calibrate is not a list of folders")])
def test_a_file_that_cannot_be_read_stops_automatu_instead_of_being_passed_over(pc, words, said):
    """Its defaults name another folder, where AutomatU would start on an empty database."""
    settings.file().parent.mkdir()
    settings.file().write_text(words, encoding="utf-8")
    with pytest.raises(settings.Unreadable, match=said):
        settings.home()
    with pytest.raises(settings.Unreadable):
        settings.save(model="x")
    assert settings.file().read_text(encoding="utf-8") == words, "what the user wrote is not written over"


def test_ollamas_address_is_a_web_address(pc):
    assert settings.ollama() == "http://127.0.0.1:11434"
    settings.save(ollama="https://ollama.example.com/")
    assert settings.ollama() == "https://ollama.example.com", "it may be another PC's"
    settings.save(ollama="file:///C:/Windows/win.ini")
    with pytest.raises(settings.Unreadable, match="must begin with http"):
        settings.ollama()


def test_what_a_program_here_wrote_as_its_address_has_to_be_on_this_pc():
    for at in ("http://127.0.0.1:7781", "http://localhost:7781/", "http://[::1]:7781"):
        assert settings.on_this_pc(at) == at.rstrip("/")
    for at in ("http://attacker.example:7781", "http://127.0.0.1:7781@example.com:7781", "file:///C:/x", "https://127.0.0.1.example.com", "", None):
        with pytest.raises(RuntimeError, match="nothing was sent"):
            settings.on_this_pc(at)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps the user's own folder to the user")
def test_a_file_with_a_password_is_read_by_its_user_alone(tmp_path):
    settings.put(tmp_path / "run" / "a.stop", "word")
    assert (tmp_path / "run" / "a.stop").stat().st_mode & 0o777 == 0o600


def test_the_command_line_says_it_in_one_line(tmp_path):
    bad = tmp_path / "settings.json"
    bad.write_text("{", encoding="utf-8")
    import os
    r = subprocess.run([sys.executable, "-m", "automatu.cli", "agents"], capture_output=True, text=True, cwd=ROOT, timeout=60,
                       env={**os.environ, "AUTOMATU_SETTINGS": str(bad)})
    assert r.returncode == 1 and "settings.json cannot be read" in r.stderr and "Traceback" not in r.stderr


def test_every_file_automatu_reads_of_its_own_is_in_the_package():
    """An installed AutomatU has the package and nothing beside it: without its
    page or its placement numbers it would not start, or place nothing."""
    made = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]
    folders = {"automatu": ROOT / "automatu", "automatu.web": ROOT / made["package-dir"]["automatu.web"]}
    left_out = made["exclude-package-data"]
    for package, folder in folders.items():
        for f in folder.rglob("*"):
            rel = f.relative_to(folder).as_posix()
            if not f.is_file() or f.suffix in (".py", ".pyc") or any(fnmatch(rel, p) for p in left_out.get(package, [])):
                continue
            if rel != "package.json":     # says only that the page's tests are modules
                assert any(fnmatch(rel, p) for p in made["package-data"][package]), f"{package}: {rel} would be missing"


def test_no_folder_of_anyones_pc_is_written_in_the_code():
    for f in [*(ROOT / "automatu").rglob("*.py"), ROOT / "automatu" / "calibration.json"]:
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if f.name in ("binding.py", "showcase.py", "security_wall.py"):   # they name paths as examples, or to find them
                continue
            assert not re.search(r"\b[A-Z]:[/\\]+(?:Coding|ter-manager|Users)", line), f"{f.name}:{n}: {line.strip()}"
