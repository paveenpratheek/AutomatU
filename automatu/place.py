"""Where GitX, CanvasX Studio and what AutomatU makes itself are kept on a PC.

A GitX or CanvasX Studio the user has already is found and used where it is
(t-547c8e3503): with a second CanvasX Studio beside it, canvases can look lost,
as only the first knows where its data is (t-d042e433fd). What setup downloads
waits whole in one folder until the user has chosen where everything goes, and
is moved there (t-609cfc1dee). That folder becomes home in settings.json, with
the two programs in apps under it (t-0294b5a03d).
"""
from __future__ import annotations

import errno
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import psutil

from . import connect, servers, settings

NAME = {"gitx": "GitX", "studio": "CanvasX Studio"}
IS = {"gitx": Path("mcp", "server.js"), "studio": Path("studio", "start.js")}      # the file each is known by
RUNS = {"gitx": Path("mcp", "broker.js"), "studio": Path("studio", "start.js")}    # the file its server is
OWN = "AutomatU"          # the folder made inside a chosen one that has other things in it
LONGEST = 100             # letters in the folder's name: the programs' own files add about 120, and Windows stops at 260

Say = Callable[[str, "float | None"], None]


# ------------------------------------------------------------------ one that is here already

def is_one(id: str, folder: Path) -> bool:
    return (folder / IS[id]).is_file()


def _of_what_runs(id: str) -> Iterator[Path]:
    """The folder of the one that runs now, from the words it was started with."""
    try:
        pid = servers._listening().get(servers.port(id))
        if not pid:
            return
        p = psutil.Process(pid)
        words, begun = p.cmdline(), p.cwd()
    except (psutil.Error, OSError, RuntimeError):
        return
    for w in words:
        at = Path(begun, w)
        if at.parts[-2:] == RUNS[id].parts:
            yield at.parents[1]


def _start_link() -> str:
    """What Windows runs for the link with which CanvasX starts CanvasX Studio, when it was put in."""
    if sys.platform != "win32":
        return ""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\canvasx-studio\shell\open\command") as k:
            return str(winreg.QueryValueEx(k, "")[0])
    except OSError:
        return ""


def _of_the_agents(name: str) -> Iterator[Path]:
    """The scripts Claude Code and Antigravity are told to run for one of the three."""
    for agent in connect.AGENTS:
        try:
            said = connect._read(agent.file())
        except RuntimeError:
            continue
        projects = said.get("projects")
        for one in (said, *(projects.values() if isinstance(projects, dict) else ())):
            given = one.get("mcpServers") if isinstance(one, dict) else None
            args = (given.get(name) or {}).get("args") if isinstance(given, dict) and isinstance(given.get(name), dict) else None
            yield from (Path(a) for a in args or () if isinstance(a, str) and Path(a).is_absolute())


def _notex_settings(studio: Path | None = None) -> dict:
    """What NoteX keeps for the user, where the CanvasX Studio in this folder lets it."""
    data = servers.studio_config(studio).get("engineData")
    at = Path((data if isinstance(data, dict) else {}).get("notex") or servers.studio_data(studio) / "plugins" / "notex")
    try:
        got = json.loads((at / "config.json").read_text(encoding="utf-8-sig"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _folders(id: str) -> Iterator[Path]:
    yield from _of_what_runs(id)
    if id == "gitx":
        yield from (a.parents[1] for a in _of_the_agents("gitx") if a.parts[-2:] == IS["gitx"].parts)
        return
    if link := re.search(r'"([^"]+)[\\/]studio[\\/]launch\.js"', _start_link()):
        yield Path(link[1])
    ragx = _notex_settings().get("ragx")            # NoteX is told where RAGX is, in <CanvasX Studio>/ragx/plugin
    if isinstance(ragx, str) and len(Path(ragx).parts) > 2:
        yield Path(ragx).parents[1]
    yield from (a.parents[2] for a in _of_the_agents("notex") if len(a.parts) > 3)


def found(id: str) -> Path | None:
    """A GitX or CanvasX Studio on this PC that the settings do not name. Only
    what tells of one itself is asked; the disk is not searched."""
    for at in _folders(id):
        if is_one(id, at) and not at.is_relative_to(downloads()):
            return Path(os.path.normpath(at))
    return None


def which(folder: Path) -> tuple[str, Path] | None:
    """Which of the two a folder the user named is, also when they named one just inside or around it."""
    around = [folder, folder.parent, *(d for d in (sorted(folder.iterdir()) if folder.is_dir() else ()) if d.is_dir())]
    return next(((id, at) for at in around for id in NAME if is_one(id, at)), None)


def canvases(studio: Path | None = None) -> str:
    """The folder the user keeps canvases in, as they chose it in CanvasX Studio, or nothing."""
    at = _notex_settings(studio).get("workspace")
    return at if isinstance(at, str) else ""


def studio_is_new() -> bool:
    """Whether CanvasX Studio's own setup is still to be done, as it decides it itself."""
    done = servers.studio_config().get("setup")
    return not (isinstance(done, dict) and done.get("done")) and not canvases()


# ------------------------------------------------------------------ the folder for everything

def downloads() -> Path:
    """Where downloads wait, beside the settings: the same place whatever is chosen, so there is never a second one."""
    return settings.file().parent / "downloads"


def settled() -> bool:
    """Whether AutomatU's folder is decided: named by someone, or with anything
    in it that would be missed. Then new programs go beside that (t-12df1ba346)."""
    if settings.named("home"):
        return True
    worth_nothing = {settings.file().name, downloads().name, "run", "logs", "apps"}
    at = settings.home()
    there = [f.name for f in at.iterdir()] if at.is_dir() else []
    apps = [f.name for f in settings.apps().iterdir()] if settings.apps().is_dir() else []
    return any(n not in worth_nothing and not n.endswith(".tmp") for n in there) or any(not n.endswith(".part") for n in apps)


def gone() -> str:
    """The drive AutomatU's folder is on, when that drive is not there now, or nothing."""
    drive = settings.home().anchor
    return drive if drive and not Path(drive).exists() else ""


def _drive(at: Path) -> tuple[int, str]:
    """What kind of drive Windows says a folder is on, and how it is formatted."""
    import ctypes
    windows, how = ctypes.windll.kernel32, ctypes.create_unicode_buffer(64)          # type: ignore[attr-defined]
    kind = windows.GetDriveTypeW(at.anchor)
    windows.GetVolumeInformationW(at.anchor, None, 0, None, None, None, how, 64)
    return kind, how.value


def _refused(at: Path, need: int) -> str:
    """Why AutomatU's folder cannot be here, or nothing (t-a5193d1e5c)."""
    if sys.platform == "win32":
        kind, how = _drive(at)
        if kind in (0, 1):
            return f"There is no drive {at.drive} on this PC."
        if kind != 3:
            return f"{at.drive} is {'a network drive' if kind == 4 else 'a drive that can be taken out'}, and the database has to be on one that is always there."
        if how and how not in ("NTFS", "ReFS"):
            return f"{at.drive} is formatted as {how}, on which the database is not safe. It needs a drive formatted as NTFS, as Windows' own is."
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if (cloud := os.environ.get(name)) and at.is_relative_to(cloud):
            return f"{at} is in OneDrive, which would copy the database while it is being written and could damage it."
    for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)"):
        if (theirs := os.environ.get(name)) and at.is_relative_to(theirs):
            return f"{at} is Windows' own place, where only an administrator can write."
    if len(str(at)) > LONGEST:
        return f"That name is too long: Windows cannot reach every file under it. It can have {LONGEST} letters at most."
    if at.is_relative_to(downloads()):
        return "Downloads wait in that folder, and it goes when they are in their place."
    if (at / "db" / "PG_VERSION").is_file() and at != settings.home():
        return f"{at} has the database of another AutomatU in it, which this one has no password for."
    made = [d for d in (at, *at.parents) if not d.exists()]
    try:
        at.mkdir(parents=True, exist_ok=True)       # the only way to know: in a drive itself, Windows lets a user make folders but no files
        with tempfile.TemporaryFile(dir=at):
            pass
        free = shutil.disk_usage(at).free
    except OSError as e:
        return f"{at} cannot be written to: {e.strerror or e}."
    finally:
        for d in made:                              # it is made for good once it is chosen
            if d.is_dir():
                d.rmdir()
    if free < need:
        return f"There is not enough room in {at}: {need / 1e9:.1f} GB is needed and {free / 1e9:.1f} GB is free."
    return ""


def typed(text: str) -> Path:
    """A folder as someone types it or pastes it, in quotes or not."""
    words = os.path.expandvars(os.path.expanduser(text.strip().strip('"').strip()))
    at = Path(words + os.sep if re.fullmatch(r"[A-Za-z]:", words) else words)
    if not words or not at.is_absolute():
        raise ValueError(f"Give the whole folder, such as {'D:' + os.sep + OWN if sys.platform == 'win32' else '/srv/' + OWN}.")
    return Path(os.path.normpath(at))


def meant(at: Path, need: int = 0) -> Path:
    """The folder to use when someone chose this one: itself, or, when it has
    other things in it, a folder of AutomatU's own inside it. Raises ValueError
    with the reason, in words for the user, when it cannot be used."""
    if sys.platform == "win32" and at.drive.startswith("\\\\"):      # said before it is looked at: another computer answers late, or not at all
        raise ValueError(f"{at} is on another computer, and the database has to be on a drive of this one.")
    if at.is_file():
        raise ValueError(f"{at} is a file, not a folder.")
    try:
        others = at.is_dir() and any(at.iterdir())
    except OSError as e:
        raise ValueError(f"{at} cannot be looked into: {e.strerror or e}.") from None
    if at != settings.home() and (at == Path(at.anchor) or others) and not (at / "db" / "PG_VERSION").is_file():
        at = at / OWN
        if at.is_dir() and any(at.iterdir()) and at != settings.home() and not (at / "db" / "PG_VERSION").is_file():
            raise ValueError(f"{at.parent} has other things in it, and so has {at}. Choose an empty folder, or give a new name.")
    if why := _refused(at, need):
        raise ValueError(why)
    return at


# ------------------------------------------------------------------ Windows' own folder window

_PICK = """
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$d = New-Object System.Windows.Forms.FolderBrowserDialog
$d.Description = $env:AUTOMATU_PICK_TITLE
$d.ShowNewFolderButton = $true
if ($env:AUTOMATU_PICK_START -and (Test-Path -LiteralPath $env:AUTOMATU_PICK_START)) { $d.SelectedPath = $env:AUTOMATU_PICK_START }
$o = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false; Opacity = 0; StartPosition = 'CenterScreen' }
$o.Show(); $o.Activate()
if ($d.ShowDialog($o) -eq [System.Windows.Forms.DialogResult]::OK) { [Console]::Out.Write($d.SelectedPath) }
$o.Close()
"""


def pick(title: str, start: str = "") -> str:
    """The folder chosen in Windows' own window, or nothing when it was closed.
    The words go in the environment, so no name is ever part of a script."""
    if sys.platform != "win32":
        raise RuntimeError("there is no folder window here; type the folder")
    near = Path(start) if start else Path.home()
    while not near.is_dir() and near != near.parent:
        near = near.parent
    powershell = Path(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    try:
        r = subprocess.run([str(powershell), "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-Command", _PICK], capture_output=True, timeout=1800,
                           stdin=subprocess.DEVNULL, env={**os.environ, "AUTOMATU_PICK_TITLE": title, "AUTOMATU_PICK_START": str(near)},
                           creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError(f"the folder window did not open: {e}") from None
    if r.returncode:
        raise RuntimeError("the folder window did not open; type the folder")
    return r.stdout.decode("utf-8", "replace").strip()


# ------------------------------------------------------------------ moved to its place

def _copied(come: Path, part: Path, say: Say) -> None:
    whole, done = sum(len(files) for _, _, files in os.walk(come)) or 1, 0

    def one(a: str, b: str) -> str:
        nonlocal done
        done += 1
        if done % 50 == 0:
            say("moving", done / whole)
        return shutil.copy2(a, b)
    shutil.copytree(come, part, copy_function=one, symlinks=True)


def move(come: Path, place: Path, say: Say) -> None:
    """A finished download put in its place. On another drive it is copied beside
    it, and takes its name when all of it is there; only then does the download go."""
    from . import setup
    say("moving", None)
    if place.exists():
        if any(place.iterdir()):
            raise RuntimeError(f"{place} holds something else, so nothing was put there")
        place.rmdir()
    place.parent.mkdir(parents=True, exist_ok=True)
    part = place.with_name(place.name + ".part")
    setup.patiently(lambda: setup.remove(part))
    try:
        setup.patiently(lambda: os.replace(come, place))
        return
    except OSError as e:
        if e.errno != errno.EXDEV and getattr(e, "winerror", None) != 17:      # both say: it is another drive
            raise
    try:
        _copied(come, part, say)
        setup.patiently(lambda: os.replace(part, place))
    except (OSError, shutil.Error) as e:
        setup.remove(part)
        raise RuntimeError(f"it could not be copied to {place}: {' '.join(str(e).split())[:200]}") from None
    setup.patiently(lambda: setup.remove(come))
