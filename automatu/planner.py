"""The Build Planner (t-4350e5719a): the architecture of projects already built,
kept as cards the user imports into a new design, places in a space and
connects - instead of discussing the same design again.

A card is named by its path, project > job > method > tools (t-861054f778). The
job says what it can stand in for: a card is swapped for another with the same
job, and what one gives is compared with what the next takes - a line that does
not match is marked, never refused (t-cb5d066e79).

A card placed in a design is the design's own copy. Where it came from is
written here, from the library, when it is first placed, and no save of a
design ever writes a library card (t-9b763d34c1).

A card can carry the protocols it is joined through, MCP, A2A and ACP, each with its
options, and a line can leave one of them for another card (t-9d737027b0). Where
a bearer token is kept is written there, never the token (t-15abc68b56).

An MCP says what it is on its card: a client, which only calls; a server, which
only answers; or a host, which agents connect to and which connects on to others
(t-1fe58d8ce1). A line can end at a protocol too (t-70852f365b), and one that
goes against a role is marked, never refused (t-4060fbece0).

A design can have regions, named areas that show which system each card belongs
to (t-f38685b4c8). A card is in one by lying in it (t-e521152d53).

A line can be of a kind the user made, drawn in its colour and dash, whose name
says what passes along it (t-b21c8e1989). A design can have flows, layers of some
of its lines in order; a line keeps its step in each itself (t-9e689d8498).

A card cites the plan boxes it stands for. They start as the library's, and are
changed only through cites.py, never by a save (t-c43d2d694d).

A design can be made for agents, which draw in it through drawing.py; no other
design is ever changed by an agent (t-b863bda6fc).
"""
from __future__ import annotations

import json
import re

import psycopg
from psycopg.types.json import Jsonb

from .models import DesignAnswer, DesignCard, DesignFlow, DesignLine, LibraryCard, LineKind, PlacedCard, PlanFlow, PlanGroup, PlanLine, PlanRegion, PlanTunnel, Protocol
from .security_wall import REAL_PASS_RX
from .store import db

MAX_CARDS, MAX_LINES, MAX_NAME, MAX_PROTOCOLS, MAX_TOOLS, MAX_REGIONS, MAX_KINDS, MAX_FLOWS, MAX_TUNNELS, MAX_GROUPS = 200, 600, 120, 8, 200, 60, 24, 24, 24, 24
FACE = (224, 92)   # a card's face on the page, as web/regions.js has it
_FIELDS = "id, project, job, method, tools, works_on, takes, gives, finds, boxes, protocols"
ROLES = {"MCP": {"client": "it only calls", "server": "it only answers",
         "host": "agents connect to it and it connects on - in MCP's terms a server to them and a host to what it reaches"},   # t-02da4bc986
         "ACP": {"client": "it starts an agent and sends it prompts", "agent": "a client starts it, and it answers"}}   # t-6210cbf1fa
CARRIED = {"MCP": ("stdio", "sse", "http"), "ACP": ("stdio", "http")}   # the types each can have (t-22618e5109)
LISTED = {"MCP": "tools", "A2A": "skills", "ACP client": "starts", "ACP": "starts", "ACP agent": "runs as"}   # what its tools are
SHAPES = {"": "step", "store": "data store", "files": "files", "person": "person or agent"}   # by their names in web/shapes.js
DASHES = {"solid": "solid", "dash": "dashed", "dot": "dotted", "dashdot": "dash and dot"}
TYPES = {"stdio": "stdio", "sse": "SSE", "http": "Streamable HTTP"}
USER = "user"   # who changed an agent's card, when it was the user


class Stale(ValueError):
    """The design was saved elsewhere since this copy of it was read."""


def path_of(card) -> str:
    """project > job > method > tools, leaving out what is not said. A card for a
    whole project is named by it once."""
    project = "" if card.project == card.method else card.project
    return " > ".join(x for x in (project, card.job, card.method, card.tools) if x)


# ------------------------------------------------------------- the cards

def _clean(text: str, what: str, need: bool = True) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if need and not text:
        raise ValueError(f"a card needs its {what}")
    if ">" in text:
        raise ValueError(f"a card's {what} cannot hold '>', which parts its path: {text!r}")
    if len(text) > MAX_NAME:
        raise ValueError(f"a card's {what} is a name, at most {MAX_NAME} characters: {text[:40]!r}...")
    return text


def looks_secret(text: str) -> bool:
    """Whether the words hold a token itself and not the name of its place: a
    demo pass, or a long run mixing letters and digits that is not an
    environment variable's name. web/planner.js judges the same way."""
    if REAL_PASS_RX.search(text):
        return True
    return any(re.search(r"\d", x) and re.search(r"[A-Za-z]", x) and not re.fullmatch(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+", x)
               for x in re.findall(r"[A-Za-z0-9_-]{20,}", text))


def _short(text: str, what: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > MAX_NAME:
        raise ValueError(f"{what} is at most {MAX_NAME} characters: {text[:40]!r}...")
    return text


def _protocols(given: list[Protocol]) -> list[dict]:
    """A card's protocols as they are stored."""
    if len(given) > MAX_PROTOCOLS:
        raise ValueError(f"a card carries at most {MAX_PROTOCOLS} protocols")
    out = []
    for n, p in enumerate(given, 1):
        if len(p.tools) > MAX_TOOLS:
            raise ValueError(f"a protocol names at most {MAX_TOOLS} tools")
        kind = p.type if p.type in CARRIED.get(p.kind, ()) else ""
        bearer = p.bearer and kind != "stdio"   # a process on this PC has no header to carry one (t-306b6ea05a)
        token = _short(p.token, "where a token is kept") if bearer else ""
        if looks_secret(token):
            raise ValueError("write where the bearer token is kept, such as AUTOMATU_TOKEN, never the token itself")
        out.append({"id": _short(p.id, "a protocol's id") or f"p{n}", "kind": p.kind, "role": p.role if p.role in ROLES.get(p.kind, {}) else "", "name": _short(p.name, "a server's name"), "type": kind, "bearer": bearer, "token": token,
                    "tools": [t for t in (_short(t, "a tool's name") for t in p.tools) if t]})
    if len({p["id"] for p in out}) != len(out):
        raise ValueError("two protocols on a card have the same id")
    return out


def add_cards(cards: list[LibraryCard]) -> dict:
    """Adds cards to the library, all or none. One with the same path as a card
    already there brings that card up to date; designs keep their copies."""
    rows = []
    for c in cards:
        for ref in c.boxes:
            if not re.match(r"^h:[^/]+/[^/]+/.+", ref):
                raise ValueError(f"a card's boxes are hex refs, h:<canvas>/<totem id>/<box>: {ref!r}")
        rows.append((_clean(c.project, "project"), _clean(c.job, "job"), _clean(c.method, "method"), _clean(c.tools, "tools", False),
                     _clean(c.works_on, "works_on", False), *(json.dumps([_clean(x, k) for x in v]) for k, v in
                                                             (("takes", c.takes), ("gives", c.gives), ("finds", c.finds))), json.dumps(c.boxes), json.dumps(_protocols(c.protocols))))
    added = updated = 0
    conn = db()
    with conn.transaction():
        for r in rows:
            new = conn.execute(
                "INSERT INTO plan_card (project, job, method, tools, works_on, takes, gives, finds, boxes, protocols) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (project, job, method, tools) DO UPDATE SET "
                "works_on = EXCLUDED.works_on, takes = EXCLUDED.takes, gives = EXCLUDED.gives, finds = EXCLUDED.finds, "
                "boxes = EXCLUDED.boxes, protocols = EXCLUDED.protocols RETURNING (xmax = 0)", r).fetchone()[0]
            added, updated = added + bool(new), updated + (not new)
    return {"added": added, "updated": updated}


def cards(query: str = "") -> list[LibraryCard]:
    """The library, by job. With a query, the cards holding every word of it in
    their names, what they work on, or what they are found by."""
    out = [LibraryCard(**dict(zip(_FIELDS.split(", "), r)))
           for r in db().execute(f"SELECT {_FIELDS} FROM plan_card ORDER BY lower(job), lower(project), lower(method), id")]
    words = re.findall(r"\w+", query.lower())
    return [c for c in out if all(w in _said(c) for w in words)]


def _said(c: LibraryCard) -> str:
    return " ".join([path_of(c), c.works_on, *c.takes, *c.gives, *c.finds, *(w for p in c.protocols for w in (p.kind, p.name, *p.tools))]).lower()


# ------------------------------------------------------------- the designs

def designs() -> list[dict]:
    return [{"id": i, "name": n, "cards": k, "saved_at": at.isoformat(), "agents": a} for i, n, k, at, a in db().execute(
        "SELECT id, name, jsonb_array_length(cards), saved_at, agents FROM plan_design WHERE removed_at IS NULL ORDER BY lower(name)")]


def design(design_id: int) -> dict:
    r = db().execute("SELECT id, name, cards, lines, rev, saved_at, regions, kinds, flows, tunnels, groups, agents FROM plan_design WHERE id = %s AND removed_at IS NULL",
                     (design_id,)).fetchone()
    if r is None:
        raise ValueError("no such design: it was removed, or never made")
    return {"id": r[0], "name": r[1], "cards": r[2], "lines": r[3], "rev": r[4], "saved_at": r[5].isoformat(), "regions": r[6], "kinds": r[7], "flows": r[8], "tunnels": r[9], "groups": r[10], "agents": r[11]}


def _design_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name or "").strip()
    if not name:
        raise ValueError("name the design")
    if len(name) > MAX_NAME:
        raise ValueError(f"a design's name is at most {MAX_NAME} characters")
    return name


def make(name: str, agents: bool = False) -> dict:
    name = _design_name(name)
    try:
        i = db().execute("INSERT INTO plan_design (name, agents) VALUES (%s, %s) RETURNING id", (name, agents)).fetchone()[0]
    except psycopg.errors.UniqueViolation:
        raise ValueError(f"there is a design called {name!r} already") from None
    return design(i)


def copy(design_id: int, name: str) -> dict:
    """The whole design again under another name, with the plan boxes its cards
    cite and who cited each (t-e60be6a841). The two have nothing in common after.
    One of an agents' design is the user's own (t-4556a35055)."""
    name = _design_name(name)
    try:
        row = db().execute("INSERT INTO plan_design (name, cards, lines, regions, kinds, flows, tunnels, groups, once) SELECT %s, cards, lines, regions, kinds, flows, tunnels, groups, once "
                           "FROM plan_design WHERE id = %s AND removed_at IS NULL RETURNING id", (name, design_id)).fetchone()
    except psycopg.errors.UniqueViolation:
        raise ValueError(f"there is a design called {name!r} already") from None
    if row is None:
        raise ValueError("no such design: it was removed, or never made")
    return design(row[0])


def _lean(x, *more: str) -> dict:
    """As it is stored: who drew it, and what follows from that, only where there is something to say."""
    d = x.model_dump()
    return {k: v for k, v in d.items() if v or k not in ("by", "edited", "held", "place", "at", *more)}


def _whose(now: list[dict], before: list[dict], says=lambda x, was: x, spot: tuple[str, ...] = (), there=lambda was: was) -> list[dict]:
    """After a save from the page of an agents' design: who drew each region,
    tunnel, flow or group is as it was, and one of an agent's that the user moved
    or changed is marked so (t-604248bd66). `says` gives what it says, `spot` names
    where it is, and `there` gives it where it would be had the user not touched it."""
    old = {x["id"]: x for x in before}
    out = []
    for x in now:
        was = old.get(x["id"])
        if was is not None:
            x = {k: v for k, v in x.items() if k not in ("by", "edited", "held", "place", "at")} | {k: was[k] for k in ("by", "edited", "held", "place", "at") if was.get(k)}
            words = lambda y, then: {k: v for k, v in says(y, then).items() if k not in ("by", "edited", "held", "place", "at", *spot)}
            if was.get("by") and words(x, False) != words(was, True):
                x["edited"] = USER
            if was.get("by") and any(x[k] != there(was)[k] for k in spot):
                x["held"] = True
        out.append(x)
    return out


def _along(before: list[dict], now: list[dict]):
    """How far what lay at a point went along with the innermost region round it,
    when the user moved that one: then it was not moved by itself (t-604248bd66)."""
    at = {r["id"]: r for r in now}

    def went(x: float, y: float, but: str = "") -> tuple[float, float]:
        own = next((r for r in before if r["id"] == but), None)
        round_it = [r for r in before if r["x"] <= x <= r["x"] + r["w"] and r["y"] <= y <= r["y"] + r["h"] and (own is None or r["w"] * r["h"] > own["w"] * own["h"])]
        r = min(round_it, key=lambda r: r["w"] * r["h"], default=None)
        return (at[r["id"]]["x"] - r["x"], at[r["id"]]["y"] - r["y"]) if r and r["id"] in at else (0, 0)
    return went


def _regions(given: list[PlanRegion]) -> list[dict]:
    """A design's regions as they are stored."""
    if len(given) > MAX_REGIONS:
        raise ValueError(f"a design holds at most {MAX_REGIONS} regions")
    if len({r.id for r in given}) != len(given):
        raise ValueError("two regions in the design have the same id")
    return [{**_lean(r), "id": _short(r.id, "a region's id"), "name": _short(r.name, "a region's name") or "Region"} for r in given]


def _kinds(given: list[LineKind]) -> list[dict]:
    """A design's kinds of line as they are stored."""
    if len(given) > MAX_KINDS:
        raise ValueError(f"a design holds at most {MAX_KINDS} kinds of line")
    out = [{**k.model_dump(exclude=None if k.by else {"by"}), "id": _short(k.id, "a kind's id"), "name": _short(k.name, "what a line means") or "Line"} for k in given]
    if "" in {k["id"] for k in out} or len({k["id"] for k in out}) != len(out):
        raise ValueError("each kind of line needs an id of its own")
    return out


def _flows(given: list[PlanFlow], groups: set[str] = frozenset()) -> list[dict]:
    """A design's flows as they are stored, each with the group it is in, if any (t-97e9ccf5c9)."""
    if len(given) > MAX_FLOWS:
        raise ValueError(f"a design holds at most {MAX_FLOWS} flows")
    out = [{**_lean(f, "g"), "id": _short(f.id, "a flow's id"), "name": _short(f.name, "a flow's name") or "Flow"} for f in given]
    if "" in {f["id"] for f in out} or len({f["id"] for f in out}) != len(out):
        raise ValueError("each flow needs an id of its own")
    if any(f.get("g", "") not in groups | {""} for f in out):
        raise ValueError("a flow is in a group the design does not have")
    return out


def _groups(given: list[PlanGroup]) -> list[dict]:
    """The groups a design's flows are kept in (t-244b4087f4)."""
    if len(given) > MAX_GROUPS:
        raise ValueError(f"a design holds at most {MAX_GROUPS} groups of flows")
    out = [{**_lean(g), "id": _short(g.id, "a group's id"), "name": _short(g.name, "a group's name") or "Group"} for g in given]
    if "" in {g["id"] for g in out} or len({g["id"] for g in out}) != len(out):
        raise ValueError("each group needs an id of its own")
    return out


def _tunnels(given: list[PlanTunnel]) -> list[dict]:
    """A design's tunnels as they are stored."""
    if len(given) > MAX_TUNNELS:
        raise ValueError(f"a design holds at most {MAX_TUNNELS} tunnels")
    out = [{**_lean(t), "id": _short(t.id, "a tunnel's id"), "name": _short(t.name, "a tunnel's name") or "Tunnel"} for t in given]
    if "" in {t["id"] for t in out} or len({t["id"] for t in out}) != len(out):
        raise ValueError("each tunnel needs an id of its own")
    return out


def region_of(card: dict, regions: list[dict]) -> str:
    """The regions a card lies in, the outer one first, by the middle of its face."""
    x, y = card.get("x", 0) + FACE[0] / 2, card.get("y", 0) + FACE[1] / 2
    inside = [r for r in regions if r["x"] <= x <= r["x"] + r["w"] and r["y"] <= y <= r["y"] + r["h"]]
    return " > ".join(r["name"] for r in sorted(inside, key=lambda r: -r["w"] * r["h"]))


def save(design_id: int, rev: int, name: str, placed: list[PlacedCard], lines: list[PlanLine], regions: list[PlanRegion] | None = None,
         kinds: list[LineKind] | None = None, flows: list[PlanFlow] | None = None, back: list[str] | None = None,
         tunnels: list[PlanTunnel] | None = None, groups: list[PlanGroup] | None = None, by: str = "") -> dict:
    """The design as it stands on the page, or as the agent named by `by` drew it. The library is only read."""
    if len(placed) > MAX_CARDS or len(lines) > MAX_LINES:
        raise ValueError(f"a design holds at most {MAX_CARDS} cards and {MAX_LINES} lines")
    name = _design_name(name)
    ids = [c.id for c in placed]
    if len(set(ids)) != len(ids):
        raise ValueError("two cards in the design have the same id")
    conn = db()
    with conn.transaction():
        row = conn.execute("SELECT rev, cards, lines, kinds, flows, once, tunnels, groups, agents, regions FROM plan_design WHERE id = %s AND removed_at IS NULL FOR UPDATE", (design_id,)).fetchone()
        if row is None:
            raise ValueError("no such design: it was removed, or never made")
        if row[0] != rev:
            raise Stale("this design was changed in another window since it was opened here")
        before = {c["id"]: c for c in row[1]}
        cited = {b for c in row[1] for b in c.get("boxes", [])}
        areas = row[9] if regions is None else _regions(regions)
        went = _along(row[9], areas)
        out = [_kept(c, before.get(c.id), cited | set(row[5]), c.id in (back or []), by, row[8], went) for c in placed]
        stay = {(c["id"], c["card"]) for c in out}
        once = sorted(set(row[5]) | {b for c in row[1] if (c["id"], c.get("card")) not in stay for b in c.get("boxes", [])})
        carried = {(c["id"], p["id"]) for c in out for p in c["protocols"]}
        made = row[3] if kinds is None else _kinds(kinds)
        known = {k["id"] for k in made}
        sets = row[7] if groups is None else _groups(groups)
        held = {g["id"] for g in sets}
        layers = [f if f.get("g", "") in held else {k: v for k, v in f.items() if k != "g"} for f in row[4]] if flows is None else _flows(flows, held)
        named = {f["id"] for f in layers}
        dug = row[6] if tunnels is None else _tunnels(tunnels)
        ways = {t["id"] for t in dug}
        was = {(x["a"], x["b"], x.get("p", ""), x.get("q", "")): x for x in row[2]}
        seen, wires = set(), []
        for ln in lines:
            if ln.t and ln.t not in ways:
                raise ValueError("a line goes through a tunnel the design does not have")
            if ln.a not in ids or (ln.b not in ids and not (ln.t and not ln.b)):
                raise ValueError("a line joins two cards of the design")
            if ln.p and (ln.a, ln.p) not in carried:
                raise ValueError("a line leaves a protocol its card does not carry")
            if ln.q and (ln.b, ln.q) not in carried:
                raise ValueError("a line ends at a protocol its card does not carry")
            key = (ln.a, ln.b, ln.p, ln.q, ln.t, ln.n if ln.t and not ln.b else 0)
            if ln.a != ln.b and key not in seen:
                seen.add(key)
                old = was.get((ln.a, ln.b, ln.p, ln.q), {})
                kind = old.get("k", "") if kinds is None else ln.k
                steps = old.get("f", {}) if flows is None else ln.f
                if not set(steps) <= named or any(not 0 < n < 100_000 for n in steps.values()):
                    raise ValueError("a line is in a flow the design does not have")
                if kind and kind not in known:
                    raise ValueError("a line is of a kind the design does not have")
                wires.append({"a": ln.a, "b": ln.b, **({"p": ln.p} if ln.p else {}), **({"q": ln.q} if ln.q else {}), **({"k": kind} if kind else {}), **({"f": steps} if steps else {}),
                              **({"t": ln.t, "e": ln.e} if ln.t else {}), **({"n": ln.n or 1} if ln.t and not ln.b else {}), **({"by": ln.by} if ln.by else {})})
        if row[8] and not by:
            shifted = lambda p, by_: {**p, "x": p["x"] + by_[0], "y": p["y"] + by_[1]}
            area_there = lambda r: shifted(r, went(r["x"] + r["w"] / 2, r["y"] + r["h"] / 2, r["id"]))
            ends_there = lambda t: {**t, "ends": [shifted(p, went(p["x"] + FACE[0] / 2, p["y"] + FACE[1] / 2)) for p in t["ends"]]}   # the point web/regions.js takes for an end's
            path = lambda f, then: {**f, "steps": [(x["a"], x["b"], x.get("p", ""), x.get("q", "")) for _, x in sorted(((x["f"][f["id"]], x) for x in (row[2] if then else wires) if f["id"] in x.get("f", {})), key=lambda s: s[0])]}
            areas, dug = _whose(areas, row[9], spot=("x", "y", "w", "h"), there=area_there), _whose(dug, row[6], spot=("ends",), there=ends_there)
            layers, sets = _whose(layers, row[4], path), _whose(sets, row[7])
        try:
            conn.execute("UPDATE plan_design SET name = %s, cards = %s, lines = %s, regions = %s, kinds = %s, flows = %s, once = %s, tunnels = %s, groups = %s, rev = rev + 1, saved_at = now() WHERE id = %s",
                         (name, json.dumps(out), json.dumps(wires), Jsonb(areas), Jsonb(made), Jsonb(layers), Jsonb(once), Jsonb(dug), Jsonb(sets), design_id))
        except psycopg.errors.UniqueViolation:
            raise ValueError(f"there is a design called {name!r} already") from None
    return design(design_id)


def _drawn(d: dict, before: dict | None, back: bool, by: str, agents: bool, went) -> dict:
    """Who drew a card and who changed it since, told from how it was. The page
    never says so itself, except of a card its undo brought back."""
    if before is None:
        return {"by": by, "edited": "", "held": agents and not by} if by or not back else {"held": agents}
    was = PlacedCard(**before)
    old = {**was.model_dump(include={"job", "method", "tools", "works_on", "takes", "gives", "shape"}), "protocols": [p.model_dump() for p in was.protocols]}
    edited = was.edited
    if any(d[k] != v for k, v in old.items()):
        edited = "" if not was.by or by == was.by else by or USER
    dx, dy = went(was.x + FACE[0] / 2, was.y + FACE[1] / 2)
    return {"by": was.by, "edited": edited, "held": was.held or (agents and not by and (d["x"], d["y"]) != (was.x + dx, was.y + dy))}


def _kept(c: PlacedCard, before: dict | None, cited: set[str], back: bool = False, by: str = "", agents: bool = False, went=lambda x, y: (0, 0)) -> dict:
    """One placed card as it is stored. Where it came from is the library's word
    at the moment it was placed or swapped in, never the page's. Of the boxes a
    new card brings, only those the design cites, or a card gone from it cited,
    are taken: it is a duplicate of a card there, or one that undo brought back,
    which has those it had and no others."""
    d = c.model_dump()
    for k in ("job", "method"):
        d[k] = _clean(d[k], k)
    for k in ("tools", "works_on"):
        d[k] = _clean(d[k], k, False)
    d["takes"], d["gives"] = [_clean(x, "takes") for x in c.takes], [_clean(x, "gives") for x in c.gives]
    d["protocols"] = _protocols(c.protocols)
    same = before if before and before.get("card") == c.card else None   # one swapped for another is the user's
    d.update(_drawn(d, same, back, by, agents, went))
    if same:
        return {**d, **{k: before[k] for k in ("project", "was", "boxes")}, "cited": before.get("cited") or {}}
    brought = [] if before and not back else [b for b in dict.fromkeys(c.boxes) if b in cited]
    by = {b: w for b, w in c.cited.items() if b in brought}
    if c.card is None:
        return {**d, "project": "", "was": "", "boxes": brought, "cited": by}
    row = db().execute(f"SELECT {_FIELDS} FROM plan_card WHERE id = %s", (c.card,)).fetchone()
    if row is None:
        raise ValueError("the card it was made from is not in the library")
    lib = LibraryCard(**dict(zip(_FIELDS.split(", "), row)))
    return {**d, "project": lib.project, "was": path_of(lib), "boxes": brought if back else list(dict.fromkeys([*lib.boxes, *brought])), "cited": by}


def remove(design_id: int) -> None:
    """Off the list; its row stays in the store."""
    design(design_id)
    db().execute("UPDATE plan_design SET removed_at = now() WHERE id = %s", (design_id,))


# ------------------------------------------------------------- for an agent

_READ_ONLY_HOW = "This is for the user to decide on: change nothing. Only when the user asks for the cards' plan boxes to be cited, use cite."
_AGENTS_HOW = ("This design was made for agents: change it with draw, by the cards' ids, when the user asked for it to be drawn. drawn_by says which agent drew a card. "
               "One with no drawn_by, or changed_by user, is the user's: ask before it is changed. So are the regions, tunnels and flows the user made, moved or changed: draw says which.")
HOW = ("For each card, open the boxes behind it with box(<its ref's box name>, canvas, words_only=true), then the decisions they cite with "
       "GitX's gitx_thought. Then say of each card whether it fits this design, fits with changes, or does not fit, and why - look at what it "
       "works on first: a method made for database tables may not suit documents or code. Say what the design is missing, and which lines do "
       "not match. A line through MCP, A2A or ACP joins two systems over that protocol: say whether its type suits where each one runs, whether the "
       "tools it names exist, and whether it needs a bearer token it does not name a place for. An MCP client only calls, a server only answers, and a host does both: ask of a host whether its program can connect on today, or whether that has to be built. ACP is the Agent Client Protocol: a client, an app, starts a coding agent such as Claude and sends it prompts. A region names the system its cards belong to: of a line between two regions, ask what carries it when it names no protocol. What a line means is the user's own word for what passes along it: say where that does not suit the two cards. A tunnel only joins two places of the drawing: a line through it truly goes from its source to its target, and one that is loose is not finished. A flow is one path the user drew through the design, step by step: follow each from its first step to its last, and say where the next step does not start at a card the flow has reached, what is missing on the way, and which step the code does not do. A card's kind says whether it does a job, stores data, is files, or is a person or agent. A card marked changed is no longer what was built. ")


def matches(gives: list[str], takes: list[str]) -> bool | None:
    """Whether what one card gives is something the next takes; None when either does not say."""
    if not gives or not takes:
        return None
    return bool({g.lower() for g in gives} & {t.lower() for t in takes})


def against(out: Protocol | None, into: Protocol | None) -> str:
    """Why a line over these protocols cannot work; empty when nothing speaks
    against it. web/planner.js judges the same way (t-4060fbece0)."""
    if out and out.role == "agent":
        return "it leaves an ACP agent, which a client starts; it starts none itself"
    if into and into.kind == "ACP" and into.role == "client":
        return "it ends at an ACP client, which starts the agent; nothing connects to it"
    if out and out.role == "server":
        return "it leaves an MCP server, which only answers; a host can connect on"
    if into and into.role == "client":
        return "it ends at an MCP client, which only calls; nothing connects to it"
    if out and into and out.kind != into.kind:
        return f"{out.kind} and {into.kind} do not speak to each other"
    return ""


def _called(p: Protocol | None) -> str:
    return f"{p.kind} {p.role}".strip() if p else ""


def protocol_said(p: Protocol) -> str:
    """MCP automatu, server: it only answers, Streamable HTTP, bearer token kept in AUTOMATU_TOKEN, tools: ask, read"""
    token = (f"bearer token kept in {p.token}" if p.token else "bearer token, place not said") if p.bearer else ""
    tools = f"{LISTED.get(_called(p), LISTED[p.kind])}: {', '.join(p.tools)}" if p.tools else ""
    return ", ".join(x for x in (f"{p.kind} {p.name}".strip(), f"{p.role}: {ROLES[p.kind][p.role]}" if p.role else "", TYPES.get(p.type, ""), token, tools) if x)


def _step(ln: DesignLine) -> str:
    """Memory > Cache to System > Place: Vectors, through MCP client, into MCP server"""
    over = ", ".join(x for x in (ln.means, f"through {ln.through}" if ln.through else "", f"into {ln.into}" if ln.into else "", f"by the tunnel {ln.tunnel}" if ln.tunnel else "") if x)
    return f"{ln.source} to {ln.target or 'nothing yet'}" + (f": {over}" if over else "")


def design_called(name: str) -> dict:
    """The design of this name, in any case."""
    listed = designs()
    hit = [d for d in listed if d["name"].lower() == name.strip().lower()]
    if not hit:
        raise ValueError(f"no design called {name!r} - there are: " + (", ".join(d["name"] for d in listed) or "none yet"))
    return design(hit[0]["id"])


def for_agent(name: str = "") -> DesignAnswer:
    """One design in words, for an agent asked whether it holds together."""
    listed = designs()
    if not name.strip():
        return DesignAnswer(designs=[d["name"] for d in listed])
    d = design_called(name)
    placed = {c["id"]: PlacedCard(**c) for c in d["cards"]}
    say = {i: path_of(c) or c.method for i, c in placed.items()}
    joined = {x for ln in d["lines"] for x in (ln["a"], ln["b"])}
    means = {k["id"]: k["name"] for k in d["kinds"]}
    dug = {t["id"]: t["name"] for t in d["tunnels"]}
    lines = []
    for ln in d["lines"]:
        by = {"means": means.get(ln.get("k"), ""), "tunnel": dug.get(ln.get("t"), "")}
        if not ln["b"]:
            lines.append(DesignLine(source=say[ln["a"]], target="", why="loose at the other side of the tunnel: it is joined to no card yet", **by))
            continue
        a, b = placed[ln["a"]], placed[ln["b"]]
        out, into = (next((p for p in c.protocols if p.id == ln.get(k)), None) for c, k in ((a, "p"), (b, "q")))
        if out or into:   # joined over a protocol: what they give and take is not compared (t-da7ff76f72)
            why = against(out, into)
            lines.append(DesignLine(source=say[ln["a"]], target=say[ln["b"]], **by, through=_called(out), into=_called(into), matches=False if why else None, why=why))
            continue
        ok = matches(a.gives, b.takes)
        lines.append(DesignLine(source=say[ln["a"]], target=say[ln["b"]], **by, matches=ok,
                                why="" if ok else "one of them does not say" if ok is None else
                                f"gives {', '.join(a.gives)}; takes {', '.join(b.takes)}"))
    sets = {g["id"]: g["name"] for g in d.get("groups", [])}
    flows = [DesignFlow(name=f["name"], group=sets.get(f.get("g", ""), ""), steps=[_step(lines[x]) for _, x in sorted(((ln["f"][f["id"]], i) for i, ln in enumerate(d["lines"]) if f["id"] in ln.get("f", {})))])
             for f in d["flows"]]
    through = {t: [x for x in d["lines"] if x.get("t") == t] for t in dug}
    return DesignAnswer(
        tunnels=[f"{dug[t]}: {len(x)} lines" + (f", between {' and '.join(p or 'the main place' for p in at)}" if (at := next((y.get("at") for y in d["tunnels"] if y["id"] == t), None)) else "") + (f", {sum(not y['b'] for y in x)} of them loose" if any(not y["b"] for y in x) else "") for t, x in through.items()], flows=flows, designs=[x["name"] for x in listed], name=d["name"], agents=d["agents"], saved_at=d["saved_at"], lines=lines, how_to_use=HOW + (_AGENTS_HOW if d["agents"] else _READ_ONLY_HOW), regions=[r["name"] + (f", in the place {r['place']}" if r.get("place") else "") for r in d["regions"]],
        kinds=[f"{k['name']} ({k['color']}, {DASHES[k['dash']]})" for k in d["kinds"]],
        cards=[DesignCard(id=i, path=say[i], kind=SHAPES[c.shape], region=region_of(c.model_dump(), d["regions"]), came_from=c.was or (f"drawn by {c.by}" if c.by else "the user's own card"), drawn_by=c.by, changed_by=c.edited, changed=bool(c.was) and c.was != say[i], works_on=c.works_on,
                          takes=c.takes, gives=c.gives, boxes=c.boxes, cited=c.cited,
                          protocols=[protocol_said(p) for p in c.protocols], joined=i in joined) for i, c in placed.items()])
