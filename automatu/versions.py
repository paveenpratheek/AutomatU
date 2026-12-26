"""The versions of AutomatU on this PC, side by side (t-0fec335d60). The install
line makes the first, in uv's folder, with the command automatu. Every later one
that /update brings is whole in a folder of its own, versions/<number> in
AutomatU's folder, and version.json there says which is in use. The command reads
it first and hands over, so nothing that runs is ever written over, and one
small file, written last, is all that changes over to a new version.

The install line run again puts a new version in uv's folder: from then on that
one is in use, as version.json was written for the one before it.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from . import settings

REPO = "paveenpratheek/AutomatU"
LINE = f"irm https://raw.githubusercontent.com/{REPO}/main/install.ps1 | iex"
NUMBER = re.compile(r"v?(\d+(?:\.\d+)*)")       # of a release: it becomes the name of a folder
AGAIN = 77                                      # what a terminal ends with when another version is to open in its place


def mine() -> str:
    """The version this program is. A folder of its source says it itself: what pip
    noted when it was installed from there is as old as that day."""
    if at := source():
        return tomllib.loads((at / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    return metadata.version("automatu")


def number(version: str) -> tuple[int, ...]:
    n = [int(x) for x in version.split(".")]
    while n and not n[-1]:
        n.pop()
    return tuple(n)


# ------------------------------------------------------------------ where each is

def folder() -> Path:
    return settings.home() / "versions"


def python(at: Path) -> Path:
    return at / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def _same(a: Path | str, b: Path | str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _file() -> Path:
    return settings.home() / "version.json"


def _read() -> dict:
    try:
        got = json.loads(_file().read_text(encoding="utf-8"))
        return got if isinstance(got, dict) and isinstance(got.get("now"), dict) and got["now"].get("folder") else {}
    except (OSError, ValueError):
        return {}


def base() -> Path:
    """The folder the install line made, whose command stays when versions come and go."""
    if _same(Path(sys.prefix).parent, folder()) and (known := _read().get("base")):
        return Path(known)
    return Path(sys.prefix)


def _made(at: Path) -> int:
    """When the AutomatU in a folder was installed: the install line run again is told by it."""
    kept = "Lib/site-packages" if sys.platform == "win32" else "lib/python*/site-packages"
    return max((f.stat().st_mtime_ns for d in at.glob(f"{kept}/automatu-*.dist-info") for f in d.iterdir()), default=0)


def _holds(at: dict) -> bool:
    """Whether version.json was written for what the install line made last."""
    first = base()
    return bool(at) and _same(at.get("base", ""), first) and at.get("made") == _made(first)


def in_use() -> Path:
    """The folder of the version the command starts."""
    at = _read()
    if _holds(at) and python(there := Path(at["now"]["folder"])).is_file():
        return there
    return base()


def this_one() -> bool:
    """Whether this program is the version in use, and not one that is still tried."""
    return _same(in_use(), sys.prefix)


def before() -> dict:
    """The version there was before the one in use, with the backup made then; empty when there is none to go back to."""
    at = _read()
    was = at.get("before") or {}
    if not was or not _same(in_use(), at["now"]["folder"]) or not python(Path(was["folder"])).is_file():
        return {}
    return was


def choose(version: str, at: Path, was: dict | None, told: bool = False) -> None:
    """From here on the command starts this one."""
    first = base()
    settings.put(_file(), json.dumps({"base": str(first), "made": _made(first), "now": {"version": version, "folder": str(at)},
                                      "before": was, "told": told}, indent=2) + "\n")


def news() -> str:
    """What the terminal says the first time a version opens, once."""
    at = _read()
    if not at or at.get("told", True) or not _same(at["now"]["folder"], sys.prefix):
        return ""
    waited = at.pop("waited", [])
    settings.put(_file(), json.dumps({**at, "told": True}, indent=2) + "\n")
    was = before()
    return " ".join([f"AutomatU {at['now']['version']} is in use.", *([f"/update back returns to {was['version']}."] if was else []),
                     *([f"Not run yet: {', '.join(waited)}."] if waited else [])])


def waited(typed: list[str]) -> None:
    """What was typed while the update worked, for the version that opens now to name."""
    if at := _read():
        settings.put(_file(), json.dumps({**at, "waited": typed}, indent=2) + "\n")


# ------------------------------------------------------------------ handing over

def run(at: Path, words: list[str]) -> int:
    """A version's own automatu, in this window, until it ends. What the user
    presses to stop it is for it, not for the one that waits here."""
    # -P: the folder the user is in is never where its parts are looked for.
    p = subprocess.Popen([str(python(at)), "-P", "-m", "automatu.cli", *words])
    while True:
        try:
            return p.wait()
        except KeyboardInterrupt:
            continue


def main() -> int:
    """The command automatu: this version, or the one that took its place; and
    after /update the terminal opens again, in the same window, as the new one."""
    words = sys.argv[1:]
    while True:
        try:
            at = in_use()
        except settings.Unreadable:          # the command line says it in words
            at = Path(sys.prefix)
        if _same(at, sys.prefix):
            from .cli import main as this
            code = this(words)
        else:
            code = run(at, words)
        if code != AGAIN:
            return code
        words = []


# ------------------------------------------------------------------ how this one came here

def source() -> Path | None:
    """The folder of AutomatU's source when it runs from it, where Git brings new versions."""
    at = Path(__file__).resolve().parents[1]
    return at if (at / "pyproject.toml").is_file() else None


def by_the_line() -> bool:
    return (base() / "uv-receipt.toml").is_file()


# ------------------------------------------------------------------ the newest, from GitHub

@dataclass(frozen=True)
class Release:
    version: str
    zip: str
    notes: str


def newest() -> Release:
    """The newest release, asked of GitHub only when the user asks (t-8b26d224d7)."""
    import urllib.error
    import urllib.request
    at = os.environ.get("AUTOMATU_RELEASES", "").rstrip("/")       # another place to ask, for a test
    ask = f"{at}/latest" if at else f"https://api.github.com/repos/{REPO}/releases/latest"
    try:
        with urllib.request.urlopen(urllib.request.Request(ask, headers={"user-agent": "automatu", "accept": "application/vnd.github+json"}), timeout=20) as r:
            got = json.load(r)
        tag = got["tag_name"]
        if not (found := NUMBER.fullmatch(tag)):
            raise ValueError(f"its name, {tag}, is not a version")
    except urllib.error.HTTPError as e:
        raise RuntimeError("GitHub answers a PC only so many times an hour: try again later" if e.code in (403, 429)
                           else f"GitHub did not say which version is the newest: {e.reason}") from None
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise RuntimeError(f"GitHub did not say which version is the newest: {getattr(e, 'reason', e)}") from None
    return Release(found[1], f"{at}/{tag}.zip" if at else f"https://github.com/{REPO}/archive/refs/tags/{tag}.zip", str(got.get("body") or ""))


# ------------------------------------------------------------------ bringing and removing

def _uv() -> str:
    there = shutil.which("uv") or next((str(p) for d in (".local", ".cargo") if (p := Path.home() / d / "bin" / "uv.exe").is_file()), None)
    if not there:
        raise RuntimeError("uv, which installed AutomatU, is no longer on this PC. The install line brings both: " + LINE)
    return there


def install(version: str, zip: str, say: Callable[[str, float | None], None]) -> Path:
    """A version made whole in a folder of its own. One that was interrupted is begun again."""
    from .setup import _run
    at, uv = folder() / version, _uv()
    if not _holds(_read()):                # the new one has to know from the start that it is not the one in use yet
        choose(mine(), Path(sys.prefix), None, told=True)
    remove(at)
    at.parent.mkdir(parents=True, exist_ok=True)
    _run([uv, "venv", "--managed-python", "--python", "3.12", str(at)], say, "installing it beside this one")
    _run([uv, "pip", "install", "--python", str(python(at)), f"automatu @ {zip}"], say, "installing it beside this one")
    return at


def remove(at: Path) -> None:
    """A version's folder taken away; the one in use never is."""
    from .setup import patiently
    from .setup import remove as away
    if not _same(at.parent, folder()) or _same(at, in_use()) or _same(at, sys.prefix):
        raise RuntimeError(f"{at} is in use, so it was left as it is")
    patiently(lambda: away(at))


def tidy() -> None:
    """Every version but the one in use and the one before it goes. One that a
    program still runs from, such as an agent's connection, goes next time."""
    keep = [in_use(), Path(sys.prefix), *([Path(was["folder"])] if (was := before()) else [])]
    for at in folder().iterdir() if folder().is_dir() else ():
        if not any(_same(at, k) for k in keep):
            shutil.rmtree(at, ignore_errors=True)
