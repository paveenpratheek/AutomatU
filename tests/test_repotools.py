"""MCP tools and A2A skills read from a repository's code (box 45, t-44d9a62fb5),
and the running server asked for its own (t-672a7d5a84). Made-up repositories."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from automatu import jsread, repotools

PY = '''
from mcp.server.mcpserver import MCPServer, Context
server = MCPServer(name="lib", instructions="x")

@server.tool(annotations=READ)
@said
def find(query: str, k: int = 6, ctx: Context = None) -> Hits:
    """Finds
    a book."""

@server.tool(name="lend", description="Lends it.")
async def _lend(book: str, *, days: int, note: str = ""): ...

def wait(seconds: int): "Waits."
def read_all(): ...
def hidden(): "Not a tool."

TOOLS = ((wait, 1), (read_all, 2))
def register(target):
    for fn, ann in TOOLS:
        target.add_tool(fn, annotations=ann)
    for x in load():
        target.add_tool(x)

if FLAG:
    @server.tool()
    def extra(): ...

server.run("stdio")
'''

JS = r'''
import fs from 'node:fs';
// { name: 'commented', inputSchema: {} }
const slash = /[{]'"/g, half = 4 / 2;
const TOOLS = [
  { name: 'file_get', description: 'Gets ' + "a file.", annotations: READS,
    inputSchema: { type: 'object', properties: { name: { type: 'string' }, how: { enum: ['a', 'b'] }, many: { type: 'array', items: { type: 'string' } } }, required: ['name'] } },
  { name: 'say', description: `Says \`hi\` to ${who({ a: `}` })}.`, inputSchema: { type: 'object', properties: {} } },
];
if (process.env.MORE) { TOOLS.push({ name: 'more', description: 'More.', inputSchema: SHAPE }); }
const person = { name: 'Ann', age: 3 };
process.stdin.on('data', (m) => { if (m.method === 'tools/list') send({ serverInfo: { name: 'files', version: '1' }, tools: TOOLS }); });
'''

SDK = '''
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
const server = new McpServer({ name: 'sdk', version: '1' });
server.registerTool('add', { title: 'Add', description: 'Adds.', inputSchema: { a: z.number(), b: z.number().optional() } }, async ({ a, b }) => ({ content: [] }));
server.tool('old', 'The older way.', { q: z.string() }, async () => {});
for (const t of made) server.registerTool(t.name, t.config, t.run);
await server.connect(new StdioServerTransport());
'''

RUN = '''
import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if m.get("method") == "initialize": out = {"serverInfo": {"name": "lib"}}
    elif m.get("method") == "tools/list":
        out = {"tools": [{"name": "lend"}], "nextCursor": ""} if m["params"].get("cursor") else {"tools": [{"name": "find"}, {"name": "new", "description": "New.", "inputSchema": {"properties": {"x": {"type": "string"}}}}], "nextCursor": "2"}
    else: continue
    print("not json"); print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": out}), flush=True)
'''


@pytest.fixture
def repo(tmp_path):
    def make(**files):
        for name, text in files.items():
            f = tmp_path / name.replace("__", "/").replace("_dot_", ".")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        for a in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", *a], cwd=tmp_path, check=True)
        return tmp_path
    return make


def test_python_tools_are_read_from_decorators_and_from_lists_they_are_added_from(repo):
    [s] = repotools.read_folder(repo(app__server_dot_py=PY, tests__test_server_dot_py=PY))
    by = {t.name: t for t in s.tools}
    assert (s.kind, s.name, s.types, s.file) == ("MCP", "lib", ["stdio"], "app/server.py")
    assert list(by) == ["find", "lend", "wait", "read_all", "extra"], "in the order of the file, and no plain function"
    find = by["find"]
    assert (find.does, find.gives, find.line) == ("Finds a book.", "Hits", 7)
    assert [(p.name, p.type, p.needed) for p in find.takes] == [("query", "str", True), ("k", "int", False)], "the server's own argument is not the agent's"
    assert by["lend"].does == "Lends it." and [p.needed for p in by["lend"].takes] == [True, True, False]
    assert [n for n, t in by.items() if t.maybe] == ["extra"], "one added under an if may not be offered"
    assert len(s.unread) == 1, "a loop over what code makes is said, not dropped"


def test_javascript_tools_are_read_from_objects_and_not_from_look_alikes(repo):
    [s] = repotools.read_folder(repo(engine__mcp_dot_js=JS))
    by = {t.name: t for t in s.tools}
    assert (s.name, s.types, list(by)) == ("files", ["stdio"], ["file_get", "say", "more"])
    assert by["file_get"].does == "Gets a file."
    assert [(p.name, p.type, p.needed) for p in by["file_get"].takes] == [("name", "string", True), ("how", "a | b", False), ("many", "list of string", False)], \
        "a property called name does not hide the tool"
    assert by["say"].does == "Says `hi` to …."
    assert [t.maybe for t in s.tools] == [False, False, True]


def test_the_sdks_own_calls_are_read_and_a_name_made_by_code_is_said():
    found, unread = jsread.tools(SDK)
    assert [(t.name, t.does) for t in found] == [("add", "Adds."), ("old", "The older way.")]
    assert jsread.zod(found[0].shape) == {"a": ("number", True), "b": ("number", False)}
    assert jsread.zod(found[1].shape) == {"q": ("string", True)} and len(unread) == 1


def test_tools_in_a_file_of_their_own_belong_to_the_server_that_imports_it(repo):
    tools = "export const LIST = [{ name: 'one', description: 'One.', inputSchema: { type: 'object', properties: {} } }];"
    server = "import { LIST } from './kit.js';\nsetRequestHandler(ListToolsRequestSchema, () => ({ tools: LIST }));\nnew Server({ name: 'split' });\nnew StreamableHTTPServerTransport();\n// Authorization: Bearer"
    [s] = repotools.read_folder(repo(kit_dot_js=tools, main_dot_js=server))
    assert (s.name, s.types, s.bearer, [(t.name, t.file) for t in s.tools]) == ("split", ["http"], True, [("one", "kit.js")])


def test_an_a2a_agents_skills_are_read(repo):
    desk = 'card = AgentCard(skills=[AgentSkill(id="ask", name="Ask", description="Asks " "well.")], s=HTTPAuthSecurityScheme())'
    [s] = repotools.read_folder(repo(resume_maker_dot_py=desk))
    assert (s.kind, s.name, s.bearer, s.types) == ("A2A", "resume maker", True, [])
    assert [(t.name, t.does) for t in s.tools] == [("ask", "Asks well.")]


@pytest.fixture
def listed(repo, tmp_path, monkeypatch):
    """A repository in the list, and a Claude config of its own."""
    folder = repo(app__server_dot_py=PY, tests__run_dot_py=RUN)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home))
    key = repotools._norm(str(folder))
    monkeypatch.setattr(repotools, "repositories_near", lambda: [{"repo": key, "name": "Lib"}])

    def set_up(**servers):
        (home / ".claude.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
    return key, folder, set_up


def test_a_check_asks_the_running_server_every_page_of_its_tools(listed):
    key, folder, set_up = listed
    set_up(lib={"command": sys.executable, "args": [str(folder / "tests" / "run.py")], "env": {"KEY": "s3cret-value"}}, other={"command": "node", "args": ["C:/else/x.js"]})
    assert [s["name"] for s in repotools.set_up(folder)] == ["lib"], "only what runs from this repository"
    [s] = repotools.check(key, "app/server.py")
    assert (s.works, s.said) == (True, "It started and offers 3 tools.")
    assert {t.name: t.offered for t in s.tools} == {"find": True, "lend": True, "wait": False, "read_all": False, "extra": False, "new": True}
    assert (s.tools[-1].file, s.tools[-1].does, s.tools[-1].takes[0].name) == ("", "New.", "x"), "what only the server told of has no place in the code"
    assert "s3cret" not in s.model_dump_json() and "run.py" not in s.model_dump_json()


def test_a_check_says_why_it_could_not_and_starts_nothing_unasked(listed, monkeypatch):
    key, folder, set_up = listed
    monkeypatch.setattr(repotools, "offered", lambda *a, **k: pytest.fail("nothing set up, nothing started"))
    assert repotools.check(key, "app/server.py")[0].works is None
    monkeypatch.undo()
    with pytest.raises(RuntimeError, match="stopped before"):
        repotools.offered(sys.executable, ["-c", "pass"], {}, str(folder))
    with pytest.raises(RuntimeError, match="within 1 seconds"):
        repotools.offered(sys.executable, ["-c", "import time; time.sleep(60)"], {}, str(folder), wait=1)
    with pytest.raises(RuntimeError, match="could not be started"):
        repotools.offered("no-such-program-here", [], {}, str(folder))


def test_two_servers_of_a_repository_that_share_a_tool_name_are_not_mixed_up():
    def server(file, *names):
        return repotools.RepoServer(kind="MCP", name=file, file=file, types=["stdio"], tools=[repotools.RepoTool(name=n) for n in names])
    a, b = server("a.py", "desks", "task"), server("b.py", "desks", "ask", "read")
    assert repotools._whose([a, b], {"desks", "ask", "read"}) is b and repotools._whose([a, b], {"desks", "task"}) is a
    assert repotools._whose([a, b], {"else"}) is None


def test_only_listed_repositories_are_read_and_only_the_page_may_check(store, listed, monkeypatch):
    from fastapi.testclient import TestClient

    from automatu.serve import app
    key, folder, _ = listed
    c = TestClient(app, base_url="http://127.0.0.1:7790")
    assert c.get("/api/planner/repos").json() == {"repos": [{"repo": key, "name": "Lib"}]}
    assert c.get("/api/planner/repo", params={"repo": key}).json()["servers"][0]["name"] == "lib"
    assert c.get("/api/planner/repo", params={"repo": str(folder.parent)}).status_code == 404
    body = {"repo": key, "file": "app/server.py"}
    assert c.post("/api/planner/repo/check", json=body, headers={"origin": "http://evil.example"}).status_code == 403
    monkeypatch.setenv("AUTOMATU_MODE", "cloud")
    assert c.get("/api/planner/repos").status_code == 403 and c.get("/api/planner/repo", params={"repo": key}).status_code == 403
    assert c.post("/api/planner/repo/check", json=body, headers={"origin": "http://127.0.0.1:7790"}).status_code == 403
