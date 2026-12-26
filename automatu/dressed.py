"""What Textual needs to draw in AutomatU's colours (colours.py): the themes, and
text that says its colours by name."""
from __future__ import annotations

import sys
from dataclasses import replace

from rich.text import Text as RichText
from textual.color import Color
from textual.content import Content, Span

from .colours import THEMES, TRAIL, chosen


def variables(theme: str) -> dict[str, str]:
    these = THEMES[theme]
    trail = {f"trail-{n}": Color.parse(these["line"]).blend(Color.parse(these["accent"]), part).hex for n, part in enumerate(TRAIL)}
    return {f"au-{name}": value for name, value in {**these, **trail}.items()}


class Text(RichText):
    """Text whose colours are names: handed to Textual as they are, where Rich would want to know them now."""

    def blank_copy(self, plain: str = "") -> Text:
        return Text(plain, style=self.style, justify=self.justify, overflow=self.overflow, no_wrap=self.no_wrap, end=self.end, tab_size=self.tab_size)

    def visualize(self) -> Content:
        whole = [Span(0, len(self.plain), self.style)] if self.style else []
        return Content(self.plain, [*whole, *(Span(s.start, s.end, s.style) for s in self._spans if s.style)])


def colour_codes_on() -> None:
    """A window of Windows says that it can show every colour only while its
    colour codes are on. Textual asks before it switches them on, and then
    takes the nearest of 256 for each colour (t-48fc547ccc, t-f39dadfa81)."""
    if sys.platform != "win32":
        return
    import atexit
    import ctypes
    windows, mode = ctypes.WinDLL("kernel32"), ctypes.c_ulong()
    windows.GetStdHandle.restype = ctypes.c_void_p
    out = ctypes.c_void_p(windows.GetStdHandle(-11))
    if windows.GetConsoleMode(out, ctypes.byref(mode)) and not mode.value & 4 and windows.SetConsoleMode(out, mode.value | 4):
        atexit.register(windows.SetConsoleMode, out, mode.value)


class Dressed:
    """What an App of AutomatU's has beside its own: every colour, the two themes, and the one that was chosen."""

    def __init__(self) -> None:
        colour_codes_on()
        super().__init__()

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variables("dark")

    def dress(self) -> None:
        for name in THEMES:
            theirs = self.get_theme(f"textual-{name}")          # for what is Textual's own, such as text marked with the mouse
            self.register_theme(replace(theirs, name=f"automatu-{name}", variables={**theirs.variables, **variables(name)}))
        self.wear(chosen())

    def wear(self, name: str) -> None:
        self.theme = f"automatu-{name}"
