"""Chat groups, seen and steered (box 41; t-44e5ed07b1 in Project WorkDesk).

The builders' chat groups are Work Desks': their rules and their store are its
group module over its own database (t-718bbf9a94 in Project WorkDesk). This is
the user's way in. AutomatU shows every group - its members and its motives,
open first, each with its messages - and passes on what the user does: making
a group and naming its members, posting as User, and closing a motive with
what was concluded. It keeps none of it.

Every change is taken only from AutomatU's own page (serve.py). Nothing an
agent says in a group is taken as the user's yes (t-098d32cbda in Project
WorkDesk). Work Desks is installed beside AutomatU for this, as for the desk
agents; without it the window says what to install.
"""
from __future__ import annotations

import importlib.util

USER = "User"


def missing() -> str:
    """Empty when Work Desks is installed beside AutomatU; else what to do."""
    if importlib.util.find_spec("workdesks") is None:
        return ("Chat groups are kept by Work Desks: install it beside AutomatU with "
                r'.venv\Scripts\pip install -e "<Project WorkDesk folder>", then start AutomatU again.')
    return ""


def _store():
    from workdesks.config import db_url
    from workdesks.groups import Groups
    return Groups(db_url())


def overview() -> dict:
    """Every group, whole, for the Groups window."""
    if missing():
        return {"up": False, "note": missing(), "groups": []}
    try:
        g = _store()
        return {"up": True, "note": "", "groups": [g.view(x["name"]) for x in g.groups()]}
    except Exception as e:   # the database down: said in the window, never a broken page
        return {"up": False, "note": f"Work Desks' groups could not be read: {type(e).__name__}: {e}"[:300], "groups": []}


def make(name: str, members: list[str]) -> dict:
    return _store().make_group(name, members)


def add(group: str, members: list[str]) -> dict:
    return _store().add_members(group, members)


def post(group: str, text: str, kind: str | None, to: list[str], motive: str | None) -> dict:
    """The user's own message, as User."""
    return _store().post(group, USER, text, kind=kind, to=to, motive=motive or None)


def close(group: str, motive: str, conclusion: str) -> dict:
    """Only the user closes a motive."""
    return _store().close(group, motive, conclusion)
