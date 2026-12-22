"""Agents draw in the Build Planner (t-b863bda6fc): cards and lines, in designs
made for agents and in no other. The user's own designs are only read.

An agent says what the cards are and what joins them, never where they go
(t-433bbecb98): arrange() puts them in columns, left to right along the lines,
goes on in a next row when the drawing gets too wide to read, and leaves alone what the user put, moved or drew a region around.

In such a design the user can change things too. What the user put there, and a
card whose words the user changed, no agent changes or removes (t-7a82dc4984).

What of a call cannot be drawn is said back with why, and the rest is drawn, as
cites.py does. The design's row is held meanwhile, so two agents drawing at once
wait for each other.
"""
from __future__ import annotations

import re
from statistics import median

from . import planner
from .models import DrawAnswer, DrawCard, DrawLine, DrawnCard, LineKind, PlacedCard, PlanLine, RefusedDraw
from .store import db

MAX_BY = 60
USER = planner.USER
SHAPE_OF = {name: shape for shape, name in planner.SHAPES.items()}
COLORS = ("green", "blue", "violet", "amber", "pink", "rust", "black", "grey")   # of the kinds of line, each as rarely used as can be
GAP_X, GAP_Y, NEAR, GAP_ROW = 88, 44, 24, 96
ROOM = (1000, 620)   # about what a screen shows of a design at its full size


class No(ValueError):
    """Why one card or line was not drawn."""


def _name(by: str) -> str:
    by = re.sub(r"\s+", " ", by).strip()
    if not by or len(by) > MAX_BY or by.lower() == USER or planner.looks_secret(by):
        raise ValueError(f"by is your own name, such as Claude or Antigravity, at most {MAX_BY} characters")
    return by


def _the(said: str, cards: list[PlacedCard]) -> PlacedCard:
    """The card an agent named by its id, its name, or its job and name."""
    want = re.sub(r"\s+", " ", said).strip().lower()
    hit = [c for c in cards if c.id.lower() == want] or [c for c in cards if want in (c.method.lower(), f"{c.job} > {c.method}".lower(), planner.path_of(c).lower())]
    if not hit:
        raise No(f"no card called {said!r}")
    if len(hit) > 1:
        raise No(f"{len(hit)} cards are called {said!r}: give the id of one of " + ", ".join(c.id for c in hit))
    return hit[0]


def _may(c: PlacedCard, what: str) -> None:
    if not c.by:
        raise No(f"the user put this card there, so only the user can {what} it: ask them")
    if c.edited == USER:
        raise No(f"the user changed this card, so only the user can {what} it now: ask them")


def _words(want: DrawCard, was: PlacedCard | None) -> dict:
    """What a card says after the call: what was left out stays as it is."""
    out = {}
    for k, given, what, need in (("method", want.name, "name", True), ("job", want.job, "job", True), ("tools", want.tools, "tools", False), ("works_on", want.works_on, "works_on", False)):
        if given is not None or (need and was is None):
            out[k] = planner._clean(given or "", what, need)
    for k, given in (("takes", want.takes), ("gives", want.gives)):
        if given is not None:
            out[k] = [planner._clean(x, k) for x in given]
    if want.kind is not None:
        out["shape"] = SHAPE_OF[want.kind]
    return out


def draw(design: str, by: str, new: bool = False, cards: list[DrawCard] = (), lines: list[DrawLine] = (),
         remove_cards: list[str] = (), remove_lines: list[DrawLine] = ()) -> DrawAnswer:
    """One drawing by an agent: what goes, then the cards, then the lines between them."""
    by = _name(by)
    if not (new or cards or lines or remove_cards or remove_lines):
        raise ValueError("nothing to draw: give cards or lines to add, change or remove")
    conn = db()
    with conn.transaction():
        d = planner.make(design, agents=True) if new else planner.design_called(design)
        if not d["agents"]:
            raise ValueError(f"{d['name']!r} is the user's own design, which agents only read. Draw in one made for agents: give a new name and new=true")
        conn.execute("SELECT id FROM plan_design WHERE id = %s FOR UPDATE", (d["id"],))
        d = planner.design(d["id"])   # as it is now that no one else can change it
        now, wires = [PlacedCard(**c) for c in d["cards"]], [PlanLine(**x) for x in d["lines"]]
        kinds, refused, done, gone = [LineKind(**k) for k in d["kinds"]], [], {}, []
        says = lambda: ([c.model_dump() for c in now], [_as_kept(w) for w in wires], [k.model_dump() for k in kinds])
        before = says()

        def each(items, said, fn):
            for x in items:
                try:
                    fn(x)
                except ValueError as e:
                    refused.append(RefusedDraw(what=said(x), why=str(e)))

        def ends(x: DrawLine) -> tuple[str, str]:
            a, b = _the(x.source, now).id, _the(x.target, now).id
            if a == b:
                raise No("a line joins two cards")
            return a, b

        def cut(x: DrawLine) -> None:
            a, b = ends(x)
            hit = [w for w in wires if (w.a, w.b) == (a, b)]
            if not hit:
                raise No("there is no such line")
            if any(not w.by for w in hit):
                raise No("the user drew this line, so only the user can remove it: ask them")
            wires[:] = [w for w in wires if w not in hit]
            gone.append(f"{x.source} to {x.target}")

        def drop(said: str) -> None:
            c = _the(said, now)
            _may(c, "remove")
            if any(c.id in (w.a, w.b) and not w.by for w in wires):
                raise No("the user drew a line to it, so only the user can remove it: ask them")
            now.remove(c)
            wires[:] = [w for w in wires if c.id not in (w.a, w.b)]
            gone.append(f"{c.id} {c.method}")

        def put(want: DrawCard) -> None:
            if want.id:
                was = next((c for c in now if c.id == want.id), None)
                if was is None:
                    raise No("no such card: give its id from design(name), such as a7, or no id for a new one")
                _may(was, "change")
                now[now.index(was)] = c = was.model_copy(update=_words(want, was))
            else:
                words = _words(want, None)
                same = next((c for c in now if (c.job.lower(), c.method.lower()) == (words["job"].lower(), words["method"].lower())), None)
                if same:
                    raise No(f"it is there already, as {same.id}: give that id to change it")
                if len(now) >= planner.MAX_CARDS:
                    raise No(f"a design holds at most {planner.MAX_CARDS} cards")
                n = next(n for n in range(1, planner.MAX_CARDS + 2) if f"a{n}" not in {c.id for c in now})
                now.append(c := PlacedCard(id=f"a{n}", **words))   # the page numbers the user's own c1, c2: two made at one moment never have the same id (t-8ca5a7ac87)
            done[c.id] = c

        def wire(x: DrawLine) -> None:
            a, b = ends(x)
            hit = next((w for w in wires if (w.a, w.b, w.p, w.q, w.t) == (a, b, "", "", "")), None)
            if hit is None:
                if len(wires) >= planner.MAX_LINES:
                    raise No(f"a design holds at most {planner.MAX_LINES} lines")
                wires.append(PlanLine(a=a, b=b, k=_kind(x.means, kinds, by), by=by))
            elif x.means.strip():
                if not hit.by:
                    raise No("the user drew this line, so only the user can say what it means: ask them")
                hit.k = _kind(x.means, kinds, by)

        joins = lambda x: f"{x.source} to {x.target}"
        each(remove_lines, joins, cut)
        each(remove_cards, str, drop)
        each(cards, lambda c: c.id or c.name or "a card with no name", put)
        each(lines, joins, wire)
        kinds = [k for k in kinds if not k.by or any(w.k == k.id for w in wires)]   # one an agent made goes with its last line
        arrange(now, wires, d["regions"], {c.id for c in now} - {c["id"] for c in d["cards"]})
        if before != says():
            d = planner.save(d["id"], d["rev"], d["name"], now, wires, None, kinds, None, by=by)
    joined = {i for w in d["lines"] for i in (w["a"], w["b"])}
    return DrawAnswer(design=d["name"], made=new, drawn=[DrawnCard(id=c.id, name=c.method) for c in done.values()], removed=gone, refused=refused, cards=len(d["cards"]), lines=len(d["lines"]),
                      not_joined=[f"{c['id']} {c['method']}" for c in d["cards"] if c["id"] not in joined],
                      not_matching=[f"{x.source} to {x.target}: {x.why}" for x in planner.for_agent(d["name"]).lines if x.matches is False])


def _as_kept(w: PlanLine) -> dict:
    """A line as the store has it: only what it says."""
    return {k: v for k, v in w.model_dump().items() if v or k in ("a", "b") or (k == "e" and w.t)}


def _kind(means: str, kinds: list[LineKind], by: str) -> str:
    """The kind of line of that name, made when the design has none yet."""
    means = planner._short(means, "what a line means")
    if not means:
        return ""
    hit = next((k for k in kinds if k.name.lower() == means.lower()), None)
    if hit is None:
        if len(kinds) >= planner.MAX_KINDS:
            raise No(f"a design holds at most {planner.MAX_KINDS} kinds of line: use one of " + ", ".join(k.name for k in kinds))
        used = [k.color for k in kinds]
        n = next(n for n in range(1, planner.MAX_KINDS + 2) if f"ak{n}" not in {k.id for k in kinds})
        kinds.append(hit := LineKind(id=f"ak{n}", name=means, color=min(COLORS, key=used.count), by=by))
    return hit.id


# ------------------------------------------------------------- where the cards go

W, H, ROW = planner.FACE[0], planner.FACE[1], 30   # a card's face, and one protocol under it, as web/planner.js has them


def _tall(c: PlacedCard) -> int:
    return H + ROW * len(c.protocols)


def _columns(ids: list[str], nexts: dict[str, list[str]]) -> dict[str, int]:
    """Each card's column: past every card that comes before it. A line that goes
    back round a loop is not counted, and one that only gives stands next to what takes from it."""
    order, state, ahead = [], {}, {i: [] for i in ids}

    def visit(i: str) -> None:
        state[i] = 1
        for j in nexts[i]:
            if state.get(j) == 1:
                continue
            ahead[i].append(j)
            if j not in state:
                visit(j)
        state[i] = 2
        order.append(i)

    fed = {j for i in ids for j in nexts[i]}
    for i in [i for i in ids if i not in fed] + ids:
        if i not in state:
            visit(i)
    col = dict.fromkeys(ids, 0)
    for i in reversed(order):
        for j in ahead[i]:
            col[j] = max(col[j], col[i] + 1)
    behind = {j for i in ids for j in ahead[i]}
    for i in ids:
        if i not in behind and ahead[i]:
            col[i] = min(col[j] for j in ahead[i]) - 1
    return col


def _rows(tall: list[float]) -> int:
    """How many columns go in a row before the drawing goes on in the next, as
    text does: one row while it can be read when shown whole (t-2cf93ec52e)."""
    def size(wide: int) -> float:
        rows = [tall[i:i + wide] for i in range(0, len(tall), wide)]
        return min(1, ROOM[0] / (wide * (W + GAP_X)), ROOM[1] / sum(max(r) + GAP_ROW for r in rows))
    best = len(tall)
    for wide in range(len(tall) - 1, 1, -1):
        if size(wide) > (1.35 if best == len(tall) else 1.05) * size(best):
            best = wide
    return best


def arrange(cards: list[PlacedCard], lines: list[PlanLine], regions: list[dict] = (), new: set[str] = frozenset()) -> None:
    """Places the cards that are AutomatU's to place; a new one is nowhere yet, so in no region."""
    fixed = [c for c in cards if c.held or (c.id not in new and planner.region_of(c.model_dump(), regions))]
    free = [c for c in cards if c not in fixed]
    if not free:
        return
    at = {c.id: c for c in cards}
    nexts = {i: list(dict.fromkeys(x.b for x in lines if x.a == i and x.b)) for i in at}
    near = {i: nexts[i] + [j for j in at if i in nexts[j]] for i in at}
    joined = [i for i in at if near[i]]
    col = _columns(joined, nexts)
    columns = [[i for i in joined if col[i] == n] for n in range(max(col.values(), default=-1) + 1)]
    place = {i: float(k) for ids in columns for k, i in enumerate(ids)}
    for _ in range(4):   # each card next to those it is joined to, so that few lines cross
        for ids in (*columns, *reversed(columns)):
            ids.sort(key=lambda i: (sum(place[j] for j in near[i]) / len(near[i]), place[i]))
            place.update({i: k - (len(ids) - 1) / 2 for k, i in enumerate(ids)})
    mid, wide = {}, _rows([sum(_tall(at[i]) + GAP_Y for i in ids) for ids in columns]) or 1
    beside = {i: [j for j in near[i] if col[j] // wide == col[i] // wide] or [i] for i in joined}
    for ids in columns:
        y = -sum(_tall(at[i]) + GAP_Y for i in ids) / 2
        for i in ids:
            mid[i] = y + _tall(at[i]) / 2
            y += _tall(at[i]) + GAP_Y
    for _ in range(4):   # and level with them, so that lines run straight
        for ids in (*columns, *reversed(columns)):
            want, low, put = [sum(mid[j] for j in beside[i]) / len(beside[i]) for i in ids], None, []
            for i, y in zip(ids, want):
                put.append(max(y, low) if low is not None else y)
                k = ids.index(i)
                low = put[-1] + (_tall(at[i]) + (_tall(at[ids[k + 1]]) if k + 1 < len(ids) else 0)) / 2 + GAP_Y
            off = sum(p - w for p, w in zip(put, want)) / len(ids) if ids else 0
            mid.update({i: p - off for i, p in zip(ids, put)})
    spot, top = {}, 0
    for n in range(0, len(columns), wide):
        row = [i for ids in columns[n:n + wide] for i in ids]
        up = min(mid[i] - _tall(at[i]) / 2 for i in row)
        spot.update({i: (col[i] % wide * (W + GAP_X), top + mid[i] - _tall(at[i]) / 2 - up) for i in row})
        top += max(mid[i] + _tall(at[i]) / 2 for i in row) - up + GAP_ROW
    moved = [c for c in fixed if c.id in spot]
    dx, dy = (median(c.x - spot[c.id][0] for c in moved), median(c.y - spot[c.id][1] for c in moved)) if len(moved) * 2 > len(joined) else (0, 0)   # the user moved the drawing: go along
    full = [(c.x, c.y, W, _tall(c)) for c in fixed] + [(r["x"], r["y"], r["w"], r["h"]) for r in regions]

    def settle(c: PlacedCard, x: float, y: float) -> None:
        """There, or under what is there already."""
        while hit := next((f for f in full if x < f[0] + f[2] + NEAR and f[0] < x + W + NEAR and y < f[1] + f[3] + NEAR and f[1] < y + _tall(c) + NEAR), None):
            y = hit[1] + hit[3] + GAP_Y
        c.x, c.y = round(x), round(y)
        full.append((c.x, c.y, W, _tall(c)))

    for c in sorted((c for c in free if c.id in spot), key=lambda c: spot[c.id][::-1]):
        settle(c, spot[c.id][0] + dx, spot[c.id][1] + dy)
    alone, under, across = [c for c in free if c.id not in spot], max((f[1] + f[3] for f in full), default=-GAP_ROW) + GAP_ROW, max(3, min(wide, len(columns)))
    left = min((f[0] for f in full), default=0)
    for n, c in enumerate(alone):   # those joined to nothing yet, in rows under the rest
        settle(c, left + n % across * (W + GAP_X), under)
