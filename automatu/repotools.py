"""What a repository offers over MCP, A2A and ACP, read from its code with no model
(t-44d9a62fb5): the tools of each MCP server and the skills of each A2A agent,
with what each takes, what it says it does, and its file and line. ACP is read by
acpread.py.

Reading runs nothing. Python is read from its syntax tree, JavaScript by
jsread.py. A tool added in a way neither can follow is said, never dropped in
silence. Whether the tools work is asked of the server itself, only when the
user presses for it (t-672a7d5a84), and only of a server the user has already
set up in Claude (t-29856818ee).
"""
from __future__ import annotations

import ast
import json
import os
import queue
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import acpread, jsread
from .binding import _norm, repositories_near
from .models import RepoParam, RepoServer, RepoTool

GREP = r"inputSchema|registerTool|\.tool\b|add_tool|AgentSkill|tools/list|ListToolsRequest|MCPServer|McpServer|FastMCP"
EXT = ("*.py", "*.js", "*.mjs", "*.cjs", "*.ts", "*.tsx")
SKIP = re.compile(r"(^|/)(tests?|__tests__|examples?|fixtures|node_modules|vendor|dist|build)/|(^|/)(test_|bench)[^/]*$|\.(test|spec|live|min)\.[a-z]+$")
BIG, WAIT = 1_500_000, 25.0
TYPE_ORDER = ("stdio", "http", "sse")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class File:
    """What one file declares."""
    path: str
    text: str
    tools: list[RepoTool] = field(default_factory=list)
    skills: list[RepoTool] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)   # places a tool is added that could not be followed
    server: str = ""                                  # the server's name
    types: list[str] = field(default_factory=list)
    serves: bool = False                              # whether it answers as a server, rather than only holding tools


def repos() -> list[dict]:
    """The repositories the Build Planner lists: those beside the ones AutomatU
    knows. A worktree is the same repository again, so it is left out."""
    return [{"repo": r["repo"], "name": r["name"]} for r in repositories_near() if not _worktree(Path(r["repo"]))]


def _worktree(repo: Path) -> bool:
    mark = repo / ".git"
    try:
        return mark.is_file() and "/worktrees/" in mark.read_text("utf-8").replace("\\", "/")
    except OSError:
        return False


def _known(repo: str) -> Path:
    """Only a listed repository is read, whatever path is asked for."""
    if repo not in {r["repo"] for r in repos()}:
        raise ValueError("that repository is not in the list")
    if not Path(repo).is_dir():
        raise ValueError("that repository's folder is gone")
    return Path(repo)


def read(repo: str) -> list[RepoServer]:
    return read_folder(_known(repo))


def _grep(folder: Path, pattern: str) -> list[str]:
    r = subprocess.run(["git", "-c", "core.quotepath=off", "grep", "-lIE", "--recurse-submodules", pattern, "--", *EXT], cwd=folder,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    return [f for f in r.stdout.splitlines() if f and not SKIP.search(f)]


def read_folder(folder: Path) -> list[RepoServer]:
    """Every MCP server, A2A agent, and ACP client or agent the tracked files of a repository declare."""
    files = []
    for name in _grep(folder, GREP):
        try:
            if (folder / name).stat().st_size > BIG:
                continue
            text = (folder / name).read_text("utf-8-sig", "replace")
        except OSError:
            continue
        f = _python(name, text) if name.endswith(".py") else _javascript(name, text)
        if f.tools or f.skills or f.unread or f.serves:
            files.append(f)
    _gather(files)
    out = []
    guarded = any(f.skills for f in files) and bool(_grep(folder, "HTTPAuthSecurityScheme"))
    for f in files:
        if f.tools or f.unread:
            types = [t for t in TYPE_ORDER if t in f.types]
            out.append(RepoServer(kind="MCP", name=f.server or _stem(f.path), file=f.path, types=types, tools=f.tools, unread=f.unread,
                                  bearer="stdio" not in types and bool(re.search(r"authorization\W+bearer", f.text, re.I))))
        if f.skills:
            out.append(RepoServer(kind="A2A", name=_stem(f.path), file=f.path, tools=f.skills, bearer=guarded))
    out += acpread.found(folder, _grep(folder, acpread.GREP), BIG)
    return sorted(out, key=lambda s: (("MCP", "A2A", "ACP").index(s.kind), -len(s.tools), s.file))


def _stem(path: str) -> str:
    """A name for what its file leaves unnamed."""
    p = Path(path)
    return re.sub(r"[_-]+", " ", p.parent.name if p.stem in ("index", "server", "mcp", "main", "mcp_server") and p.parent.name else p.stem)


def _gather(files: list[File]) -> None:
    """Tools written in a file of their own belong to the server that imports it."""
    servers = [f for f in files if f.serves]
    for f in [f for f in files if f.tools and not f.serves]:
        stem = re.escape(Path(f.path).stem)
        by = [s for s in servers if re.search(rf"(?:import|require|from)\b[^\n]*\b{stem}\b", s.text)]
        if len(by) == 1:
            by[0].tools += f.tools
            by[0].unread += f.unread
            f.tools, f.unread = [], []


def _says(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _once(tools: list[RepoTool]) -> list[RepoTool]:
    seen: dict[str, RepoTool] = {}
    for t in sorted(tools, key=lambda t: t.line):
        seen.setdefault(t.name, t)
    return list(seen.values())


def _types(text: str, stdio: str, http: str, sse: str) -> list[str]:
    return [t for t, rx in (("stdio", stdio), ("http", http), ("sse", sse)) if re.search(rx, text)]


# ------------------------------------------------------------- Python

def _python(path: str, text: str) -> File:
    f = File(path, text)
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return f
    mcp = re.search(r"\bmcp\b", text, re.I) is not None
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            c.up = n   # so a tool under an if can be told
    defs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    lists = {t.id: n.value for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and mcp:
            for d in n.decorator_list:
                call = d if isinstance(d, ast.Call) else None
                if getattr(call.func if call else d, "attr", "") == "tool":
                    f.tools.append(_function(path, n, call))
        elif isinstance(n, ast.Call):
            name = getattr(n.func, "attr", None) or getattr(n.func, "id", "")
            if name in ("MCPServer", "FastMCP", "Server") and mcp:
                f.serves = True
                f.server = f.server or _text(_arg(n, "name", 0))
            elif name == "add_tool" and mcp and n.args:
                got = _added(n, defs, lists)
                f.tools += [_function(path, d, None, n) for d in got]
                if not got:
                    f.unread.append(f"{path}:{n.lineno}")
            elif name == "AgentSkill":
                said = _text(_arg(n, "id", 0)) or _text(_arg(n, "name", 1))
                if said:
                    f.skills.append(RepoTool(name=said, does=_says(_text(_arg(n, "description", 2))), file=path, line=n.lineno))
        elif isinstance(n, ast.Dict):
            got = {k.value: v for k, v in zip(n.keys, n.values) if isinstance(k, ast.Constant)}
            if "inputSchema" in got and _text(got.get("name")):
                f.tools.append(RepoTool(name=_text(got["name"]), does=_says(_text(got.get("description"))), takes=_schema(_plain(got["inputSchema"])),
                                        file=path, line=n.lineno, maybe=_under_if(n)))
    f.serves = f.serves or bool(f.tools and re.search(r"""["']tools/list["']""", text))
    f.types = _types(text, r"""\.run\(\s*(?:transport\s*=\s*)?["']stdio|stdio_server\(|sys\.stdin""",
                     r"""streamable_http_app\(|["']streamable-http""", r"""sse_app\(|["']sse["']""")
    if "FastMCP(" in text and re.search(r"\.run\(\s*\)", text):
        f.types.append("stdio")
    f.tools = _once(f.tools)
    return f


def _arg(call: ast.Call, name: str, at: int):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return call.args[at] if len(call.args) > at else None


def _text(node) -> str:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""


def _plain(node):
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None


def _under_if(node) -> bool:
    """Whether code decides, as it runs, if this is there at all."""
    while (node := getattr(node, "up", None)) is not None:
        if isinstance(node, ast.If):
            return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return False   # answering under "if method == ..." is how a server written by hand works
    return False


def _function(path: str, fn, call: ast.Call | None, at=None) -> RepoTool:
    a = fn.args
    plain = [*a.posonlyargs, *a.args]
    need = len(plain) - len(a.defaults)
    takes = [(x, i < need) for i, x in enumerate(plain)] + [(x, d is None) for x, d in zip(a.kwonlyargs, a.kw_defaults)]

    def said(x) -> str:
        return ast.unparse(x.annotation) if x.annotation else ""
    name = _text(_arg(call, "name", 0)) if call else ""
    does = next((_text(k.value) for k in call.keywords if k.arg == "description"), "") if call else ""
    return RepoTool(name=name or fn.name, does=_says(does or ast.get_docstring(fn) or ""), gives=ast.unparse(fn.returns) if fn.returns else "",
                    takes=[RepoParam(name=x.arg, type=said(x), needed=n) for x, n in takes if x.arg not in ("self", "cls") and "Context" not in said(x)],
                    file=path, line=fn.lineno, maybe=_under_if(at or fn))


def _added(call: ast.Call, defs: dict, lists: dict) -> list:
    """The functions an add_tool adds: the one it names, or every one of the
    list its loop goes through. Empty when that cannot be followed."""
    what = call.args[0]
    if not isinstance(what, ast.Name):
        return []
    node = call
    while (node := getattr(node, "up", None)) is not None:
        if not isinstance(node, ast.For):
            continue
        names = [getattr(t, "id", "") for t in node.target.elts] if isinstance(node.target, ast.Tuple) else None
        if what.id not in (names if names is not None else [getattr(node.target, "id", "")]):
            continue
        rows = lists.get(node.iter.id) if isinstance(node.iter, ast.Name) else node.iter
        out = []
        for row in getattr(rows, "elts", []):
            x = row if names is None else dict(zip(names, getattr(row, "elts", []))).get(what.id)
            if not isinstance(x, ast.Name) or x.id not in defs:
                return []
            out.append(defs[x.id])
        return out
    return [defs[what.id]] if what.id in defs else []


def _schema(s) -> list[RepoParam]:
    """The parameters a JSON schema names."""
    if not isinstance(s, dict) or not isinstance(s.get("properties"), dict):
        return []
    need = s.get("required") if isinstance(s.get("required"), list) else []
    return [RepoParam(name=str(k), type=_kind(v), needed=k in need) for k, v in s["properties"].items()]


def _kind(p) -> str:
    if not isinstance(p, dict):
        return ""
    if isinstance(p.get("enum"), list):
        return " | ".join(str(x) for x in p["enum"] if isinstance(x, (str, int)))
    if isinstance(p.get("anyOf"), list):
        return " | ".join(x for x in map(_kind, p["anyOf"]) if x)
    t = p.get("type")
    t = " | ".join(x for x in t if isinstance(x, str)) if isinstance(t, list) else t if isinstance(t, str) else ""
    inner = _kind(p.get("items")) if t == "array" else ""
    return f"list of {inner}" if inner else t


# ------------------------------------------------------------- JavaScript

def _javascript(path: str, text: str) -> File:
    f = File(path, text)
    found, unread = jsread.tools(text)
    for t in found:
        takes = _schema(t.shape) if "properties" in t.shape or t.shape.get("type") == "object" else [
            RepoParam(name=k, type=kind, needed=need) for k, (kind, need) in jsread.zod(t.shape).items()]
        f.tools.append(RepoTool(name=t.name, does=_says(t.does), takes=takes, file=path, line=t.line, maybe=t.maybe))
    f.tools = _once(f.tools)
    f.unread = [f"{path}:{n}" for n in unread]
    m = re.search(r"serverInfo\s*:\s*\{[^}]*?name\s*:\s*['\"]([^'\"]+)", text) or re.search(r"new\s+(?:Mcp)?Server\(\s*\{[^}]*?name\s*:\s*['\"]([^'\"]+)", text)
    f.server = m[1] if m else ""
    f.serves = bool(m or re.search(r"""(===?|case)\s*['"]tools/list['"]|setRequestHandler\(\s*ListToolsRequestSchema""", text))
    f.types = _types(text, r"StdioServerTransport|process\.stdin", r"StreamableHTTPServerTransport", r"SSEServerTransport")
    return f


# ------------------------------------------------------------- the server itself

def _claude_config() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"


def set_up(folder: Path) -> list[dict]:
    """The MCP servers the user set up in Claude that run from this repository.
    Kept on the server side: a command or its settings can hold a token (t-29856818ee).
    A repository's own .mcp.json is not the user's choice, so it is not read (t-3d5c2ba53b)."""
    try:
        conf = json.loads(_claude_config().read_text("utf-8-sig"))
    except (OSError, ValueError):
        return []
    inside = _norm(str(folder)).lower() + "/"
    projects = conf.get("projects") if isinstance(conf.get("projects"), dict) else {}
    found: dict[str, dict] = {}
    for group in [conf.get("mcpServers"), *(p.get("mcpServers") for p in projects.values() if isinstance(p, dict))]:
        for name, s in (group or {}).items():
            if not isinstance(s, dict) or not isinstance(s.get("command"), str):
                continue
            args = [str(a) for a in s.get("args") or []]
            if any(_norm(x).lower().startswith(inside) for x in (s["command"], *args)):
                found.setdefault(name, {"name": name, "command": s["command"], "args": args, "env": s.get("env") or {}})
    return list(found.values())


def offered(command: str, args: list[str], env: dict, cwd: str, wait: float = WAIT) -> list[dict]:
    """Starts an MCP server over stdio, asks for its tools and closes it. No tool is called."""
    try:
        p = subprocess.Popen([command, *args], cwd=cwd, env={**os.environ, **{str(k): str(v) for k, v in env.items()}}, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    except OSError:
        raise RuntimeError("it could not be started") from None
    lines: queue.Queue = queue.Queue()

    def listen() -> None:
        for x in p.stdout:
            lines.put(x)
        lines.put(None)
    threading.Thread(target=listen, daemon=True).start()
    until = time.monotonic() + wait

    def send(m: dict) -> None:
        try:
            p.stdin.write(json.dumps({"jsonrpc": "2.0", **m}) + "\n")
            p.stdin.flush()
        except OSError:
            raise RuntimeError("it stopped as it started") from None

    def answer(n: int) -> dict:
        while True:
            try:
                x = lines.get(timeout=max(0.01, until - time.monotonic()))
            except queue.Empty:
                raise RuntimeError(f"it did not answer within {wait:g} seconds") from None
            if x is None:
                raise RuntimeError("it stopped before it answered")
            try:
                m = json.loads(x)
            except ValueError:
                continue
            if isinstance(m, dict) and m.get("id") == n and "method" not in m:
                if not isinstance(m.get("result"), dict):
                    raise RuntimeError("it answered with an error")
                return m["result"]
    try:
        send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                          "clientInfo": {"name": "automatu", "version": "1"}}})
        answer(1)
        send({"method": "notifications/initialized"})
        out: list[dict] = []
        page = None
        for n in range(2, 22):
            send({"id": n, "method": "tools/list", "params": {"cursor": page} if page else {}})
            r = answer(n)
            out += [t for t in r.get("tools") or [] if isinstance(t, dict) and isinstance(t.get("name"), str)]
            page = r.get("nextCursor")
            if not page:
                break
        return out
    finally:
        _close(p)


def _close(p: subprocess.Popen) -> None:
    """A server ends when its input does; one that does not is stopped, with what it started."""
    try:
        p.stdin.close()
    except OSError:
        pass
    try:
        p.wait(3)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=NO_WINDOW)
        else:
            p.kill()


def check(repo: str, file: str) -> list[RepoServer]:
    """A repository read again, with the MCP of one file checked against the
    running server: which of its tools it offers now."""
    folder = _known(repo)
    every = read_folder(folder)
    one = next((s for s in every if s.kind == "MCP" and s.file == file), None)
    if one is None:
        raise ValueError("that MCP is not in the code any more")
    if one.types and "stdio" not in one.types:
        one.said = "It runs over HTTP, so AutomatU does not start it."
        return every
    ready, failed = set_up(folder), []
    for s in ready:
        try:
            live = {t["name"]: t for t in offered(s["command"], s["args"], s["env"], str(folder))}
        except RuntimeError as e:
            failed.append(f"{s['name']} does not work: {e}.")
            continue
        if _whose(every, set(live)) is not one:
            continue   # another server of the same repository
        names = {t.name for t in one.tools}
        for t in one.tools:
            t.offered = t.name in live
        one.tools += [RepoTool(name=n, does=_says(t.get("description") or ""), takes=_schema(t.get("inputSchema")), offered=True)
                      for n, t in live.items() if n not in names]
        one.works, one.said = True, f"It started and offers {len(live)} tool{'' if len(live) == 1 else 's'}."
        return every
    one.works = False if failed else None
    one.said = " ".join(failed) or ("It is not set up in Claude on this PC, so it was not started." if not ready
                                    else "None of the servers you set up from this repository is this one.")
    return every


def _whose(every: list[RepoServer], live: set[str]) -> RepoServer | None:
    """The server whose code says most nearly the tools a running one offers.
    Sharing a name is not enough: Work Desks and Knowledge Desk both have desks (t-50a09198a2)."""
    def near(s: RepoServer) -> float:
        names = {t.name for t in s.tools}
        return len(names & live) / len(names | live) if names & live else 0
    best = max((s for s in every if s.kind == "MCP" and (not s.types or "stdio" in s.types)), key=near, default=None)
    return best if best and near(best) else None
