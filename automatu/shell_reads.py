"""Which shell commands a desk's agent may run without asking the user
(t-39698eafe9, t-5339d4a79e).

On 29 Nov the agent at the AutomatU desk was asked about every command it ran,
plain searches in its own project folder among them, so the user answered a
card for each `grep` and `ls`. A command is let through here only when it can
be shown to do nothing but read files inside the desk's granted folders:

- every part of it is a command on the short list below, with its options
  read one by one (a write option such as `sed -i`, `sort -o`, `find -exec`
  or `git diff --output` sends it to the user);
- every path it names, and the folder each part runs in, is inside a granted
  folder - a relative path counts only from a folder known for sure: a
  `cd <granted folder>` earlier in the same command, or the folder the agent's
  shell starts in;
- nothing in it names a secret (`.env`, keys, tokens, passwords, database
  URLs, cloud credentials), even as a search word;
- it holds nothing this reader cannot follow: variables, command
  substitution, here-documents, `&` to the background, a redirect into a
  file, brace expansion, `~`, or a drive like `env:` or `HKLM:`.

A compound command (`&&`, `||`, `;`, `|`, a `( subshell )`) passes only when
every part does. Anything else - a write, a delete, an install, a download, the
network or the cloud (`gcloud`, `curl`, a proxy), a secret, a path outside -
is asked of the user, as before. When in doubt, it asks.

Bash and PowerShell read the same text differently (a backslash, a comma), so
a command from a shell not named is judged as both, and passes only if both
pass. Nothing here runs anything: it reads the text and looks for `.git`.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

# Git Bash on Windows writes drive E as /e/... and has no other root a desk's
# folder can be under; elsewhere a leading / is an ordinary absolute path,
# checked against the granted folders like any other (CI runs on Linux).
GIT_BASH = os.name == "nt"

MAX_LEN = 4000
NULL_TARGETS = {"/dev/null", "$null", "nul"}
SECRET = re.compile(
    r"(^|[\\/\s\"'=])\.env|\.env$|secret|passw|pass_?code|credential|token|api[_-]?key|apikey|private[_-]?key|"
    r"id_rsa|id_ed25519|id_ecdsa|\.pem\b|\.key$|\.pfx\b|\.p12\b|\.kdbx\b|\.netrc|\.npmrc|\.pypirc|git-credentials|"
    r"\.ssh\b|\.aws\b|\.gnupg|\.docker\b|kubeconfig|\.kube\b|db_url|database_url|\bdsn\b|connection.?string|"
    r"runtime\.json|cookie|service.?account|gcloud|cloud.?sql|\bauth\b", re.I)


class Refuse(Exception):
    """The command is not one that only reads inside the granted folders."""


# ------------------------------------------------------------------ reading the text

@dataclass
class Word:
    text: str
    globbed: bool = False     # an unquoted * ? or [ - the shell expands it


@dataclass
class Redirect:
    op: str                   # '>', '>>', '<', '>&'
    target: str


@dataclass
class Simple:
    words: list[Word] = field(default_factory=list)
    redirects: list[Redirect] = field(default_factory=list)


@dataclass
class Sub:
    body: list                # a list: [(op, pipeline), ...]


OPS = ("&&", "||", ";", "|", "(", ")")


def _tokens(cmd: str, shell: str) -> list:
    """The command as words, operators ('&&', '||', ';', '|', '(', ')') and
    redirects, as `shell` reads it; Refuse for anything it cannot follow."""
    out: list = []
    i, n = 0, len(cmd)
    ps = shell == "powershell"
    while i < n:
        c = cmd[i]
        if c in " \t\r":
            i += 1
            continue
        if c == "\n":
            out.append(";")
            i += 1
            continue
        if c == "#":                              # a comment, in both shells
            while i < n and cmd[i] != "\n":
                i += 1
            continue
        two = cmd[i:i + 2]
        if two in ("&&", "||"):
            out.append(two)
            i += 2
            continue
        if two == "|&" or (c == "&" and two != "&>"):
            raise Refuse("runs something in the background")
        if c in ";|()":
            out.append(c)
            i += 1
            continue
        # a redirect: [n]> [n]>> &> < [n]>&m, its target attached or the next word
        m = re.match(r"(\d*|&|\*)(>>|>\||>&|>|<<|<&|<)", cmd[i:])
        if m:
            op = m.group(2)
            i += m.end()
            if op in ("<<", "<&"):
                raise Refuse("a here-document or descriptor read")
            if op == ">&":
                d = re.match(r"\d+|-", cmd[i:])
                if not d:
                    raise Refuse("a redirect it cannot follow")
                i += d.end()
                out.append(Redirect(">&", d.group(0)))
                continue
            while i < n and cmd[i] in " \t":
                i += 1
            if cmd[i:i + 5].lower() == "$null" and (i + 5 == n or not re.match(r"[\w:]", cmd[i + 5])):
                out.append(Redirect(op, "$null"))
                i += 5
                continue
            w, i = _word(cmd, i, ps)
            if w is None:
                raise Refuse("a redirect with no target")
            out.append(Redirect(">" if op in (">", ">>", ">|") else "<", w.text))
            continue
        w, i = _word(cmd, i, ps)
        if w is None:
            raise Refuse(f"cannot read {cmd[i:i + 10]!r}")
        out.append(w)
    return out


def _word(cmd: str, i: int, ps: bool) -> tuple[Word | None, int]:
    n = len(cmd)
    buf: list[str] = []
    globbed = False
    start = i
    while i < n:
        c = cmd[i]
        if c in " \t\r\n;|&()<>":
            break
        if c == "'":
            j = i + 1
            while True:
                k = cmd.find("'", j)
                if k < 0:
                    raise Refuse("an unclosed quote")
                if ps and cmd[k + 1:k + 2] == "'":   # '' is a quote inside PowerShell's single quotes
                    buf.append(cmd[j:k] + "'")
                    j = k + 2
                    continue
                buf.append(cmd[j:k])
                i = k + 1
                break
            continue
        if c == '"':
            i += 1
            while True:
                if i >= n:
                    raise Refuse("an unclosed quote")
                d = cmd[i]
                if d == '"':
                    i += 1
                    break
                if d in "$`":
                    raise Refuse("a variable or a command inside quotes")
                if d == "\\" and not ps and i + 1 < n and cmd[i + 1] in '"\\$`\n':
                    buf.append(cmd[i + 1])
                    i += 2
                    continue
                buf.append(d)
                i += 1
            continue
        if c in "$`":
            raise Refuse("a variable or a command substitution")
        if c in "{}":
            raise Refuse("braces")
        if c == "~" and i == start:
            raise Refuse("the home folder")
        if c == "@" and ps and i == start:
            raise Refuse("a PowerShell splat or array")
        if c == "," and ps:
            raise Refuse("a PowerShell list")
        if c == "\\" and not ps:
            if i + 1 >= n:
                raise Refuse("a trailing backslash")
            if cmd[i + 1] == "\n":
                i += 2
                continue
            buf.append(cmd[i + 1])
            i += 2
            continue
        if c in "*?[":
            globbed = True
        buf.append(c)
        i += 1
    if i == start:
        return None, i
    return Word("".join(buf), globbed), i


def _parse(tokens: list) -> list:
    """[(op, pipeline)]: op is None for the first, then '&&', '||' or ';';
    a pipeline is a list of Simple or Sub."""
    pos = 0

    def chain(inner: bool) -> list:
        nonlocal pos
        out, op = [], None
        while pos < len(tokens):
            t = tokens[pos]
            if t == ")":
                if not inner:
                    raise Refuse("an unmatched parenthesis")
                break
            if t in ("&&", "||", ";"):
                if t == ";" and (op is None and not out or op == ";"):
                    pos += 1
                    continue
                if op is not None or not out:
                    raise Refuse("an operator it cannot follow")
                op = t
                pos += 1
                continue
            if out and op is None:
                raise Refuse("two commands with nothing between them")
            out.append((op if out else None, pipeline()))
            op = None
        if op in ("&&", "||"):
            raise Refuse("a command cut short")
        return out

    def pipeline() -> list:
        nonlocal pos
        parts = [command()]
        while pos < len(tokens) and tokens[pos] == "|":
            pos += 1
            parts.append(command())
        return parts

    def command():
        nonlocal pos
        if pos < len(tokens) and tokens[pos] == "(":
            pos += 1
            body = chain(True)
            if pos >= len(tokens) or tokens[pos] != ")":
                raise Refuse("an unclosed parenthesis")
            pos += 1
            if not body:
                raise Refuse("an empty subshell")
            return Sub(body)
        s = Simple()
        while pos < len(tokens) and not (isinstance(tokens[pos], str) and tokens[pos] in OPS):
            t = tokens[pos]
            (s.redirects if isinstance(t, Redirect) else s.words).append(t)
            pos += 1
        if not s.words:
            raise Refuse("an empty command")
        if pos < len(tokens) and tokens[pos] == "(":
            raise Refuse("a parenthesis inside a command")
        return s

    out = chain(False)
    if pos != len(tokens):
        raise Refuse("an unmatched parenthesis")
    return out


# ------------------------------------------------------------------ paths

class Places:
    """The granted folders, and where a path lands."""

    def __init__(self, folders: list[Path], shell: str):
        self.folders = [Path(f).resolve() for f in folders]
        self.shell = shell

    def where(self, text: str, cwd: Path | None) -> Path:
        """The path a word names, resolved; Refuse when it cannot be told."""
        t = text
        if not t:
            raise Refuse("an empty path")
        if t.startswith(("\\\\", "//")):
            raise Refuse("a network path")
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]+:", t):
            raise Refuse(f"{t.split(':')[0]}: is not a folder on disk")
        if self.shell == "bash" and GIT_BASH:
            m = re.match(r"^/([A-Za-z])(/|$)", t)
            if m:
                t = m.group(1).upper() + ":/" + t[m.end():]
            elif t.startswith("/"):
                raise Refuse(f"{t} is outside the desk's folders")
        if re.match(r"^[A-Za-z]:([^\\/]|$)", t):
            raise Refuse("a drive-relative path")
        p = Path(t)
        if not p.is_absolute():
            if cwd is None:
                raise Refuse("a relative path from a folder not known")
            p = cwd / p
        parts = p.parts
        cut = next((k for k, s in enumerate(parts) if any(ch in s for ch in "*?[")), None)
        if cut is not None:
            rest = parts[cut:]
            if any(s == ".." or (s.startswith(".") and any(ch in s for ch in "*?[")) for s in rest):
                raise Refuse("a pattern that can climb out of its folder")
            p = Path(*parts[:cut]) if cut else Path(".")
        try:
            return p.resolve()
        except (OSError, ValueError, RuntimeError):
            raise Refuse(f"cannot resolve {text}") from None

    def granted(self, p: Path) -> Path | None:
        """The granted folder p is in, the deepest if several."""
        hits = [f for f in self.folders if p == f or p.is_relative_to(f)]
        return max(hits, key=lambda f: len(f.parts)) if hits else None

    def inside(self, p: Path) -> bool:
        return self.granted(p) is not None

    def read(self, text: str, cwd: Path | None) -> None:
        if text.lower() in NULL_TARGETS:
            return
        p = self.where(text, cwd)
        root = self.granted(p)
        if root is None:
            raise Refuse(f"{text} is outside the desk's folders")
        # judged below the granted folder, so a folder's own name never counts
        if SECRET.search("/" + p.relative_to(root).as_posix()):
            raise Refuse(f"{text} names a secret or the cloud")


# ------------------------------------------------------------------ the commands

@dataclass
class Spec:
    """How a command's words are read: which options take a value and what
    that value is, which are refused, and what its operands are."""
    values: dict[str, str] = field(default_factory=dict)    # option -> 'path' or 'text'
    refuse: tuple[str, ...] = ()                             # options (or '--long' prefixes) never let through
    operands: str = "path"                                   # 'path', 'text', or 'pattern' (first is text, unless -e/-f)
    implicit: bool = False                                   # with no path operand it reads the folder it is in
    recursive_implicit: tuple[str, ...] = ()                 # reads the folder only with one of these
    pattern_flags: tuple[str, ...] = ("-e", "--regexp", "-f", "--file")
    max_operands: int | None = None
    known_only: bool = False                                 # an option not in values or switches is refused
    switches: tuple[str, ...] = ()


GREP = Spec(values={"-e": "text", "--regexp": "text", "-f": "path", "--file": "path", "-m": "text", "--max-count": "text",
                    "-A": "text", "-B": "text", "-C": "text", "--context": "text", "-d": "text", "-D": "text",
                    "--include": "text", "--exclude": "text", "--exclude-dir": "text", "--exclude-from": "path",
                    "--label": "text", "--color": "text", "--colour": "text", "--binary-files": "text"},
            operands="pattern", recursive_implicit=("-r", "-R", "--recursive", "--dereference-recursive"))

SPECS: dict[str, Spec] = {
    "ls": Spec(values={"-I": "text", "--ignore": "text", "-w": "text", "--width": "text", "-T": "text", "--color": "text",
                       "--sort": "text", "--time": "text", "--format": "text", "--hide": "text", "--block-size": "text"},
               implicit=True),
    "cat": Spec(), "tac": Spec(), "nl": Spec(values={"-s": "text", "-w": "text", "-b": "text", "-n": "text"}),
    "wc": Spec(values={"--files0-from": "path"}),
    "head": Spec(values={"-n": "text", "-c": "text", "--lines": "text", "--bytes": "text"}),
    "tail": Spec(values={"-n": "text", "-c": "text", "--lines": "text", "--bytes": "text", "-s": "text", "--pid": "text"}),
    "grep": GREP, "egrep": GREP, "fgrep": GREP,
    "rg": Spec(values={"-e": "text", "--regexp": "text", "-f": "path", "--file": "path", "-g": "text", "--glob": "text",
                       "--iglob": "text", "-t": "text", "--type": "text", "-T": "text", "--type-not": "text", "-m": "text",
                       "--max-count": "text", "-A": "text", "-B": "text", "-C": "text", "--context": "text", "-M": "text",
                       "--max-columns": "text", "--max-depth": "text", "-d": "text", "--color": "text", "--sort": "text",
                       "--ignore-file": "path", "-j": "text", "--threads": "text", "-E": "text", "--encoding": "text"},
               refuse=("--pre", "--pre-glob", "-z", "--search-zip"), operands="pattern", implicit=True),
    "sort": Spec(values={"-k": "text", "--key": "text", "-t": "text", "--field-separator": "text", "-S": "text",
                         "--buffer-size": "text", "--parallel": "text"},
                 refuse=("-o", "--output", "-T", "--temporary-directory", "--compress-program", "--files0-from")),
    "uniq": Spec(values={"-f": "text", "-s": "text", "-w": "text", "--skip-fields": "text", "--skip-chars": "text",
                         "--check-chars": "text"}, max_operands=1),
    "cut": Spec(values={"-d": "text", "-f": "text", "-c": "text", "-b": "text", "--delimiter": "text", "--fields": "text",
                        "--output-delimiter": "text"}),
    "tr": Spec(operands="text"),
    "echo": Spec(operands="text"), "printf": Spec(operands="text", refuse=("-v",)),
    "pwd": Spec(operands="text"), "true": Spec(operands="text"), "basename": Spec(operands="text"),
    "dirname": Spec(operands="text"), "which": Spec(operands="text"),
    "stat": Spec(values={"-c": "text", "--format": "text", "--printf": "text"}),
    "file": Spec(values={"-m": "path", "-F": "text"}, refuse=("-C", "--compile")),
    "du": Spec(values={"-d": "text", "--max-depth": "text", "-B": "text", "--exclude": "text", "-t": "text"},
               refuse=("--files0-from", "-X", "--exclude-from"), implicit=True),
    "diff": Spec(values={"-x": "text", "--exclude": "text", "-X": "path", "--exclude-from": "path", "-I": "text",
                         "-L": "text", "--label": "text", "-U": "text", "-C": "text", "--from-file": "path",
                         "--to-file": "path", "-W": "text", "--width": "text"}),
    "cmp": Spec(values={"-i": "text", "-n": "text", "--bytes": "text", "--ignore-initial": "text"}),
    "tree": Spec(values={"-L": "text", "-P": "text", "-I": "text", "--filelimit": "text", "--charset": "text"},
                 refuse=("-o", "-R", "--fromfile"), implicit=True),
    "column": Spec(values={"-s": "text", "-t": "text", "-c": "text", "-o": "text"}),
    "realpath": Spec(operands="text"), "readlink": Spec(operands="text"),
}

# PowerShell's own, and the aliases it puts over the names above
PS_ALIASES = {"ls": "get-childitem", "dir": "get-childitem", "gci": "get-childitem", "cat": "get-content",
              "gc": "get-content", "type": "get-content", "sls": "select-string", "cd": "set-location",
              "sl": "set-location", "chdir": "set-location", "pwd": "get-location", "gl": "get-location",
              "echo": "write-output", "write": "write-output", "sort": "sort-object", "measure": "measure-object",
              "select": "select-object", "ft": "format-table", "fl": "format-list", "gi": "get-item",
              "rvpa": "resolve-path", "diff": "compare-object"}
PS_SWITCHES = ("-recurse", "-force", "-name", "-file", "-directory", "-hidden", "-raw", "-simplematch", "-casesensitive",
               "-list", "-quiet", "-notmatch", "-allmatches", "-unique", "-descending", "-autosize", "-wrap", "-line",
               "-word", "-character", "-sum", "-average", "-maximum", "-minimum", "-leaf", "-parent", "-resolve",
               "-isvalid", "-relative", "-noenumerate", "-nonewline", "-readonly", "-system", "-stream", "-noqualifier",
               "-qualifier", "-extension", "-leafbase", "-followsymlink", "-nonewline", "-ascending")
PS_TEXT = {"-filter": "text", "-include": "text", "-exclude": "text", "-pattern": "text", "-first": "text", "-last": "text",
           "-skip": "text", "-tail": "text", "-totalcount": "text", "-head": "text", "-encoding": "text", "-depth": "text",
           "-property": "text", "-expandproperty": "text", "-context": "text", "-delimiter": "text", "-readcount": "text",
           "-childpath": "text", "-additionalchildpath": "text", "-width": "text", "-groupby": "text", "-index": "text",
           "-pathtype": "text", "-attributes": "text", "-inputobject": "text", "-object": "text"}
PS_PATHS = {"-path": "path", "-literalpath": "path", "-lp": "path", "-pspath": "path"}
PS_COMMON = ("-erroraction", "-ea", "-warningaction", "-wa", "-outvariable", "-ov")
PS_SPECS: dict[str, Spec] = {
    name: Spec(values={**PS_TEXT, **PS_PATHS}, switches=PS_SWITCHES, known_only=True, operands=kind, implicit=imp)
    for name, kind, imp in [("get-childitem", "path", True), ("get-content", "path", False), ("test-path", "path", False),
                            ("resolve-path", "path", False), ("get-item", "path", False), ("split-path", "text", False),
                            ("join-path", "text", False), ("select-string", "pattern", False), ("get-location", "text", False),
                            ("write-output", "text", False), ("write-host", "text", False), ("sort-object", "text", False),
                            ("measure-object", "text", False), ("select-object", "text", False),
                            ("format-table", "text", False), ("format-list", "text", False), ("out-string", "text", False),
                            ("compare-object", "text", False)]}
PS_SPECS["select-string"].pattern_flags = ("-pattern",)

SED_SCRIPT = re.compile(r"^((\d+|\$)(,(\d+|\$))?p|(\d+|\$)(,(\d+|\$))?d|s/([^/\\]|\\.)*/([^/\\]|\\.)*/[gip0-9]*|"
                        r"/([^/\\]|\\.)*/(,/([^/\\]|\\.)*/)?p|\d+q|q)$")
GIT_READS = {"status", "log", "show", "diff", "blame", "annotate", "grep", "ls-files", "ls-tree", "rev-parse", "rev-list",
             "cat-file", "describe", "shortlog", "show-ref", "merge-base", "name-rev", "whatchanged", "count-objects",
             "for-each-ref", "branch", "tag", "stash"}
GIT_REFUSE = ("--output", "--ext-diff", "--no-index", "--exec", "--upload-pack", "--contents", "-O", "--open-files-in-pager",
              "--receive-pack", "--git-dir", "--work-tree")
GIT_LISTING = {"-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "-l", "--list", "--show-current", "--contains",
               "--no-contains", "--merged", "--no-merged", "--points-at", "-n", "--no-color", "--color", "--column",
               "--no-column", "--ignore-case", "-i"}


def _options(words: list[Word], spec: Spec, places: Places, cwd: Path | None, ps: bool) -> list[tuple[str, Word]]:
    """Read a command's options by its spec: each option's value checked as a
    path or kept as text; the operands given back as (kind, word)."""
    ops: list[tuple[str, Word]] = []
    pattern_given = False
    seen: set[str] = set()
    i, n = 0, len(words)
    done = False

    def value(kind: str, text: str) -> None:
        if kind == "path":
            places.read(text, cwd)

    while i < n:
        w = words[i]
        t = w.text
        if done or not t.startswith("-") or t == "-":
            ops.append(("operand", w))
            i += 1
            continue
        if t == "--" and not ps:
            done = True
            i += 1
            continue
        if ps:
            name, _, attached = t.partition(":")
            low = name.lower()
            seen.add(low)
            if low in PS_COMMON:
                if attached:
                    pass
                elif i + 1 < n:
                    i += 1
                i += 1
                continue
            if low in spec.switches:
                i += 1
                continue
            kind = spec.values.get(low)
            if kind is None:
                raise Refuse(f"the option {name} is not one this reader knows")
            if low in spec.pattern_flags:
                pattern_given = True
            if attached:
                value(kind, attached)
            elif i + 1 < n:
                value(kind, words[i + 1].text)
                i += 1
            else:
                raise Refuse(f"{name} with no value")
            i += 1
            continue
        if t.startswith("--"):
            name, eq, val = t.partition("=")
            seen.add(name)
            if any(name == r or (r.startswith("--") and name.startswith(r)) for r in spec.refuse):
                raise Refuse(f"the option {name} writes, runs or reaches out")
            if name in spec.pattern_flags:
                pattern_given = True
            kind = spec.values.get(name)
            if eq:
                value(kind or ("path" if re.search(r"[\\/:]", val) else "text"), val)
            elif kind is not None:
                if i + 1 >= n:
                    raise Refuse(f"{name} with no value")
                value(kind, words[i + 1].text)
                i += 1
            elif spec.known_only:
                raise Refuse(f"the option {name} is not one this reader knows")
            i += 1
            continue
        # short options, perhaps clustered: -rn, -A3, -n5, -e pattern
        j = 1
        while j < len(t):
            flag = "-" + t[j]
            seen.add(flag)
            if flag in spec.refuse:
                raise Refuse(f"the option {flag} writes, runs or reaches out")
            if flag in spec.pattern_flags:
                pattern_given = True
            kind = spec.values.get(flag)
            if kind is not None:
                rest = t[j + 1:]
                if rest:
                    value(kind, rest)
                elif i + 1 < n:
                    value(kind, words[i + 1].text)
                    i += 1
                else:
                    raise Refuse(f"{flag} with no value")
                break
            if t[j].isdigit() and t[1:].isdigit():          # head -40, tail -5
                break
            if re.search(r"[\\/:]", t[j:]):
                raise Refuse(f"cannot read the option {t}")
            j += 1
        i += 1
    if spec.max_operands is not None and len(ops) > spec.max_operands:
        raise Refuse("too many operands: the last would be written")
    kinds: list[tuple[str, Word]] = []
    for k, (_, w) in enumerate(ops):
        if spec.operands == "pattern":
            kinds.append(("text" if k == 0 and not pattern_given else "path", w))
        else:
            kinds.append((spec.operands, w))
    recursive = any(f in seen for f in spec.recursive_implicit)
    if (spec.implicit or recursive) and not any(k == "path" for k, _ in kinds):
        kinds.append(("path", Word(".")))
    return kinds


def _git(words: list[Word], places: Places, cwd: Path | None) -> None:
    i, where = 0, cwd
    while i < len(words) and words[i].text.startswith("-"):
        t = words[i].text
        if t == "-C" and i + 1 < len(words):
            where = places.where(words[i + 1].text, where)
            i += 2
            continue
        if t in ("--no-pager", "-P", "--no-optional-locks", "--literal-pathspecs"):
            i += 1
            continue
        raise Refuse(f"git {t} changes how git runs")
    if i >= len(words):
        raise Refuse("git with no command")
    sub = words[i].text
    args = [w.text for w in words[i + 1:]]
    if sub not in GIT_READS:
        raise Refuse(f"git {sub} is not one of git's reads")
    for a in args:
        name = a.split("=", 1)[0]
        if any(name == r or (r.startswith("--") and name.startswith(r)) for r in GIT_REFUSE):
            raise Refuse(f"git {sub} {name} writes, runs or reaches out")
    if sub in ("branch", "tag"):
        listing = any(a in ("-l", "--list", "--show-current") for a in args)
        for a in args:
            if a.startswith("-"):
                if a.split("=", 1)[0] not in GIT_LISTING and not a.startswith(("--sort", "--format", "--color")):
                    raise Refuse(f"git {sub} {a} changes branches or tags")
            elif not listing:
                raise Refuse(f"git {sub} {a} makes a {sub}")
    if sub == "stash" and (not args or args[0] not in ("list", "show")):
        raise Refuse("git stash changes the work tree")
    if where is None:
        raise Refuse("git in a folder not known")
    if not places.inside(where):
        raise Refuse(f"git runs in {where}, outside the desk's folders")
    # The repository git reads is the nearest folder up that holds .git: it must
    # be inside the granted folders too, and a plain one, not a worktree's link.
    for d in [where, *where.parents]:
        g = d / ".git"
        if g.exists():
            if not places.inside(d):
                raise Refuse(f"git would read the repository at {d}, outside the desk's folders")
            if not g.is_dir():
                raise Refuse("a git worktree, whose history lives elsewhere")
            break


def _simple(s: Simple, places: Places, cwd: Path | None, shell: str) -> Path | None:
    """Judge one command; give back the folder a `cd` moves to, or None."""
    for r in s.redirects:
        if r.op == ">&":
            continue
        if r.op == ">":
            if r.target.lower() not in NULL_TARGETS:
                raise Refuse("writes into a file")
            continue
        places.read(r.target, cwd)
    words = s.words
    for w in words:
        if SECRET.search(w.text):
            raise Refuse(f"{w.text[:60]!r} names a secret or the cloud")
    name = words[0].text
    if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", name):
        raise Refuse("sets a variable for the command")
    if words[0].globbed or "/" in name or "\\" in name:
        raise Refuse(f"{name} is not a command by name")
    low = name.lower()
    ps = shell == "powershell"
    args = words[1:]
    if (not ps and low in ("cd", "pushd")) or (ps and PS_ALIASES.get(low, low) == "set-location"):
        if ps:
            args = [w for w in args if w.text.lower() not in ("-path", "-literalpath", "-lp")]
        if len(args) != 1 or args[0].text in ("-",) or args[0].globbed:
            raise Refuse("cd needs one folder")
        to = places.where(args[0].text, cwd)
        if not places.inside(to):
            raise Refuse(f"cd {args[0].text} leaves the desk's folders")
        return to
    if low == "git":
        _git(args, places, cwd)
        return None
    if low == "find" and not ps:
        _find(args, places, cwd)
        return None
    if low == "sed" and not ps:
        _sed(args, places, cwd)
        return None
    # PowerShell's own commands take -Name[:value] options; a program it runs,
    # such as grep or git, takes its own, as in Bash.
    cmdlet = ps and (low in PS_ALIASES or low in PS_SPECS)
    spec = PS_SPECS.get(PS_ALIASES.get(low, low)) if cmdlet else SPECS.get(low)
    if spec is None:
        raise Refuse(f"{name} is not on the list of reading commands")
    for kind, w in _options(args, spec, places, cwd, cmdlet):
        if kind == "path":
            places.read(w.text, cwd)
    return None


FIND_VALUES = {"-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename", "-regex", "-iregex", "-type", "-xtype",
               "-maxdepth", "-mindepth", "-size", "-mtime", "-mmin", "-atime", "-amin", "-ctime", "-cmin", "-perm", "-user",
               "-group", "-printf", "-regextype", "-links", "-inum", "-used", "-uid", "-gid", "-lname", "-ilname"}
FIND_PATHS = {"-newer", "-anewer", "-cnewer", "-samefile"}
FIND_PLAIN = {"-print", "-print0", "-o", "-or", "-a", "-and", "-not", "!", "(", ")", "-prune", "-empty", "-true", "-false",
              "-readable", "-writable", "-executable", "-depth", "-mount", "-xdev", "-noleaf", "-ls", "-quit", "-nouser",
              "-nogroup", "-follow", "-daystart", ",", "-P", "-H", "-L"}


def _find(args: list[Word], places: Places, cwd: Path | None) -> None:
    i, roots = 0, []
    while i < len(args) and args[i].text in ("-P", "-H", "-L"):
        i += 1
    while i < len(args) and not args[i].text.startswith("-") and args[i].text not in ("!", "(", ")"):
        roots.append(args[i].text)
        i += 1
    for r in roots or ["."]:
        places.read(r, cwd)
    while i < len(args):
        t = args[i].text
        if t in FIND_VALUES:
            i += 2
        elif t in FIND_PATHS:
            if i + 1 >= len(args):
                raise Refuse(f"find {t} with no file")
            places.read(args[i + 1].text, cwd)
            i += 2
        elif t in FIND_PLAIN:
            i += 1
        else:
            raise Refuse(f"find {t} writes, runs or is not known")


def _sed(args: list[Word], places: Places, cwd: Path | None) -> None:
    scripts, files, i = [], [], 0
    while i < len(args):
        t = args[i].text
        if t in ("-n", "-E", "-r", "-u", "-z", "--quiet", "--silent", "--regexp-extended", "-s", "--posix", "-nE", "-En"):
            i += 1
        elif t in ("-e", "--expression"):
            if i + 1 >= len(args):
                raise Refuse("sed -e with no script")
            scripts.append(args[i + 1].text)
            i += 2
        elif t.startswith("-"):
            raise Refuse(f"sed {t} may write or run")
        else:
            files.append(t)
            i += 1
    if not scripts:
        if not files:
            raise Refuse("sed with no script")
        scripts.append(files.pop(0))
    for s in scripts:
        for piece in s.split(";"):
            if not SED_SCRIPT.match(piece.strip()):
                raise Refuse(f"the sed script {s!r} may write or run")
    for f in files:
        places.read(f, cwd)


# ------------------------------------------------------------------ the whole command

def _chain(chain: list, places: Places, cwds: set, shell: str) -> tuple[set, set]:
    """Judge a chain run from any folder in cwds: the folders it may end in,
    as (after success, after failure). Bash runs a && b || c left to right."""
    succ = fail = None
    for op, pipe in chain:
        if op is None:
            start = cwds
        elif op == "&&":
            start = succ
        elif op == "||":
            start = fail
        else:
            start = succ | fail
        ps, pf = _pipeline(pipe, places, start, shell)
        if op is None or op == ";":
            succ, fail = ps, pf
        elif op == "&&":
            succ, fail = ps, fail | pf
        else:
            succ, fail = succ | ps, pf
    return succ, fail


def _pipeline(pipe: list, places: Places, cwds: set, shell: str) -> tuple[set, set]:
    if not cwds:
        return set(), set()
    if len(pipe) > 1 or isinstance(pipe[0], Sub):
        for part in pipe:
            if isinstance(part, Sub):
                _chain(part.body, places, cwds, shell)
            else:
                for c in cwds:
                    if _simple(part, places, c, shell) is not None:
                        raise Refuse("cd inside a pipeline")
        return set(cwds), set(cwds)
    moved = set()
    for c in cwds:
        to = _simple(pipe[0], places, c, shell)
        moved.add(to if to is not None else c)
    return moved, set(cwds)


def judge(command: str, folders: list[Path], cwd: Path | None, shells: tuple[str, ...] = ("bash", "powershell")) -> tuple[bool, str]:
    """(True, why) when the command only reads files inside `folders`, as
    every shell in `shells` would run it from `cwd`; else (False, why not)."""
    if not command or not command.strip():
        return False, "no command"
    if len(command) > MAX_LEN:
        return False, "a command too long to read"
    try:
        for shell in shells:
            places = Places(folders, shell)
            start = cwd.resolve() if cwd is not None else None
            if start is not None and not places.inside(start):
                start = None
            _chain(_parse(_tokens(command, shell)), places, {start}, shell)
    except Refuse as e:
        return False, str(e)
    return True, "only reads inside the desk's folders"


def shells_of(tool_call) -> tuple[str, ...]:
    """The shell a command call runs in: Claude names its tool, Bash or
    PowerShell; agy, or anything else, is judged as both. Claude's ACP adapter
    puts the tool's name in the request's `name` (its `_meta.claudeCode.toolName`
    comes only with an MCP tool or a subagent's call) - found on the first live
    try, 30 Nov, when every Bash read was judged as PowerShell too and asked."""
    shells = {"bash": ("bash",), "powershell": ("powershell",)}
    named = getattr(tool_call, "name", None) or ""
    if isinstance(named, str) and named.lower() in shells:
        return shells[named.lower()]
    meta = getattr(tool_call, "field_meta", None) or {}
    name = ((meta.get("claudeCode") or {}).get("toolName") if isinstance(meta, dict) else None) or ""
    return shells.get(name.lower(), ("bash", "powershell"))


def command_of(tool_call) -> str:
    raw = tool_call.raw_input if isinstance(getattr(tool_call, "raw_input", None), dict) else {}
    for k in ("command", "CommandLine", "commandLine", "cmd"):
        v = raw.get(k)
        if isinstance(v, str):
            return v
    return ""


def cwd_of(tool_call, default: Path) -> Path | None:
    """The folder the command starts in: the call's own, if it names one,
    else the folder the agent's shell starts in."""
    raw = tool_call.raw_input if isinstance(getattr(tool_call, "raw_input", None), dict) else {}
    for k in ("cwd", "Cwd", "working_directory", "workdir"):
        v = raw.get(k)
        if isinstance(v, str) and v.strip():
            p = Path(re.sub(r"^/([A-Za-z])(/|$)", lambda m: m.group(1) + ":/", v.strip()))
            return p if p.is_absolute() else None
    return default
