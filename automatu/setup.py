"""What AutomatU needs on a PC, looked for and installed one by one (/setup), and
the search model RAGX uses (/model). What is there already is used as it is.

Git, Node.js and Ollama come from winget, Windows' own installer. GitX and
CanvasX Studio, which brings NoteX, RAGX and CanvasX, come from GitHub at the
versions this AutomatU was tried with (t-56be86281f), unless the user has them
already. Each is made ready where downloads wait, and moved to its place when it
is whole and the user has said where that is (place.py), so half a download is
never taken for the program.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import place, servers, settings

GITX = ("https://github.com/paveenpratheek/Project-GitX.git", "35fd0c949bf0214b800a609adc926c6a33f76cc3")
STUDIO = ("https://github.com/paveenpratheek/CanvasX-Studio.git", "d99b759e03691bee40f9f8aae229e61f11efb764")
NODE = 24                                 # the version CanvasX Studio needs, or newer
OWN_MODEL = "bge-m3"                      # AutomatU's: its placement is tuned for no other
MODELS = (                                # the ones RAGX suggests: name, what it is, megabytes
    ("embeddinggemma-2:440m", "text and figures", 671),
    ("embeddinggemma-2:740m", "text and figures, larger", 1285),
    ("bge-m3", "many languages, text only", 1158),
    ("nomic-embed-text-v2-moe", "many languages, text only", 958),
    ("qwen3-embedding:0.6b", "many languages, text only", 639),
    ("mxbai-embed-large", "English, text only", 670),
    ("nomic-embed-text", "English, text only, small", 274),
)
MB = {name: mb for name, _, mb in MODELS}

Say = Callable[[str, "float | None"], None]       # what it is doing, and how far it is when that is known


@dataclass(frozen=True)
class Part:
    id: str
    mb: int                                       # megabytes to download
    look: Callable[[], tuple[bool, str]]          # whether it is here, and which it is or what is wrong
    install: Callable[[Say], None] | None = None  # what is done first: the program installed, or downloaded
    needs: tuple[str, ...] = ()
    winget: bool = False
    put: Callable[[Say], None] | None = None      # what is done in AutomatU's folder, once it is known


# ------------------------------------------------------------------ running programs

def _run(cmd: list[str], say: Say, doing: str, cwd: Path | None = None, longest: float = 3600, bar: str = "") -> str:
    """Runs a program to its end, saying how far it is when its lines give a
    percentage after the words in bar. Raises with the last it said when it fails."""
    env = servers.with_programs({"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"})
    say(doing, None)
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    late = threading.Event()

    def give_up() -> None:
        late.set()
        servers._end(p.pid)
    clock = threading.Timer(longest, give_up)
    clock.daemon = True
    clock.start()
    said, line = [], b""
    try:
        while chunk := p.stdout.read1(4096):
            *whole, line = re.split(rb"[\r\n]+", line + chunk)
            for w in whole:
                text = w.decode("utf-8", "replace").strip()
                if not re.search(r"\w", text):       # a drawn bar or a blank line
                    continue
                said.append(text)
                if bar and (m := re.search(re.escape(bar) + r"\D*(\d{1,3})%", text)):
                    say(doing, int(m[1]) / 100)
        code = p.wait()
    finally:
        clock.cancel()
        p.stdout.close()
    if late.is_set():
        raise RuntimeError(f"it did not finish in {longest / 60:.0f} minutes")
    if code:
        said.append(line.decode("utf-8", "replace").strip())
        raise RuntimeError(" ".join(" ".join(s for s in said if s)[-300:].split()) or f"it ended with {code}")
    return "\n".join(said)


def _version(name: str) -> str:
    """The version a program gives of itself, or nothing when it is not here."""
    exe = servers.program(name)
    if not exe:
        return ""
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                           stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    except (OSError, subprocess.SubprocessError):
        return ""
    found = re.search(r"\d+(\.\d+)+", r.stdout + r.stderr)
    return found[0] if found else ""


def _winget(id: str, page: str) -> Callable[[Say], None]:
    def install(say: Say) -> None:
        exe = shutil.which("winget")
        if not exe:
            raise RuntimeError(f"Windows' installer, winget, is not on this PC: get it from {page}, then /setup again")
        _run([exe, "install", "--id", id, "-e", "--source", "winget", "--silent", "--disable-interactivity",
              "--accept-package-agreements", "--accept-source-agreements"], say, "installing; Windows may ask you to allow it")
    return install


# ------------------------------------------------------------------ the programs

def _git() -> tuple[bool, str]:
    v = _version("git")
    return bool(v), v


def _node() -> tuple[bool, str]:
    v = _version("node")
    if v and int(v.split(".")[0]) < NODE:
        return False, f"{v} is too old: {NODE} or newer is needed"
    return bool(v), v


def _ollama() -> tuple[bool, str]:
    if not _ollama_is_here():
        return True, f"on {settings.get('ollama')}"
    v = _version("ollama")
    return bool(v), v


def _ollama_is_here() -> bool:
    return urllib.parse.urlsplit(settings.get("ollama")).hostname in ("127.0.0.1", "localhost", "::1")


# ------------------------------------------------------------------ GitX and CanvasX Studio

def _npm(folder: Path, say: Say, doing: str) -> None:
    """npm ci, run by Node itself: npm on Windows is a script that only a shell runs."""
    node = servers.program("node")
    cli = Path(node or "").parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
    npm = [node, str(cli)] if node and cli.is_file() else [shutil.which("npm") or "npm"]
    _run([*npm, "ci", "--omit=dev", "--no-audit", "--no-fund"], say, doing, cwd=folder)


def remove(folder: Path) -> None:
    """Takes away a folder that was not finished; Git's own files in it cannot be written to."""
    def allow(do, path, _):
        os.chmod(path, stat.S_IWRITE)
        do(path)
    if folder.exists():
        shutil.rmtree(folder, onexc=allow)


def patiently(do: Callable[[], None]) -> None:
    """Done as soon as Windows lets it: a virus scanner may still be reading what
    was just written, or a program that has ended may still hold it."""
    for tries in range(20):
        try:
            return do()
        except PermissionError:
            if tries == 19:
                raise
            time.sleep(0.5)


def _fetch(at: Path, repo: tuple[str, str], say: Say, ready: Callable[[Path], None]) -> None:
    """A repository at one commit, made ready beside this folder and given its name when it is whole."""
    if at.exists() and any(at.iterdir()):
        raise RuntimeError(f"{at} holds something else, so nothing was put there")
    git, (url, commit) = servers.program("git"), repo
    part = at.with_name(at.name + ".part")
    patiently(lambda: remove(part))
    part.mkdir(parents=True)
    _run([git, "init", "--quiet"], say, "downloading", cwd=part)
    _run([git, "config", "core.longpaths", "true"], say, "downloading", cwd=part)
    _run([git, "remote", "add", "origin", url], say, "downloading", cwd=part)
    _run([git, "fetch", "--depth", "1", "--progress", "origin", commit], say, "downloading", cwd=part, bar="Receiving objects:")
    _run([git, "-c", "advice.detachedHead=false", "checkout", "--quiet", "FETCH_HEAD"], say, "downloading", cwd=part)
    ready(part)
    if at.exists():
        at.rmdir()                          # empty, as looked at above
    patiently(lambda: os.replace(part, at))


def _app(id: str) -> tuple[tuple[str, str], Callable[..., None]]:
    """Where GitX or CanvasX Studio comes from, and how it is got."""
    return {"gitx": (GITX, get_gitx), "studio": (STUDIO, get_studio)}[id]


def waiting(id: str) -> bool:
    """Whether it is downloaded, at the commit wanted, and not in its place yet (t-813708dd14)."""
    at = place.downloads() / id
    try:
        return at.is_dir() and commit_of(at) == _app(id)[0][1]
    except (OSError, RuntimeError):               # not whole after all: it is downloaded again
        return False


def fetch(id: str, say: Say) -> None:
    """GitX or CanvasX Studio downloaded, to where downloads wait. One that a
    /setup before this one downloaded, and could not put in its place, is used."""
    to = Path(settings.get(id))
    if to.exists() and any(to.iterdir()):         # said before anything is downloaded for nothing
        raise RuntimeError(f"{to} holds something else, so nothing was put there")
    if waiting(id):
        return
    at = place.downloads() / id
    patiently(lambda: remove(at))
    _app(id)[1](say, at)


def put(id: str, say: Say) -> None:
    place.move(place.downloads() / id, Path(settings.get(id)), say)
    if place.downloads().is_dir() and not any(place.downloads().iterdir()):
        place.downloads().rmdir()


def _not_here(id: str) -> tuple[bool, str]:
    if waiting(id):
        return False, "downloaded, and not in its place yet"
    at = place.found(id)
    return False, f"found in {at}" if at else ""


def _gitx() -> tuple[bool, str]:
    at = Path(settings.get("gitx"))
    if not (at / "mcp" / "server.js").is_file():
        return _not_here("gitx")
    if not (at / "node_modules" / "ws").is_dir():
        return False, f"in {at}, without its packages: run npm install there"
    return True, _package_version(at)


def _package_version(folder: Path) -> str:
    try:
        return str(json.loads((folder / "package.json").read_text(encoding="utf-8")).get("version") or "here")
    except (OSError, ValueError, AttributeError):
        return "here"


def commit_of(folder: Path) -> str:
    """The commit a program fetched here is at, or nothing when it is no repository of its own."""
    if not (folder / ".git").exists():
        return ""
    return _run([servers.program("git") or "git", "rev-parse", "HEAD"], lambda *a: None, "", cwd=folder, longest=60).strip()


def changed_in(folder: Path) -> bool:
    """Whether someone changed files of a program that was fetched here. What it adds itself does not count."""
    return bool(_run([servers.program("git") or "git", "status", "--porcelain", "--untracked-files=no", "--ignore-submodules=untracked"],
                     lambda *a: None, "", cwd=folder, longest=120))


def aside(id: str, commit: str) -> Path:
    """Where GitX or CanvasX Studio waits at a commit that is not the one in use."""
    at = Path(settings.get(id))
    return at.with_name(f"{at.name}.{commit[:8]}")


def get_gitx(say: Say, at: Path) -> None:
    _fetch(at, GITX, say, lambda part: _npm(part, say, "adding its packages"))


def _studio() -> tuple[bool, str]:
    at = Path(settings.get("studio"))
    if not (at / "studio" / "start.js").is_file():
        return _not_here("studio")
    named = servers.studio_config().get("projects") or {}
    for id, folder, marker in (("rag", "ragx", "pdfjs-dist"), ("notex", "notex", "yjs")):
        repo = Path(named.get(id) or at / folder)
        if not (repo / "engine" / "cli.js").is_file() or not (repo / "node_modules" / marker).is_dir():
            return False, f"in {at}, without all of {folder}: run npm run setup there"
    return True, _package_version(at)


def get_studio(say: Say, at: Path) -> None:
    def ready(part: Path) -> None:
        _run([servers.program("git"), "-c", "core.longpaths=true", "submodule", "update", "--init", "--depth", "1", "--progress"], say,
             "downloading NoteX, RAGX and CanvasX", cwd=part, bar="Receiving objects:")
        for folder, name in (("ragx", "RAGX"), ("notex", "NoteX")):
            _npm(part / folder, say, f"adding {name}'s packages")
    _fetch(at, STUDIO, say, ready)


# ------------------------------------------------------------------ the database

def _database() -> tuple[bool, str]:
    from . import localdb
    from psycopg.conninfo import conninfo_to_dict
    if localdb.made():
        return True, "its own Postgres"
    at = conninfo_to_dict(settings.get("database"))
    if at.get("host") not in localdb.LOCAL:
        return True, f"on {at.get('host')}"
    if servers.port("database") in servers._listening():
        return True, f"another Postgres, on port {servers.port('database')}"
    return False, ""


def _make_database(say: Say) -> None:
    from . import localdb
    if localdb.programs() is None:
        raise RuntimeError("Postgres's programs are not installed: pip install \"automatu[local]\"")
    say("making it", None)
    if not settings.named("database"):       # nobody else's PC has this password
        settings.save(database=f"postgresql://automatu:{secrets.token_urlsafe(24)}@127.0.0.1:{servers.port('database')}/automatu")
    localdb.create(settings.get("database"))


# ------------------------------------------------------------------ the search models

def _tagged(name: str) -> str:
    return name if ":" in name else name + ":latest"


def _ask_ollama(route: str, body: dict | None = None, timeout: float = 10):
    req = urllib.request.Request(settings.ollama() + route, data=None if body is None else json.dumps(body).encode(),
                                 headers={"content-type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def downloaded(name: str) -> bool:
    """Whether Ollama has a model: asked when it runs, else looked for where it keeps them."""
    if not _ollama_is_here() or servers.port("ollama") in servers._listening():
        try:
            with _ask_ollama("/api/tags") as r:
                return _tagged(name) in {_tagged(m["name"]) for m in json.load(r).get("models") or []}
        except (OSError, ValueError, KeyError):
            return False
    model, tag = _tagged(name).split(":")
    where = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
    return (where / "manifests" / "registry.ollama.ai" / "library" / model / tag).is_file()


def download(name: str, say: Say) -> None:
    if _ollama_is_here():
        servers.start("ollama")
    whole, layers = MB.get(name, 0) * 1e6, {}
    say("downloading", 0)
    try:
        with _ask_ollama("/api/pull", {"model": name, "stream": True}, timeout=120) as r:
            for line in r:
                step = json.loads(line)
                if step.get("error"):
                    raise RuntimeError(f"Ollama could not download it: {step['error']}")
                if step.get("digest"):
                    layers[step["digest"]] = (step.get("completed") or 0, step.get("total") or 0)
                    size = max(whole, sum(t for _, t in layers.values())) or 1
                    say("downloading", min(1.0, sum(c for c, _ in layers.values()) / size))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RuntimeError(f"the download stopped: {getattr(e, 'reason', e)}. /setup goes on where it stopped") from None
    if not downloaded(name):
        raise RuntimeError("Ollama ended the download without the model")


def _model(name: Callable[[], str]) -> Callable[[], tuple[bool, str]]:
    return lambda: (downloaded(name()), "search model" if name() == OWN_MODEL else f"search model, {name()}")


def ragx_model() -> str:
    """The model chosen for RAGX here, or the one it begins with."""
    return settings.get("ragx_model")


def parts() -> tuple[Part, ...]:
    ragx = ragx_model()
    out = [
        Part("git", 75, _git, _winget("Git.Git", "git-scm.com"), winget=True),
        Part("node.js", 37, _node, _winget("OpenJS.NodeJS.LTS", "nodejs.org"), winget=True),
        Part("ollama", 2109, _ollama, _winget("Ollama.Ollama", "ollama.com/download"), winget=True),
        Part("gitx", 0 if waiting("gitx") else 5, _gitx, lambda say: fetch("gitx", say), ("git", "node.js"), put=lambda say: put("gitx", say)),
        Part("canvasx studio", 0 if waiting("studio") else 80, _studio, lambda say: fetch("studio", say), ("git", "node.js"), put=lambda say: put("studio", say)),
        Part("database", 0, _database, None, ("git",), put=_make_database),
        Part(OWN_MODEL, MB[OWN_MODEL], _model(lambda: OWN_MODEL), lambda say: download(OWN_MODEL, say), ("ollama",)),
    ]
    if ragx != OWN_MODEL:
        out.append(Part(ragx.split(":")[0], MB.get(ragx, 700), _model(lambda: ragx), lambda say: download(ragx, say), ("ollama",)))
    return tuple(out)


def missing() -> list[tuple[Part, bool, str]]:
    """Every part with whether it is here, for the first look at a new PC."""
    return [(p, *p.look()) for p in parts()]


def room(at: Path | None = None) -> int:
    """Megabytes free in a folder, or where downloads wait."""
    at = at or place.downloads()
    while not at.exists() and at != at.parent:
        at = at.parent
    return shutil.disk_usage(at).free // 1_000_000


def size_of_downloads() -> int:
    """Bytes that go into AutomatU's folder now, with half a gigabyte for the database and what comes later."""
    return sum(f.stat().st_size for f in place.downloads().rglob("*") if f.is_file()) + 500_000_000
