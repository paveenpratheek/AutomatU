"""install.ps1, run the way a new user runs it, with a stand-in for uv that
writes down what it is asked. The real one runs in the clean Windows test."""
import http.server
import subprocess
import sys
import threading
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="install.ps1 is for Windows")
SCRIPT = Path(__file__).parents[1] / "install.ps1"
LATEST = "https://github.com/paveenpratheek/AutomatU/releases/latest"


@pytest.fixture
def github():
    """Stands in for the page of the newest release, which points on to that release's own."""
    class Answer(http.server.BaseHTTPRequestHandler):
        to = "/paveenpratheek/AutomatU/releases/tag/v0.10.2"

        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", self.to)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *a):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Answer.at = f"http://127.0.0.1:{server.server_port}/latest"
    yield Answer
    server.shutdown()


@pytest.fixture
def pc(tmp_path, github):
    """A PC with only Windows' own folders and, unless taken away, the stand-in uv. What would fetch the real one only brings the stand-in."""
    has = tmp_path / "has"
    has.mkdir()
    uv = has / "uv.cmd"
    uv.write_text(f'''@echo off
echo %*>> "{tmp_path}\\asked.txt"
if "%2"=="dir" if exist "{tmp_path}\\old" exit /b 2
if "%2"=="dir" echo {tmp_path}\\bin
if "%2"=="install" if exist "{tmp_path}\\fails" exit /b 2
exit /b 0
''')

    def run(on_path="", after="", here=True, **env):
        away = uv.rename(tmp_path / "uv.cmd") if not here else None
        fetch = f"function powershell {{ Add-Content '{tmp_path}\\fetched.txt' $args[-1]; " + (f"Move-Item '{away}' '{uv}' }}; " if away else "}; ")
        windows = r"C:\Windows\System32;C:\Windows;C:\Windows\System32\WindowsPowerShell\v1.0"
        said = subprocess.run(["powershell", "-NoProfile", "-Command", fetch + f"(Get-Content -Raw -LiteralPath '{SCRIPT}').Replace('{LATEST}', '{github.at}') | Invoke-Expression; {after}"],
                              capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
                              env={"SystemRoot": r"C:\Windows", "USERPROFILE": str(tmp_path), "TEMP": str(tmp_path), "PATHEXT": ".COM;.EXE;.BAT;.CMD", "PATH": f"{has};{on_path}{windows}", **env})
        asked = tmp_path / "asked.txt"
        return said, asked.read_text().splitlines() if asked.exists() else []
    return run


def test_the_line_installs_automatu_and_makes_it_a_command_here_and_everywhere(pc, tmp_path):
    said, asked = pc(after="($env:Path -split ';')[0]; $ErrorActionPreference")
    assert said.returncode == 0, said.stderr
    assert asked[:-1] == ["tool dir --bin", "tool update-shell"], "before the install, or uv warns that its folder is not on the PATH"
    assert asked[-1].startswith("tool install --managed-python --python 3.12 --force ")
    assert asked[-1].endswith('"automatu @ https://github.com/paveenpratheek/AutomatU/archive/refs/tags/v0.10.2.zip"'), "the newest release"
    assert LATEST in SCRIPT.read_text() and "Installing AutomatU v0.10.2 ..." in said.stdout
    assert said.stdout.split("In any folder, type: automatu")[1].split("\n")[1:3] == [f"{tmp_path}\\bin", "Continue"], "the user's own settings stay as they were"


def test_run_again_it_leaves_the_path_as_it_is_and_installs_from_where_it_is_told(pc, tmp_path):
    said, asked = pc(on_path=f"{tmp_path}\\bin;", AUTOMATU_FROM="https://example.com/a.zip")
    assert said.returncode == 0 and asked[0] == "tool dir --bin" and asked[1].endswith('"automatu @ https://example.com/a.zip"') and len(asked) == 2


def test_a_folder_on_the_path_with_a_stroke_at_its_end_is_the_same_folder(pc, tmp_path):
    said, asked = pc(on_path=f"{tmp_path}\\bin\\;")
    assert said.returncode == 0 and "tool update-shell" not in asked


def test_a_uv_that_does_not_say_where_it_puts_commands_stops_before_anything_changes(pc, tmp_path):
    (tmp_path / "old").write_text("")
    said, asked = pc()
    assert asked == ["tool dir --bin"] and "uv did not say where it puts commands" in " ".join(said.stderr.split()) and "is installed" not in said.stdout


def test_uv_is_fetched_from_its_makers_only_when_it_is_not_there(pc, tmp_path):
    fetched = tmp_path / "fetched.txt"
    assert pc()[0].returncode == 0 and not fetched.exists()
    (tmp_path / "asked.txt").unlink()
    said, asked = pc(here=False)
    assert said.returncode == 0 and asked[-1].startswith("tool install"), said.stderr
    assert fetched.read_text().count("https://") == 1 and "irm https://astral.sh/uv/0.14.0/install.ps1 | iex" in fetched.read_text()


def test_with_no_release_to_be_found_nothing_is_installed(pc, github):
    github.to = "/paveenpratheek/AutomatU/releases"
    said, asked = pc()
    assert not asked and "did not say which version is the newest" in " ".join(said.stderr.split()) and "is installed" not in said.stdout


def test_when_it_fails_it_says_so_and_the_users_window_stays_open(pc, tmp_path):
    (tmp_path / "fails").write_text("")
    said, asked = pc(after="'still here'")
    assert "tool install" in asked[-1] and "AutomatU was not installed" in said.stderr and "is installed" not in said.stdout


def test_the_script_is_plain_ascii():
    SCRIPT.read_bytes().decode("ascii")      # older PowerShells read anything else wrongly from the internet
