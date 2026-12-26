"""/theme: a light or a dark terminal, and chat window. The settings are the test's own."""
from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

pytest.importorskip("textual")

from automatu import colours, commands, place, servers, setup, versions       # noqa: E402
from automatu.chatwindow import ChatWindow       # noqa: E402
from automatu.colours import THEMES       # noqa: E402
from automatu.dressed import Text, variables       # noqa: E402
from automatu.servers import SERVERS, Seen       # noqa: E402
from automatu.terminal import Prompt, Terminal       # noqa: E402

CODE = Path(colours.__file__).parent


@pytest.fixture
def file(tmp_path, monkeypatch) -> Path:
    """The settings file of a PC where three servers run."""
    monkeypatch.setenv("AUTOMATU_SETTINGS", str(tmp_path / "settings.json"))
    monkeypatch.setattr(servers, "look", lambda: {s.id: Seen(s.id in ("database", "ollama", "automatu"), 1, True) for s in SERVERS})
    monkeypatch.setattr(servers, "port", lambda id: 7000)
    monkeypatch.setattr(setup, "missing", lambda: [])
    monkeypatch.setattr(place, "found", lambda id: None)
    monkeypatch.setattr(versions, "news", lambda: "")
    return tmp_path / "settings.json"


class Told:
    def __init__(self):
        self.lines, self.worn = {}, []

    def line(self, key, mark="", name="", text="", bar=None):
        self.lines[key] = (mark, name, text)

    def theme(self, name):
        self.worn.append(name)


def drawn(app) -> list[list[tuple[str, str, str]]]:
    """What is on the screen now: each piece of text with its colour and what it is written on."""
    def of(c):
        return c.get_truecolor().hex.upper() if c else ""
    return [[(s.text, of(s.style.color), of(s.style.bgcolor)) for s in strip if s.style] for strip in app.screen._compositor.render_strips()]


def has(app, text: str, colour: str, theme: str, on: str = "ground") -> bool:
    return any(text in t and c == THEMES[theme][colour] and b == THEMES[theme][on] for row in drawn(app) for t, c, b in row)


async def until(pilot, true, what=""):
    for _ in range(150):
        await pilot.pause(0.03)
        if true():
            return
    raise AssertionError(f"never: {what}")


# ------------------------------------------------------------------ the two sets

def contrast(a: str, b: str) -> float:
    """How far apart two colours are for the eye, from 1 to 21, as the WCAG counts it."""
    def light(h: str) -> float:
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


@pytest.mark.parametrize("theme", THEMES)
def test_every_text_can_be_read_on_what_it_is_written_on(theme):
    c = THEMES[theme]
    pairs = [*((t, on) for on in ("ground", "panel") for t in ("ink", "words", "quiet", "soft", "accent")),
             *((f"who-{n + 1}", "ground") for n in range(len(colours.WHO))), ("ink", "line"), ("accent", "line"), ("ground", "accent")]
    assert not [(t, on, round(contrast(c[t], c[on]), 1)) for t, on in pairs if contrast(c[t], c[on]) < 4.5]
    assert contrast(c["dots"], c["ground"]) >= 3, "a stopped letter is large, and can be seen"
    assert set(c) == set(THEMES["dark"]) and all(re.fullmatch("#[0-9A-F]{6}", v) for v in c.values())


def test_no_colour_is_written_outside_the_two_sets():
    for name in ("terminal", "chatwindow", "lettering", "dressed"):
        assert not re.search(r"#[0-9A-Fa-f]{6}\b", (CODE / f"{name}.py").read_text(encoding="utf-8")), name
    said = {colours.GROUND, colours.PANEL, colours.LINE, colours.INK, colours.WORDS, colours.QUIET, colours.SOFT, colours.DOTS, colours.ACCENT, colours.BAR, colours.BAR_OVER, *colours.WHO, *colours.LIGHT}
    assert {s.removeprefix("$") for s in said} == set(variables("dark")) == set(variables("light")), "every name has a colour, and every colour is used"


def test_text_keeps_the_names_of_its_colours_when_it_is_put_together():
    t = Text("\n", "$au-soft").join([Text("one", "bold $au-ink"), Text("two").append("!", "$au-accent")])
    got = t.visualize()
    assert got.plain == "one\ntwo!" and {"bold $au-ink", "$au-accent"} <= {s.style for s in got.spans}


@pytest.mark.skipif(sys.platform != "win32", reason="only a window of Windows has to be asked in time")
def test_a_window_that_can_show_every_colour_is_drawn_in_every_colour(tmp_path):
    """Each in a window of its own that is not seen, as cmd or PowerShell opens one: its colour codes are off at first."""
    made = {"Terminal()": "terminal", "ChatWindow(read=dict)": "chatwindow"}
    runs = [subprocess.Popen([sys.executable, "-c", f"import pathlib, automatu.{of} as m; pathlib.Path('{of}.txt').write_text(str(m.{app}.console.color_system))"],
                             cwd=tmp_path, creationflags=subprocess.CREATE_NO_WINDOW) for app, of in made.items()]
    assert [r.wait(60) for r in runs] == [0, 0]
    assert {(tmp_path / f"{of}.txt").read_text() for of in made.values()} == {"truecolor"}


# ------------------------------------------------------------------ the command

def test_it_lists_both_and_marks_the_one_in_use(file):
    out = Told()
    assert commands.run("/theme", out) and out.lines["dark"][0] == "on" and "in use" in out.lines["dark"][2] and out.lines["light"][0] == "off" and "/theme light" in out.lines["light"][2]
    assert not file.exists() and not out.worn
    seen = servers.look()
    assert [(o.fill, "in use" in o.does) for o in commands.options("/theme ", seen)] == [("/theme dark", True), ("/theme light", False)]
    assert [o.fill for o in commands.options("/theme L", seen)] == ["/theme light"] and commands.options("/the", seen)[0].more


def test_the_choice_is_kept_beside_the_other_settings(file):
    file.write_text('{"ragx_model": "mine"}', encoding="utf-8")
    out = Told()
    assert commands.run("/theme LIGHT", out) and out.worn == ["light"] and "light from now on" in out.lines["done"][2]
    assert json.loads(file.read_text(encoding="utf-8")) == {"ragx_model": "mine", "theme": "light"} and colours.chosen() == "light"
    out = Told()
    assert commands.run("/theme light", out) and "light already" in out.lines["done"][2]
    for wrong in ("/theme blue", "/theme light dark"):
        out = Told()
        assert not commands.run(wrong, out) and "There is dark and light." in out.lines["wrong"][2] and not out.worn
    assert colours.chosen() == "light"


def test_settings_that_cannot_be_used_leave_it_dark(file):
    for bad in ('{"theme": "blue"}', '{"theme": 4}', "{"):
        file.write_text(bad, encoding="utf-8")
        assert colours.chosen() == "dark", bad


def test_choosing_waits_for_a_command_that_may_write_the_settings_and_looking_does_not(file):
    seen = servers.look()
    assert commands.changes("theme", ["light"], seen) and not commands.changes("theme", [], seen)


def test_typed_without_the_terminal(file, monkeypatch, capsys):
    from automatu import cli
    monkeypatch.setattr("sys.argv", ["automatu", "theme", "light"])
    cli.main()
    assert "The terminal is light from now on." in capsys.readouterr().out and colours.chosen() == "light"


# ------------------------------------------------------------------ on the screen

def test_the_terminal_changes_at_once_with_what_is_on_it_and_opens_so_again(file):
    async def go():
        app = Terminal()
        async with app.run_test(size=(130, 40)) as pilot:
            await until(pilot, lambda: app.welcomed and has(app, "2 servers are running.", "words", "dark"), "it opens dark")
            assert has(app, "█", "ink", "dark") and has(app, "█", "accent", "dark")
            await pilot.press(*"/theme light", "enter")
            await until(pilot, lambda: has(app, "2 servers are running.", "words", "light") and has(app, "The terminal is light from now on.", "words", "light"), "what was said before is light too")
            assert has(app, "█", "ink", "light") and has(app, "█", "accent", "light") and has(app, " commands", "quiet", "light", "panel")
            left = {c for row in drawn(app) for _, *two in row for c in two} & (set(THEMES["dark"].values()) - set(THEMES["light"].values()))
            assert not left, "nothing dark is left"
            await pilot.press("slash")
            await until(pilot, lambda: has(app, "/start", "ground", "light", "accent") and has(app, "/stop", "ink", "light", "panel"), "the list")
        again = Terminal()
        async with again.run_test(size=(60, 14)) as pilot:
            await until(pilot, lambda: again.welcomed and has(again, "automatu", "ink", "light"), "it opens light")
            again.query_one(Prompt).value = ""
            again.run_typed("/theme dark")
            await until(pilot, lambda: has(again, "automatu", "ink", "dark"), "and goes back")
    asyncio.run(go())


def test_the_loading_light_runs_in_the_colours_of_the_theme(file, monkeypatch):
    go_on = threading.Event()
    monkeypatch.setattr(commands, "BY_NAME", {**commands.BY_NAME, "status": commands.Command("status", "", lambda words, out: go_on.wait(20))})

    async def go():
        commands.settings.save(theme="light")
        app = Terminal()
        async with app.run_test(size=(130, 40)) as pilot:
            await until(pilot, lambda: app.welcomed)
            app.run_typed("/status")
            head = variables("light")["au-trail-0"].upper()
            await until(pilot, lambda: any("■" in t and c == head == THEMES["light"]["accent"] for row in drawn(app) for t, c, _ in row), "its head is the accent")
            go_on.set()
    try:
        asyncio.run(go())
    finally:
        go_on.set()


def test_the_chat_window_opens_in_the_theme_that_was_chosen(file):
    said = [{"author": a, "text": "hello", "at": "2020-03-02T10:00:00+00:00", "kind": "Discuss", "to": []} for a in ("Ada", "User")]
    now = {"up": True, "note": "", "groups": [{"group": "G", "members": [{"name": "Ada"}], "motives": [
        {"motive": "M-1", "open": True, "opened_by": "Ada", "opened_at": said[0]["at"], "last_at": said[0]["at"], "first": "hello", "conclusion": "", "lines": said}]}]}

    async def go(theme):
        app = ChatWindow(read=lambda: now)
        async with app.run_test(size=(120, 30)) as pilot:
            await until(pilot, lambda: has(app, "hello", "words", theme), theme)
            assert has(app, "Ada", "who-1", theme) and has(app, "User", "accent", theme) and has(app, "M-1", "ink", theme, "panel")
    asyncio.run(go("dark"))
    commands.settings.save(theme="light")
    asyncio.run(go("light"))
