"""AutomatU's terminal (t-5699bcc7de), as the user chose it from its design: the
name drawn large with a server in each letter (lettering.py, t-f44fa343ef), what
the commands said under it, and a line to type them in (commands.py). Worked by
typing, by keys alone or by the mouse; built with Textual (t-405c2ceb68).

The servers are looked at every two seconds, whoever starts or stops them.
"""
from __future__ import annotations

import sys
import threading
import time

from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.message import Message
from textual.widgets import Input, Static

from . import commands, lettering, place, servers, setup, versions
from .colours import ACCENT, BAR_OVER, GROUND, INK, LIGHT, LINE, PANEL, QUIET, SOFT, WORDS
from .colours import BAR as SCROLL
from .dressed import Dressed, Text
from .servers import LETTERS, SERVERS, Seen

MARKS = {"on": ("■", INK), "off": ("□", SOFT), "busy": ("■", ACCENT), "": (" ", SOFT)}
SHOWN = 7            # options shown at once: more where a tall window has room, fewer in a low one
KEPT = 400           # lines kept above the prompt
BAR = 24             # characters of a bar
SQUARES = len(lettering.WORD)      # of the loading animation: one for each letter of the name
TIGHT = 30           # lines of a window that has none to spare
BLINK = 0.25         # seconds: what is done sooner needs no animation
WINDOWS = sys.platform == "win32"      # which has a window to choose a folder in


class Name(Static):
    """The large name, each letter with its server's name and port under it."""

    class Picked(Message):
        def __init__(self, at: int):
            super().__init__()
            self.at = at

    spans: list[tuple[int, int]] = []      # where each letter is; none when there is no room for them

    def compose_name(self, width: int, height: int, seen: dict[str, Seen], levels: list[float], under: list[str], picked: int | None) -> None:
        size = lettering.fitting(width, height)
        ids = [s.id for s in LETTERS]
        if size is None:            # no room for letters: the servers in a line of words
            t = Text()
            t.append("Automat", INK)
            t.append("U", ACCENT)
            at = 8
            for i, id in enumerate(ids):
                on = seen[id].running
                at += len(id) + 4
                new = at > width - 4      # a mark is never parted from its name
                t.append("\n" if new else "  ")
                at = len(id) + 2 if new else at
                t.append(MARKS["on" if on else "off"][0], MARKS["on" if on else "off"][1])
                t.append(" " + id, ("underline " if picked == i else "") + (INK if on else SOFT))
            self.spans = []
            self.update(t)
            return
        self.spans = size.spans()
        rows = lettering.draw(size, levels)
        line, label, state = Text(), Text(), Text()
        for i, (a, b) in enumerate(self.spans):
            end = self.spans[i + 1][0] if i + 1 < len(self.spans) else b
            you = i == len(ids)
            line.append(("━" * (b - a) if picked == i else " " * (b - a)).ljust(end - a), ACCENT)
            on = you or seen[ids[i]].running
            label.append(("you" if you else ids[i]).ljust(end - a), INK if on else SOFT)
            state.append(("type /" if you else under[i]).ljust(end - a), SOFT)
        self.update(Text("\n").join([*rows, line, label, state]))

    def on_click(self, event: events.Click) -> None:
        x = event.x - self.styles.padding.left
        for i, (a, b) in enumerate(self.spans):
            if a <= x <= (self.spans[i + 1][0] - 1 if i + 1 < len(self.spans) else b):
                self.post_message(self.Picked(i))
                return


class Options(Static):
    """What the line can go on to, shown while it begins with a slash."""

    class Chosen(Message):
        def __init__(self, at: int):
            super().__init__()
            self.at = at

    class Over(Chosen):
        pass

    first = below = 0

    def show(self, options: list[commands.Option], at: int, width: int, height: int, taken: int = 0) -> None:
        self.display = bool(options)
        rows = max(3, min(max(SHOWN, height - 27), height - 9) - taken)     # 27: the largest name, the line, and a few of the last answers
        self.first = max(0, min(at - rows + 2, len(options) - rows))
        shown = options[self.first:self.first + rows]
        self.below = len(options) - self.first - len(shown)
        t = Text(no_wrap=True)
        for n, o in enumerate(shown):
            here = self.first + n == at
            name, does = f"bold {GROUND if here else INK}", GROUND if here else QUIET
            row = Text(no_wrap=True, style=f"on {ACCENT if here else PANEL}")
            row.append(f" {o.name:<14}", name)
            row.append(o.does[:max(0, width - 18)].ljust(max(0, width - 16)), does)
            t.append_text(row)
            if n < len(shown) - 1:
                t.append("\n")
        self.update(t)

    def on_click(self, event: events.Click) -> None:
        self.post_message(self.Chosen(self.first + event.y))

    def on_mouse_move(self, event: events.MouseMove) -> None:
        self.post_message(self.Over(self.first + event.y))


class Prompt(Input):
    """The line commands are typed in. What its keys mean depends on what is
    typed, so the terminal is asked about each first."""

    async def _on_key(self, event: events.Key) -> None:
        if self.app.key(event.key, event.character):      # type: ignore[attr-defined]
            event.stop()
            event.prevent_default()
            return
        await super()._on_key(event)


class Working(Static):
    """The loading animation above the line, with what is under way and since when
    (t-21372b460e). Its line is kept while nothing is, so what was said does not
    jump; only a window with no line to spare has it just while something is."""

    step = 0

    def show(self, what: str, seconds: float, then: str, moves: bool) -> None:
        self.step = (self.step + 1) % (SQUARES + len(LIGHT))
        t = Text(no_wrap=True)
        for n in range(SQUARES):
            behind = self.step - n
            t.append("■", ACCENT if not moves else LIGHT[behind] if 0 <= behind < len(LIGHT) else LINE)
        t.append(f"  {what}", WORDS)
        if seconds >= 1:
            t.append("  " + (f"{int(seconds // 60)} min " if seconds >= 60 else "") + f"{int(seconds % 60)} s", SOFT)
        if then:
            t.append(f", then {then}", SOFT)
        self.update(t)
        self.set_class(True, "on")

    def rest(self) -> None:
        if self.has_class("on"):
            self.step = 0
            self.update("")
            self.set_class(False, "on")


class Said:
    """One command in the terminal, writing what it does under it: called from
    the command's own thread, it hands everything to the screen's."""

    def __init__(self, terminal: Terminal):
        self.terminal = terminal
        self.lines: dict[str, Static] = {}
        self.answered = threading.Event()
        self.yes: bool | str = False
        self.questions = 0
        self.other: tuple[str, str] | None = None      # the third answer to the question that is open
        self.start: str | None = None                  # the folder suggested, when it is a folder that is asked for

    def _to_screen(self, do, *args) -> None:
        if self.terminal.is_running:
            self.terminal.call_from_thread(do, *args)

    def line(self, key: str, mark: str = "", name: str = "", text: str = "", bar: float | None = None) -> None:
        self._to_screen(self._line, key, mark, name, text, bar)

    def next(self, typed: str) -> None:
        self._to_screen(self.terminal.offer, typed)

    def _line(self, key: str, mark: str, name: str, text: str, bar: float | None = None) -> None:
        t = Text()
        t.append(MARKS[mark][0] + " ", MARKS[mark][1])
        if name:
            t.append(f"{name + ' ':<{commands.WIDE}}", INK)
        if bar is not None:
            full = round(BAR * min(1.0, max(0.0, bar)))
            t.append("━" * full, ACCENT)
            t.append("━" * (BAR - full) + "  ", LINE)
            text += f" {bar:.0%}"
        t.append(text, WORDS)
        if key in self.lines:
            self.lines[key].update(t)
        else:
            self.lines[key] = self.terminal.write(t)

    def ask(self, question: str, other: tuple[str, str] | None = None) -> bool | str:
        self.other, self.start = other, None
        return self._answer(question)

    def folder(self, question: str, start: str) -> str:
        self.other, self.start = None, start
        return str(self._answer(question) or "")

    def _answer(self, question: str) -> bool | str:
        self.answered.clear()
        self.questions += 1
        self._to_screen(self.terminal.question, self, question)
        while not self.answered.wait(0.2):
            if not self.terminal.is_running:       # closed with the question open: nothing is stopped
                return False
        return self.yes

    def moving(self, id: str, how: str) -> None:
        self._to_screen(self.terminal.moves, id, how)

    def reopen(self) -> None:
        self.terminal.again = True

    def theme(self, name: str) -> None:
        self._to_screen(self.terminal.wear, name)

    def screen(self) -> list[str]:
        return self.terminal.call_from_thread(self._screen) if self.terminal.is_running else []

    def _screen(self) -> list[str]:
        mine = set(self.lines.values())
        return [ln for s in self.terminal.query_one("#said", VerticalScroll).children if s not in mine for ln in str(s.render()).split("\n") if ln.strip()]


class Terminal(Dressed, App):
    TITLE = "AutomatU"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [Binding("ctrl+q", "close", priority=True), Binding("ctrl+c", "leave", priority=True)]
    CSS = f"""
    Screen {{ background: {GROUND}; color: {INK}; layers: page; }}
    #name {{ padding: 1 0 0 2; height: auto; width: 100%; }}
    #strip {{ height: auto; padding: 1 2; }}
    #lead {{ width: 1fr; height: 1; text-wrap: nowrap; text-overflow: ellipsis; }}
    #acts {{ width: auto; height: 1; link-color: {INK}; link-background: {LINE}; link-style: none;
             link-color-hover: {GROUND}; link-background-hover: {ACCENT}; link-style-hover: none; }}
    #said {{ height: 1fr; padding: 0 2; border-top: solid {LINE}; scrollbar-size-vertical: 1; scrollbar-color: {SCROLL};
             scrollbar-background: {GROUND}; scrollbar-background-hover: {GROUND}; scrollbar-color-hover: {BAR_OVER}; }}
    #said Static {{ height: auto; width: 100%; }}
    .command {{ color: {SOFT}; margin: 1 0 0 0; }}
    .first {{ margin: 0; }}
    .ask {{ link-color: {INK}; link-background: {LINE}; link-style: none; link-color-hover: {GROUND};
            link-background-hover: {ACCENT}; link-style-hover: none; padding: 0 0 0 2; }}
    #working {{ height: 1; padding: 0 2; text-wrap: nowrap; text-overflow: ellipsis; }}
    #options {{ height: auto; padding: 0 2; background: {PANEL}; display: none; }}
    #line {{ height: 2; border-top: solid {ACCENT}; padding: 0 2; }}
    #arrow {{ width: 2; color: {ACCENT}; text-style: bold; }}
    Prompt {{ width: 1fr; height: 1; border: none; padding: 0; background: {GROUND}; color: {INK}; }}
    Prompt:focus {{ border: none; background: {GROUND}; background-tint: {GROUND} 0%; }}
    Prompt > .input--placeholder, Prompt > .input--suggestion {{ color: {SOFT}; }}
    Prompt > .input--cursor {{ background: {ACCENT}; color: {GROUND}; text-style: none; }}
    #hints {{ height: 1; padding: 0 2; background: {PANEL}; color: {QUIET}; }}
    .low #name {{ padding: 0 0 0 2; }}
    .low #strip {{ padding: 0 2; }}
    .low #hints {{ display: none; }}
    .tight #working {{ display: none; }}
    .tight #working.on {{ display: block; }}
    """

    def __init__(self):
        super().__init__()
        self.dress()
        self.seen: dict[str, Seen] = {s.id: Seen() for s in SERVERS}
        self.busy: dict[str, tuple[str, float]] = {}       # server -> what it is doing, since when
        self.picked: int | None = None
        self.at = 0                                        # the option chosen
        self.opts: list[commands.Option] = []
        self.opts_for = ""                                 # what was typed when they were listed
        self.past: list[str] = []
        self.back = 0                                      # how far into the past the line is
        self.asking: Said | None = None
        self.asked: Static | None = None
        self.under_way: tuple[str, float] | None = None    # the command at work, or the first look, and since when
        self.working = ""                                  # what was typed, when that command changes something
        self.waiting: list[str] = []                       # what was typed since, for when it is done
        self.first = True                                  # the first look is not over
        self.warned = False                                # and that closing now stops it was said
        self.hint: Static | None = None                    # the welcome's word on what to type
        self.welcomed = False
        self.up = False                                    # its parts are in place
        self.again = False                                 # closing, to open as another version
        self.window_open = False                           # Windows' folder window
        self._looking = self._look_again = False

    def compose(self) -> ComposeResult:
        yield Name(id="name")
        with Horizontal(id="strip"):
            yield Static(id="lead")
            yield Static(id="acts")
        yield VerticalScroll(id="said", can_focus=False)
        yield Working(id="working")
        yield Options(id="options")
        with Horizontal(id="line"):
            yield Static(">", id="arrow")
            yield Prompt(placeholder="Type / for commands, or click a letter", select_on_focus=False, id="prompt")
        yield Static(id="hints")

    def on_mount(self) -> None:
        self.prompt, self.light = self.query_one(Prompt), self.query_one(Working)      # kept: a command may end while the window closes
        self.up = True
        self.prompt.focus()
        self.under_way = ("Looking at the servers", time.monotonic())
        self.draw()
        self.look_now()
        self.set_interval(2, self.look_now)
        self.set_interval(0.12, self.fill)

    # -------------------------------------------------------------- the servers

    def look_now(self) -> None:
        """Asked on a thread of its own: it takes a tenth of a second, which typing would feel."""
        self._look_again = self._looking         # one under way may have passed what just changed
        if not self._looking:
            self._looking = True
            threading.Thread(target=self._look, daemon=True, name="look").start()

    def _look(self) -> None:
        try:
            seen = servers.look()
            if self.is_running:
                self.call_from_thread(self.saw, seen)
        except Exception as e:           # one look that failed is not the last: said once, tried again
            if self.is_running and self.first:
                self.call_from_thread(self.write, Text(f"□ the servers could not be looked at: {e}", WORDS))
                self.call_from_thread(self.first_over)
        finally:
            self._looking = False
            if self._look_again and self.is_running:
                self.call_from_thread(self.look_now)

    def saw(self, seen: dict[str, Seen]) -> None:
        changed, self.seen = seen != self.seen, seen
        if not self.welcomed:
            self.welcomed = True
            if self.first or not self.under_way:          # not into the middle of a command
                self.welcome()
            threading.Thread(target=self._first, daemon=True, name="first").start()
            self.first_over()
        elif not changed:
            return
        self.choices()
        self.draw()

    def first_over(self) -> None:
        """Seen or not: what was typed meanwhile can run, /doctor above all."""
        if self.first:
            self.first, self.under_way = False, None
            self.next_one()

    def welcome(self) -> None:
        self.write(Text("> automatu"), "command first")
        on, off = self._split()
        t = Text("■ ", INK) if on else Text("□ ", SOFT)
        t.append({0: "Only the database is running." if self.seen["database"].running else "Nothing is running.", 1: f"{on[0]} is running." if on else ""}.get(len(on), f"{len(on)} servers are running."), WORDS)
        if self.query_one(Name).spans:
            t.append(" Each letter above is one server; the U is you.", WORDS)
        self.write(t)
        if new := versions.news():
            self.write(Text("■ ", INK).append(new, WORDS))
        if off:
            one = off[0] if on else "all"
            t = Text("□ ", SOFT)
            t.append(f"{commands.names(off)} {'is' if len(off) == 1 else 'are'} stopped. Try /start {one}, or click a letter." if on
                     else "Type /start all to light the name.", WORDS)
            self.hint = self.write(t)

    def _first(self) -> None:
        """On a PC where something is missing: what is here and what is not, and /setup on the line."""
        try:
            parts = setup.missing()
        except commands.FAILS:                  # /setup itself will say it
            return
        if self.is_running and not all(here for _, here, _ in parts):
            self.call_from_thread(self.first_time, parts)

    def first_time(self, parts: list) -> None:
        if self.past:                           # something was typed while it looked, and what that says is not cut in two
            return
        if self.hint is not None and "/start all" in str(self.hint.render()):
            self.hint.remove()                  # nothing can start yet
        said = Said(self)
        for p, here, what in parts:
            said._line(p.id, "on" if here else "off", p.id, what or ("here" if here else "not on this PC"))
        said._line("end", "", "", "Type /setup to install what is missing.")
        self.offer("/setup")

    def _split(self) -> tuple[list[str], list[str]]:
        """What runs and what does not: the letters, and Work Desks' two, which
        have none. The database is not counted, as it runs for the others alone."""
        shown = [*(s.id for s in LETTERS), *(s.id for s in SERVERS if s.id in servers.DESKS)]
        return [i for i in shown if self.seen[i].running], [i for i in shown if not self.seen[i].running]

    def moves(self, id: str, how: str) -> None:
        if how:
            self.busy[id] = (how, time.monotonic())
        else:
            self.busy.pop(id, None)
            self.look_now()
        self.draw()

    def fill(self) -> None:
        if self.busy:
            self.draw_name()
        self.draw_working()

    def level(self, id: str) -> float:
        """How far a letter is lit: a start fills it as fast as that server
        usually starts, and leaves the last of it for when it answers."""
        if id not in self.busy:
            return 1.0 if self.seen[id].running else 0.0
        how, since = self.busy[id]
        done = min(0.9, (time.monotonic() - since) / servers.BY_ID[id].usual * 0.9)
        return done if how == "starting" else 1 - done

    # -------------------------------------------------------------- drawing

    def draw(self) -> None:
        if not self.up:
            return
        self.draw_name()
        self.draw_strip()
        self.draw_hints()

    def draw_name(self) -> None:
        under = [self.busy[s.id][0] if s.id in self.busy else str(servers_port(s.id)) if self.seen[s.id].running else "stopped" for s in LETTERS]
        self.query_one(Name).compose_name(self.size.width, self.size.height, self.seen, [self.level(s.id) for s in LETTERS], under, self.picked)

    def draw_working(self) -> None:
        """While a question is open the command waits, and the user is who it waits for."""
        now, before = time.monotonic(), self.light.has_class("on")
        what, since = self.under_way or ("", now)
        if self.asking or now - since < BLINK:
            self.light.rest()
        else:
            if self.busy:
                ids = [i for i in commands.IDS if i in self.busy]
                what, since = f"{self.busy[ids[0]][0].capitalize()} {commands.names(ids)}", min(self.busy[i][1] for i in ids)
            elif what.startswith("/"):
                what = f"Working on {what}"
            then = self.waiting[0] + (f" and {len(self.waiting) - 1} more" if len(self.waiting) > 1 else "") if self.waiting else ""
            self.light.show(what, now - since, then, self.animation_level != "none")
        if self.tight and self.opts and before != self.light.has_class("on"):
            self.choices()                   # the list gives up a row, or has it back

    def draw_strip(self) -> None:
        lead, acts = self.query_one("#lead", Static), self.query_one("#acts", Static)
        t = Text()
        if self.picked is None:
            on, off = self._split()
            t.append(f"{len(on)} of {len(on) + len(off)} running", f"bold {INK}")
            which = f" {commands.names(off)} {'is' if len(off) == 1 else 'are'} stopped."
            if len(off) > 1 and 0 < lead.size.width < len(t) + len(which):          # the last names would be cut off, and they have no letter
                which = f" {len(off)} are stopped, /status tells which."
            t.append(" Everything is up." if not off else " Type /start to light the name." if not on else which, QUIET)
            acts.update("")
        else:
            s = LETTERS[self.picked]
            now = self.seen[s.id]
            t.append(s.id, f"bold {INK}")
            t.append(f" {s.does}" + (f", on port {servers_port(s.id)}" + ("" if now.ours else ", started by something else") if now.running else ", stopped"), QUIET)
            acts.update("  ".join(f"[@click=app.act('{verb}')] {word} [{ACCENT}]{key}[/] [/]" for word, key, verb in self.actions()))
        lead.update(t)

    def actions(self) -> list[tuple[str, str, str]]:
        """What can be done with the letter picked: the word, its key, the command."""
        if self.picked is None:
            return []
        s = LETTERS[self.picked]
        if not self.seen[s.id].running:
            return [("Start", "s", "start"), ("Logs", "l", "logs")]
        return [("Restart", "r", "restart"), ("Stop", "x", "stop"), *([("Open", "o", "open")] if s.page else []), ("Logs", "l", "logs")]

    def draw_hints(self) -> None:
        if self.asking and self.asking.start is not None:
            keys = [("Enter", "use this folder"), *([("Tab", "browse")] if WINDOWS else []), ("Esc", "none")]
        elif self.asking:
            keys = [("y", "yes"), ("n", "no"), *([self.asking.other] if self.asking.other else [])]
        elif self.opts:
            below = self.query_one(Options).below
            keys = [("↑ ↓", f"choose, {below} more below" if below else "choose"), ("Tab", "fill in"), ("Enter", "run"), ("Esc", "close")]
        elif self.picked is not None:
            keys = [("← →", "next letter"), ("Enter", "stop" if self.seen[LETTERS[self.picked].id].running else "start"), ("Esc", "back")]
        else:
            keys = [*([("Esc", f"take back {self.waiting[-1]}")] if self.waiting else []), ("/", "commands"), ("← →", "pick a server"), ("↑", "last command"), ("mouse", "click any letter"), ("Ctrl+C", "leave")]
        t = Text(no_wrap=True)
        for k, what in keys:
            t.append(k, f"bold {INK}")
            t.append(f" {what}   ")
        self.query_one("#hints", Static).update(t)

    def on_resize(self) -> None:
        self.call_later(self.resized)            # the new size is known only once this event is through

    def resized(self) -> None:
        if not self.up:
            return
        self.screen.set_class(self.size.height < 24, "low")      # the list of commands needs the room
        self.screen.set_class(self.tight, "tight")
        self.choices()
        self.draw()

    @property
    def tight(self) -> bool:
        return self.size.height < TIGHT

    def write(self, text: Text, classes: str = "") -> Static:
        said = self.query_one("#said", VerticalScroll)
        line = Static(text, classes=classes)
        said.mount(line)
        for old in list(said.children)[:-KEPT]:
            old.remove()
        said.scroll_end(animate=False)
        return line

    # -------------------------------------------------------------- the line

    def on_input_changed(self, event: Input.Changed) -> None:
        self.choices()

    def choices(self) -> None:
        if self.prompt.value != self.opts_for:
            self.opts_for, self.at = self.prompt.value, 0
        self.opts = commands.options(self.opts_for, self.seen)
        self.at = min(self.at, max(0, len(self.opts) - 1))
        taken = self.tight and self.light.has_class("on")
        self.query_one(Options).show(self.opts, self.at, self.size.width, self.size.height, int(taken))
        self.draw_hints()

    def fill_in(self, text: str) -> None:
        self.prompt.value = text
        self.prompt.cursor_position = len(text)

    def choose(self, o: commands.Option) -> None:
        if o.more:
            self.fill_in(o.fill)
        else:
            self.run_typed(o.fill)

    def key(self, key: str, char: str | None) -> bool:
        """What a key does here, before the line has it. True when it was used."""
        typed = self.prompt.value
        if typed != self.opts_for:       # keys come faster than the word that the line changed
            self.choices()
        if self.asking and self.asking.start is not None and key in ("enter", "tab", "up", "down") and not self.opts:
            if key == "enter" and typed.strip():
                self.fill_in("")
                self.answer(typed.strip())
            elif key == "tab":
                self.action_look_for_folder()
        elif self.asking and self.asking.start is None and not typed and char and char.lower() in "yn":
            self.answer(char.lower() == "y")
        elif self.asking and self.asking.other and not typed and char and char.lower() == self.asking.other[0]:
            self.answer(self.asking.other[0])
        elif key == "escape":
            if self.asking:
                self.answer(False)
            elif self.waiting and not typed and self.picked is None:
                self.waiting.pop()
            self.fill_in("")
            self.picked = None
        elif self.opts and key in ("up", "down"):
            self.at = (self.at + (1 if key == "down" else -1)) % len(self.opts)
            self.choices()
        elif key == "tab":
            if self.opts:
                self.fill_in(self.opts[self.at].fill)
        elif key == "enter":
            if self.opts:
                self.choose(self.opts[self.at])
            elif typed.strip():
                self.run_typed(typed)
            elif self.picked is not None:
                self.action_act("stop" if self.seen[LETTERS[self.picked].id].running else "start")
        elif key in ("up", "down"):
            self.back = max(0, min(len(self.past), self.back + (1 if key == "up" else -1)))
            # Without its slash, so the list of commands does not open over it.
            self.fill_in(self.past[-self.back].removeprefix("/") if self.back else "")
        elif not typed and key in ("left", "right"):
            n = len(LETTERS)
            self.picked = (0 if key == "right" else n - 1) if self.picked is None else (self.picked + (1 if key == "right" else -1)) % n
        elif not typed and self.picked is not None and char in [k for _, k, _ in self.actions()]:
            self.action_act(next(verb for _, k, verb in self.actions() if k == char))
        else:
            return False
        self.draw()
        return True

    # -------------------------------------------------------------- the mouse

    def on_name_picked(self, event: Name.Picked) -> None:
        if self.asking and self.asking.start is not None:       # a folder is on the line
            return
        if event.at == len(LETTERS):         # the U: the user
            self.picked = None
            self.fill_in("/")
        else:
            self.picked = None if self.picked == event.at else event.at
            self.fill_in("")
        self.prompt.focus()
        self.draw()

    def on_options_chosen(self, event: Options.Chosen) -> None:
        if event.at < len(self.opts):
            self.choose(self.opts[event.at])
        self.prompt.focus()

    def on_options_over(self, event: Options.Over) -> None:
        if event.at < len(self.opts) and event.at != self.at:
            self.at = event.at
            self.choices()

    def action_act(self, verb: str) -> None:
        if self.picked is not None:
            self.run_typed(f"/{verb} {LETTERS[self.picked].id}")
        self.prompt.focus()

    def action_answer(self, given: bool | str) -> None:
        self.answer(given)
        self.prompt.focus()

    def action_use_folder(self) -> None:
        self.key("enter", None)
        self.prompt.focus()

    def action_look_for_folder(self) -> None:
        """Windows' own folder window. What is chosen there goes on the line, to be looked at before it is used."""
        if self.window_open or not self.asking:
            return
        self.window_open, for_, start = True, self.asking, self.prompt.value

        def look() -> None:
            try:
                at, why = place.pick("The folder for AutomatU" if for_.start else "The folder of your GitX or CanvasX Studio", start), ""
            except RuntimeError as e:
                at, why = "", str(e)
            if self.is_running:
                self.call_from_thread(self.looked_for_folder, for_, at, why)
        threading.Thread(target=look, daemon=True, name="folder window").start()

    def looked_for_folder(self, for_: Said, at: str, why: str) -> None:
        self.window_open = False
        if self.asking is not for_:          # answered meanwhile
            return
        if why:
            for_._line("window", "off", "", why)
        if at:
            self.fill_in(at)
        self.prompt.focus()
        self.draw()

    def action_leave(self) -> None:
        """Ctrl+C copies what is marked with the mouse; with nothing marked it closes the terminal."""
        if marked := self.screen.get_selected_text():
            self.copy_to_clipboard(marked)
            self.screen.clear_selection()
        else:
            self.action_close()

    def action_close(self) -> None:
        """Closes the terminal. A command half way, such as /setup making the
        database, would end with it, and one that waits would never run, so that
        is said first and asked for twice."""
        lost = [f"{self.working} is still working, and closing now stops it half way."] if self.working and not self.asking else []
        if self.waiting:
            lost.append(f"{commands.names(self.waiting)} still {'waits' if len(self.waiting) == 1 else 'wait'}, and would not run.")
        if lost and not self.warned:
            self.warned = True
            self.write(Text(f"□ {' '.join(lost)} Close once more to do it anyway.", WORDS))
            return
        self.exit()

    # -------------------------------------------------------------- running

    def run_typed(self, text: str) -> None:
        """One works at a time, and what is typed meanwhile waits its turn, so no
        answer stands under another command (t-258ec8a8ab, t-ff16464b77)."""
        name, words = commands.parse(text)
        text = "/" + " ".join([name, *words])
        self.fill_in("")
        self.back = 0
        if not self.past or self.past[-1] != text:
            self.past.append(text)
        if self.asking:
            self.answer(False)
        if name == "quit":
            self.action_close()
            return
        self.waiting.append(text)
        self.warned = False
        self.next_one()

    def next_one(self) -> None:
        while self.waiting and not self.under_way:
            self.begin(self.waiting.pop(0))
        self.draw_working()
        self.draw_hints()

    def begin(self, text: str) -> None:
        name, words = commands.parse(text)
        if name == "clear":
            self.query_one("#said").remove_children()
            return
        self.write(Text("> " + text), "command")
        said = Said(self)
        self.working = text if commands.changes(name, words, self.seen) else ""
        self.under_way = (f"/{name}", time.monotonic())

        def work() -> None:
            try:
                commands.run(text, said)
            except Exception as e:       # not one that commands.run knows how to say: without this it would end in silence
                said.line("failed", "off", text=f"{text} stopped at something unexpected: {type(e).__name__}: {' '.join(str(e).split())}")
            finally:
                if self.is_running:
                    self.call_from_thread(self.ended)
        threading.Thread(target=work, daemon=True, name=text).start()

    def offer(self, typed: str) -> None:
        if not self.prompt.value and not self.waiting:
            self.fill_in(typed)

    def ended(self) -> None:
        if self.working:
            self.look_now()
        self.under_way, self.working, self.warned = None, "", False
        self.busy.clear()
        self.draw()
        if self.again:
            if self.waiting:
                versions.waited(self.waiting)
            self.exit()
            return
        self.next_one()

    def question(self, said: Said, question: str) -> None:
        said._line(f"question {said.questions}", "busy", "", question)       # each on a line of its own, above its answers
        self.asking = said
        self.asked = self.write(Text(""), "ask")
        if said.start is None:
            answers = [("answer(True)", "Yes", "y"), ("answer(False)", "No", "n"), *([(f"answer('{said.other[0]}')", said.other[1], said.other[0])] if said.other else [])]
        else:
            answers = [("use_folder", "Use this folder", "Enter"), *([("look_for_folder", "Browse", "Tab")] if WINDOWS else []), ("answer(False)", "None", "Esc")]
            self.fill_in(said.start)
            self.prompt.action_select_all()      # Enter takes it, and typing puts another in its place
        self.asked.update("  ".join(f"[@click=app.{do}] {word} [{ACCENT}]{key}[/] [/]" for do, word, key in answers))
        self.draw()

    def answer(self, yes: bool | str) -> None:
        said, self.asking = self.asking, None
        if self.asked:
            self.asked.remove()
            self.asked = None
        if said:
            said.yes = yes
            if self.under_way:                   # the time the user took is not time it worked
                self.under_way = (self.under_way[0], time.monotonic())
            said.answered.set()
        self.draw()


_ports: dict[str, int] = {}


def servers_port(id: str) -> int:
    """A port as the settings gave it when the terminal opened: asked for each
    time the name is drawn, and read from a file."""
    if id not in _ports:
        _ports[id] = servers.port(id)
    return _ports[id]
