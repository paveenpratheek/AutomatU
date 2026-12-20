"""Where a repository speaks ACP, the Agent Client Protocol, read from its code
with no model (t-b1a2664775). A file is a client when it opens a connection to an
agent with the protocol's library, and an agent when it serves one; which agents
a client starts is read from the commands that launch them (t-d7f1873651).

A repository can launch an agent and leave the connection to another program's
code, as AutomatU does through Work Desks. It is a client too, and that is said
(t-fd3d5fcb18). Nothing is run: ACP written by hand, with no library, is not seen.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import jsread
from .models import RepoServer, RepoTool

GREP = r"\bacp\b|_acp|agentclientprotocol|agent-client-protocol"
OPENS = {"spawn_agent_process": "client", "connect_to_agent": "client", "ClientSideConnection": "client", "run_agent": "agent", "AgentSideConnection": "agent"}
# What each side answers, in the names the protocol's libraries give them.
OF_AGENT = ("initialize", "authenticate", "new_session", "load_session", "resume_session", "fork_session", "list_sessions", "close_session",
            "set_session_mode", "set_session_model", "set_config_option", "prompt", "cancel")
OF_CLIENT = ("request_permission", "session_update", "read_text_file", "write_text_file", "create_terminal", "terminal_output",
             "wait_for_terminal_exit", "kill_terminal", "release_terminal", "create_elicitation")
WITH = {"session_id", "cwd", "protocol_version", "prompt", "mode_id", "model_id", "method_id"}   # what a call over the connection names
SDK = re.compile(r"""["'](@agentclientprotocol/sdk|@zed-industries/agent-client-protocol)["'/]""")
FLAG = re.compile(r"^--(?:[a-z]+-)*acp$")
ADAPTER = re.compile(r"([a-z0-9]+)[-_](?:agent[-_]|code[-_])?acp(?![a-z0-9])", re.I)
COMMAND = re.compile(r"command|cmd|argv|args|launch", re.I)
RUNS = {"Popen", "run", "create_subprocess_exec", "spawn", "spawn_agent_process", "spawn_stdio_connection", "execFile", "exec"}


@dataclass
class Found:
    path: str
    roles: list[str] = field(default_factory=list)
    starts: list[RepoTool] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    answers: dict[str, list[str]] = field(default_factory=dict)   # by role
    stdio: bool = False


def found(folder: Path, names: list[str], big: int) -> list[RepoServer]:
    """Every ACP client and agent among these files."""
    files = []
    for name in names:
        try:
            if (folder / name).stat().st_size > big:
                continue
            text = (folder / name).read_text("utf-8-sig", "replace")
        except OSError:
            continue
        f = python(name, text) if name.endswith(".py") else javascript(name, text)
        if f.roles or f.starts:
            files.append(f)
    clients = [f for f in files if "client" in f.roles]
    out = []
    for f in files:
        if f.starts and "client" not in f.roles and len(clients) == 1:   # its one client starts what is launched elsewhere in it
            clients[0].starts = _once(clients[0].starts + f.starts)
            f.starts = []
    for f in files:
        away = bool(f.starts) and "client" not in f.roles
        for role in f.roles + (["client"] if away else []):
            mine = role == "client"
            out.append(RepoServer(kind="ACP", role=role, name=_name(f.path), file=f.path, types=["stdio"] if f.stdio or away else [],
                                  tools=f.starts if mine else [], calls=f.calls if mine else [], answers=f.answers.get(role, []),
                                  said="It starts the agent, and code outside this repository makes the connection." if away else ""))
    return out


def _name(path: str) -> str:
    p = Path(path)
    return re.sub(r"[_-]+", " ", p.parent.name if p.stem in ("index", "main", "acp", "client", "agent") and p.parent.name else p.stem)


def _once(tools: list[RepoTool]) -> list[RepoTool]:
    seen: dict[str, RepoTool] = {}
    for t in tools:
        seen.setdefault(t.name, t)
    return list(seen.values())


def _program(words: list[str]) -> str:
    """The agent a command launches: the program before acp or an acp flag, or
    the one an adapter is for, such as claude-agent-acp. Empty when it is neither."""
    for w in words:
        m = ADAPTER.search(w)
        if m and not FLAG.match(w) and m[1].lower() not in ("agent", "experimental"):
            return m[1].lower()
    if len(words) > 1 and (words[-1] == "acp" or any(FLAG.match(w) for w in words[1:])):
        return re.sub(r"[_-](path|exe|bin|cmd|command)$", "", re.sub(r"\.(exe|cmd|bat|js|mjs)$", "", re.split(r"[\\/]", words[0])[-1])).lower()
    return ""


# ------------------------------------------------------------- Python

def python(path: str, text: str) -> Found:
    f = Found(path)
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return f
    ours, modules = {}, set()   # names the file has from the library, by what they are there
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            c.up = n
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "acp":
            ours.update({a.asname or a.name: a.name for a in n.names})
        elif isinstance(n, ast.Import):
            modules.update(a.asname or a.name for a in n.names if a.name.split(".")[0] == "acp")
    classes = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
    made = {t.id: n.value for n in ast.walk(tree) if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            what = ours.get(n.func.id, "") if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id in modules else ""
            role = OPENS.get(what)
            if role:
                if role not in f.roles:
                    f.roles.append(role)
                f.stdio = f.stdio or what in ("spawn_agent_process", "run_agent")
                f.answers.setdefault(role, _handled(n.args[0] if n.args else None, classes, made, OF_CLIENT if role == "client" else OF_AGENT))
                if what == "spawn_agent_process":
                    _launch(f, n.args[1:], n.lineno)
        elif isinstance(n, ast.List) and _is_command(n):
            _launch(f, n.elts, n.lineno)
    if "client" in f.roles:
        used = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and {k.arg for k in n.keywords} & WITH}
        f.calls = [x for x in OF_AGENT if x in used]
    f.starts = _once(sorted(f.starts, key=lambda t: t.line))
    return f


def _handled(node, classes: dict, made: dict, names: tuple) -> list[str]:
    """Which of the protocol's calls the object handed to the library answers."""
    if isinstance(node, ast.Name):
        node = made.get(node.id, node)
    if isinstance(node, ast.Call):
        node = node.func
    c = classes.get(getattr(node, "id", ""))
    has = {m.name for m in c.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))} if c else set()
    return [x for x in names if x in has]


def _word(n) -> str:
    """What an item of a command says: its text, or the name of what makes it."""
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return n.value
    if isinstance(n, ast.Call):
        n = n.func
    return getattr(n, "attr", None) or getattr(n, "id", "")


def _is_command(n: ast.List) -> bool:
    """A list that is run, or kept under a name that says so - and not just any list with acp in it."""
    while (up := getattr(n, "up", None)) is not None and not isinstance(up, ast.stmt):
        if isinstance(up, ast.keyword) and COMMAND.search(up.arg or "") or isinstance(up, ast.Call) and _word(up) in RUNS:
            return True
        n = up
    targets = up.targets if isinstance(up, ast.Assign) else [up.target] if isinstance(up, ast.AnnAssign) else []
    return any(COMMAND.search(_word(t)) for t in targets)


def _launch(f: Found, parts: list, line: int) -> None:
    name = _program([_word(x) for x in parts])
    if name:
        f.starts.append(RepoTool(name=name, file=f.path, line=line))


# ------------------------------------------------------------- JavaScript

def javascript(path: str, text: str) -> Found:
    f = Found(path)
    if not SDK.search(text) and not re.search(r"\bspawn\b|\bexecFile\b", text):
        return f
    T = jsread.tokens(text)
    sdk = bool(SDK.search(text))
    spaces = {m[0] for m in re.findall(r"import\s+\*\s+as\s+(\w+)\s+from\s+" + SDK.pattern, text)}

    def said(i: int) -> str:
        return T[i][1] if 0 <= i < len(T) and T[i][0] != "str" else ""
    words = set()
    for i, (kind, t, at) in enumerate(T):
        if sdk and kind == "word" and said(i + 1) == "(":
            words.add(t)
            role = OPENS.get(t) if said(i - 1) == "new" or said(i - 3) == "new" else ""
            if t in ("client", "agent") and (said(i - 2) in spaces if said(i - 1) == "." else re.search(rf"import\s*\{{[^}}]*\b{t}\b[^}}]*\}}\s*from\s*" + SDK.pattern, text)):
                role = t
            if role and role not in f.roles:
                f.roles.append(role)
        elif sdk and kind == "str":
            words.add(t)
        if kind == "punct" and t == "[":
            got = jsread._list(T, i)
            items = [str(x) for x in got[0] if isinstance(x, str)] if got else []
            ran = said(i - 1) == "," and i > 2 and T[i - 2][0] == "str" and said(i - 3) == "("
            if items and (ran or sdk):
                name = _program(([T[i - 2][1]] if ran else []) + items)
                if name:
                    f.starts.append(RepoTool(name=name, file=path, line=text.count("\n", 0, at) + 1))
    snake = {re.sub(r"([A-Z])", lambda m: "_" + m[1].lower(), w.rsplit("/", 1)[-1]) for w in words}
    if "client" in f.roles:
        f.calls, f.answers["client"] = [x for x in OF_AGENT if x in snake], [x for x in OF_CLIENT if x in snake]
    if "agent" in f.roles:
        f.answers["agent"] = [x for x in OF_AGENT if x in snake]
    f.stdio = bool(re.search(r"\bspawn\b|process\.std(?:in|out)", text))
    f.starts = _once(f.starts)
    return f
