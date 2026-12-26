"""What AutomatU needs to know about this PC, in one file: settings.json in
AutomatU's own folder (t-1e639e506b). Everything has a default, so the file need
not be there, and no folder of anyone's PC is written in the code.

  home              the folder for everything AutomatU makes or fetches here, as
                    chosen in /setup
  gitx              GitX's folder
  studio            CanvasX Studio's folder, which NoteX, RAGX and CanvasX come in
  notex_runtime     the file a running NoteX leaves its address in, when NoteX is
                    not where CanvasX Studio's own settings say
  model             the search model AutomatU places with
  ragx_model        the search model chosen for RAGX, which keeps it itself
  ollama            Ollama's address
  database          the address of the database
  workdesks_tokens  Work Desks' tokens file, when Work Desks is on this PC
  desk_agents       the folder of the agents at desks
  calibrate         {folder: totem on the Harness canvas}, for automatu calibrate
  theme             the terminal's colours, dark or light, as chosen with /theme

An environment variable goes before the file, as it did before there was one.
Ask here each time a setting is used and never keep one from when AutomatU
started: /setup and /model write new ones while it runs (t-643a1eb771).
"""
from __future__ import annotations

import json
import os
import tempfile
import urllib.parse
from pathlib import Path

ENV = {"home": "AUTOMATU_HOME", "gitx": "GITX_DIR", "studio": "AUTOMATU_STUDIO", "notex_runtime": "NOTEX_RUNTIME",
       "model": "AUTOMATU_EMBED_MODEL", "ollama": "OLLAMA_URL", "database": "AUTOMATU_DB_URL",
       "ragx_model": "", "workdesks_tokens": "AUTOMATU_WORKDESKS_TOKENS", "desk_agents": "AUTOMATU_DESK_AGENTS", "calibrate": "",
       "theme": ""}
FIXED = {"model": "bge-m3", "ragx_model": "embeddinggemma-2:440m", "ollama": "http://127.0.0.1:11434",
         "database": "postgresql://automatu:automatu@127.0.0.1:5433/automatu", "calibrate": {}, "theme": "dark"}


class Unreadable(RuntimeError):
    """The file is there but cannot be read as settings. Said, never passed
    over: the defaults name another folder, and AutomatU would start on an
    empty database there as if everything were gone (t-da1e8cc510)."""


def _env(key: str) -> str:
    return (os.environ.get(ENV[key]) or "").strip() if ENV[key] else ""


def file() -> Path:
    """Where the file is: in the folder AUTOMATU_HOME names, else in .automatu
    in the user's own folder - even when home, set in it, is somewhere else."""
    if f := (os.environ.get("AUTOMATU_SETTINGS") or "").strip():
        return Path(f)
    return Path(_env("home") or Path.home() / ".automatu") / "settings.json"


def read() -> dict:
    f = file()
    try:
        got = json.loads(f.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Unreadable(f"AutomatU's settings in {f} cannot be read: {e}") from None
    if not isinstance(got, dict):
        raise Unreadable(f"AutomatU's settings in {f} are not a list of names and values")
    for key, value in got.items():
        if key in ENV and not isinstance(value, dict if key == "calibrate" else str):
            raise Unreadable(f"AutomatU's settings in {f}: {key} is not {'a list of folders' if key == 'calibrate' else 'text'}")
    return got


def get(key: str):
    """One setting: the environment's, else the file's, else its default."""
    return _env(key) or read().get(key) or _default(key)


def ollama() -> str:
    """Ollama's address, which may be another PC's. Python would open a file as readily as a web address."""
    at = get("ollama").rstrip("/")
    if urllib.parse.urlsplit(at).scheme not in ("http", "https"):
        raise Unreadable(f"Ollama's address in AutomatU's settings is {at}: it must begin with http:// or https://")
    return at


def on_this_pc(address: str) -> str:
    """An address that a program here wrote down for itself, as NoteX does. A
    word that opens it goes along with every question, so nothing is sent
    when the address is not on this PC."""
    at = urllib.parse.urlsplit(str(address))
    if at.scheme != "http" or at.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise RuntimeError(f"{address} is not an address on this PC, so nothing was sent to it")
    return str(address).rstrip("/")


def named(key: str) -> bool:
    """Whether the environment or the file names it, rather than its default."""
    return bool(_env(key) or read().get(key))


def _default(key: str):
    if key in FIXED:
        return FIXED[key]
    return {"home": lambda: str(Path.home() / ".automatu"),
            "gitx": lambda: str(apps() / "gitx"),
            "studio": lambda: str(apps() / "canvasx-studio"),
            "notex_runtime": lambda: str(notex() / "plugin" / "runtime.json"),
            "desk_agents": lambda: str(home() / "desk-agents"),
            "workdesks_tokens": lambda: ""}[key]()


def home() -> Path:
    return Path(get("home"))


def apps() -> Path:
    """The programs AutomatU fetched itself."""
    return home() / "apps"


def notex() -> Path:
    """The NoteX that CanvasX Studio runs: the folder its settings name, else
    the one that comes in it."""
    studio = Path(get("studio"))
    try:
        named = json.loads((studio / "studio.config.json").read_text(encoding="utf-8-sig"))["projects"]["notex"]
        return Path(named)
    except (OSError, ValueError, KeyError, TypeError):
        return studio / "notex"


def save(**changes) -> None:
    """Writes these settings into the file, keeping the others; None takes one out."""
    if unknown := set(changes) - set(ENV):
        raise ValueError(f"not a setting: {', '.join(sorted(unknown))}")
    now = {k: v for k, v in {**read(), **changes}.items() if v is not None}
    put(file(), json.dumps(now, indent=2, ensure_ascii=False) + "\n")


def put(f: Path, text: str) -> None:
    """A file that only this user can read, written beside its place first, so a stop halfway never leaves half of it."""
    f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=f.stem + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(tmp, f)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
