"""AutomatU used on a Windows PC that has nothing it needs, by typing what a new
user types after the one line that installs it, in a folder of no project: setup,
start, choose the canvas folder, the sample, the doctor, stop. Run by .github/workflows/clean-windows.yml.

It installs programs, downloads the search models and stops every server, so it
runs only on a machine of GitHub's, which is thrown away afterwards - never on
anybody's PC. pytest does not collect it."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

DONE: list[str] = []
# The terminal's commands in one program that stays open, begun as its window is:
# what /setup makes and installs has to be known to what is typed after it.
WINDOW = """import sys
from automatu import cli, commands, servers
servers.programs_in_path()
for line in sys.stdin:
    print("<done>" if commands.run(line, commands.Lines(yes=True)) else "<failed>", flush=True)
"""
sys.stdout.reconfigure(encoding="utf-8")            # GitHub's Windows gives a program an older alphabet, without the squares


def typed(*words: str, minutes: float = 3, says: str = "") -> str:
    """One command as a user types it. Stops everything here when it fails, or does not say what it should."""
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
    if p.returncode or says not in "\n".join(said):
        raise SystemExit(f"{line} ended with {p.returncode}" + (f", and should say: {says}" if says else ""))
    DONE.append(f"| `{line}` | {time.monotonic() - began:.0f} s |")
    return "\n".join(said)


class Window:
    def __init__(self):
        tools = subprocess.run([shutil.which("uv") or sys.exit("uv is not here"), "tool", "dir"], capture_output=True, text=True, check=True).stdout.strip()
        self.p = subprocess.Popen([Path(tools) / "automatu" / "Scripts" / "python.exe", "-c", WINDOW], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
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


def main() -> None:
    window = Window()
    window.typed("/setup", minutes=45, says="Everything is here.")
    window.typed("/start all", minutes=6, says="/open studio")       # it says where the canvas folder is chosen
    print("\nThe canvas folder:", choose_canvas_folder(Path.home() / "Canvases"))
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


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") != "true" or sys.platform != "win32":
        sys.exit("This installs programs and stops every server: it runs only on GitHub's own Windows machines.")
    try:
        main()
    finally:
        if at := os.environ.get("GITHUB_STEP_SUMMARY"):
            Path(at).write_text("\n".join(["| Typed on a PC with nothing of AutomatU | Took |", "|---|---|", *DONE]) + "\n", encoding="utf-8")
