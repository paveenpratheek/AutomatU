"""The agents' chats in a terminal window (t-62040ea57a): the groups along the
top, a group's topics at the left with the open ones first, and what was said in
the one that is picked. It reads and never writes (t-dc5d4f2c3f).

The chats are read again a few seconds after the last answer, and never before
it, so a slow PC is not asked faster than it can say (t-bd6a1d5f89). What an
agent wrote is shown letter for letter: nothing in it can move the cursor, change
a colour or hide a word.
"""
from __future__ import annotations

import sys
import threading
from datetime import datetime

from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Static

from . import inside
from .lettering import ACCENT, INK, SOFT

GROUND, PANEL, LINE, WORDS = "#141518", "#1D1F24", "#33363E", "#C9CBD1"      # the terminal's own
WHO = ("#8FB8DE", "#A9C98A", "#D9A8D0", "#E0C080", "#8ED0C4", "#C4B5F0")      # a colour for each member; ACCENT is the user's
EVERY = 4            # seconds between an answer and the next question
KEPT = 300           # messages of a topic shown, the newest
SLIM = 90            # characters: a window narrower than this has no list of topics


def plain(text: str) -> str:
    """What can be seen of a text, and its lines."""
    return "".join(c for c in text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ") if c == "\n" or c.isprintable())


def when(at: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(str(at).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def day(at: datetime | None) -> str:
    return "" if at is None else f"{at.day} {at:%b}" + (f" {at.year}" if at.year != datetime.now().year else "")


class Pick(Static):
    """Something that a click chooses: a group, or a topic."""

    class Chosen(Message):
        def __init__(self, what: str, name: str):
            super().__init__()
            self.what, self.name = what, name

    def __init__(self, what: str, name: str):
        super().__init__(classes=what)
        self.what, self.named = what, name

    def on_click(self, event: events.Click) -> None:
        self.post_message(self.Chosen(self.what, self.named))


class ChatWindow(App):
    TITLE = "AutomatU agent chats"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [Binding(k, "leave", priority=True) for k in ("ctrl+c", "ctrl+q", "q")] + [
        Binding("left", "group(-1)"), Binding("right", "group(1)"), Binding("tab", "group(1)", priority=True), Binding("shift+tab", "group(-1)", priority=True),
        Binding("up", "topic(-1)"), Binding("down", "topic(1)"),
        Binding("pageup", "page(-1)"), Binding("pagedown", "page(1)"), Binding("home", "edge(0)"), Binding("end", "edge(1)")]
    CSS = f"""
    Screen {{ background: {GROUND}; color: {INK}; }}
    #groups {{ height: 2; padding: 0 2; border-bottom: solid {LINE}; }}
    #name {{ width: auto; margin: 0 3 0 0; }}
    .group {{ width: auto; margin: 0 2 0 0; }}
    #topics {{ width: 38; border-right: solid {LINE}; padding: 1 1 0 2; }}
    .topic {{ height: 2; width: 100%; margin: 0 0 1 0; text-wrap: nowrap; text-overflow: ellipsis; }}
    #right {{ width: 1fr; }}
    #about {{ height: auto; max-height: 3; padding: 0 2; background: {PANEL}; }}
    #said {{ height: 1fr; padding: 1 2 0 2; }}
    #said Static {{ width: 100%; height: auto; margin: 0 0 1 0; }}
    VerticalScroll {{ scrollbar-size-vertical: 1; scrollbar-color: #4B4F59; scrollbar-background: {GROUND};
                      scrollbar-background-hover: {GROUND}; scrollbar-color-hover: #757B88; }}
    #hints {{ height: 1; padding: 0 2; background: {PANEL}; color: #B4B7BF; text-wrap: nowrap; text-overflow: ellipsis; }}
    .slim #topics {{ display: none; }}
    """

    def __init__(self, first: str = "", read=inside.groups_now):
        super().__init__()
        self.read, self.first = read, first
        self.groups: list[dict] = []
        self.group = self.topic = ""
        self.problem = self.note = ""
        self.answered = False                                   # whether the chats have been read once
        self.known: dict[tuple[str, str], int] = {}             # messages of a topic that were seen, or there at the start
        self.drawn: tuple = ()                                  # the group, the topic, and how many of its messages are on the screen
        self.gone = threading.Event()

    def compose(self) -> ComposeResult:
        with Horizontal(id="groups"):
            yield Static(Text.assemble(("Automat", INK), ("U", ACCENT), ("  agent chats", SOFT)), id="name")
        with Horizontal():
            yield VerticalScroll(id="topics", can_focus=False)
            with Vertical(id="right"):
                yield Static(id="about")
                yield VerticalScroll(id="said", can_focus=False)
        yield Static(id="hints")

    def on_mount(self) -> None:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW(self.TITLE)
        self.query_one("#about", Static).update(Text("Reading the chats.", SOFT))
        self.resized()
        threading.Thread(target=self.follow, daemon=True).start()

    def on_unmount(self) -> None:
        self.gone.set()

    def follow(self) -> None:
        while not self.gone.is_set():
            try:
                now = self.read()
                if not self.gone.is_set():
                    self.call_from_thread(self.take, now)
            except Exception as e:                 # whatever it is, it is told and tried again
                if self.gone.is_set() or not self.is_running:
                    return
                self.call_from_thread(self.take, {"up": False, "note": f"{type(e).__name__}: {' '.join(str(e).split())[:200]}", "groups": []})
            self.gone.wait(EVERY)

    # -------------------------------------------------------------- what there is

    def take(self, now: dict) -> None:
        problem = "" if now["up"] else str(now["note"])
        if self.answered and problem == self.problem and (problem or now["groups"] == self.groups):
            return                                 # nothing is new, so nothing is drawn
        self.problem = problem
        if now["up"]:
            self.groups = now["groups"]
            for g in self.groups:
                for m in g["motives"]:
                    if not self.answered:
                        self.known[(g["group"], m["motive"])] = len(m["lines"])
            self.answered = True
            if self.first:
                self.group = next((g["group"] for g in self.groups if g["group"].lower() == self.first.lower()), "")
                self.note, self.first = "" if self.group else f"There is no chat group {plain(self.first)}. ", ""
        self.draw()

    def now(self) -> dict | None:
        """The group that is picked; the first when it is not there."""
        if not self.groups:
            return None
        g = next((g for g in self.groups if g["group"] == self.group), self.groups[0])
        self.group = g["group"]
        return g

    def about(self, g: dict) -> dict | None:
        """The topic that is picked: where nobody picked one, the open one with the newest message, or the newest of all."""
        if not g["motives"]:
            self.topic = ""
            return None
        m = next((m for m in g["motives"] if m["motive"] == self.topic), None)
        if m is None:
            some = [m for m in g["motives"] if m["open"]] or g["motives"]
            m = max(some, key=lambda m: str(m["last_at"] or ""))
            self.topic = m["motive"]
        return m

    def new(self, group: str, m: dict) -> int:
        return len(m["lines"]) - self.known.get((group, m["motive"]), 0)

    # -------------------------------------------------------------- drawing it

    def draw(self) -> None:
        g = self.now()
        if g is None:
            self.query_one("#about", Static).update(Text(self.problem or "There is no chat group yet: make one on AutomatU's page, in Agent Chats.", ACCENT if self.problem else SOFT))
            self.draw_hints()
            return
        m = self.about(g)
        if m:
            self.known[(g["group"], m["motive"])] = len(m["lines"])
        self.draw_groups(g)
        self.draw_topics(g)
        self.draw_chat(g, m)
        self.draw_hints()

    def _picks(self, at: str, what: str, names: list[str]) -> list[Pick]:
        """One widget for each, made anew only when there are others than before."""
        box = self.query_one(at)
        have = [w for w in box.query(Pick) if not w.has_class("old")]
        if [w.named for w in have] != names:
            for w in have:
                w.add_class("old")
                w.remove()
            have = [Pick(what, n) for n in names]
            box.mount(*have)
        return have

    def draw_groups(self, here: dict) -> None:
        for w, g in zip(self._picks("#groups", "group", [g["group"] for g in self.groups]), self.groups):
            on, new = g is here, any(self.new(g["group"], m) > 0 for m in g["motives"])
            t = Text(g["group"], Style(color=INK if on else SOFT, bold=on, underline=on))
            t.append(" ●" if new else "", ACCENT)
            w.update(t)

    def draw_topics(self, g: dict) -> None:
        picks = self._picks("#topics", "topic", [m["motive"] for m in g["motives"]])
        for w, m in zip(picks, g["motives"]):
            on, new = m["motive"] == self.topic, self.new(g["group"], m)
            t = Text()
            t.append("■ " if m["open"] else "□ ", ACCENT if on else INK if m["open"] else SOFT)
            t.append(m["motive"], Style(color=INK if on or m["open"] else SOFT, bold=on))
            t.append(f"  {day(when(m['last_at']))}", SOFT)
            t.append(f"  ● {new} new" if new > 0 else "", ACCENT)
            t.append("\n  " + " ".join(plain(str(m["first"] or "")).split()), WORDS if on else SOFT)
            w.update(t)
            if on and w.is_mounted:
                self.call_after_refresh(w.scroll_visible, animate=False)

    def draw_chat(self, g: dict, m: dict | None) -> None:
        said, about = self.query_one("#said", VerticalScroll), self.query_one("#about", Static)
        if m is None:
            about.update(Text(f"Nothing was said in {g['group']} yet. In it: {', '.join(x['name'] for x in g['members'])}", SOFT))
            said.remove_children()
            self.drawn = ()
            return
        t = Text()
        t.append(m["motive"], Style(color=INK, bold=True))
        at = [x["motive"] for x in g["motives"]].index(m["motive"]) + 1
        t.append(f"  {'open' if m['open'] else 'closed'}, {at} of {len(g['motives'])}, opened by {plain(str(m['opened_by']))} on {day(when(m['opened_at']))}", SOFT)
        if not m["open"] and m["conclusion"]:
            t.append(f"\nConcluded: {' '.join(plain(str(m['conclusion'])).split())}", WORDS)
        about.update(t)
        lines, colour = m["lines"], self.colours(g)
        key, had = (g["group"], m["motive"]), self.drawn[1] if self.drawn else 0
        if not self.drawn or self.drawn[0] != key or had > len(lines):
            said.remove_children()
            had = max(0, len(lines) - KEPT)
            if had:
                said.mount(Static(Text(f"{had} earlier messages are on AutomatU's page.", SOFT)))
            low = True
        else:
            low = said.scroll_offset.y >= said.max_scroll_y - 1       # who reads further up is not pulled down
        for i in range(had, len(lines)):
            said.mount(Static(self.message(lines[i], lines[i - 1] if i else None, colour)))
        if len(lines) > had and low:
            self.call_after_refresh(said.scroll_end, animate=False)       # how long they are is known only once they are laid out
        self.drawn = (key, len(lines))

    def colours(self, g: dict) -> dict[str, str]:
        names = sorted({*(x["name"] for x in g["members"]), *(ln["author"] for m in g["motives"] for ln in m["lines"])} - {"User"})
        return {"User": ACCENT, **{n: WHO[i % len(WHO)] for i, n in enumerate(names)}}

    @staticmethod
    def message(ln: dict, before: dict | None, colour: dict[str, str]) -> Text:
        at, was = when(ln["at"]), when(before["at"]) if before else None
        t = Text()
        if at and (was is None or was.date() != at.date()):
            t.append(f"{day(at)}\n\n", SOFT)
        t.append(plain(ln["author"]), Style(color=colour.get(ln["author"], INK), bold=True))
        t.append(f"  {at:%H:%M}" if at else "", SOFT)
        t.append(f"  #{plain(str(ln['kind']))}", SOFT)
        if ln["to"]:
            t.append("  to ", SOFT)
            for i, who in enumerate(ln["to"]):
                t.append(", " if i else "", SOFT)
                t.append(plain(who), Style(color=colour.get(who, WORDS)))
        t.append("\n" + plain(str(ln["text"])).strip("\n"), WORDS)
        return t

    def draw_hints(self) -> None:
        t = Text(no_wrap=True)
        if self.problem and self.groups:
            t.append(f"Not read again: {self.problem}", ACCENT)
        else:
            t.append(self.note, ACCENT)
            for k, what in (("← →", "group"), ("↑ ↓", "topic"), ("PgUp PgDn", "read on"), ("End", "newest"), ("q", "close")):
                t.append(k, Style(bold=True, color=INK))
                t.append(f" {what}   ")
        self.query_one("#hints", Static).update(t)

    # -------------------------------------------------------------- keys and the mouse

    def on_resize(self) -> None:
        self.call_later(self.resized)              # the new size is known only once this event is through

    def resized(self) -> None:
        self.screen.set_class(self.size.width < SLIM, "slim")

    def on_pick_chosen(self, event: Pick.Chosen) -> None:
        if event.what == "group":
            self.group, self.topic, self.note = event.name, "", ""
        else:
            self.topic = event.name
        self.draw()

    def action_group(self, by: int) -> None:
        if self.now():
            names = [g["group"] for g in self.groups]
            self.group, self.topic, self.note = names[(names.index(self.group) + by) % len(names)], "", ""
            self.draw()

    def action_topic(self, by: int) -> None:
        g = self.now()
        if g and self.about(g):
            names = [m["motive"] for m in g["motives"]]
            self.topic = names[max(0, min(len(names) - 1, names.index(self.topic) + by))]
            self.draw()

    def action_page(self, by: int) -> None:
        said = self.query_one("#said", VerticalScroll)
        said.scroll_relative(y=by * max(1, said.size.height - 2), animate=False)

    def action_edge(self, end: int) -> None:
        said = self.query_one("#said", VerticalScroll)
        said.scroll_end(animate=False) if end else said.scroll_home(animate=False)

    def action_leave(self) -> None:
        self.gone.set()
        self.exit()
