"""/automatu: the canvases, the desks and the agents' chats seen from the terminal.
Canvases, desks and chats are made up; none of this PC's own is read."""
from __future__ import annotations

import asyncio
import subprocess
import sys

import httpx
import pytest

pytest.importorskip("textual")

from automatu import canvases, chatwindow, commands, groups, inside, knowledge, servers       # noqa: E402
from automatu.chatwindow import ChatWindow, Pick       # noqa: E402
from automatu.servers import Seen       # noqa: E402


class Told:
    def __init__(self):
        self.lines = {}

    def line(self, key, mark="", name="", text="", bar=None):
        self.lines[key] = (mark, name, text)

    def all(self) -> str:
        return "\n".join(" ".join(ln) for ln in self.lines.values())


@pytest.fixture
def up(monkeypatch):
    """The servers that run, as a test names them."""
    def these(*ids):
        monkeypatch.setattr(servers, "look", lambda: {s.id: Seen(s.id in ids, 1, True) for s in servers.SERVERS})
    these("database", "notex")
    monkeypatch.setattr(groups, "missing", lambda: "")
    monkeypatch.setattr(groups, "cloud_url", lambda: "")
    return these


# ------------------------------------------------------------------ the lists

def test_help_tells_what_can_follow_and_capitals_and_dashes_do_not_matter(up):
    for typed in ("/automatu", "/automatu -help", "/automatu -HELP", "/automatu help"):
        out = Told()
        assert commands.run(typed, out) and all(name in out.lines for name, _ in inside.THESE), typed
    out = Told()
    assert not commands.run("/automatu -Boxes", out) and "/automatu -Boxes is not one of these" in out.all() and "-canvas" in out.lines


def test_the_line_offers_the_four(up):
    seen = servers.look()
    assert [o.name for o in commands.options("/automatu ", seen)] == ["-canvas", "-desk", "-agentchat", "-help"]
    assert [o.fill for o in commands.options("/automatu -D", seen)] == ["/automatu -desk"] == [o.fill for o in commands.options("/automatu de", seen)]
    (whole,) = commands.options("/aut", seen)
    assert whole.fill == "/automatu " and whole.more


def test_each_canvas_has_the_projects_it_plans(up, monkeypatch):
    have = [{"name": "Orchard", "added": True, "repos": ["C:/work/Apple press", "C:/work/Cellar"], "missing": False}, {"name": "Not added", "added": False, "repos": [], "missing": False},
            {"name": "Attic", "added": True, "repos": [], "missing": False}, {"name": "Lost", "added": True, "repos": [], "missing": True}]
    monkeypatch.setattr(canvases, "listing", lambda: {"canvases": have})
    out = Told()
    assert commands.run("/automatu -canvases", out)
    assert list(out.lines.values())[:3] == [("on", "Attic", "no project is planned on it"), ("off", "Lost", "NoteX no longer has it. no project is planned on it"), ("on", "Orchard", "plans Apple press and Cellar")]
    assert "3 canvases in AutomatU" in out.all() and "Not added" not in out.all()
    up("database")                              # NoteX is stopped: the list is AutomatU's own
    monkeypatch.setattr(canvases, "listing", lambda: pytest.fail("NoteX is stopped, and was asked"))
    monkeypatch.setattr(canvases, "added", lambda: ["Orchard"])
    monkeypatch.setattr(canvases, "_bound_to", lambda c: ["C:/work/Cellar"])
    out = Told()
    assert commands.run("/automatu -canvas", out) and out.lines["canvas Orchard"] == ("on", "Orchard", "plans Cellar") and "1 canvas in" in out.all()
    up()
    out = Told()
    assert not commands.run("/automatu -canvas", out) and "/start database" in out.all()


DESKS = [{"slug": "press", "name": "Press", "main_canvas": "Orchard", "attached": ["Attic", "Cellar"], "sitting": [
              {"agent": "Claude Code", "away": True, "last_seen": "2020-03-02T12:00:00Z"}, {"agent": "Antigravity", "away": True, "last_seen": "2020-03-05T12:00:00Z"}]},
         {"slug": "store", "name": "Store", "main_canvas": "Cellar", "attached": [], "sitting": [{"agent": "Claude Code", "away": False, "last_seen": "2020-03-02T12:00:00Z"}]}]
FLOWS = {"press": {"steps": {"weigh": {"name": "Weigh it"}}, "runs": [{"id": "r-1", "flow": "Juice", "state": "waiting", "waiting": {"question": "is it sweet enough"}}, {"id": "r-2", "flow": "Juice", "state": "done"}],
                   "flows": [{"name": "Juice", "steps": [{"step": "read_main"}, {"step": "agent", "mode": "draft"}, {"step": "stop"}, {"step": "agent", "mode": "write"}, {"step": "weigh"}]}]},
         "store": {"flows": [], "steps": {}, "runs": []}}


def desk_server(req: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"desks": DESKS} if req.url.path == "/knowledge/desks" else FLOWS[req.url.params["desk"]])


def test_each_desk_has_its_canvas_who_sits_there_and_its_flow(up, work_desks, monkeypatch):
    monkeypatch.setattr(knowledge, "_token", lambda: "tok")
    made = knowledge.made
    monkeypatch.setattr(knowledge, "made", lambda: made(httpx.MockTransport(desk_server)))
    out = Told()
    assert commands.run("/automatu -Desk", out)
    assert out.lines["desk press"] == ("off", "Press", "canvas Orchard, and reads Attic and Cellar") and out.lines["desk press who"][2] == "  nobody sits there now, Antigravity was the last, on 5 Mar 2020"
    assert out.lines["desk press flow Juice"][2] == "  flow Juice: reads its canvas → agent drafts → your yes → agent writes → Weigh it"
    assert out.lines["desk press run r-1"] == ("busy", "", "  Juice waits for your yes: is it sweet enough. Answer it on AutomatU's page") and "desk press run r-2" not in out.lines
    assert out.lines["desk store"] == ("on", "Store", "canvas Cellar") and out.lines["desk store who"][2] == "  Claude Code sits there" and out.lines["desk store flows"][2] == "  no flow yet"


def test_desks_that_cannot_be_read_say_why(up, work_desks, monkeypatch):
    def refused(req):
        raise httpx.ConnectError("no")
    monkeypatch.setattr(knowledge, "_token", lambda: "tok")
    made = knowledge.made
    monkeypatch.setattr(knowledge, "made", lambda: made(httpx.MockTransport(refused)))
    out = Told()
    assert not commands.run("/automatu -desk", out) and "/start knowledge" in out.all()


def test_without_work_desks_it_says_so_and_asks_nothing(up, monkeypatch):
    monkeypatch.setattr(groups, "missing", lambda: "install it")
    monkeypatch.setattr(inside, "_window", lambda cmd: pytest.fail("a window was opened"))
    for typed in ("/automatu -desk", "/automatu -agentchat"):
        out = Told()
        assert not commands.run(typed, out) and "not public yet" in out.all() and "install it" not in out.all()


# ------------------------------------------------------------------ the window of its own

def line(author: str, text: str, at: str = "2020-03-02T10:00:00+00:00", kind: str = "Discuss", to: tuple = ()) -> dict:
    return {"author": author, "text": text, "at": at, "kind": kind, "to": list(to)}


def topic(id: str, *lines: dict, open: bool = True, conclusion: str = "") -> dict:
    return {"motive": id, "open": open, "opened_by": lines[0]["author"], "opened_at": lines[0]["at"], "last_at": lines[-1]["at"], "first": lines[0]["text"], "conclusion": conclusion, "lines": list(lines)}


def chats() -> dict:
    return {"up": True, "note": "", "groups": [
        {"group": "Press_Team", "members": [{"name": "Ada"}, {"name": "Bo"}], "motives": [
            topic("M-2", line("Ada", "the press is loud", kind="Raise", to=("Bo",)), line("Bo", "oil it")), topic("M-1", line("Bo", "hello"), open=False, conclusion="only a greeting")]},
        {"group": "Cellar", "members": [{"name": "Cy"}], "motives": [topic("M-1", line("Cy", "it is cold"))]},
        {"group": "Empty", "members": [{"name": "Cy"}], "motives": []}]}


def test_the_chats_open_in_a_window_of_their_own_at_the_group_named(up, monkeypatch):
    opened = []
    monkeypatch.setattr(groups, "overview", chats)
    monkeypatch.setattr(inside, "_window", opened.append)
    assert commands.run("/automatu -agentchat", Told()) and commands.run("/automatu -AgentChat cellar", Told())
    assert opened == [[sys.executable, "-m", "automatu.cli", "agentchat"], [sys.executable, "-m", "automatu.cli", "agentchat", "Cellar"]]
    out = Told()
    assert not commands.run("/automatu -agentchat Barn", out) and "no chat group Barn. There is Press_Team, Cellar and Empty." in out.all() and len(opened) == 2
    monkeypatch.setattr(groups, "overview", lambda: {"up": True, "note": "", "groups": []})
    out = Told()
    assert not commands.run("/automatu -agentchat", out) and "no chat group yet" in out.all() and len(opened) == 2
    up("notex")
    out = Told()
    assert not commands.run("/automatu -agentchat", out) and "/start database" in out.all() and len(opened) == 2


@pytest.mark.skipif(sys.platform != "win32", reason="a window is opened on Windows only")
def test_the_window_is_apart_from_this_one_and_one_that_closes_at_once_is_told(monkeypatch):
    how, stays = [], [True]

    class Program:
        def __init__(self, cmd, creationflags):
            how.append(creationflags)
            if creationflags & subprocess.CREATE_BREAKAWAY_FROM_JOB:
                raise PermissionError

        def wait(self, seconds):
            if stays[0]:
                raise subprocess.TimeoutExpired("x", seconds)
            return 1
    monkeypatch.setattr(subprocess, "Popen", Program)
    inside._window(["x"])
    assert all(h & subprocess.CREATE_NEW_CONSOLE for h in how) and len(how) == 2
    stays[0] = False
    with pytest.raises(RuntimeError, match="closed at once"):
        inside._window(["x"])


def test_elsewhere_it_says_what_to_type(monkeypatch):
    monkeypatch.setattr(inside.sys, "platform", "linux")
    with pytest.raises(RuntimeError, match="automatu agentchat in another terminal"):
        inside._window(["x"])


def test_typed_without_the_terminal(up, monkeypatch, capsys):
    from automatu import cli
    monkeypatch.setattr(canvases, "listing", lambda: {"canvases": [{"name": "Orchard", "added": True, "repos": [], "missing": False}]})
    monkeypatch.setattr("sys.argv", ["automatu", "canvas"])
    cli.main()
    assert "Orchard" in capsys.readouterr().out
    monkeypatch.setattr("sys.argv", ["automatu", "agentchat"])
    with pytest.raises((SystemExit, RuntimeError)) as end:           # the tests have no window to draw in
        sys.exit(cli.main())
    assert "type automatu agentchat in a terminal" in capsys.readouterr().err + str(end.value)


# ------------------------------------------------------------------ what it shows

def shown(steps, size=(120, 32), first="", now=None):
    """Runs a test's steps in the chat window, which reads what the test has in its list."""
    says = [now or chats()]

    async def go():
        app = ChatWindow(first, read=lambda: says[0])
        async with app.run_test(size=size) as pilot:
            await until(pilot, lambda: app.answered or app.problem)
            await steps(app, pilot, says)
    asyncio.run(go())


async def until(pilot, true, what=""):
    for _ in range(150):
        await pilot.pause(0.03)
        if true():
            await pilot.pause(0.05)
            return
    raise AssertionError(f"never: {what}\n{said(pilot.app)}")


def said(app, at="#said") -> str:
    return "\n".join(str(s.render()) for s in app.query(at + " Static")) if at in ("#said", "#topics", "#groups") else str(app.query_one(at).render())


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(chatwindow, "EVERY", 0.05)


def test_it_opens_at_the_open_topic_with_what_was_said_in_it(quick):
    async def steps(app, pilot, says):
        assert (app.group, app.topic) == ("Press_Team", "M-2")
        assert "the press is loud" in said(app) and "oil it" in said(app) and "hello" not in said(app) and "#Raise  to Bo" in said(app) and "2 Mar 2020" in said(app)
        assert "M-2  open, 1 of 2, opened by Ada" in said(app, "#about")
        assert said(app, "#topics").index("■ M-2") < said(app, "#topics").index("□ M-1")
        await pilot.press("down")
        assert "hello" in said(app) and "loud" not in said(app) and "Concluded: only a greeting" in said(app, "#about")
        await pilot.press("right")
        assert app.group == "Cellar" and "it is cold" in said(app)
        await pilot.press("right")
        assert app.group == "Empty" and "Nothing was said in Empty yet. In it: Cy" in said(app, "#about") and said(app) == ""
        await pilot.press("tab")
        assert (app.group, app.topic) == ("Press_Team", "M-2") and "loud" in said(app)
    shown(steps)


def test_a_new_message_comes_by_itself_and_one_elsewhere_is_marked(quick):
    async def steps(app, pilot, says):
        now = chats()
        now["groups"][0]["motives"][0]["lines"].append(line("Ada", "it is quiet now"))
        now["groups"][0]["motives"][1]["lines"].append(line("Bo", "again"))
        now["groups"][1]["motives"].append(topic("M-2", line("Cy", "colder")))
        says[0] = now
        await until(pilot, lambda: "it is quiet now" in said(app), "the new message")
        assert said(app).count("oil it") == 1 and "● 1 new" in said(app, "#topics").split("M-1")[1] and "new" not in said(app, "#topics").split("M-1")[0]
        assert "Cellar ●" in said(app, "#groups") and "Press_Team ●" in said(app, "#groups"), "a mark on each group with something unseen"
        await pilot.press("down")
        assert "again" in said(app) and "new" not in said(app, "#topics") and "Press_Team ●" not in said(app, "#groups")
    shown(steps)


def test_it_stays_at_the_newest_and_does_not_pull_down_who_reads_further_up(quick):
    long = {"up": True, "note": "", "groups": [{"group": "G", "members": [], "motives": [topic("M-1", *(line("Ada", f"word {n}\n" * 4) for n in range(30)))]}]}

    async def steps(app, pilot, says):
        box = app.query_one("#said")
        await until(pilot, lambda: box.max_scroll_y > 0 and box.scroll_offset.y == box.max_scroll_y, "it begins at the newest")
        await pilot.press("home")
        await until(pilot, lambda: box.scroll_offset.y == 0, "the first")
        await pilot.press("pagedown")
        await until(pilot, lambda: box.scroll_offset.y > 0, "a page on")
        at = box.scroll_offset.y

        def one_more(text):
            m = says[0]["groups"][0]["motives"][0]
            says[0] = {**long, "groups": [{**long["groups"][0], "motives": [{**m, "lines": [*m["lines"], line("Bo", text)]}]}]}
        one_more("come down")
        await until(pilot, lambda: "come down" in said(app))
        assert box.scroll_offset.y == at
        await pilot.press("end")
        await until(pilot, lambda: box.scroll_offset.y == box.max_scroll_y, "the newest")
        one_more("one\n" * 9)
        await until(pilot, lambda: said(app).count("one\n") > 5 and box.scroll_offset.y == box.max_scroll_y, "it follows")
    shown(steps, now=long)


def test_of_a_very_long_topic_the_newest_are_shown(quick):
    long = {"up": True, "note": "", "groups": [{"group": "G", "members": [], "motives": [topic("M-1", *(line("Ada", f"<{n}>") for n in range(chatwindow.KEPT + 5)))]}]}

    async def steps(app, pilot, says):
        assert "5 earlier messages" in said(app) and "<4>" not in said(app) and "<5>" in said(app) and f"<{chatwindow.KEPT + 4}>" in said(app)
    shown(steps, now=long)


def test_what_an_agent_wrote_is_only_ever_words(quick):
    bad = "[bold red]x[/] \x1b[2J\x1b]0;mine\x07 \u202eback\u200b [@click=app.exit]go[/]\r\nnext"
    now = {"up": True, "note": "", "groups": [{"group": "G", "members": [], "motives": [topic("M-1", line("Ada", bad))]}]}

    async def steps(app, pilot, says):
        got = said(app)
        assert "[bold red]x[/] [2J]0;mine back [@click=app.exit]go[/]\nnext" in got and not any(c in got + said(app, "#topics") for c in "\x1b\x07\u202e\u200b\r")
    shown(steps, now=now)


def test_when_the_chats_cannot_be_read_it_says_so_keeps_what_it_has_and_goes_on(quick):
    async def steps(app, pilot, says):
        assert "is stopped" in said(app, "#about")
        says[0] = chats()
        await until(pilot, lambda: "loud" in said(app), "they are read")
        says[0] = {"up": False, "note": "the database is away", "groups": []}
        await until(pilot, lambda: "Not read again: the database is away" in said(app, "#hints"), "it says so")
        assert "loud" in said(app)
        says[0] = chats()
        await until(pilot, lambda: "PgUp" in said(app, "#hints"), "all is well again")
        says[0] = None                                      # what it cannot even take for an answer
        await until(pilot, lambda: "Not read again: TypeError" in said(app, "#hints"), "it says so")
        says[0] = chats()
        await until(pilot, lambda: "PgUp" in said(app, "#hints") and "loud" in said(app), "and goes on")
    shown(steps, now={"up": False, "note": "AutomatU's database is stopped", "groups": []})


def test_the_group_named_is_first_and_an_unknown_one_is_told(quick):
    async def cellar(app, pilot, says):
        assert app.group == "Cellar"
    shown(cellar, first="cellar")

    async def barn(app, pilot, says):
        assert app.group == "Press_Team" and "There is no chat group Barn" in said(app, "#hints")
        await pilot.press("right")
        assert "Barn" not in said(app, "#hints")
    shown(barn, first="Barn")


def test_the_mouse_picks_and_a_small_window_has_only_the_chat(quick):
    async def steps(app, pilot, says):
        pick = {(p.what, p.named): p for p in app.query(Pick)}
        await pilot.click(pick[("topic", "M-1")])
        await until(pilot, lambda: "hello" in said(app))
        await pilot.click(pick[("group", "Cellar")])
        await until(pilot, lambda: "it is cold" in said(app))
        assert app.query_one("#topics").display
        await pilot.resize_terminal(70, 20)
        await until(pilot, lambda: not app.query_one("#topics").display, "no list")
        assert "1 of 1" in said(app, "#about") and app.query_one("#said").size.height > 10
    shown(steps)


def test_q_closes_it(quick):
    async def steps(app, pilot, says):
        await pilot.press("q")
        assert app.gone.is_set()
    shown(steps)
