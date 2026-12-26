"""AutomatU used on a Windows PC that has nothing it needs, by typing what a new
user types after the one line that installs it, in a folder of no project: setup
with a folder chosen on another drive, CanvasX and the canvas folder, start, the
sample, the doctor, stop. With 0.1.0 it types what the first release knew. And then,

    python clean_pc.py update

what someone types who has all that and brings a new version: one that is broken,
which has to leave everything as it was, a good one, and the one before again. Or

    python clean_pc.py newest

where the release before is what they have, and this AutomatU is the new version.
Run by .github/workflows/clean-windows.yml.

It installs programs, downloads the search models and stops every server, so it
runs only on a machine of GitHub's, which is thrown away afterwards - never on
anybody's PC. pytest does not collect it."""
from __future__ import annotations

import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib
import urllib.request
import zipfile
from pathlib import Path

DONE: list[str] = []
# The terminal's commands in one program that stays open, begun as its window is:
# what /setup makes and installs has to be known to what is typed after it.
WINDOW = """import sys
from automatu import cli, commands, servers
servers.programs_in_path()
for line in sys.stdin:
    print("<done>" if commands.run(line, commands.Lines(True, *sys.argv[1:])) else "<failed>", flush=True)
"""
sys.stdout.reconfigure(encoding="utf-8")            # GitHub's Windows gives a program an older alphabet, without the squares


def typed(*words: str, minutes: float = 3, says: str = "", fails: bool = False) -> str:
    """One command as a user types it. Stops everything here when it fails, or, with fails, when it does not, or does not say what it should."""
    line, began = "automatu " + " ".join(words), time.monotonic()
    print(f"\n> {line}", flush=True)
    said, late = [], threading.Event()
    p = subprocess.Popen([shutil.which("automatu") or sys.exit("automatu is not a command here"), *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    clock = threading.Timer(minutes * 60, lambda: (late.set(), p.kill()))
    clock.start()
    for part in p.stdout:                             # shown as it comes, so a run that hangs shows where
        said.append(part.decode("utf-8", "replace").rstrip())
        print(said[-1], flush=True)
    p.wait()
    clock.cancel()
    if late.is_set():
        raise SystemExit(f"{line} did not end in {minutes:g} minutes")
    if bool(p.returncode) != fails or says not in "\n".join(said):
        raise SystemExit(f"{line} ended with {p.returncode}" + (f", and should say: {says}" if says else ""))
    DONE.append(f"| `{line}` | {time.monotonic() - began:.0f} s |")
    return "\n".join(said)


def another_drive() -> Path:
    """A folder with a space in its name, on a drive Windows is not on when there is one."""
    import ctypes
    kind = ctypes.windll.kernel32.GetDriveTypeW
    drives = [d for d in "DEFGH" if kind(f"{d}:\\") == 3]
    return Path(f"{drives[0]}:\\" if drives else str(Path.home()), "My programs", "AutomatU")


class Window:
    def __init__(self, *folder: str):
        tools = subprocess.run([shutil.which("uv") or sys.exit("uv is not here"), "tool", "dir"], capture_output=True, text=True, check=True).stdout.strip()
        self.p = subprocess.Popen([Path(tools) / "automatu" / "Scripts" / "python.exe", "-c", WINDOW, *folder], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})

    def typed(self, line: str, minutes: float = 3, says: str = "") -> None:
        print(f"\n> {line}", flush=True)
        said, began, late = [], time.monotonic(), threading.Event()
        clock = threading.Timer(minutes * 60, lambda: (late.set(), self.p.kill()))
        clock.start()
        self.p.stdin.write(f"{line}\n".encode())
        self.p.stdin.flush()
        for part in self.p.stdout:
            said.append(part.decode("utf-8", "replace").rstrip())
            if said[-1] in ("<done>", "<failed>"):
                break
            print(said[-1], flush=True)
        clock.cancel()
        if late.is_set():
            raise SystemExit(f"{line} did not end in {minutes:g} minutes")
        if not said or said[-1] != "<done>" or says not in "\n".join(said):
            raise SystemExit(f"{line} failed" + (f", or did not say: {says}" if says else ""))
        DONE.append(f"| `{line}` | {time.monotonic() - began:.0f} s |")

    def close(self) -> None:
        self.p.stdin.close()
        self.p.wait(30)


def choose_canvas_folder(folder: Path) -> str:
    """What the button on CanvasX Studio's first page does, with the word that page carries."""
    base = "http://127.0.0.1:" + re.search(r"studio +running on port (\d+)", typed("status"))[1]
    with urllib.request.urlopen(base + "/", timeout=30) as r:
        word = re.search(r'name="studio-token" content="([^"]+)"', r.read().decode("utf-8"))[1]
    req = urllib.request.Request(base + "/api/host/setup/folders", method="POST", data=json.dumps({"canvas": str(folder)}).encode(),
                                 headers={"content-type": "application/json", "x-studio-token": word})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)["workspace"]


def main(first_release: bool = False) -> None:
    at = Path.home() / ".automatu" if first_release else another_drive()
    window = Window(*([] if first_release else [str(at)]))
    window.typed("/setup", minutes=45, says="Everything is here.")
    if missing := [f for f in ("apps/gitx/mcp/server.js", "apps/canvasx-studio/studio/start.js", "db/PG_VERSION") if not (at / f).is_file()]:
        raise SystemExit(f"{at} was chosen, and has no {missing}")
    if first_release:
        window.typed("/start all", minutes=6, says="/open studio")   # it says where the canvas folder is chosen
    else:
        if left := {f.name for f in (Path.home() / ".automatu").iterdir()} - {"settings.json", "logs", "run"}:
            raise SystemExit(f"left behind where the downloads waited: {left}")
        window.typed("/open canvasx", minutes=6, says="CanvasX Studio's own setup")
    print("\nThe canvas folder:", choose_canvas_folder(Path.home() / "Canvases"))
    if not first_release:
        window.typed("/open canvasx", minutes=6, says="Opened http://127.0.0.1:9075")
    window.typed("/start all", minutes=6)
    window.typed("/init sample", minutes=6, says="One box is behind its code")
    window.close()
    typed("setup", says="Everything is here.")                       # and typed without the terminal: there is nothing to ask
    typed("init", "sample", says="is there already")
    typed("notices", says="1 boxes behind")
    typed("doctor", minutes=4, says="Everything that runs works.")
    typed("stop", "all", "--yes", minutes=4)
    left = typed("status")
    if "running" in left:
        raise SystemExit("a server still runs after stop all")


# ------------------------------------------------------------------ a new version

SOURCE = Path(__file__).resolve().parents[1]
# Commits before the ones this AutomatU brings: a version with these moves GitX and CanvasX Studio too.
OTHERS = {"GITX": "d8891ef7f949ba24042d6f1367c42bcd77faca24", "STUDIO": "48f0f9879b9eff399d60df9f63ff26033c2bd27f"}
READ = """
import json, psycopg
from automatu import backup, settings, store, update
with psycopg.connect(settings.get("database"), autocommit=True) as c:
    holds = backup.holds(c)
print(json.dumps({"finds": update.contents(), "at": {n: settings.get(n) for n in ("gitx", "studio")}, "holds": {t: holds[t] for t in ("added_canvas", "binding", "map_run", "placement", "applied_migrations")}}))
store.close()
"""


def zipped(v: str, files: dict[str, bytes]) -> bytes:
    """Files as GitHub gives out a release."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f, text in files.items():
            z.writestr(f"AutomatU-{v}/{f}", text)
    return out.getvalue()


def this_source() -> dict[str, bytes]:
    return {f: (SOURCE / f).read_bytes() for f in subprocess.run(["git", "ls-files"], cwd=SOURCE, capture_output=True, text=True, check=True).stdout.splitlines()}


def as_version(v: str, migration: str, serve: str = "") -> bytes:
    """This source with another number, other programs beside it, and a change to how the data is kept."""
    files = this_source()
    files["pyproject.toml"] = re.sub(rb'(?m)^version = ".*"', f'version = "{v}"'.encode(), files["pyproject.toml"], count=1)
    files["automatu/setup.py"] += "".join(f"\n{name} = ({name}[0], {commit!r})\n" for name, commit in OTHERS.items()).encode()
    files["automatu/serve.py"] += f"\n{serve}\n".encode()
    files["automatu/migrations/900-later.sql"] = migration.encode()
    return zipped(v, files)


def releases(given: dict[str, bytes]) -> str:
    """Stands in for GitHub's releases; the last one given is the newest."""
    class Answer(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            newest = list(given)[-1]
            body = given.get(self.path.removeprefix("/v").removesuffix(".zip")) or json.dumps({"tag_name": f"v{newest}", "body": f"## What is new\n- All of {newest}"}).encode()
            self.send_response(200)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


def there() -> dict:
    """What a user would miss: the data as AutomatU finds it, and which GitX and CanvasX Studio there are, with the canvas folder chosen in it."""
    tools = Path(subprocess.run([shutil.which("uv"), "tool", "dir"], capture_output=True, text=True, check=True).stdout.strip())
    commit = lambda at: subprocess.run(["git", "rev-parse", "HEAD"], cwd=at, capture_output=True, text=True, check=True).stdout.strip()
    read = subprocess.run([tools / "automatu" / "Scripts" / "python.exe", "-P", "-c", READ], capture_output=True, text=True)
    if read.returncode:
        raise SystemExit(f"the data could not be read: {read.stderr}")
    said = json.loads(read.stdout)
    gitx, studio = map(Path, said.pop("at").values())
    return {**said, "gitx": commit(gitx), "studio": commit(studio), "settings": (studio / "studio.config.json").read_text(encoding="utf-8")}


def same(was: dict, now: dict, what: str) -> None:
    if wrong := {k: (was[k], now[k]) for k in was if was[k] != now[k]}:
        raise SystemExit(f"{what}, these are not as they were: {wrong}")
    print(f"\n{what}, these are as they were: {', '.join(was)}", flush=True)


def everything_runs() -> dict:
    if not shutil.which("git"):                       # /setup installed it after this window was opened
        os.environ["PATH"] += os.pathsep + str(Path(os.environ["ProgramFiles"]) / "Git" / "cmd")
    typed("start", "all", minutes=6)
    typed("doctor", minutes=4, says="Everything that runs works.")
    return there()


def newest() -> None:
    """The way everyone who has the release before gets this one, what is new in it, and the way back."""
    had, v = everything_runs(), tomllib.loads((SOURCE / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    os.environ["AUTOMATU_RELEASES"] = releases({v: zipped(v, this_source())})
    typed("update", "--yes", minutes=15, says=f"AutomatU {v} is in use.")
    same(had, there(), f"After {v}")
    typed("doctor", minutes=4, says="Everything that runs works.")
    typed("notices", says="1 boxes behind")
    typed("canvas", says="1 canvas in AutomatU.")
    typed("theme", "light", says="The terminal is light from now on.")
    typed("update", "back", "--yes", minutes=15, says="is back.")
    same(had, there(), "After going back")
    typed("doctor", minutes=4, says="Everything that runs works.")
    typed("stop", "all", "--yes", minutes=4)


def update() -> None:
    had, given = everything_runs(), {}
    os.environ["AUTOMATU_RELEASES"] = releases(given)
    given["99.0"] = as_version("99.0", "UPDATE placement SET region = region || ' spoiled';", "raise SystemExit('broken on purpose')")
    typed("update", "--yes", minutes=15, says="is back, with your data as it was.", fails=True)
    same(had, there(), "After a version broken on purpose")
    typed("doctor", minutes=4, says="Everything that runs works.")
    given["99.1"] = as_version("99.1", "ALTER TABLE placement ADD COLUMN later text NOT NULL DEFAULT 'new here';")
    typed("update", "--yes", minutes=15, says="AutomatU 99.1 is in use.")
    now = there()
    if (now["gitx"], now["studio"]) != tuple(OTHERS.values()):
        raise SystemExit(f"GitX and CanvasX Studio did not move with it: {now}")
    if now["holds"]["placement"] == had["holds"]["placement"]:
        raise SystemExit("the new version did not change how the data is kept")
    same({k: had[k] for k in ("finds", "settings")}, now, "After a good version")
    typed("doctor", minutes=4, says="Everything that runs works.")
    typed("notices", says="1 boxes behind")
    typed("update", "back", "--yes", minutes=15, says="is back.")
    same(had, there(), "After going back")
    typed("doctor", minutes=4, says="Everything that runs works.")
    typed("stop", "all", "--yes", minutes=4)


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") != "true" or sys.platform != "win32":
        sys.exit("This installs programs and stops every server: it runs only on GitHub's own Windows machines.")
    try:
        {"update": update, "newest": newest}.get("".join(sys.argv[1:]), lambda: main(sys.argv[1:] == ["0.1.0"]))()
    finally:
        if at := os.environ.get("GITHUB_STEP_SUMMARY"):
            head = "Typed to bring new versions" if sys.argv[1:] in (["update"], ["newest"]) else "Typed on a PC with nothing of AutomatU"
            Path(at).write_text("\n".join([f"| {head} | Took |", "|---|---|", *DONE]) + "\n", encoding="utf-8")
