"""AutomatU's terminal and its commands, against made-up servers: none of this
PC's own is looked at, started or stopped."""
from __future__ import annotations

import asyncio
import threading

import pytest

pytest.importorskip("textual")

from textual import events       # noqa: E402

from automatu import setup       # noqa: E402
from automatu import commands, lettering, place, servers, terminal, update, versions       # noqa: E402
from automatu.servers import BY_ID, LETTERS, SERVERS, Seen       # noqa: E402
from automatu.terminal import Name, Options, Prompt, Said, Terminal, Working       # noqa: E402

PORTS = {"database": 5433, "ollama": 11434, "automatu": 7790, "gitx": 7771, "studio": 7075, "notex": 7781, "ragx": 7780, "canvasx": 9075}


class World:
    """The servers as a test has them: which run, which were started elsewhere."""

    def __init__(self, *up: str):
        self.up, self.foreign, self.fails, self.others, self.did = set(up), set(), {}, 0, []

    def look(self) -> dict[str, Seen]:
        by_studio = {"notex", "ragx", "canvasx"} if "studio" in self.up else set()
        return {s.id: Seen(s.id in self.up, 1000, s.id not in self.foreign, s.id in by_studio and s.id not in self.foreign) if s.id in self.up else Seen()
                for s in servers.SERVERS}

    def start(self, id: str) -> None:
        if id in self.fails:
            raise self.fails[id]
        need = BY_ID[id].needs
        assert not need or need in self.up, f"{id} started before {need}"
        self.did.append("+" + id)
        self.up.add(id)
        if id == "studio":
            self.up |= {"canvasx", "notex", "ragx"}

    def stop(self, id: str) -> None:
        self.did.append("-" + id)
        self.up.discard(id)
        if id == "studio":
            self.up.discard("canvasx")


@pytest.fixture
def world(monkeypatch):
    def make(*up: str) -> World:
        w = World(*up)
        for name in ("look", "start", "stop"):
            monkeypatch.setattr(servers, name, getattr(w, name))
        monkeypatch.setattr(servers, "port", {**PORTS, "knowledge": 7796, "resume": 7795}.__getitem__)
        monkeypatch.setattr(servers, "comes_with_studio", lambda id: True)
        monkeypatch.setattr(servers, "others_at_the_database", lambda going=(): w.others)
        monkeypatch.setattr(setup, "missing", lambda: [])
        monkeypatch.setattr(place, "found", lambda id: None)          # nor is anything of this PC's looked for
        monkeypatch.setattr(place, "canvases", lambda studio=None: "D:/Canvases")
        return w
    return make


class Told:
    """An Out that keeps what it was told, and answers as the test says."""

    def __init__(self, yes: bool = True):
        self.yes, self.lines, self.asked, self.typed = yes, {}, [], ""

    def line(self, key, mark="", name="", text="", bar=None):
        self.lines[key] = (mark, name, text)

    def ask(self, question, other=None):
        self.asked.append(question)
        return self.yes

    def moving(self, id, how):
        pass

    def next(self, typed):
        self.typed = typed


ALL = tuple(PORTS)


# ------------------------------------------------------------------ the commands

def test_starting_one_starts_what_it_needs_first(world):
    w, out = world(), Told()
    assert commands.run("/start automatu", out)
    assert w.did == ["+database", "+automatu"] and not out.asked
    assert out.lines["automatu"] == ("on", "automatu", "running on port 7790")
    assert commands.run("start automatu", out) and out.lines["done"][2] == "automatu is already running."


def test_starting_canvasx_studio_says_what_it_brings_along(world):
    w, out = world(), Told()
    assert commands.run("/start ragx", out)
    assert w.did[0] == "+studio" and {"studio", "notex", "ragx", "canvasx"} <= set(out.lines)
    assert all(mark == "on" for mark, _, _ in out.lines.values())


def test_one_that_fails_says_why_and_the_others_go_on(world):
    w, out = world(), Told()
    w.fails = {"database": servers.NotHere("the database has not been made yet"), "ollama": RuntimeError("ollama ended as it started: no memory")}
    assert not commands.run("/start all", out)
    assert out.lines["database"][2] == "cannot start: the database has not been made yet"
    assert out.lines["automatu"] == ("off", "automatu", "waits for database")
    assert out.lines["ollama"][2] == "ollama ended as it started: no memory"
    assert out.lines["studio"][0] == "on", "what does not need them starts all the same"


def test_stopping_one_that_nobody_needs_asks_nothing(world):
    w, out = world(*ALL), Told()
    assert commands.run("/stop ragx", out) and w.did == ["-ragx"] and not out.asked


def test_stopping_one_that_others_need_asks_and_stops_them_first(world):
    w, out = world(*ALL), Told(yes=False)
    assert not commands.run("/stop studio", out)
    assert out.asked == ["notex, ragx and canvasx need studio. Stop all 4?"]
    assert not w.did and out.lines["left"][2] == "Left running."
    out.yes = True
    assert commands.run("/stop studio", out) and w.did == ["-ragx", "-notex", "-studio", "-canvasx"]
    out.asked.clear()
    assert commands.run("/stop database", out) and out.asked == ["automatu needs database. Stop both?"]


def test_work_desks_two_go_with_the_rest_and_by_one_name(work_desks, world):
    w, out = world(), Told()
    assert commands.run("/start workdesks", out) and w.did == ["+database", "+knowledge", "+resume"] and not out.asked
    assert out.lines["knowledge"] == ("on", "knowledge", "running on port 7796")
    assert commands.run("/start workdesks", out) and out.lines["done"][2] == "knowledge and resume are already running."
    assert commands.run("/stop database", out) and out.asked == ["knowledge and resume need database. Stop all 3?"]
    assert w.did[3:] == ["-resume", "-knowledge", "-database"]
    w.did.clear()
    assert commands.run("/start all", out) and w.did[-2:] == ["+knowledge", "+resume"]
    w.did.clear()
    assert commands.run("/stop all", out) and w.did[:2] == ["-resume", "-knowledge"] and w.up == set()


def test_work_desks_two_are_offered_where_it_is_installed(work_desks, world):
    seen = world("database", "knowledge").look()
    offered = {c: [o.name for o in commands.options(f"/{c} ", seen)] for c in ("start", "stop")}
    assert "resume" in offered["start"] and not {"knowledge", "workdesks"} & set(offered["start"])
    assert "knowledge" in offered["stop"] and "workdesks" in [o.name for o in commands.options("/start work", world().look())]


def test_without_work_desks_nothing_of_it_is_named(world):
    w, out = world(), Told()
    assert not commands.run("/start workdesks", out)
    assert out.lines["wrong"][2].startswith("There is no server called workdesks.") and "knowledge" not in out.lines["wrong"][2]
    assert commands.run("/start all", out) and commands.run("/status", out) and not {"knowledge", "resume"} & {*w.up, *out.lines}
    assert not [o for o in commands.options("/start ", world().look()) if o.name in ("knowledge", "resume", "workdesks")]


def test_canvasx_and_the_studio_that_serves_it_stop_together(world):
    w, out = world(*ALL), Told()
    commands.run("/stop canvasx", out)
    assert out.asked == ["CanvasX is served by studio, so they stop together. notex and ragx need studio. Stop all 4?"]
    assert w.up == {"database", "ollama", "automatu", "gitx"}


def test_one_that_something_else_started_is_asked_about(world):
    w, out = world("ollama", "studio", "notex"), Told(yes=False)
    w.foreign = {"ollama", "notex"}
    commands.run("/stop ollama", out)
    assert out.asked == ["ollama was started by something else, not from here. Stop ollama?"] and not w.did
    commands.run("/stop studio", out)
    assert w.did == ["-studio"], "NoteX started elsewhere goes on without the studio, so nothing is asked"
    commands.run("/restart notex", out)
    assert "Restart anyway?" in out.asked[-1] and w.did == ["-studio"]


def test_the_database_says_who_else_is_using_it(world):
    w, out = world("database"), Told(yes=False)
    w.others = 2
    commands.run("/stop database", out)
    assert out.asked == ["2 other programs are using the database. Stop database?"]


def test_stopping_all_asks_once_and_goes_in_order(world):
    w, out = world(*ALL), Told()
    assert commands.run("/stop all", out) and out.asked == ["Stop all 8?"]
    assert w.did == ["-ragx", "-notex", "-studio", "-canvasx", "-gitx", "-automatu", "-ollama", "-database"]
    assert commands.run("/stop", out) and out.lines["done"][2] == "Nothing is running."


def test_restarting_brings_back_what_went_with_it(world):
    w, out = world(*ALL), Told()
    assert commands.run("/restart database", out) and not out.asked
    assert w.did == ["-automatu", "-database", "+database", "+automatu"]


def test_words_that_mean_nothing_are_said_to(world):
    world()
    out = Told()
    assert not commands.run("/stat", out) and out.lines["wrong"][2] == "/stat is not a command. Type / to see them all."
    assert not commands.run("/start rag", out) and out.lines["wrong"][2].startswith("There is no server called rag. They are database,")
    assert not commands.run("/open", out) and out.lines["which"][2] == "Say which one: automatu, studio or canvasx."
    assert not commands.run("/open ragx", out) and out.lines["which"][2] == "ragx has no page of its own."
    assert not commands.run("/open automatu", out) and "/start automatu first" in out.lines["which"][2]


def test_opening_canvasx_starts_canvasx_studio_and_shows_its_setup_until_that_is_done(world, monkeypatch):
    w, opened, new = world(), [], [True]
    monkeypatch.setattr(commands.webbrowser, "open", opened.append)
    monkeypatch.setattr(place, "studio_is_new", lambda: new[0])
    monkeypatch.setattr(servers, "canvases_have_no_folder", lambda: new[0])
    out = Told()
    assert commands.run("/open CanvasX", out) and w.did[:2] == ["+ollama", "+studio"], "its setup looks for Ollama"
    assert opened == ["http://127.0.0.1:7075"] and "choose the folder your canvases are kept in" in out.lines["first"][2] and out.typed == "/start all"
    new[0], w.did[:] = False, []
    assert commands.run("/open canvasx", Told()) and not w.did and opened[1:] == ["http://127.0.0.1:9075"], "from then on CanvasX itself"
    w.up.clear()
    assert commands.run("/open canvasx studio", Told()) and "+ollama" not in w.did and opened[2:] == ["http://127.0.0.1:7075"]
    w.up.clear()
    w.fails["studio"] = RuntimeError("Node.js is too old")
    assert not commands.run("/open canvasx", out) and len(opened) == 3 and out.lines["studio"][2] == "Node.js is too old"
    assert [commands.changes("open", ["canvasx"], w.look()), commands.changes("open", ["automatu"], w.look()), commands.changes("stop", [], w.look())] == [True, False, True]


def test_what_can_be_typed_next_follows_what_runs(world):
    w = world("database", "studio", "canvasx")
    names = lambda typed: [o.name for o in commands.options(typed, w.look())]
    assert names("/")[:3] == ["/start", "/stop", "/restart"] and names("/st") == ["/start", "/stop", "/status"]
    assert names("/start ") == ["all", "ollama", "automatu", "gitx", "notex", "ragx"] and names("/stop ") == ["database", "studio", "canvasx", "all"]
    assert names("/open ") == ["studio", "canvasx"] and names("/start r") == ["ragx"] and names("start") == [] and names("/status ") == []
    assert {c.name for c in commands.COMMANDS if c.run is None} == {"clear", "quit"}


def test_the_way_back_is_offered_only_when_there_is_one(world, monkeypatch):
    seen, was = world().look(), {}
    monkeypatch.setattr(versions, "before", lambda: was)
    assert [o.name for o in commands.options("/update ", seen)] == ["newest"]
    was["version"] = "0.2.0"
    assert [(o.name, o.does) for o in commands.options("/update b", seen)] == [("back", "return to 0.2.0")]


# ------------------------------------------------------------------ the lettering

def test_the_name_is_solid_where_a_server_runs_and_dotted_where_not():
    for size in (lettering.BIG, lettering.SMALL):
        lit = lettering.draw(size, [1] * 7)
        dark = lettering.draw(size, [0] * 7)
        assert len(lit) == size.rows and all(len(r.plain) == size.width for r in lit + dark)
        a, b = size.spans()[-1]
        assert [r.plain[a:b] for r in lit] == [r.plain[a:b] for r in dark], "the U is the user, always lit"
        assert sum(r.plain[:a].count("█") for r in dark) == 0 < sum(r.plain[:a].count("█") for r in lit)
        half = lettering.draw(size, [0.5] * 7)
        assert "█" not in half[1].plain[:a] and "█" in half[-2].plain[:a], "it fills from the bottom"


def test_every_name_fits_under_its_letter():
    for size in (lettering.BIG, lettering.SMALL):
        starts = [a for a, _ in size.spans()]
        for s, a, b in zip(SERVERS, starts, starts[1:]):
            assert len(s.id) < b - a and len("starting") < b - a, s.id


def test_the_size_follows_the_window():
    assert lettering.fitting(130, 40) is lettering.BIG and lettering.fitting(80, 24) is lettering.SMALL
    assert lettering.fitting(130, 24) is lettering.SMALL and lettering.fitting(60, 40) is None and lettering.fitting(130, 12) is None


# ------------------------------------------------------------------ the terminal

def text(app) -> str:
    return "\n".join(str(s.render()) for s in app.query("#said Static"))


async def until(pilot, true, what=""):
    for _ in range(100):
        await pilot.pause(0.03)
        if true():
            return
    raise AssertionError(f"never: {what}\n{text(pilot.app)}")


def shown(size=(130, 40)):
    """Runs a test's own steps in a terminal of this size."""
    def wrap(steps):
        def test(world):
            async def go():
                w = world("database", "ollama", "automatu")
                app = Terminal()
                async with app.run_test(size=size) as pilot:
                    await until(pilot, lambda: app.welcomed, "the servers were never looked at")
                    await steps(app, pilot, w)
            asyncio.run(go())
        test.__name__, test.__doc__ = steps.__name__, steps.__doc__
        return test
    return wrap


def test_the_line_under_the_name_counts_work_desks_two(work_desks, world):
    @shown()
    async def steps(app, pilot, w):
        w.up |= {*ALL, "knowledge"}
        line = lambda: str(app.query_one("#lead").render())          # noqa: E731
        await until(pilot, lambda: "8 of 9 running resume is stopped." in line(), "one of the two is missing")
        app.run_typed("start workdesks")
        await until(pilot, lambda: "9 of 9 running Everything is up." in line(), "all of them run")
    steps(world)


def test_names_that_do_not_fit_under_the_name_are_counted(work_desks, world):
    @shown((80, 24))
    async def steps(app, pilot, w):
        line = lambda: str(app.query_one("#lead").render())          # noqa: E731
        await until(pilot, lambda: line() == "2 of 9 running 7 are stopped, /status tells which.", "there is no room for seven names")
        w.up |= set(ALL)
        await until(pilot, lambda: line() == "7 of 9 running knowledge and resume are stopped.", "there is room for two")
    steps(world)


@shown()
async def test_it_opens_saying_what_runs(app, pilot, w):
    assert "2 servers are running." in text(app) and "gitx, studio, notex, ragx and canvasx are stopped" in text(app)
    assert "2 of 7 running" in str(app.query_one("#lead").render())


@shown()
async def test_the_database_has_no_letter_and_is_seen_in_status(app, pilot, w):
    assert "".join(s.id[0] for s in LETTERS) == "aogsnrc" and len(LETTERS) == len(lettering.WORD) - 1
    assert "database" not in str(app.query_one(Name).render())
    app.run_typed("status")
    await until(pilot, lambda: "running on port 5433, keeps the maps" in " ".join(text(app).split()), "/status tells")
    app.run_typed("stop automatu ollama")
    await until(pilot, lambda: "0 of 7 running" in str(app.query_one("#lead").render()), "both stopped")
    assert w.up == {"database"}


def test_with_only_the_database_running_it_does_not_say_that_nothing_is(world):
    async def go():
        world("database")
        app = Terminal()
        async with app.run_test(size=(130, 40)) as pilot:
            await until(pilot, lambda: app.welcomed)
            assert "Only the database is running." in text(app) and "/start all" in text(app)
    asyncio.run(go())


def test_on_a_pc_where_something_is_missing_it_says_what_and_setup_is_on_the_line(world, monkeypatch):
    done = []
    git = setup.Part("git", 75, lambda: (True, "2.56.1"), None)
    gitx = setup.Part("gitx", 5, lambda: (bool(done), ""), lambda say: (say("fetching", 0.5), done.append(1)))

    async def go():
        world()
        monkeypatch.setattr(setup, "missing", lambda: [(git, True, "2.56.1"), (gitx, False, "")])
        monkeypatch.setattr(setup, "parts", lambda: (git, gitx))
        app = Terminal()
        async with app.run_test(size=(130, 40)) as pilot:
            await until(pilot, lambda: app.query_one(Prompt).value == "/setup", "setup is offered")
            said = " ".join(text(app).split())
            assert "■ git 2.56.1 □ gitx not on this PC" in said and "/start all" not in said, "nothing can start yet"
            await pilot.press("enter")
            await until(pilot, lambda: app.asking is not None, "it asked")
            assert "Install gitx? That downloads about 5 MB." in text(app)
            await pilot.press("y")
            await until(pilot, lambda: app.query_one(Prompt).value == "/start all", "and then the servers")
            assert done and "Everything is here." in text(app)
    asyncio.run(go())


def test_what_is_missing_is_not_said_into_the_middle_of_a_command(world, monkeypatch):
    git = setup.Part("git", 75, lambda: (False, ""), None)

    async def go():
        world()
        app = Terminal()
        async with app.run_test(size=(130, 40)) as pilot:
            await until(pilot, lambda: app.welcomed)
            app.run_typed("status")
            app.first_time([(git, False, "")])
            await pilot.pause()
            assert "not on this PC" not in text(app)
    asyncio.run(go())


@shown()
async def test_a_command_that_breaks_in_an_unknown_way_says_so_and_the_next_one_runs(app, pilot, w):
    w.fails["studio"] = KeyError("surprise")
    app.run_typed("start studio")
    await until(pilot, lambda: "/start studio stopped at something unexpected: KeyError" in " ".join(text(app).split()), "it said what broke")
    await until(pilot, lambda: not app.working, "it is free again")


def test_closing_while_a_command_works_is_asked_for_twice(world, monkeypatch):
    for closing in ("ctrl+c", "ctrl+q", "/quit"):
        asyncio.run(_closed_twice(world, monkeypatch, closing))


async def _closed_twice(world, monkeypatch, closing):
    world("database")
    go_on, begun = threading.Event(), threading.Event()
    monkeypatch.setattr(servers, "start", lambda id: (begun.set(), go_on.wait(20)))

    async def close(app, pilot):
        app.run_typed(closing) if closing == "/quit" else await pilot.press(closing)
        await pilot.pause()
    app = Terminal()
    async with app.run_test(size=(130, 40)) as pilot:
        await until(pilot, lambda: app.welcomed)
        app.run_typed("start ollama")
        await until(pilot, begun.is_set, "it is under way")
        await close(app, pilot)
        assert app.is_running and "/start ollama is still working" in text(app)
        await close(app, pilot)
        assert not app.is_running
        go_on.set()


def slow(monkeypatch, name="status"):
    """A command that says one line, waits for the test, and says another."""
    go_on = threading.Event()

    def run(words, out):
        out.line("a", text="it begins")
        go_on.wait(20)
        out.line("b", text="it is done")
        return True
    monkeypatch.setattr(commands, "BY_NAME", {**commands.BY_NAME, name: commands.Command(name, "", run)})
    return go_on


def test_what_is_typed_while_a_command_works_waits_its_turn(world, monkeypatch):
    go_on = slow(monkeypatch)

    @shown()
    async def steps(app, pilot, w):
        app.run_typed("status")
        await until(pilot, lambda: "it begins" in text(app))
        await pilot.press(*"/start studio", "enter")
        for typed in ("open", "logs"):
            app.run_typed(typed)
        assert app.waiting == ["/start studio", "/open", "/logs"] and "> /start" not in text(app) and not w.did
        await until(pilot, lambda: working(app).endswith(", then /start studio and 2 more"), "they are named beside the light")
        assert "Esc take back /logs" in str(app.query_one("#hints").render())
        await pilot.press("escape", "escape")
        await until(pilot, lambda: working(app).endswith(", then /start studio") and app.waiting == ["/start studio"], "Esc takes back the last ones")
        go_on.set()
        await until(pilot, lambda: "studio" in w.up and not app.under_way, "it ran after the other")
        said = text(app)
        assert said.index("> /status") < said.index("it begins") < said.index("it is done") < said.index("> /start studio") and "> /open" not in said
        assert not working(app) and "take back" not in str(app.query_one("#hints").render())
    try:
        steps(world)
    finally:
        go_on.set()


@shown()
async def test_two_that_change_something_run_one_after_the_other_in_the_order_typed(app, pilot, w):
    for typed in ("start studio", "stop ollama", "clear", "start ollama"):
        app.run_typed(typed)
    await until(pilot, lambda: not app.under_way and not app.waiting, "all are done")
    assert w.did == ["+studio", "+notex", "+ragx", "+canvasx", "-ollama", "+ollama"]
    assert "> /stop ollama" not in text(app) and "> /start ollama" in text(app), "/clear waited its turn too"


@shown()
async def test_a_command_typed_at_a_question_is_a_no_and_runs_after_it(app, pilot, w):
    app.run_typed("stop database")
    await until(pilot, lambda: app.asking is not None, "it asked")
    await pilot.press(*"stop ollama", "enter")
    await until(pilot, lambda: w.did == ["-ollama"] and not app.under_way, "the other ran")
    said = text(app)
    assert said.index("Left running.") < said.index("> /stop ollama")


def test_what_is_typed_during_the_first_look_runs_after_it_even_when_it_fails(world, monkeypatch):
    for fails in (False, True):
        go_on, asked_for = threading.Event(), []

        async def go():
            w = world("database", "ollama")

            def look():
                asked_for.append(1)
                go_on.wait(20)
                if fails:
                    raise RuntimeError("no answer")
                return w.look()
            monkeypatch.setattr(servers, "look", look)
            monkeypatch.setattr(commands, "BY_NAME", {**commands.BY_NAME, "status": commands.Command("status", "", lambda words, out: out.line("a", text="it ran"))})
            app = Terminal()
            async with app.run_test(size=(130, 40)) as pilot:
                app.run_typed("status")
                await pilot.pause(0.05)
                assert app.waiting == ["/status"] and "it ran" not in text(app)
                go_on.set()
                await until(pilot, lambda: "it ran" in text(app), "it ran")
                first = "could not be looked at: no answer" if fails else "ollama is running."
                assert text(app).index(first) < text(app).index("> /status")
                if fails:
                    await until(pilot, lambda: len(asked_for) > 1, "it is tried again")
                    await pilot.pause(0.05)
                    assert text(app).count("no answer") == 1, "and said once"
        try:
            asyncio.run(go())
        finally:
            go_on.set()


def test_closing_with_a_command_that_waits_says_that_it_would_not_run(world, monkeypatch):
    go_on = slow(monkeypatch)

    @shown()
    async def steps(app, pilot, w):
        app.run_typed("status")
        app.run_typed("start studio")
        await pilot.press("ctrl+c")
        await pilot.pause()
        assert app.is_running and "/start studio still waits, and would not run. Close once more" in " ".join(text(app).split())
        await pilot.press("ctrl+c")
        await pilot.pause()
        assert not app.is_running
        go_on.set()
        assert not w.did
    try:
        steps(world)
    finally:
        go_on.set()


def test_what_waits_behind_an_update_is_handed_to_the_version_that_opens(world, monkeypatch):
    go_on, handed = threading.Event(), []
    monkeypatch.setattr(update, "update", lambda words, out: (go_on.wait(20), out.reopen(), True)[-1])
    monkeypatch.setattr(versions, "waited", handed.extend)

    @shown()
    async def steps(app, pilot, w):
        app.run_typed("update newest")
        app.run_typed("start all")
        go_on.set()
        await until(pilot, lambda: app.again and not app.is_running, "it closes")
        assert handed == ["/start all"] and not w.did
    try:
        steps(world)
    finally:
        go_on.set()


def working(app) -> str:
    return str(app.query_one(Working).render()).replace("■", "").strip()


def lit(app) -> list[str]:
    """The colours of the loading animation's squares, as they are now."""
    return [str(s.style) for s in app.query_one(Working).render().spans][:8]


@shown()
async def test_while_a_server_starts_or_stops_a_light_runs_above_the_line(app, pilot, w):
    """The database has no letter that could show it."""
    go_on, start = threading.Event(), servers.start
    servers.start = lambda id: (go_on.wait(20), start(id))
    try:
        assert not working(app)
        room = app.query_one("#said").size.height
        app.run_typed("restart database")
        await until(pilot, lambda: working(app) == "Starting database", "it says what starts")
        assert app.query_one("#said").size.height == room, "what was said does not jump"
        line = app.query_one(Working).region
        assert app.query_one("#said").region.bottom == line.y and line.bottom == app.query_one("#line").region.y
        before = lit(app)
        await until(pilot, lambda: lit(app) != before, "the light moves")
        app.busy["database"] = ("starting", app.busy["database"][1] - 65)
        await until(pilot, lambda: working(app).startswith("Starting database  1 min "), "it says for how long")
    finally:
        go_on.set()
    await until(pilot, lambda: not app.working, "both are up again")
    assert not working(app) and w.did == ["-automatu", "-database", "+database", "+automatu"]


@shown()
async def test_while_a_question_is_open_no_light_runs_for_the_one_that_asks(app, pilot, w):
    go_on, stop = threading.Event(), servers.stop
    servers.stop = lambda id: (go_on.wait(20), stop(id))
    try:
        app.run_typed("stop database")
        await until(pilot, lambda: app.asking is not None, "it asks, for AutomatU needs it")
        app.under_way = ("/stop", 0)                      # as if it had been open for long
        app.draw_working()
        assert not working(app), "it is the user's turn"
        await pilot.press("y")
        await until(pilot, lambda: working(app) == "Stopping automatu", "it works again, and the wait is not counted")
    finally:
        go_on.set()
    await until(pilot, lambda: not app.working, "both stopped")


@shown(size=(60, 14))
async def test_a_command_that_only_looks_has_the_light_too_and_a_small_window_gives_it_room(app, pilot, w):
    from automatu import doctor
    go_on, checks = threading.Event(), doctor.checks

    def slow():
        go_on.wait(20)
        yield "database", True, "answers"
    doctor.checks = slow

    def fits():                       # its words are there a moment before the screen is laid out for them
        return app.query_one(Working).region.height == 1 and app.query_one("#line").region.bottom <= 14
    try:
        assert not app.query_one(Working).display, "in a small window its line is not kept free"
        app.run_typed("doctor")
        await until(pilot, lambda: working(app) == "Working on /doctor", "it says so")
        await until(pilot, fits, "it has its line, and the one to type in is in the window")
        await pilot.press("slash")
        await until(pilot, lambda: app.query_one(Options).region.height > 0, "the commands open over it")
        await until(pilot, fits, "they have too")
        go_on.set()
        await until(pilot, lambda: not app.under_way, "it is done")
        assert not app.query_one(Working).display
    finally:
        go_on.set()
        doctor.checks = checks


@shown()
async def test_what_is_done_at_once_shows_no_light(app, pilot, w):
    app.run_typed("status")
    app.draw_working()
    assert not working(app)
    await until(pilot, lambda: not app.under_way, "it is done")
    assert not working(app)


def test_the_first_look_at_the_servers_has_the_light(world, monkeypatch):
    async def go():
        world("database")
        go_on, look = threading.Event(), servers.look
        monkeypatch.setattr(servers, "look", lambda: (go_on.wait(20), look())[1])
        app = Terminal()
        async with app.run_test(size=(130, 40)) as pilot:
            await until(pilot, lambda: working(app) == "Looking at the servers", "it says so")
            go_on.set()
            await until(pilot, lambda: app.welcomed and not working(app), "it is gone with the answer")
    asyncio.run(go())


@shown()
async def test_a_slash_opens_the_commands_and_keys_choose_and_run_one(app, pilot, w):
    await pilot.press("slash")
    assert app.query_one(Options).display and app.opts[0].name == "/start"
    await pilot.press("s", "t", "a", "r", "t", "tab")
    assert app.query_one(Prompt).value == "/start " and app.opts[0].name == "all"
    await pilot.press("down", "down", "enter")
    await until(pilot, lambda: "studio" in w.up and not app.working, "studio started")
    assert w.did == ["+studio", "+notex", "+ragx", "+canvasx"] and "> /start studio" in text(app)
    assert not app.query_one(Options).display and app.query_one(Prompt).value == ""
    await until(pilot, lambda: "6 of 7 running" in str(app.query_one("#lead").render()), "the count followed")
    await pilot.press("up")
    assert app.query_one(Prompt).value == "start studio", "the last command, and no list over it"


@shown()
async def test_a_command_typed_faster_than_the_list_follows_is_the_one_that_runs(app, pilot, w):
    for ch in "/start studio":
        app.post_message(events.Key({"/": "slash", " ": "space"}.get(ch, ch), ch))
    app.post_message(events.Key("enter", "\r"))
    await until(pilot, lambda: "> /start studio" in text(app) and "studio" in w.up and not app.working, "studio started")


@shown()
async def test_with_keys_alone_a_letter_is_picked_and_its_server_worked(app, pilot, w):
    await pilot.press("right", "right")
    assert LETTERS[app.picked].id == "ollama" and "Restart" in str(app.query_one("#acts").render())
    await pilot.press("x")
    await until(pilot, lambda: "ollama" not in w.up and not app.working, "ollama stopped")
    await until(pilot, lambda: not app.seen["ollama"].running, "the letter followed")
    await pilot.press("enter")
    await until(pilot, lambda: "ollama" in w.up and not app.working, "Enter starts one that is stopped")
    await pilot.press("escape")
    assert app.picked is None


@shown()
async def test_a_question_is_answered_by_a_key_and_no_is_no(app, pilot, w):
    await pilot.press(*"stop database", "enter")
    await until(pilot, lambda: app.asking is not None, "it asked")
    assert "automatu needs database. Stop both?" in text(app)
    await pilot.press("n")
    await until(pilot, lambda: "Left running." in text(app) and not app.working, "left running")
    assert not w.did and app.query_one(Prompt).value == ""
    await pilot.press(*"stop database", "enter")
    await until(pilot, lambda: app.asking is not None, "it asked again")
    await pilot.press("y")
    await until(pilot, lambda: w.did == ["-automatu", "-database"], "both stopped")


def asked(app, ask) -> list:
    """A question put as a command puts it, from a thread of its own; the answer comes into the list."""
    got = []
    threading.Thread(target=lambda: got.append(ask(Said(app))), daemon=True).start()
    return got


@shown()
async def test_a_folder_is_asked_for_with_one_on_the_line_already(app, pilot, w):
    line = app.query_one(Prompt)
    got = asked(app, lambda said: said.folder("Which folder?", "C:/one"))
    await until(pilot, lambda: line.value == "C:/one", "the suggested one is there")
    assert "Which folder?" in text(app) and "use this folder" in str(app.query_one("#hints").render())
    await pilot.press("y", "n", "enter")
    await until(pilot, lambda: got == ["yn"], "typing puts another in its place, and y and n are letters of it")
    assert line.value == "" and app.asking is None
    got = asked(app, lambda said: said.folder("Which folder?", "C:/one"))
    await until(pilot, lambda: line.value == "C:/one")
    await pilot.press("up", "enter")
    await until(pilot, lambda: got == ["C:/one"], "Enter alone takes it, and the last command does not come over it")
    got = asked(app, lambda said: said.folder("Which folder?", "C:/one"))
    await until(pilot, lambda: line.value == "C:/one")
    await pilot.press("escape")
    await until(pilot, lambda: got == [""], "Esc is none")
    assert line.value == ""


def test_windows_own_folder_window_puts_what_was_chosen_on_the_line(world, monkeypatch):
    given = {"C:/one": "D:/From the window", "D:/From the window": ""}
    monkeypatch.setattr(terminal, "WINDOWS", True)
    monkeypatch.setattr(place, "pick", lambda title, start: given[start])

    @shown()
    async def steps(app, pilot, w):
        line = app.query_one(Prompt)
        got = asked(app, lambda said: said.folder("Which folder?", "C:/one"))
        await until(pilot, lambda: line.value == "C:/one")
        await pilot.press("tab")
        await until(pilot, lambda: line.value == "D:/From the window" and not app.window_open)
        assert not got, "it is looked at before it is used"
        await pilot.press("tab")
        await until(pilot, lambda: not app.window_open)
        assert line.value == "D:/From the window", "closed without a choice, it changes nothing"
        await pilot.click(".ask", offset=(4, 0))
        await until(pilot, lambda: got == ["D:/From the window"], "a click on Use this folder")

        def fails(title, start):
            raise RuntimeError("the folder window did not open; type the folder")
        monkeypatch.setattr(place, "pick", fails)
        got = asked(app, lambda said: said.folder("Which folder?", ""))
        await until(pilot, lambda: app.asking is not None)
        await pilot.press("tab")
        await until(pilot, lambda: "did not open; type the folder" in text(app))
        await pilot.press("enter")
        await pilot.pause()
        assert app.asking is not None, "an empty line is no answer"
        await pilot.press("escape")
        await until(pilot, lambda: got == [""])
    steps(world)


@shown()
async def test_a_question_can_have_a_third_answer(app, pilot, w):
    for how in ("h", "click"):
        got = asked(app, lambda said: said.ask("Install gitx?", ("h", "I have GitX")))
        await until(pilot, lambda: app.asking is not None)
        assert "I have GitX" in text(app) and "I have GitX" in str(app.query_one("#hints").render())
        await pilot.pause()
        if how == "h":
            await pilot.press("h")
        else:
            await pilot.click(".ask", offset=(text(app).splitlines()[-1].index("I have") + 4, 0))
        await until(pilot, lambda: got == ["h"], how)
    got = asked(app, lambda said: said.ask("Stop it?"))
    await until(pilot, lambda: app.asking is not None)
    await pilot.press("h", "backspace", "y")
    await until(pilot, lambda: got == [True], "h is no answer where it is not offered")


def test_a_report_has_what_was_on_the_screen_and_is_read_and_sent_by_keys(world, monkeypatch, tmp_path):
    from automatu import doctor, report, settings
    pages, read = [], []
    monkeypatch.setattr(doctor, "checks", lambda: iter([("gitx", False, "it does not answer")]))
    monkeypatch.setattr(settings, "home", lambda: tmp_path)
    monkeypatch.setattr(servers, "log", lambda id: None)
    monkeypatch.setattr(setup, "parts", lambda: [])
    monkeypatch.setattr(report, "_names_here", lambda: {})
    monkeypatch.setattr(report, "key", lambda: report._bytes(report.new_keys()[0]))
    monkeypatch.setattr(report, "_read", read.append)
    monkeypatch.setattr(report.webbrowser, "open", lambda page: pages.append(page) or True)

    @shown()
    async def steps(app, pilot, w):
        app.run_typed("status")
        await until(pilot, lambda: not app.working and "11434" in text(app))
        await pilot.press(*"/doctor report It Froze", "enter")
        await until(pilot, lambda: app.asking is not None, "it asked")
        assert "nobody else can read it" in text(app) and "read it first" in text(app) and not pages
        (kept,) = (tmp_path / "reports").glob("*.txt")
        said = kept.read_text(encoding="utf-8")
        assert "\nIt Froze\n" in said and "11434" in said.split("ON THE SCREEN BEFORE")[1] and said.count("it does not answer") == 1
        await pilot.press("r")
        await until(pilot, lambda: read == [kept] and app.asking is not None, "it is open to read, and it asks again")
        await pilot.press("y")
        await until(pilot, lambda: len(pages) == 1 and "GitHub is open in your browser" in text(app), "the page is open")
    steps(world)


@shown()
async def test_the_mouse_picks_a_letter_runs_a_command_and_answers(app, pilot, w):
    a, _ = app.query_one(Name).spans[0]
    await pilot.click(Name, offset=(a + 4, 5))
    assert LETTERS[app.picked].id == "automatu"
    a, _ = app.query_one(Name).spans[2]
    await pilot.click(Name, offset=(a + 4, 5))
    assert LETTERS[app.picked].id == "gitx" and "Start" in str(app.query_one("#acts").render())
    a, _ = app.query_one(Name).spans[7]
    await pilot.click(Name, offset=(a + 4, 5))
    assert app.picked is None and app.query_one(Prompt).value == "/", "the U is the user: it shows the commands"
    await pilot.pause()
    await pilot.click(Options, offset=(6, 5))
    await until(pilot, lambda: "> /status" in text(app) and "running on port 11434" in text(app), "the sixth command ran")
    await pilot.press(*"stop database", "enter")
    await until(pilot, lambda: app.asking is not None, "it asked")
    await pilot.pause()
    await pilot.click(".ask", offset=(4, 0))
    await until(pilot, lambda: "database" not in w.up, "a click on Yes")


@shown()
async def test_leaving_stops_nothing(app, pilot, w):
    await pilot.press("ctrl+c")
    await pilot.pause()
    assert not app.is_running and not w.did


def test_the_line_stays_in_the_window_at_every_height(world):
    async def go():
        world("database")
        for high in (12, 16, 19, 20, 22, 23, 24, 29, 30, 34):
            app = Terminal()
            async with app.run_test(size=(80, high)) as pilot:
                await until(pilot, lambda: app.welcomed)
                await pilot.press("slash")
                for light in (False, True):
                    if light:
                        app.under_way = ("/doctor", 0)
                        app.draw_working()
                    await pilot.pause(0.05)
                    line = app.query_one("#line").region
                    assert app.query_one(Options).display and line.bottom <= high, f"{high} lines, {light}: the line ends at {line.bottom}"
                    assert not light or app.query_one(Working).region.bottom <= line.y
    asyncio.run(go())


@shown((130, 45))
async def test_a_window_made_smaller_is_drawn_for_the_size_it_has_now(app, pilot, w):
    big = app.query_one(Name).spans
    await pilot.resize_terminal(100, 12)
    await until(pilot, lambda: app.query_one("#line").region.bottom == 12 and not app.query_one(Name).spans, "drawn for 12 lines")
    await pilot.resize_terminal(130, 45)
    await until(pilot, lambda: app.query_one("#hints").region.bottom == 45 and app.query_one(Name).spans == big, "and for 45 again")


@shown((80, 24))
async def test_a_small_window_has_the_small_name_and_every_command_in_reach(app, pilot, w):
    assert app.query_one(Name).spans == lettering.SMALL.spans()
    await pilot.press("slash")
    await pilot.pause()
    options, line = app.query_one(Options).region, app.query_one(Prompt).region
    assert options.height == 7 and options.bottom <= line.y and line.bottom <= 24
    assert f"{len(app.opts) - 7} more below" in str(app.query_one("#hints").render())
    for _ in range(len(app.opts) - 1):
        await pilot.press("down")
    assert app.opts[app.at].name == "/quit" and "/quit" in str(app.query_one(Options).render())
    assert "more below" not in str(app.query_one("#hints").render())


@shown((130, 44))
async def test_a_tall_window_shows_every_command_at_once(app, pilot, w):
    assert app.query_one(Name).spans == lettering.fitting(130, 44).spans()
    await pilot.press("slash")
    await pilot.pause()
    options, said = app.query_one(Options).region, app.query_one("#said").region
    assert options.height == len(app.opts) == len(commands.COMMANDS) and "/quit" in str(app.query_one(Options).render())
    assert options.bottom <= app.query_one(Prompt).region.y and said.height >= 3, "and the last answers stay in sight"


@shown((60, 14))
async def test_in_a_window_too_small_for_letters_the_servers_are_words(app, pilot, w):
    assert "■ automatu" in str(app.query_one(Name).render()) and "database" not in str(app.query_one(Name).render()) and "□ studio" in str(app.query_one(Name).render())
    await pilot.press("right")
    await pilot.press("slash")
    assert app.query_one(Prompt).region.bottom <= 14


def test_after_an_update_it_closes_to_open_as_the_new_version_which_says_so_once(world, monkeypatch):
    async def go():
        world("database", "ollama")
        monkeypatch.setattr(update, "update", lambda words, out: (out.line("end", "on", text="AutomatU 9.9 is in use."), out.reopen(), True)[-1])
        monkeypatch.setattr(versions, "news", lambda: "AutomatU 9.9 is in use. /update back returns to 0.2.0.")
        app = Terminal()
        async with app.run_test(size=(130, 40)) as pilot:
            await until(pilot, lambda: app.welcomed, "the servers were never looked at")
            assert "AutomatU 9.9 is in use. /update back returns to 0.2.0." in text(app)
            app.run_typed("/update newest")
            await until(pilot, lambda: app.again and not app.is_running, "it closes")
    asyncio.run(go())
