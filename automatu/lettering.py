"""The name AutomatU drawn large in block characters, as the user chose it: each
letter is one server, solid while it runs, dotted while it is stopped, and
filling from the bottom as it starts; the U is the user (t-f44fa343ef).

A letter is its width and the blocks it is made of, on a grid of squares: one
square is half a character high, so a row of text holds two rows of squares.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from rich.style import Style
from rich.text import Text

INK, SOFT, DOTS, ACCENT = "#F4F2EC", "#9A9DA6", "#757B88", "#FF7A45"
WORD = "AutomatU"

Blocks = tuple[int, tuple[tuple[int, int, int, int], ...]]     # width, then (x, y, width, height) of each block


@dataclass(frozen=True)
class Size:
    high: int            # in squares
    gap: int             # between letters
    letters: dict[str, Blocks]

    @property
    def width(self) -> int:
        return sum(self.letters[c][0] for c in WORD) + self.gap * (len(WORD) - 1)

    @property
    def rows(self) -> int:
        return self.high // 2

    def spans(self) -> list[tuple[int, int]]:
        """Where each letter of the word starts and ends."""
        out, x = [], 0
        for c in WORD:
            out.append((x, x + self.letters[c][0]))
            x += self.letters[c][0] + self.gap
        return out


BIG = Size(18, 2, {
    "A": (15, ((3, 0, 9, 1), (2, 1, 11, 1), (1, 2, 13, 1), (0, 3, 15, 1), (0, 4, 4, 14), (11, 4, 4, 14), (4, 4, 1, 1), (10, 4, 1, 1), (4, 9, 7, 4))),
    "u": (12, ((0, 5, 4, 9), (8, 5, 4, 9), (0, 14, 12, 1), (1, 15, 11, 1), (2, 16, 10, 1), (3, 17, 9, 1))),
    "t": (9, ((1, 1, 4, 13), (0, 5, 9, 4), (1, 14, 8, 1), (2, 15, 7, 1), (3, 16, 6, 1), (4, 17, 5, 1))),
    "o": (12, ((3, 5, 6, 1), (2, 6, 8, 1), (1, 7, 10, 1), (0, 8, 12, 1), (0, 9, 4, 5), (8, 9, 4, 5), (0, 14, 12, 1), (1, 15, 10, 1), (2, 16, 8, 1), (3, 17, 6, 1))),
    "m": (20, ((0, 5, 17, 1), (0, 6, 18, 1), (0, 7, 19, 1), (0, 8, 20, 1), (0, 9, 4, 9), (8, 9, 4, 9), (16, 9, 4, 9))),
    "a": (12, ((3, 5, 9, 1), (2, 6, 10, 1), (1, 7, 11, 1), (0, 8, 12, 1), (0, 9, 4, 5), (8, 9, 4, 5), (0, 14, 12, 1), (1, 15, 11, 1), (2, 16, 10, 1), (3, 17, 9, 1))),
    "U": (15, ((0, 0, 4, 14), (11, 0, 4, 14), (4, 13, 1, 1), (10, 13, 1, 1), (0, 14, 15, 1), (1, 15, 13, 1), (2, 16, 11, 1), (3, 17, 9, 1))),
})
# For a window of 80 columns, where the large one does not fit. Its t is as wide
# as the longest name written under it.
SMALL = Size(12, 1, {
    "A": (9, ((2, 0, 5, 1), (1, 1, 7, 1), (0, 2, 9, 1), (0, 3, 3, 9), (6, 3, 3, 9), (3, 6, 3, 2))),
    "u": (8, ((0, 3, 3, 6), (5, 3, 3, 6), (0, 9, 8, 1), (1, 10, 7, 1), (2, 11, 6, 1))),
    "t": (8, ((2, 1, 3, 8), (0, 3, 8, 2), (2, 9, 6, 1), (3, 10, 5, 1), (4, 11, 4, 1))),
    "o": (8, ((2, 3, 4, 1), (1, 4, 6, 1), (0, 5, 8, 1), (0, 6, 3, 3), (5, 6, 3, 3), (0, 9, 8, 1), (1, 10, 6, 1), (2, 11, 4, 1))),
    "m": (13, ((0, 3, 11, 1), (0, 4, 12, 1), (0, 5, 13, 1), (0, 6, 3, 6), (5, 6, 3, 6), (10, 6, 3, 6))),
    "a": (8, ((2, 3, 6, 1), (1, 4, 7, 1), (0, 5, 8, 1), (0, 6, 3, 3), (5, 6, 3, 3), (0, 9, 8, 1), (1, 10, 7, 1), (2, 11, 6, 1))),
    "U": (9, ((0, 0, 3, 9), (6, 0, 3, 9), (0, 9, 9, 1), (1, 10, 7, 1), (2, 11, 5, 1))),
})


@lru_cache(maxsize=64)
def _grid(size: Size, letter: str) -> tuple[tuple[bool, ...], ...]:
    wide, blocks = size.letters[letter]
    return tuple(tuple(any(x <= i < x + w and y <= j < y + h for x, y, w, h in blocks) for i in range(wide)) for j in range(size.high))


Size.__hash__ = lambda self: hash((self.high, self.gap))     # the two sizes differ in both


@lru_cache(maxsize=1024)
def _row(size: Size, letter: str, row: int, cut: int, ink: str) -> tuple[tuple[str, Style], ...]:
    """One row of characters of a letter: squares from cut down are lit, the
    others are dots, every second one."""
    grid = _grid(size, letter)

    def square(x: int, y: int) -> str | None:
        if not grid[y][x]:
            return None
        return ink if y >= cut else DOTS if (x + y) % 2 == 0 else None

    out = []
    for x in range(size.letters[letter][0]):
        top, bottom = square(x, 2 * row), square(x, 2 * row + 1)
        if top is None and bottom is None:
            out.append((" ", Style()))
        elif top == bottom:
            out.append(("█", Style(color=top)))
        elif bottom is None:
            out.append(("▀", Style(color=top)))
        elif top is None:
            out.append(("▄", Style(color=bottom)))
        else:
            out.append(("▀", Style(color=top, bgcolor=bottom)))
    return tuple(out)


def draw(size: Size, levels: list[float]) -> list[Text]:
    """The name's rows, for how far each letter is lit: 0 dotted, 1 solid. The
    U, the user's own, is always lit, in its own colour."""
    cuts = [size.high - round(size.high * min(1.0, max(0.0, p))) for p in levels] + [0]
    rows = []
    for r in range(size.rows):
        t = Text(no_wrap=True)
        for i, c in enumerate(WORD):
            if i:
                t.append(" " * size.gap)
            for ch, style in _row(size, c, r, cuts[i], ACCENT if c == "U" else INK):
                t.append(ch, style)
        rows.append(t)
    return rows


def fitting(width: int, height: int) -> Size | None:
    """The size for a window, or None when even the small one leaves no room to
    work in."""
    if width >= BIG.width + 4 and height >= 30:
        return BIG
    return SMALL if width >= SMALL.width + 2 and height >= 20 else None
