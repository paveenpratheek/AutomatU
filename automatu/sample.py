"""A small finished project to look at (automatu init sample): a tea timer with
its plan on a canvas, four commits, and the reasons behind them in GitX. Its
last commit changes code under a box that was ticked before it, so the map
shows a box the code has moved past. Everything is made the way an agent would:
through Git, GitX and NoteX.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import project, servers, settings

NAME = "Tea Timer"
RULES = "chore: the rules agents follow and GitX's skill"      # its first commit


@dataclass(frozen=True)
class Commit:
    subject: str
    why: str
    files: dict[str, str]
    thoughts: list[dict] = field(default_factory=list)


LEAVES = '''"""The teas, and how each is made."""

TEAS = {                      # minutes to steep, and how hot the water is in degrees
    "green": (3, 80),
    "black": (4, 95),
    "oolong": (5, 90),
    "white": (4, 75),
    "peppermint": (7, 100),
}


def find_tea(asked):
    """The tea whose name begins as asked, or None when no one tea does."""
    fits = [name for name in TEAS if name.startswith(asked.strip().lower())]
    return fits[0] if len(fits) == 1 else None


def close_to(asked):
    """The teas that share a letter pair with what was asked, for when none fits."""
    pairs = {asked[i:i + 2].lower() for i in range(len(asked) - 1)}
    return [name for name in TEAS if any(p in name for p in pairs)]


def how_to_make(name):
    """One line saying how a tea is made."""
    minutes, degrees = TEAS[name]
    return f"{name} tea: {minutes} minutes in water of {degrees} degrees"
'''
SLEEPS = '''"""Counts a tea down and rings when it is ready."""
import time


def countdown(minutes, show):
    """Counts the seconds down, showing each one."""
    left = int(minutes * 60)
    while left > 0:
        show(as_clock(left))
        time.sleep(1)
        left -= 1


def as_clock(seconds):
    """Seconds written as 3:05."""
    return f"{seconds // 60}:{seconds % 60:02d}"


def ring(times=3):
    """Rings the terminal's bell."""
    for _ in range(times):
        print("\\a", end="", flush=True)
        time.sleep(0.4)
'''
BY_CLOCK = SLEEPS.replace('''    """Counts the seconds down, showing each one."""
    left = int(minutes * 60)
    while left > 0:
        show(as_clock(left))
        time.sleep(1)
        left -= 1
''', '''    """Counts down to a moment on the clock, so slow drawing never makes it late."""
    ready = time.monotonic() + minutes * 60
    while (left := ready - time.monotonic()) > 0:
        show(as_clock(round(left)))
        time.sleep(min(left, 0.2))
''')
CUPS = '''"""Writes down every cup, so a day's tea can be counted."""
import datetime
import json


def pour(file, tea):
    """Adds one cup to the file, a line of its own, so nothing written before is touched."""
    cup = {"tea": tea, "at": datetime.datetime.now().isoformat(timespec="minutes")}
    with open(file, "a", encoding="utf-8") as out:
        out.write(json.dumps(cup) + "\\n")


def cups(file):
    """Every cup written down so far."""
    try:
        with open(file, encoding="utf-8") as lines:
            return [json.loads(line) for line in lines if line.strip()]
    except FileNotFoundError:
        return []


def on_day(file, day):
    """How many cups were poured on a day, given as 2026-12-24."""
    return sum(1 for cup in cups(file) if cup["at"].startswith(day))
'''


def _decided(key: str, text: str, because: str) -> dict:
    return {"key": key, "kind": "decision", "outcome": "accepted", "decided_by": "agent", "text": text, "forces": [{"direction": "forward", "text": because}]}


def _turned_down(text: str, because: str, for_: str) -> dict:
    return {"key": "not", "kind": "decision", "outcome": "rejected", "decided_by": "agent", "text": text,
            "forces": [{"direction": "backward", "kind": "structural", "text": because}], "links": [{"type": "lost-to", "to": for_}]}


BUILT = (
    Commit("feat(leaves): a table of teas with the water's degrees and steeping minutes, and finding a tea by its first letters",
           "Each tea in the table - green, black, oolong, white, peppermint - has how hot\nits water is and how long the leaves steep. A tea is looked up by the first\nletters of its name, and when none fits, teas with a name like it are suggested.",
           {"tea/leaves.py": LEAVES},
           [_decided("table", "The teas are a table in the code, each with its water's degrees and its steeping minutes.",
                     "Five teas change once a year at most, and looking one up should work with no internet."),
            _turned_down("Read the table of teas, their degrees and steeping minutes from a tea shop's website.",
                         "Looking up a tea would stop working whenever the shop changed its page.", "table")]),
    Commit("feat(timer): a countdown that shows the time left every second and rings the bell at zero",
           "The countdown shows the time left second by second, so a glance is enough,\nand rings the terminal's own bell when it reaches zero.", {"tea/timer.py": SLEEPS},
           [_decided("bell", "When the countdown reaches zero it rings the terminal's own bell.", "The bell works on every computer without a sound file or a library.")]),
    Commit("feat(cups): a diary file with a line for every cup poured, and the count of a day's cups",
           "Each cup poured is written as a new line at the end of the diary file, with its\ntea and the date, so a crash while writing can lose that cup and no other. The\ncups of a day are counted by reading the diary.", {"tea/cups.py": CUPS},
           [_decided("lines", "The diary of cups is a file with one line for each cup poured, not a database.",
                     "Nothing written in the diary before is touched, and any editor can read it.")]),
)
LATER = Commit("fix(timer): the countdown ends by the clock, as sleeping one second at a time rang the bell late",
               "Showing the time left took a little of every second, so a countdown of four\nminutes rang the bell three seconds late. It now looks at the clock for the time\nleft.", {"tea/timer.py": BY_CLOCK},
               [_decided("clock", "The countdown reads the time left from the clock instead of taking one second off at a time.",
                         "Sleeping a second and then showing the time left takes longer than a second, and the difference added up.")])


def _node(script: str, *a: str, given: str | None = None) -> str:
    node = servers.program("node")
    if not node:
        raise RuntimeError("Node.js is not on this PC yet: /setup installs it")
    r = subprocess.run([node, str(Path(settings.get("gitx")) / "mcp" / script), *a], input=given or "", capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=120, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    if r.returncode:
        raise RuntimeError(f"GitX did not take it: {' '.join((r.stderr or r.stdout).split())[-300:]}")
    return r.stdout


def _commit(folder: Path, c: Commit, before: str) -> str:
    """One commit with the thoughts behind it, recorded and settled as an agent does."""
    said = json.loads(_node("call.js", "gitx_thought_record", "-", given=json.dumps({"cwd": str(folder), "thoughts": c.thoughts})))
    if not said.get("ok"):
        raise RuntimeError(f"GitX did not take the reasons: {json.dumps(said)[:300]}")
    ids = [t["id"] for t in said["thoughts"]]
    for name, text in c.files.items():
        f = folder / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8", newline="\n")
        project.git(folder, "add", "--", name)
    link = f"GitX-Builds-On: {before}" if before else f"GitX-Root: {NAME}"
    sha = commit(folder, f"{c.subject}\n\n{c.why}\n\n{link}\nGitX-Thoughts: {', '.join(ids)}")
    _node("tools/promote.js", str(folder), sha, *ids)
    return sha[:7]


def commit(folder: Path, message: str) -> str:
    """A commit under a name of the sample's own: a new PC may have none set, and it is not the user's work."""
    project.git(folder, "-c", "user.name=AutomatU sample", "-c", "user.email=sample@example.com", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
                "commit", "--quiet", "-m", message)
    return project.git(folder, "rev-parse", "HEAD")


def _made(folder: Path) -> dict[str, str]:
    """The sample's commits an earlier try made, by their subjects."""
    lines = project.git(folder, "log", "--all", "--format=%H %s").splitlines()
    return {subject: sha[:7] for sha, _, subject in (line.partition(" ") for line in lines)}


def make(say: Callable[[str, str, str], None]) -> dict:
    """The whole sample, saying each part as it is done. Returns its map, or None
    for the map when it was all there. After its canvas an earlier try may have
    stopped anywhere, and this one goes on from there."""
    from .maps import latest_map, make_map
    from .notices import notices, refresh
    folder, made = settings.home() / "sample" / NAME, {}
    if folder.exists():
        if not project.bound(folder):
            raise RuntimeError(f"an earlier try did not finish: delete {folder} and its canvas in CanvasX, then try again")
        made = _made(folder)
        if {RULES, *(c.subject for c in (*BUILT, LATER))} <= set(made) and latest_map(str(folder)):
            return {"folder": folder, "map": None}
        if made:
            _node("tools/promote.js", str(folder))      # reasons whose commit was made, and which it had not settled yet
    folder.mkdir(parents=True, exist_ok=True)
    names = project.names_for(folder)
    for step in project.lacking(folder, lambda n: [project.filled("sample.xml", n), project.filled("works.xml", n)]):
        say(step.id, "busy", "making it")
        say(step.id, "on", step.do())
    now = project.bound(folder)
    names["canvas"] = now["canvas"]
    say("commits", "busy", "making them")
    if RULES not in made:
        project.git(folder, "add", "-A")
        commit(folder, RULES)
    shas: list[str] = []
    for c in BUILT:
        shas.append(made.get(c.subject) or _commit(folder, c, shas[-1] if shas else ""))
    if LATER.subject not in made:
        _tick(names, shas)
        time.sleep(1.1)                        # Git keeps whole seconds, and this one comes after the tick
        _commit(folder, LATER, shas[1])
    say("commits", "on", "four, with the reasons behind them")
    say("map", "busy", "placing the code under the plan")
    m = make_map(str(folder))
    refresh(m["repo"])
    m["behind"] = notices(m["repo"])["count"]            # not what this added: an AutomatU that is running may have found it first
    say("map", "on", f"{m['placed']} of {m['regions']} pieces of code are placed under the plan")
    return {"folder": folder, "map": m}


def _tick(names: dict[str, str], shas: list[str]) -> None:
    """The plan's steps ticked with the commit of each, two to a box; the boxes keep the ids NoteX gave them."""
    from .sources.canvas import read_canvas_script
    script = read_canvas_script(names["canvas"])
    totem = next(t for t in re.findall(r"<Totem\b.*?</Totem>", script, re.S) if f'name="{names["plan"]}"' in t[:t.index(">")])
    ticks = iter([sha for sha in shas for _ in range(2)])
    totem = re.sub(r"- \[ \] ([^\n<]*)", lambda m: f"- [x] {m[1]} ({next(ticks)})", totem)
    project.write(f'<Canvas name="{names["canvas"]}">\n{totem}\n</Canvas>')
