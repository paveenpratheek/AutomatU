"""The colours of AutomatU's terminal and its chat window, a dark and a light set
of the same names (t-e5bfc27b16, t-d4f3446873).

The code says a colour by its name, and the name is looked up as the screen is
drawn. So /theme changes what is on the screen already, and nothing has to be
written again.
"""
from __future__ import annotations

from . import settings

THEMES = {
    "dark": {
        "ground": "#141518", "panel": "#1D1F24", "line": "#33363E",      # what is written on, and what parts it
        "ink": "#F4F2EC", "words": "#C9CBD1", "quiet": "#B4B7BF", "soft": "#9A9DA6", "dots": "#757B88",      # from the plainest to the faintest
        "accent": "#FF7A45",                                             # the user's own, and what is chosen
        "bar": "#4B4F59", "bar-over": "#757B88",
        "who-1": "#8FB8DE", "who-2": "#A9C98A", "who-3": "#D9A8D0", "who-4": "#E0C080", "who-5": "#8ED0C4", "who-6": "#C4B5F0"},
    "light": {
        "ground": "#FAF9F5", "panel": "#EFEDE5", "line": "#E0DDD3",
        "ink": "#1B1C20", "words": "#36383F", "quiet": "#4C4E57", "soft": "#62646D", "dots": "#8A8B91",
        "accent": "#AD390A",                                             # the dark one's orange cannot be read on white
        "bar": "#BDBAB0", "bar-over": "#8A8B91",
        "who-1": "#2A618F", "who-2": "#47671F", "who-3": "#8A3E7C", "who-4": "#7A5708", "who-5": "#1C695C", "who-6": "#5B45A8"},
}
DOES = {"dark": "light letters on a dark background", "light": "dark letters on a light background"}
TRAIL = (1, 0.65, 0.35)      # how much of the accent the loading light has, from its head to the end of its tail


def _said(name: str) -> str:
    return f"$au-{name}"


GROUND, PANEL, LINE, INK, WORDS, QUIET, SOFT, DOTS, ACCENT, BAR, BAR_OVER = map(
    _said, ("ground", "panel", "line", "ink", "words", "quiet", "soft", "dots", "accent", "bar", "bar-over"))
WHO = tuple(_said(f"who-{n}") for n in range(1, 7))      # a colour for each member of a chat; ACCENT is the user's
LIGHT = tuple(_said(f"trail-{n}") for n in range(len(TRAIL)))


def chosen() -> str:
    """The one in the settings. A terminal opens dark when they cannot be read: what is wrong with them is said by what needs them."""
    try:
        name = settings.get("theme")
    except settings.Unreadable:
        name = ""
    return name if name in THEMES else "dark"
