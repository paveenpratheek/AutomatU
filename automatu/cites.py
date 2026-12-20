"""The plan boxes a design's cards cite (t-1fce88864f): what each card stands
for in a build plan on a canvas, shown at its top by the box's number.

The user cites in the card's window, and an agent through the one tool of
AutomatU's MCP that writes (t-08467bdbe1) - so a small model can find the boxes
and the user need not (t-62cf4f604f). An agent's call replaces only what it
cited itself before (t-6126d43891), and a box is taken only when a canvas the
user added holds it now (t-e4dd823720).

Citations are kept on the card but not saved with the design: the page's save
never changes them, and one made here leaves the design's revision as it was,
so an agent can cite while the user moves cards (t-c43d2d694d).
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable

from . import context
from .models import CardCites, CitableBox, CitedCard, CiteAnswer, RefusedCite
from .store import db

MAX_CITES, MAX_BY = 12, 60
REF = re.compile(r"^h:([^/]+)/([^/]+)/(.+)$")


def _on(canvas: str) -> list[CitableBox]:
    """A canvas's boxes, as NoteX holds them now."""
    script = context.read_canvas_script(canvas)
    ids, plan = {name: tid for tid, name in context.totem_ids(script).items()}, context._plan_totems_of(canvas, script)
    return [CitableBox(ref=context.hex_of(canvas, script, s, ids).ref, canvas=canvas, totem=s.totem or "", name=s.name,
                       plan=plan is None or s.totem in plan) for s in context.sections(script)]


def citable() -> list[CitableBox]:
    """Every box of the canvases the user added, those of a build plan first."""
    out = []
    for canvas in context._canvases():
        try:
            out += _on(canvas)
        except context.NoteXDown:
            raise
        except RuntimeError:
            continue   # one canvas NoteX cannot read does not hide the others
    return sorted(out, key=lambda b: not b.plan)


def _found(refs: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    """Each ref that names a box there now, as the canvas writes it; and why each other does not."""
    good, bad, held = {}, {}, {}
    for ref in refs:
        m = REF.match(ref.strip())
        if not m:
            bad[ref] = "give the box's hex ref as outline, find or box gives it: h:<canvas>/<totem id>/<box>"
            continue
        canvas = next((c for c in context._canvases() if c.lower() == m[1].lower()), None)
        if canvas is None:
            bad[ref] = f"the canvas {m[1]!r} is not in AutomatU; in it now: " + (", ".join(context._canvases()) or "none")
            continue
        if canvas not in held:
            held[canvas] = {b.ref.lower(): b.ref for b in _on(canvas)}
        if ref.strip().lower() in held[canvas]:
            good[ref] = held[canvas][ref.strip().lower()]
        else:
            bad[ref] = f"no such box on {canvas} now: outline({canvas!r}) lists them"
    return good, bad


def _change(design_id: int, fn: Callable[[dict[str, dict]], None]) -> dict:
    """Changes a design's cards under its lock. Its revision stays, so the page's copy is not stale."""
    from . import planner
    conn = db()
    with conn.transaction():
        row = conn.execute("SELECT cards FROM plan_design WHERE id = %s AND removed_at IS NULL FOR UPDATE", (design_id,)).fetchone()
        if row is None:
            raise ValueError("no such design: it was removed, or never made")
        fn({c["id"]: c for c in row[0]})
        conn.execute("UPDATE plan_design SET cards = %s WHERE id = %s", (json.dumps(row[0]), design_id))
    return planner.design(design_id)


def cite_one(design_id: int, card: str, add: str = "", remove: str = "") -> dict:
    """The user's own citing, one box at a time."""
    if add:
        good, bad = _found([add])
        if bad:
            raise ValueError(bad[add])
        add = good[add]

    def change(cards: dict[str, dict]) -> None:
        c = cards.get(card)
        if c is None:
            raise ValueError("that card is not in the design any more")
        boxes, cited = [b for b in c.get("boxes", []) if b != remove], c.get("cited") or {}
        if add and add not in boxes:
            boxes.append(add)
        if len(boxes) > MAX_CITES:
            raise ValueError(f"a card cites at most {MAX_CITES} boxes")
        c["boxes"], c["cited"] = boxes, {b: by for b, by in cited.items() if b in boxes and b != add}   # one the user cites too is the user's
    return _change(design_id, change)


def cited(design_id: int) -> dict[str, dict]:
    """What each card cites now, for the page to show what an agent cited since."""
    from . import planner
    return {c["id"]: {"boxes": c.get("boxes", []), "cited": c.get("cited") or {}} for c in planner.design(design_id)["cards"]}


def cite(design: str, cites: list[CardCites], by: str) -> CiteAnswer:
    """An agent's citing: on each card it names, its own citations become these."""
    from . import planner
    by = re.sub(r"\s+", " ", by).strip()
    if not by or len(by) > MAX_BY or planner.looks_secret(by):
        raise ValueError(f"by is your name, such as haiku, at most {MAX_BY} characters")
    if not cites:
        raise ValueError("name at least one card and its boxes; design(name) gives the cards' ids")
    d = planner.design_called(design)
    good, bad = _found(list(dict.fromkeys(b for c in cites for b in c.boxes)))
    refused, done = [], []

    def change(cards: dict[str, dict]) -> None:
        for want in cites:
            c = cards.get(want.card)
            if c is None:
                refused.append(RefusedCite(card=want.card, why="no such card: give its id from design(name), such as c7"))
                continue
            was = c.get("cited") or {}
            boxes = [b for b in c.get("boxes", []) if was.get(b) != by]
            mine = {b: w for b, w in was.items() if w != by}
            for ref in want.boxes:
                if ref in bad:
                    refused.append(RefusedCite(card=want.card, box=ref, why=bad[ref]))
                elif good[ref] in boxes:
                    continue
                elif len(boxes) >= MAX_CITES:
                    refused.append(RefusedCite(card=want.card, box=ref, why=f"a card cites at most {MAX_CITES} boxes"))
                else:
                    boxes.append(good[ref])
                    mine[good[ref]] = by
            c["boxes"], c["cited"] = boxes, mine
            done.append(CitedCard(card=want.card, name=c["method"], boxes=boxes))
    after = _change(d["id"], change)
    return CiteAnswer(design=d["name"], cards=done, refused=refused, uncited=[f"{c['id']} {c['method']}" for c in after["cards"] if not c.get("boxes")])
