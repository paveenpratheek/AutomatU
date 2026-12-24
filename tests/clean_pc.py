"""AutomatU installed and used on a Windows PC that has nothing of it, by typing
what a new user types: setup, start, choose the canvas folder, the sample, the
doctor, stop. Run by .github/workflows/clean-windows.yml.

It installs programs, downloads the search models and stops every server, so it
runs only on a machine of GitHub's, which is thrown away afterwards - never on
anybody's PC. pytest does not collect it."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

DONE: list[str] = []


def typed(*words: str, minutes: float = 3, says: str = "") -> str:
    """One command as a user types it. Stops everything here when it fails, or does not say what it should."""
    line, began = "automatu " + " ".join(words), time.monotonic()
    print(f"\n> {line}", flush=True)
    p = subprocess.Popen([str(Path(sys.executable).with_name("automatu.exe")), *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    try:
        said = p.communicate(timeout=minutes * 60)[0].decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        p.kill()
        print(p.communicate()[0].decode("utf-8", "replace"))
        raise SystemExit(f"{line} did not end in {minutes:g} minutes")
    print(said, flush=True)
    if p.returncode or says not in said:
        raise SystemExit(f"{line} ended with {p.returncode}" + (f", and should say: {says}" if says else ""))
    DONE.append(f"| `{line}` | {time.monotonic() - began:.0f} s |")
    return said


def choose_canvas_folder(folder: Path) -> str:
    """What the button on CanvasX Studio's first page does, with the word that page carries."""
    from automatu import servers
    base = f"http://127.0.0.1:{servers.port('studio')}"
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
