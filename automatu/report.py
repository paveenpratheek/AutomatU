"""A report of what is wrong on this PC, for AutomatU's maker: /doctor report
(t-3e03f3fbe1).

What the doctor found, the last words on the screen and the newest lines of the
logs go into one file, with the names taken out (t-6938e4f1a2). Whoever sends it
reads it first. After their yes it is locked with a public key, so that only the
repository it goes to can open it (t-8859fa2949), and GitHub's own page is opened
with it filled in: AutomatU itself sends nothing (t-bad7abac7f).

The workflow that opens reports on GitHub uses this file too, with no more of
AutomatU installed than cryptography, so what else it needs is imported where it
is used.
"""
from __future__ import annotations

import base64
import hashlib
import os
import platform
import re
import socket
import subprocess
import sys
import urllib.parse
import webbrowser
import zlib
from datetime import datetime
from pathlib import Path

REPO = "paveenpratheek/AutomatU"      # where a report is handed in
MARK = "automatu-report"              # what its block is called there
LONGEST_LINK = 6000                   # GitHub takes one of this length and refuses 8,000 (t-837b15e0db)
LARGEST = 400_000                     # bytes a report may be when it is opened, whoever packed it
MOST_LINES = 400                      # of one log, before all of them are made to fit
WIDEST = 400                          # characters of one line
KEEP = 10                             # reports kept on this PC


class NotOurs(ValueError):
    """What is there cannot be opened as a report."""


# ------------------------------------------------------------------ the lock

def key() -> bytes | None:
    """The public key reports are locked with, or None while this AutomatU has none."""
    try:
        return _bytes((Path(__file__).parent / "report_key.txt").read_text(encoding="ascii").strip()) or None
    except (OSError, ValueError):
        return None


def _bytes(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _text(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def new_keys() -> tuple[str, str]:
    """A new pair: the public one, that locks, and the private one, that opens."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    opens = X25519PrivateKey.generate()
    return _text(opens.public_key().public_bytes_raw()), _text(opens.private_bytes_raw())


def _cipher(shared: bytes, once: bytes, public: bytes):
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return ChaCha20Poly1305(HKDF(SHA256(), 32, salt=once + public, info=b"automatu report 1").derive(shared))


NONCE = bytes(12)          # the key is used once, so this need not change


def lock(text: str, public: bytes) -> str:
    """The text packed and locked, in letters a link can hold as they are. Only
    the private key that goes with this public one opens it, not even who locked it."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    mine = X25519PrivateKey.generate()
    once = mine.public_key().public_bytes_raw()
    sealed = _cipher(mine.exchange(X25519PublicKey.from_public_bytes(public)), once, public).encrypt(NONCE, zlib.compress(text.encode("utf-8"), 9), None)
    return "1." + _text(once + sealed)


def unlock(locked: str, private: str) -> str:
    """What was locked. It may come from anybody, so it is opened to a set size and no further."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    kind, _, rest = locked.strip().partition(".")
    try:
        raw, opens = _bytes(rest), X25519PrivateKey.from_private_bytes(_bytes(private.strip()))
        if kind != "1" or len(raw) < 48:
            raise NotOurs("it is not a report, or only a part of one")
        once, public = raw[:32], opens.public_key().public_bytes_raw()
        packed = _cipher(opens.exchange(X25519PublicKey.from_public_bytes(once)), once, public).decrypt(NONCE, raw[32:], None)
        unpack = zlib.decompressobj()
        text = unpack.decompress(packed, LARGEST)
    except NotOurs:
        raise
    except (InvalidTag, ValueError, zlib.error):
        raise NotOurs("it was locked for another key, or changed on the way") from None
    if unpack.unconsumed_tail:
        raise NotOurs("it is larger than a report can be")
    return text.decode("utf-8", "replace")


# ------------------------------------------------------------------ the names taken out

OURS = {"automatu", "gitx", "notex", "ragx", "canvasx", "canvasx studio", "notex studio", "studio", "work desks", "knowledge desk", "resume maker",
        "ollama", "python", "node", "node.js", "nodejs", "git", "postgres", "postgresql", "claude", "claude code", "antigravity", "windows", "github"}
COMMON = {"project", "projects", "home", "test", "tests", "testing", "notes", "main", "master", "src", "docs", "data", "logs", "log", "bin", "lib", "app",
          "apps", "user", "users", "admin", "administrator", "owner", "default", "public", "desktop", "documents", "downloads", "code", "coding", "temp",
          "local", "server", "engine", "plugin", "plugins", "mcp", "root", "new", "sample", "runner", "resume", "the", "and"}

# A folder or a file by its whole path. A name may hold blanks, so all up to what
# no name can hold belongs to it, or up to a program's next option or address:
# rather a word too many than half a name left.
_ROOT = r"""(?<![A-Za-z])(?:[A-Za-z]:(?:[\\/]|%2F|%5C)|\\\\(?=[\w.-]+\\)|/(?=(?:home|Users|root|tmp|var|mnt|media|Volumes|private|opt|srv)/)|[A-Za-z]%3A(?:%2F|%5C|[\\/]))"""
_PATH = re.compile(_ROOT + r"""(?:(?![A-Za-z]:[\\/]|\s+--\w|\s+\w+://)[^"'`<>|*?:\r\n])*""")
# In a person's own sentence more words follow, and they see what is left: the last name ends at a blank.
_PATH_SAID = re.compile(_ROOT + r"""(?:[^"'`<>|*?:\r\n\\/]+[\\/]+)*[^\s"'`<>|*?:\\/]*""")
_QUERY = re.compile(r"""\?[\w%.~+-]+=[^\s"'<>]*""")
_ADDRESS = re.compile(r"(?<![\d.])(?!127\.0\.0\.1|0\.0\.0\.0)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
_LONG_CODE = re.compile(r"\b(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[A-Za-z0-9_-]{24,}\b")
_GITHUB = re.compile(r"(github\.com[/:])([\w.-]+)/([\w.-]+)", re.I)
_KINDS = "pdf|docx?|xlsx?|pptx?|txt|csv|rtf|odt|epub|png|jpe?g|gif|webp|svg|heic|mp4|mov|zip"
_FILE = re.compile(rf"""(["'`])[^"'`\r\n]*\.({_KINDS})\1|[^\s"'`\\/<>()]+\.({_KINDS})\b""", re.I)


def _names_here() -> dict[str, str]:
    """Names this PC knows, and what to say instead. Each is asked for by
    itself: a report is wanted most when something does not answer."""
    from . import place, servers
    said: dict[str, str] = {}

    def person() -> None:
        for name in (os.environ.get("USERNAME"), os.environ.get("USER"), Path.home().name):
            said[name or ""] = "<you>"
        git = servers.program("git")
        if git:
            full = subprocess.run([git, "config", "--global", "user.name"], capture_output=True, text=True, encoding="utf-8", timeout=10,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
            for name in (full, *(w for w in full.split() if len(w) > 3)):
                said[name] = "<you>"

    def computer() -> None:
        said[socket.gethostname()] = "<this PC>"

    def canvases() -> None:
        if at := place.canvases():
            said.update({d.name: "" for d in Path(at).iterdir() if d.is_dir()})

    def projects() -> None:
        if servers.look()["database"].running:
            from .binding import all_bindings
            for b in all_bindings():
                said.update({b["repo"].rsplit("/", 1)[-1]: "", b["canvas"]: ""})

    def documents() -> None:
        if servers.look()["ragx"].running:
            said.update({Path(str(d.get("name") or d.get("title") or "")).stem: "" for d in servers.engine_api("ragx", "GET", "/api/docs").get("docs") or []})

    for ask in (person, computer, canvases, projects, documents):
        try:
            ask()
        except Exception:                 # whatever does not answer has no names to give
            continue
    return said


def _programs() -> list[tuple[str, str]]:
    """The folders of the programs themselves, which say where an error is."""
    from . import settings
    these = [("<AutomatU>", Path(__file__).parent), ("<AutomatU's folder>", settings.home()), ("<Python>", Path(sys.prefix)), ("<Python>", Path(sys.base_prefix))]
    for id, name in (("gitx", "<GitX>"), ("studio", "<CanvasX Studio>")):
        if at := settings.get(id):
            these.append((name, Path(at)))
    return sorted(((name, str(at)) for name, at in these if len(at.parts) > 1), key=lambda x: -len(x[1]))


def _as_written(path: str) -> str:
    """A path as a pattern, whichever way its slashes are written."""
    return r"(?:\\+|/)".join(re.escape(part) for part in re.split(r"[\\/]+", path) if part)


def _is_there(path: str) -> bool:
    return not path.startswith(("\\\\", "//")) and os.path.exists(path.strip())          # another PC's folders are not asked for


def _last_folder(path: str) -> str:
    """What the last part of a path is called, without the words that only follow it."""
    last = re.split(r"[\\/]+|%2F|%5C", path.rstrip("\\/ ."))[-1]
    return re.split(r"[)\],;(\[]", urllib.parse.unquote(last))[0].strip()


def cleaner(text: str, names: dict[str, str] | None = None, programs: list[tuple[str, str]] | None = None):
    """What takes the names out of a text: those this PC knows, and those that
    the paths in this text give away. The same name is the same <name 1> throughout."""
    from . import security_wall as wall
    programs = _programs() if programs is None else programs
    roots = [(re.compile(r"(?<![A-Za-z])/?" + _as_written(at) + r"(?![\w-])", re.I), name) for name, at in programs]

    def without_programs(t: str) -> str:
        for rx, name in roots:
            t = rx.sub(lambda m, name=name: name, t)
        return re.sub(r"(desk-agents(?:\\+|/))[^\\/\s\"']+", r"\1<desk>", t)

    known = dict(_names_here() if names is None else names)
    for m in _PATH.finditer(without_programs(text)):
        parts = [p for p in re.split(r"[\\/]+", m.group(0)[2:]) if p]
        for part in {_last_folder(m.group(0)), *parts[:-1]}:
            if "." not in part[1:]:
                known.setdefault(part, "")
    said, n = {}, 0
    for name in sorted((k.strip() for k in known), key=lambda k: (-len(k), k)):
        if len(name) < 3 or name.lower() in OURS | COMMON or name.isdigit():
            continue
        if not known.get(name):
            n += 1
        said[name] = known.get(name) or f"<name {n}>"
    # The person's and the PC's however they are written; other names as they are, so that a canvas called Plan does not take every plan along.
    ways = {w: to for name, to in said.items() for w in (name, urllib.parse.quote(name), name.replace(" ", "-").lower() if " " in name else name)}
    any_case = {w.lower(): to for w, to in ways.items() if to.startswith(("<you", "<this"))}

    def pattern(these, flags=0):
        some = "|".join(re.escape(w) for w in sorted(these, key=len, reverse=True))
        return re.compile(rf"(?<![\w<])(?:{some})(?!\w)", flags) if some else None

    exact, loose = pattern([w for w, to in ways.items() if w.lower() not in any_case]), pattern(any_case, re.I)

    def a_path(m: re.Match) -> str:
        """A path goes whole. What only follows its last part, such as a bracket that closes, stays."""
        whole = m.group(0)
        if _is_there(whole):
            return "<path>"
        cut = max(whole.rfind("\\"), whole.rfind("/")) + 1
        end = re.search(r"[)\],;]", whole[cut:])
        return "<path>" + (whole[cut + end.start():] if end else " " if whole.endswith(" ") else "")

    def clean(t: str) -> str:
        t = without_programs(t)
        t = _QUERY.sub("?<left out>", t)
        t = _PATH.sub(a_path, t)
        t = _GITHUB.sub(lambda m: m.group(0) if m.group(2).lower() == REPO.split("/")[0] else m.group(1) + "<name>", t)
        for rx in (wall._API_TOKEN_RX, wall.REAL_PASS_RX):
            t = rx.sub("<secret>", t)
        t = wall._BEARER_RX.sub("Authorization: <secret>", t)
        t = re.sub(r"(?i)(\w+://[^:/\s\"']+:)[^@/\s\"']+@", r"\1<secret>@", t)
        t = re.sub(r"(?i)\b(pass(?:word|wd|code)?|secret|token|api[_-]?key)(\"?\s*[:=]\s*\"?)[^\s\"',;<]+", r"\1\2<secret>", t)
        t = wall._EMAIL_RX.sub("<address>", t)
        t = wall._PHONE_RX.sub("<number>", t)
        t = _ADDRESS.sub("<address>", t)
        t = _FILE.sub(lambda m: f"{m.group(1) or ''}<file>.{m.group(2) or m.group(3)}{m.group(1) or ''}", t)
        if loose:
            t = loose.sub(lambda m: any_case[m.group(0).lower()], t)
        if exact:
            t = exact.sub(lambda m: ways[m.group(0)], t)
        t = _LONG_CODE.sub("<code>", t)
        return "\n".join("<a line left out>" if wall.scan_text(ln, "report") else ln for ln in t.split("\n"))
    return clean


# ------------------------------------------------------------------ what is in it

_WRONG = re.compile(r"""error|exception|traceback|fail|fatal|panic|refused|denied|could not|cannot|can't|not found|^\s+File \"""", re.I)
_FINE = re.compile(r"""HTTP/\d(?:\.\d)?"\s+[23]\d\d|\[GIN\].*\|\s*[23]\d\d\s*\||HTTP Request: \w+\s.*"HTTP/\S+ [23]\d\d""")


def _log_lines(id: str) -> list[str]:
    """The newest lines of a log that say more than that something went well.
    What it says again and again, but for its numbers, is there once, where it was
    said last: one such line would fill the report."""
    from . import servers
    f = servers.log(id)
    if f is None or not f.is_file():
        return []
    with f.open("rb") as h:
        h.seek(max(0, f.stat().st_size - 600_000))
        raw = h.read().decode("utf-8", "replace")
    lines: list[str] = []
    for ln in raw.splitlines():
        ln = re.sub(r"\x1b\[[\d;]*[A-Za-z]", "", ln).rstrip()
        if re.match(r"\s{10,}\S", ln) and lines:         # one message, broken where the window of its program ended
            lines[-1] += " " + ln.strip()
        elif ln.strip():
            lines.append(ln)
    said, times = {}, {}
    for ln in lines:
        if not _FINE.search(ln):
            alike = re.sub(r"\d+", "#", ln)
            times[alike] = times.get(alike, 0) + 1
            said.pop(alike, None)
            said[alike] = ln[:WIDEST]
    return [ln + (f"  (said {times[alike]} times)" if times[alike] > 1 else "") for alike, ln in said.items()][-MOST_LINES:]


def _telling(lines: list[str], n: int) -> list[str]:
    """The n lines of a log worth most: the newest, with half the room kept for
    those that tell of something wrong, however long ago."""
    if n >= len(lines) or not n:
        return lines if n else []
    wrong = [i for i, ln in enumerate(lines) if _WRONG.search(ln)]
    wrong = wrong[-max((n + 1) // 2, n - len(lines) + len(wrong)):]          # more of them, where there is little else
    rest = [i for i in range(len(lines)) if i not in set(wrong)][-(n - len(wrong)):] if n > len(wrong) else []
    return [lines[i] for i in sorted(wrong + rest)]


def _system() -> str:
    import psutil

    from . import versions
    m = psutil.virtual_memory()
    return (f"AutomatU {versions.mine()} on {platform.system()} {platform.release()} ({platform.version()}, {platform.machine()}), "
            f"Python {platform.python_version()}, {m.available / 2**30:.1f} of {m.total / 2**30:.1f} GB of memory free")


def _installed() -> list[str]:
    from . import setup
    said = []
    for p in setup.parts():
        try:
            here, what = p.look()
            said.append(f"{p.id}: {what or ('here' if here else 'not on this PC')}")
        except Exception as e:
            said.append(f"{p.id}: {type(e).__name__}: {e}")
    return said


def compose(found: list[tuple[str, bool | None, str]], words: str, screen: list[str], public: bytes | None) -> str:
    """The report as it is shown and sent. Every log gives its newest lines, as
    many as all of them together may have; one whose part does not work gives more."""
    from . import servers
    wrong = {name.removesuffix(" mcp") for name, works, _ in found if works is False}
    logs = {s.id: _log_lines(s.id) for s in servers.SERVERS}
    order = sorted((id for id, lines in logs.items() if lines), key=lambda id: id not in wrong)
    parts = [_system(), "", "WHAT THE PERSON SAYS", _PATH_SAID.sub("<path>", words) or "(nothing)", "", "WHAT THE DOCTOR FOUND"]
    parts += [f"[{'works' if works else 'not in use' if works is None else 'WRONG'}] {name}: {said}" for name, works, said in found]
    parts += ["", "WHAT IS INSTALLED", *_installed()]
    if screen:
        parts += ["", "WHAT WAS ON THE SCREEN BEFORE", *(ln[:WIDEST] for ln in screen[-60:])]
    clean = cleaner("\n".join([*parts, *(ln for id in order for ln in logs[id])]))
    head, logs = clean("\n".join(parts)), {id: clean("\n".join(logs[id])).split("\n") for id in order}

    def whole(n: int) -> str:
        said = [head]
        for id in order:
            if some := _telling(logs[id], n * (3 if id in wrong else 1)):
                said += ["", f"FROM THE LOG OF {id.upper()}", *some]
        return "\n".join(said) + "\n"

    few, many, public_words = 0, MOST_LINES, in_public(found)
    while few < many:                     # the most lines with which the link is not too long
        half = (few + many + 1) // 2
        few, many = (half, many) if len(link(*public_words, whole(half), public)) <= LONGEST_LINK else (few, half - 1)
    return whole(few)


# ------------------------------------------------------------------ handing it in

def _known_parts() -> set[str]:
    from . import connect, servers, setup
    return {*(p.id for p in setup.parts()), *(s.id for s in (*servers.SERVERS, *servers.WORK_DESKS)), *(f"{n} mcp" for n in connect.GIVEN),
            *(a.name for a in connect.AGENTS), "projects"}


def in_public(found: list[tuple[str, bool | None, str]]) -> tuple[str, str]:
    """The title and the one line everybody can read, made of fixed words: a
    project's name is not one of them."""
    from . import commands, versions
    known = _known_parts()
    wrong = list(dict.fromkeys(name if name in known else "a project" for name, works, _ in found if works is False))
    what = f"{commands.names(wrong)} {'needs' if len(wrong) == 1 else 'need'} a look" if wrong else "the doctor found nothing wrong"
    return f"Report: {what}"[:90], f"AutomatU {versions.mine()} on {platform.system()} {platform.release()}: {what}."[:200]


def body(line: str, locked: str) -> str:
    return (f"{line}\n\nThe rest is locked: only AutomatU's maker and those who help can read it. Press the green button to send it. "
            f"Answers come to this page.\n\n```{MARK}\n{locked}\n```\n")


def link(title: str, line: str, text: str, public: bytes | None) -> str:
    """GitHub's page for a new issue with all of it filled in. With no key yet, one as long as it would be."""
    q = urllib.parse.urlencode({"title": title, "body": body(line, lock(text, public or bytes([9]) + bytes(31)))}, quote_via=urllib.parse.quote)
    return f"https://github.com/{REPO}/issues/new?{q}"


def _keep(text: str) -> Path:
    from . import settings
    d = settings.home() / "reports"
    d.mkdir(parents=True, exist_ok=True)
    for old in sorted(d.glob("report-*.txt"))[:-(KEEP - 1)]:
        old.unlink(missing_ok=True)
    f = d / f"report-{datetime.now():%Y-%m-%d-%H%M%S}.txt"
    f.write_text(text, encoding="utf-8")
    return f


def _read(f: Path) -> None:
    if sys.platform == "win32":
        os.startfile(f)
    else:
        webbrowser.open(f.as_uri())


ASK = ("Send it? It goes to AutomatU's maker and the people who help fix it, and nobody else can read it. "
       "GitHub opens in your browser with it filled in, and you send it there with your own account.")


def send(found: list[tuple[str, bool | None, str]], words: str, out) -> bool:
    """The report written, shown and, after a yes, opened on GitHub's page."""
    out.line("report", "busy", text="Writing the report.")
    public = key()
    f = _keep(compose(found, words, out.screen(), public))
    out.line("report", "on", text=f"The report is in {f}. Names of people, projects, canvases and folders, passwords and keys are taken out, as far as AutomatU can tell them.")
    if not public:
        out.line("sent", "", text="This version of AutomatU cannot send reports yet. You can hand that file to whoever helps you.")
        return True
    while (said := out.ask(ASK, ("r", "read it first"))) == "r":
        _read(f)
        out.line("read", "on", text="It is open. What you take out of it and save is not sent.")
    if not said:
        out.line("sent", "off", text="Nothing was sent. The report stays in that file, for you alone.")
        return False
    title, line = in_public(found)
    text = f.read_text(encoding="utf-8-sig", errors="replace")          # as it is now: they may have changed it
    page = link(title, line, text, public)
    while len(page) > LONGEST_LINK:                                     # the end goes first, by whole lines while there are any
        shorter = text[: int(len(text) * 0.95)]
        text = shorter.rpartition("\n")[0] or shorter
        page = link(title, line, text, public)
    if not webbrowser.open(page):
        out.line("sent", "off", text="No browser opened, so nothing was sent. The report stays in that file: hand it to whoever helps you.")
        return False
    out.line("sent", "on", text="GitHub is open in your browser: press the green button there to send it. An answer comes to that page.")
    out.line("other", "", text="No GitHub account? The file above is the same report, not locked: hand it to whoever helps you.")
    return True
