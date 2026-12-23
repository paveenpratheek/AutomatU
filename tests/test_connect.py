"""Claude Code and Antigravity connected to AutomatU, GitX and NoteX, in a home
folder of the tests' own: the user's settings are never read or written."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from automatu import commands, connect, settings


class Out:
    def __init__(self):
        self.lines = {}

    def line(self, key, mark="", name="", text="", bar=None):
        self.lines[key] = (mark, text)


@pytest.fixture
def pc(tmp_path, monkeypatch):
    for name in ("USERPROFILE", "HOME"):
        monkeypatch.setenv(name, str(tmp_path / "me"))
    for name in ("CLAUDE_CONFIG_DIR", "AUTOMATU_HOME", "GITX_DIR", "AUTOMATU_STUDIO"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AUTOMATU_SETTINGS", str(tmp_path / "settings.json"))
    settings.save(home=str(tmp_path / "home"))
    for script in (Path(settings.get("gitx")) / "mcp" / "server.js", settings.notex() / "engine" / "mcp.js"):
        script.parent.mkdir(parents=True)
        script.write_text("")
    assert connect._antigravity_file().is_relative_to(tmp_path) and connect._claude_file().is_relative_to(tmp_path)
    return monkeypatch


def antigravity(text: str) -> Path:
    f = connect._antigravity_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    return f


def test_antigravity_gets_what_it_lacks_and_keeps_everything_it_had(pc):
    mine = {"mcpServers": {"mine": {"serverUrl": "https://example.com", "headers": {"X-Key": "é"}}, "gitx": {"command": "node", "args": ["my own gitx"]}}, "other": 1}
    f = antigravity("\ufeff" + json.dumps(mine, ensure_ascii=False))
    out = Out()
    assert commands.run("/agents", out) and out.lines["antigravity"] == ("off", "has gitx, not automatu and notex")
    assert commands.run("/agents antigravity", out)
    assert out.lines["antigravity"] == ("on", "has automatu, gitx and notex; automatu and notex from its next conversation")
    now = json.loads(f.read_text(encoding="utf-8"))
    assert {**now["mcpServers"], "automatu": 0, "notex": 0} == {**mine["mcpServers"], "automatu": 0, "notex": 0} and now["other"] == 1
    assert now["mcpServers"]["automatu"]["args"][-1] == "mcp" and now["mcpServers"]["notex"]["args"] == [str(settings.notex() / "engine" / "mcp.js")]
    kept = f.with_name("mcp_config.json.before-automatu")
    assert json.loads(kept.read_text(encoding="utf-8-sig")) == mine
    before = f.read_bytes()
    assert commands.run("/agents antigravity", out) and out.lines["antigravity"][1] == "has automatu, gitx and notex already" and f.read_bytes() == before


def test_settings_that_cannot_be_read_are_left_as_they_are(pc):
    f = antigravity('{"mcpServers": {"mine": ')
    out = Out()
    assert not commands.run("/agents antigravity", out) and "left as they are" in out.lines["antigravity"][1]
    assert f.read_text() == '{"mcpServers": {"mine": ' and len(list(f.parent.iterdir())) == 1
    assert commands.run("/agents", out) and "left as they are" in out.lines["antigravity"][1]


def test_nothing_is_written_when_one_of_the_three_is_not_here(pc):
    f = antigravity("{}")
    (settings.notex() / "engine" / "mcp.js").unlink()
    out = Out()
    assert not commands.run("/agents antigravity", out) and out.lines["antigravity"][1] == "NoteX is not on this PC yet: /setup installs it"
    assert f.read_text() == "{}"


def test_claude_code_is_told_through_its_own_command(pc):
    f, told = connect._claude_file(), []
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"mcpServers": {"notex": {}}, "projects": {}}))

    def run(cmd, **how):
        told.append(cmd)
        now = json.loads(f.read_text())
        now["mcpServers"][cmd[5]] = {}
        f.write_text(json.dumps(now))
        return type("Done", (), {"returncode": 0})
    pc.setattr(connect, "_claude", lambda: "claude")
    pc.setattr(connect.subprocess, "run", run)
    out = Out()
    assert commands.run("/agents claude", out) and out.lines["claude"][1] == "has automatu, gitx and notex; automatu and gitx from its next conversation"
    assert [c[:7] for c in told] == [["claude", "mcp", "add", "--scope", "user", n, "--"] for n in ("automatu", "gitx")]
    pc.setattr(connect.subprocess, "run", lambda cmd, **how: type("Done", (), {"returncode": 1, "stderr": "not signed in", "stdout": ""}))
    f.write_text("{}")
    assert not commands.run("/agents claude", out) and out.lines["claude"] == ("off", "Claude Code did not take automatu: not signed in")


def test_typed_alone_it_is_connect_and_agents_still_lists_who_answers(pc, capsys):
    from automatu import cli
    antigravity("{}")
    assert cli.main(["connect", "antigravity"]) in (0, None) and connect.has(connect.BY_ID["antigravity"]) == ["automatu", "gitx", "notex"]
    with pytest.raises(SystemExit):
        cli.main(["agents", "--help"])
    assert "connect" not in capsys.readouterr().out.split("usage:")[1]


def test_an_agent_that_is_not_here_is_said_with_where_to_get_it(pc):
    pc.setattr(connect.shutil, "which", lambda name: None)
    pc.delenv("LOCALAPPDATA", raising=False)
    out = Out()
    assert commands.run("/agents", out) and out.lines["claude"] == ("off", "not on this PC: claude.com/claude-code")
    assert not commands.run("/agents antigravity", out) and "antigravity.google and sign in there" in out.lines["antigravity"][1]
    assert not commands.run("/agents gpt", out) and out.lines["wrong"][1] == "There is no agent called gpt. They are claude and antigravity."


def test_a_connection_to_something_that_was_moved_away_is_found(pc):
    antigravity(json.dumps({"mcpServers": {"automatu": {"command": "node", "args": [str(Path(settings.get("gitx")) / "mcp" / "server.js")]}}}))
    assert connect.gone(connect.BY_ID["antigravity"]) == ""
    antigravity(json.dumps({"mcpServers": {"gitx": {"command": "node", "args": [str(settings.notex() / "gone.js")]}}}))
    assert connect.gone(connect.BY_ID["antigravity"]).endswith("gone.js")
