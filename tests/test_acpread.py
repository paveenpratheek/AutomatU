"""Where a repository speaks ACP, read from its code (box 45.14, t-b1a2664775). Made-up repositories."""
from __future__ import annotations

import pytest

from automatu import acpread, repotools

CLIENT = '''
from acp import spawn_agent_process, PROTOCOL_VERSION
from .config import agy_path, claude_acp_path

class _Client:
    async def session_update(self, session_id, update, **kw): ...
    async def request_permission(self, session_id, tool_call, options, **kw): ...
    async def ask(self): ...

class Desk:
    def __init__(self, agent, command=None):
        if agent == "claude":
            self.command = command or ["node", claude_acp_path()]
        else:
            self.command = command or [agy_path(), "--settings", "{}", "acp"]
    async def start(self):
        self.conn, self.proc = await self.stack.enter(spawn_agent_process(_Client(self), self.command[0], *self.command[1:]))
        await self.conn.initialize(protocol_version=PROTOCOL_VERSION)
    async def turn(self, sid, text):
        self.task.cancel()
        return await self.conn.prompt(session_id=sid, prompt=[text])
'''
AGENT = '''
import acp

class Fake(acp.Agent):
    async def initialize(self, protocol_version, **kw): ...
    async def prompt(self, prompt, session_id, **kw): ...

me = Fake()
asyncio.run(acp.run_agent(me))
'''
SERVER = '''
from mcp.server.fastmcp import FastMCP
server = FastMCP("lib")

@server.tool()
def find(q: str): ...
'''


def acp_of(**texts):
    return {n: acpread.python(n + ".py", t) if not t.lstrip().startswith("//") else acpread.javascript(n + ".js", t) for n, t in texts.items()}


def test_a_client_is_seen_by_the_connection_it_opens_and_its_agents_by_their_commands():
    f = acp_of(desk=CLIENT)["desk"]
    assert (f.roles, f.stdio, [(t.name, t.line) for t in f.starts]) == (["client"], True, [("claude", 13), ("agy", 15)])
    assert f.calls == ["initialize", "prompt"], "a task's own cancel is not one over the connection"
    assert f.answers == {"client": ["request_permission", "session_update"]}


def test_an_agent_is_seen_by_the_connection_it_serves():
    f = acp_of(fake=AGENT)["fake"]
    assert (f.roles, f.stdio, f.starts, f.answers) == (["agent"], True, [], {"agent": ["initialize", "prompt"]})


@pytest.mark.parametrize("words, name", [
    (["agy", "--model", "x", "acp"], "agy"), (["agy_path", "acp"], "agy"), (["C:\\\\bin\\\\gemini.cmd", "--experimental-acp"], "gemini"), (["copilot", "--acp", "--stdio"], "copilot"),
    (["npx", "-y", "@agentclientprotocol/claude-agent-acp"], "claude"), (["npx", "@zed-industries/claude-code-acp"], "claude"), (["node", "codex_acp_path"], "codex"),
    (["acp"], ""), (["git", "log"], ""), (["node", "--experimental-acp-off"], ""), (["agent-acp"], "")])
def test_a_commands_agent_is_named(words, name):
    assert acpread._program(words) == name


def test_look_alikes_are_not_acp():
    for text in ('from tasks import run_agent\nrun_agent(Bot())', 'KINDS = ["mcp", "a2a", "acp"]', 'choices(["serve", "acp"])', '"""speaks acp"""', 'def broken(:'):
        f = acpread.python("x.py", text)
        assert not f.roles and not f.starts, text
    f = acpread.javascript("x.js", "// new ClientSideConnection(x)\nconst kinds = ['mcp', 'acp']; client(); spawn('git', ['log']);")
    assert not f.roles and not f.starts


def test_javascript_is_read_in_the_librarys_older_and_newer_ways():
    old = acpread.javascript("a.ts", """import * as acp from '@agentclientprotocol/sdk';
      const p = spawn('gemini', ['--experimental-acp']);
      const c = new acp.ClientSideConnection(() => ({ async requestPermission(p) {}, async sessionUpdate(p) {} }), acp.ndJsonStream(a, b));
      await c.newSession({ cwd }); await c.prompt({ sessionId });""")
    assert (old.roles, [t.name for t in old.starts], old.calls) == (["client"], ["gemini"], ["new_session", "prompt"])
    assert old.answers["client"] == ["request_permission", "session_update"]
    new = acpread.javascript("b.ts", """import { agent, ndJsonStream } from '@agentclientprotocol/sdk';
      agent({ name: 'x' }).onRequest('session/prompt', async () => {}).connect(ndJsonStream(process.stdout, process.stdin));""")
    assert (new.roles, new.stdio, new.answers["agent"]) == (["agent"], True, ["prompt"])


@pytest.fixture
def repo(tmp_path):
    import subprocess

    def make(files: dict):
        for name, text in files.items():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text(text, encoding="utf-8")
        for a in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", *a], cwd=tmp_path, check=True)
        return tmp_path
    return make


def test_a_repository_lists_its_acp_after_the_rest_and_leaves_its_tests_out(repo):
    folder = repo({"app/occupant.py": CLIENT, "app/extra.py": 'launch_cmd = ["gemini", "--experimental-acp"]', "tests/fake.py": AGENT,
                   "app/server.py": SERVER})
    mcp, one = repotools.read_folder(folder)
    assert (mcp.kind, one.kind, one.role, one.name, one.file, one.types, one.said) == ("MCP", "ACP", "client", "occupant", "app/occupant.py", ["stdio"], "")
    assert [(t.name, t.file) for t in one.tools] == [("claude", "app/occupant.py"), ("agy", "app/occupant.py"), ("gemini", "app/extra.py")], "its one client starts what the repository launches"


def test_a_repository_that_leaves_the_connection_to_another_says_so(repo):
    [one] = repotools.read_folder(repo({"app/desk_agents.py": 'from other.occupant import Occupant\ncommand = [agy_path(), "--model", m, "acp"]\nOccupant(command=command)'}))
    assert (one.role, one.name, [t.name for t in one.tools]) == ("client", "desk agents", ["agy"])
    assert "outside this repository" in one.said
