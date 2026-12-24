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
    typed("setup", "--yes", minutes=45, says="Everything is here.")
    typed("setup", says="Everything is here.")                       # a second time there is nothing to ask
    typed("start", "all", minutes=6, says="/open studio")            # it says where the canvas folder is chosen
    print("\nThe canvas folder:", choose_canvas_folder(Path.home() / "Canvases"))
    typed("start", "all", minutes=6)
    typed("init", "sample", minutes=6, says="One box is behind its code")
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
