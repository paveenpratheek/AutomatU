"""Agents draw in the Build Planner (t-b863bda6fc): cards and lines, and the
regions, tunnels and flows of a whole design (t-279fe23933), in designs made for
agents and in no other. The user's own designs are only read.

An agent says what the parts are, what joins them and what is in what, never
where anything goes (t-433bbecb98, t-11fdaa9c8f): arranging.py works that out.
A line between two places drawn apart goes through the tunnel that joins them
(t-c29f4529eb).

In such a design the user can change things too. What the user put there, and
what of an agent's the user moved or changed, no agent changes or removes
(t-7a82dc4984, t-604248bd66). A region, tunnel or flow is known by its name, so
one another agent drew is left alone as well: a name used twice by accident
would move the other's.

What of a call cannot be drawn is said back with why, and the rest is drawn, as
cites.py does. The design's row is held meanwhile, so two agents drawing at once
wait for each other.
"""
from __future__ import annotations

import re

from . import arranging, planner
from .models import (DrawAnswer, DrawCard, DrawFlow, DrawLine, DrawnCard, DrawRegion, DrawStep, DrawTunnel, LineKind, PlacedCard, PlanFlow, PlanGroup,
                     PlanLine, PlanPoint, PlanRegion, PlanTunnel, RefusedDraw)
from .store import db

MAX_BY = 60
USER = planner.USER
SHAPE_OF = {name: shape for shape, name in planner.SHAPES.items()}
COLORS = ("green", "blue", "violet", "amber", "pink", "rust", "black", "grey")   # of the kinds of line, each as rarely used as can be
DASHES = tuple(planner.DASHES)


class No(ValueError):
    """Why one part was not drawn."""


def _name(by: str) -> str:
    by = _flat(by)
    if not by or len(by) > MAX_BY or by.lower() == USER or planner.looks_secret(by):
        raise ValueError(f"by is your own name, such as Claude or Antigravity, at most {MAX_BY} characters")
    return by


def _flat(said: str) -> str:
    return re.sub(r"\s+", " ", said or "").strip()


def _the(said: str, cards: list[PlacedCard]) -> PlacedCard:
    """The card an agent named by its id, its name, or its job and name."""
    want = _flat(said).lower()
    hit = [c for c in cards if c.id.lower() == want] or [c for c in cards if want in (c.method.lower(), f"{c.job} > {c.method}".lower(), planner.path_of(c).lower())]
    if not hit:
        raise No(f"no card called {said!r}")
    if len(hit) > 1:
        raise No(f"{len(hit)} cards are called {said!r}: give the id of one of " + ", ".join(c.id for c in hit))
    return hit[0]


def _named(said: str, things: list, what: str):
    """The region, tunnel, flow or group of this name; none when there is none."""
    want = _flat(said).lower()
    hit = [x for x in things if x.name.lower() == want]
    if len(hit) > 1:
        raise No(f"{len(hit)} {what}s are called {said!r}, so it is not clear which is meant")
    return hit[0] if hit else None


def _next(things: list, letter: str, most: int, what: str) -> str:
    """An id of its own. The page numbers the user's own c1, r1: two made at one moment never have the same (t-8ca5a7ac87)."""
    if len(things) >= most:
        raise No(f"a design holds at most {most} {what}")
    ids = {x.id for x in things}
    return next(f"{letter}{n}" for n in range(1, most + 2) if f"{letter}{n}" not in ids)


def _may(c: PlacedCard, what: str) -> None:
    if not c.by:
        raise No(f"the user put this card there, so only the user can {what} it: ask them")
    if c.edited == USER:
        raise No(f"the user changed this card, so only the user can {what} it now: ask them")


def _may_too(x, by: str, noun: str, what: str) -> None:
    """The same for a region, tunnel or flow, which is the user's also when moved."""
    if not x.by or x.edited or getattr(x, "held", False):
        did = "made" if not x.by else "changed" if x.edited else "moved"
        raise No(f"the user {did} this {noun}, so only the user can {what} it: ask them")
    if x.by != by:
        raise No(f"{x.by} drew a {noun} of this name: give yours another name, or ask {x.by} to {what} it")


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


class _Sheet:
    """The design as it is while one call draws in it."""

    def __init__(self, d: dict, by: str):
        self.by = by
        self.cards, self.lines = [PlacedCard(**c) for c in d["cards"]], [PlanLine(**x) for x in d["lines"]]
        self.kinds, self.regions = [LineKind(**k) for k in d["kinds"]], [PlanRegion(**r) for r in d["regions"]]
        self.tunnels, self.flows, self.groups = [PlanTunnel(**t) for t in d["tunnels"]], [PlanFlow(**f) for f in d["flows"]], [PlanGroup(**g) for g in d["groups"]]
        self.inside, self.around = arranging.nest(self.cards, self.regions)
        self.new: set[str] = set()   # what lies nowhere yet, or goes elsewhere
        self.drawn: dict[str, PlacedCard] = {}
        self.gone: list[str] = []
        self.refused: list[RefusedDraw] = []

    def says(self) -> list:
        return [[x.model_dump() for x in part] for part in (self.cards, self.lines, self.kinds, self.regions, self.tunnels, self.flows, self.groups)]

    def each(self, items, said, fn) -> None:
        for x in items:
            try:
                fn(x)
            except ValueError as e:
                self.refused.append(RefusedDraw(what=said(x), why=str(e)))

    # places and the ways between them

    def places(self) -> dict[str, str]:
        return arranging.places(self.cards, self.regions, self.tunnels, self.inside, self.around, self.new)

    def way(self, a: str, b: str, through: str = "") -> tuple[str, int]:
        """The tunnel a line goes through and the end it goes in by; no tunnel when both cards are in one place."""
        at = self.places()
        p, q = at[a], at[b]
        if p == q:
            if through:
                raise No("both cards are in one place, so it goes through no tunnel")
            return "", 0
        ways = [t for t in self.tunnels if {at[f"{t.id}:0"], at[f"{t.id}:1"]} == {p, q}]
        if through:
            ways = [t for t in ways if t.name.lower() == _flat(through).lower()]
        said = f"{p or 'the main place'} and {q or 'the main place'}"
        if not ways:
            raise No(f"its cards are in two places drawn apart, {said}, and no tunnel{f' called {through!r}' if through else ''} joins them: draw one")
        if len(ways) > 1:
            raise No(f"{len(ways)} tunnels join {said}: say in through which it takes, " + " or ".join(t.name for t in ways))
        return ways[0].id, 0 if at[f"{ways[0].id}:0"] == p else 1

    def shift(self, change) -> None:
        """Something goes elsewhere, and the agents' lines with it, unless one would be left with no way."""
        was = dict(self.inside), dict(self.around), [r.place for r in self.regions], set(self.new)
        change()
        try:
            ways = [self.way(w.a, w.b, next((t.name for t in self.tunnels if t.id == w.t), "") if self._still(w) else "") if w.by and w.b else (w.t, w.e) for w in self.lines]
        except No as e:
            self.inside, self.around, self.new = was[0], was[1], was[3]
            for r, place in zip(self.regions, was[2]):
                r.place = place
            raise No(f"a line would be left with no way: {e}") from None
        for w, (t, e) in zip(self.lines, ways):
            w.t, w.e = t, e

    def _still(self, w: PlanLine) -> bool:
        """Whether the tunnel a line goes through still joins the places of its cards."""
        at = self.places()
        return bool(w.t) and {at[w.a], at[w.b]} == {at[f"{w.t}:0"], at[f"{w.t}:1"]}

    # regions

    def region(self, want: DrawRegion) -> None:
        name = planner._short(want.name, "a region's name")
        if not name:
            raise No("give the region a name")
        self._once("region", name)
        r = _named(name, self.regions, "region")
        if r is not None:
            _may_too(r, self.by, "region", "change")
        outer = self._holder(want.inside) if want.inside is not None or r is None else next((x for x in self.regions if x.id == self.around[r.id]), None)
        if outer is not None and want.place:
            raise No(f"it lies inside {outer.name!r}, so it is in that one's place: leave place out, or give an empty inside to take it out")
        into, place = outer.id if outer else "", self._place(want.place) if want.place is not None else "" if outer or r is None else r.place
        if r is not None and (into, place) == (self.around[r.id], r.place):
            return
        if r is not None and self._put_by_the_user(r.id):
            raise No("the user put something in it where it is, so only the user can move it: ask them")
        up = outer
        while up is not None:
            if up is r:
                raise No("a region cannot lie inside itself")
            up = next((x for x in self.regions if x.id == self.around[up.id]), None)
        if r is None:
            r = PlanRegion(id=_next(self.regions, "ar", planner.MAX_REGIONS, "regions"), name=name, x=0, y=0, w=1, h=1, by=self.by)
            self.regions.append(r)

        def change() -> None:
            self.around[r.id], r.place = into, place
            self.new.add(r.id)
        self.shift(change)

    def _put_by_the_user(self, rid: str) -> bool:
        """Whether a region holds, at any depth, something that is the user's or that the user moved."""
        return (any(self.inside[c.id] == rid and (c.held or not c.by) for c in self.cards)
                or any(self.around[r.id] == rid and (r.held or not r.by or self._put_by_the_user(r.id)) for r in self.regions if r.id != rid))

    def _once(self, what: str, name: str) -> None:
        """Two of one name in one call are a slip: the second would change the first."""
        seen = self.__dict__.setdefault("_seen", set())
        if (what, name.lower()) in seen:
            raise No(f"this call names two {what}s {name!r}: give each a name of its own")
        seen.add((what, name.lower()))

    def _holder(self, said: str | None) -> PlanRegion | None:
        """The region a card or region is to go in; none when it goes in no region."""
        if not _flat(said):
            return None
        r = _named(said, self.regions, "region")
        if r is None:
            raise No(f"no region called {said!r}: draw it in regions")
        if not r.by:
            raise No(f"the user made the region {r.name!r}, so only the user puts things in it: ask them")
        return r

    def _place(self, said: str) -> str:
        """A place as it is written already, whatever the case it is given in."""
        said = planner._short(said, "a place's name")
        return next((r.place for r in self.regions if r.place.lower() == said.lower()), said)

    def unregion(self, said: str) -> None:
        r = _named(said, self.regions, "region")
        if r is None:
            raise No("there is no such region")
        _may_too(r, self.by, "region", "remove")

        def change() -> None:
            up = self.around[r.id]
            for held in (self.inside, self.around):
                held.update({i: up for i, x in held.items() if x == r.id})
            for x in self.regions:
                if self.around[x.id] == "" == up and x.id in within:
                    x.place = r.place
        within = {i for i, x in self.around.items() if x == r.id}
        self.shift(change)
        self.regions.remove(r)
        del self.around[r.id]
        self.gone.append(f"region {r.name}")

    # tunnels

    def tunnel(self, want: DrawTunnel) -> None:
        name = planner._short(want.name, "a tunnel's name")
        if not name:
            raise No("give the tunnel a name")
        self._once("tunnel", name)
        there = set(self.places().values()) | {r.place for r in self.regions if r.by and not self.around[r.id]}
        ends = [self._place(p) for p in want.places]
        for p in ends:
            if p not in there:
                raise No(f"nothing is drawn in {'a place called ' + repr(p) if p else 'the main place'}: give it a region first. There are " + ", ".join(sorted(repr(x) if x else "the main one" for x in there)))
        if ends[0] == ends[1]:
            raise No("a tunnel joins two places")
        t = _named(name, self.tunnels, "tunnel")
        if t is None:
            self.tunnels.append(t := PlanTunnel(id=_next(self.tunnels, "at", planner.MAX_TUNNELS, "tunnels"), name=name, ends=[PlanPoint(x=0, y=0), PlanPoint(x=0, y=0)], at=ends, by=self.by))
            self.new |= {f"{t.id}:0", f"{t.id}:1"}
            return
        _may_too(t, self.by, "tunnel", "change")
        if set(t.at) != set(ends):
            if any(w.t == t.id for w in self.lines):
                raise No("lines go through it, so it stays between its two places: draw another tunnel")
            t.at = ends
            self.new |= {f"{t.id}:0", f"{t.id}:1"}

    def untunnel(self, said: str) -> None:
        t = _named(said, self.tunnels, "tunnel")
        if t is None:
            raise No("there is no such tunnel")
        _may_too(t, self.by, "tunnel", "remove")
        if n := sum(w.t == t.id for w in self.lines):
            raise No(f"{n} line{'s go' if n > 1 else ' goes'} through it: remove {'them' if n > 1 else 'it'} first")
        self.tunnels.remove(t)
        self.gone.append(f"tunnel {t.name}")

    # cards

    def drop(self, said: str) -> None:
        c = _the(said, self.cards)
        _may(c, "remove")
        if any(c.id in (w.a, w.b) and not w.by for w in self.lines):
            raise No("the user drew a line to it, so only the user can remove it: ask them")
        self.cards.remove(c)
        del self.inside[c.id]
        self.lines[:] = [w for w in self.lines if c.id not in (w.a, w.b)]
        self.gone.append(f"{c.id} {c.method}")

    def put(self, want: DrawCard) -> None:
        if want.id:
            was = next((c for c in self.cards if c.id == want.id), None)
            if was is None:
                raise No("no such card: give its id from design(name), such as a7, or no id for a new one")
            _may(was, "change")
            words = _words(want, was)
            if want.region is not None:
                r = self._holder(want.region)
                if (into := r.id if r else "") != self.inside[was.id]:
                    if was.held:
                        raise No("the user put this card where it is, so only the user can move it: ask them")

                    def change() -> None:
                        self.inside[was.id] = into
                        self.new.add(was.id)
                    self.shift(change)
            self.cards[self.cards.index(was)] = c = was.model_copy(update=words)
        else:
            words = _words(want, None)
            same = next((c for c in self.cards if (c.job.lower(), c.method.lower()) == (words["job"].lower(), words["method"].lower())), None)
            if same:
                raise No(f"it is there already, as {same.id}: give that id to change it")
            r = self._holder(want.region)
            self.cards.append(c := PlacedCard(id=_next(self.cards, "a", planner.MAX_CARDS, "cards"), **words))
            self.inside[c.id] = r.id if r else ""
            self.new.add(c.id)
        self.drawn[c.id] = c

    # lines

    def ends(self, x: DrawLine | DrawStep) -> tuple[str, str]:
        a, b = _the(x.source, self.cards).id, _the(x.target, self.cards).id
        if a == b:
            raise No("a line joins two cards")
        return a, b

    def cut(self, x: DrawLine) -> None:
        a, b = self.ends(x)
        hit = [w for w in self.lines if (w.a, w.b) == (a, b)]
        if not hit:
            raise No("there is no such line")
        if any(not w.by for w in hit):
            raise No("the user drew this line, so only the user can remove it: ask them")
        self.lines[:] = [w for w in self.lines if w not in hit]
        self.gone.append(f"{x.source} to {x.target}")

    def wire(self, x: DrawLine) -> None:
        a, b = self.ends(x)
        hit = next((w for w in self.lines if (w.a, w.b, w.p, w.q) == (a, b, "", "")), None)
        if hit is None:
            t, e = self.way(a, b, x.through)
            if len(self.lines) >= planner.MAX_LINES:
                raise No(f"a design holds at most {planner.MAX_LINES} lines")
            self.lines.append(PlanLine(a=a, b=b, k=self.kind(x.means), t=t, e=e, by=self.by))
        elif x.means.strip() or x.through.strip():
            if not hit.by:
                raise No("the user drew this line, so only the user can change it: ask them")
            t, e = self.way(a, b, x.through) if x.through.strip() else (hit.t, hit.e)
            if x.means.strip():
                hit.k = self.kind(x.means)
            hit.t, hit.e = t, e

    def kind(self, means: str) -> str:
        """The kind of line of that name, made when the design has none yet. When
        each colour is taken once, the next kinds are told apart by their dash."""
        means = planner._short(means, "what a line means")
        if not means:
            return ""
        hit = next((k for k in self.kinds if k.name.lower() == means.lower()), None)
        if hit is None:
            if len(self.kinds) >= planner.MAX_KINDS:
                raise No(f"a design holds at most {planner.MAX_KINDS} kinds of line: use one of " + ", ".join(k.name for k in self.kinds))
            looks = [(k.color, k.dash) for k in self.kinds]
            color, dash = min(((c, h) for h in DASHES for c in COLORS), key=lambda x: (looks.count(x), DASHES.index(x[1]), [c for c, _ in looks].count(x[0])))
            self.kinds.append(hit := LineKind(id=_next(self.kinds, "ak", planner.MAX_KINDS, "kinds of line"), name=means, color=color, dash=dash, by=self.by))
        return hit.id

    # flows

    def flow(self, want: DrawFlow) -> None:
        name = planner._short(want.name, "a flow's name")
        if not name:
            raise No("give the flow a name")
        self._once("flow", name)
        f = _named(name, self.flows, "flow")
        if f is not None:
            _may_too(f, self.by, "flow", "change")
        elif not want.steps:
            raise No("give a new flow its steps, in order")
        path = []
        for n, x in enumerate(want.steps or (), 1):
            try:
                a, b = self.ends(x)
            except No as e:
                raise No(f"step {n}: {e}") from None
            line = next((w for w in self.lines if (w.a, w.b) == (a, b)), None)
            if line is None:
                raise No(f"step {n}: no line goes from {x.source} to {x.target}: draw it in lines")
            if any(line is w for w in path):
                raise No(f"step {n}: the line from {x.source} to {x.target} is a step of it already, and a line is one step of a flow")
            path.append(line)
        g = self.group(want.group) if want.group is not None else None
        if f is None:
            self.flows.append(f := PlanFlow(id=_next(self.flows, "af", planner.MAX_FLOWS, "flows"), name=name, by=self.by))
        if g is not None:
            f.g = g
        if path:
            for w in self.lines:
                w.f = {k: v for k, v in w.f.items() if k != f.id}
            for n, w in enumerate(path, 1):
                w.f = {**w.f, f.id: n}

    def group(self, said: str) -> str:
        """The group of that name, made when the design has none yet."""
        name = planner._short(said, "a group's name")
        if not name:
            return ""
        hit = _named(name, self.groups, "group")
        if hit is None:
            self.groups.append(hit := PlanGroup(id=_next(self.groups, "ag", planner.MAX_GROUPS, "groups of flows"), name=name, by=self.by))
        return hit.id

    def unflow(self, said: str) -> None:
        f = _named(said, self.flows, "flow")
        if f is None:
            raise No("there is no such flow")
        _may_too(f, self.by, "flow", "remove")
        self.flows.remove(f)
        for w in self.lines:
            w.f = {k: v for k, v in w.f.items() if k != f.id}
        self.gone.append(f"flow {f.name}")

    # at the end

    def tidy(self) -> None:
        """What an agent made goes with the last that needed it: a kind with its last line, a flow with its last step, a group with its last flow."""
        used = {i for w in self.lines for i in w.f}
        self.kinds = [k for k in self.kinds if not k.by or any(w.k == k.id for w in self.lines)]
        self.flows = [f for f in self.flows if not f.by or f.edited or f.id in used]
        self.groups = [g for g in self.groups if not g.by or g.edited or any(f.g == g.id for f in self.flows)]

    def arrange(self, d: dict) -> None:
        if any(r.by for r in self.regions) or any(t.by for t in self.tunnels):
            arranging.lay(self.cards, self.lines, self.regions, self.tunnels, self.inside, self.around, self.new)
        else:
            arranging.arrange(self.cards, self.lines, d["regions"], self.new)

    def gaps(self) -> list[str]:
        """The steps of agents' flows that start at a card their flow has not reached (t-686243858b)."""
        called, out = {c.id: c.method for c in self.cards}, []
        for f in self.flows:
            reached: set[str] = set()
            for n, w in enumerate(sorted((w for w in self.lines if f.id in w.f), key=lambda w: w.f[f.id]), 1):
                if reached and w.a not in reached and f.by:
                    out.append(f"{f.name}, step {n}: it starts at {called[w.a]}, which no step before it reaches")
                reached |= {w.a, w.b}
        return out


def draw(design: str, by: str, new: bool = False, cards: list[DrawCard] = (), lines: list[DrawLine] = (),
         remove_cards: list[str] = (), remove_lines: list[DrawLine] = (), regions: list[DrawRegion] = (), tunnels: list[DrawTunnel] = (),
         flows: list[DrawFlow] = (), remove_regions: list[str] = (), remove_tunnels: list[str] = (), remove_flows: list[str] = ()) -> DrawAnswer:
    """One drawing by an agent: what goes, then the regions, the tunnels, the cards in them, the lines between those and the flows along the lines."""
    by = _name(by)
    if not (new or cards or lines or regions or tunnels or flows or remove_cards or remove_lines or remove_regions or remove_tunnels or remove_flows):
        raise ValueError("nothing to draw: give cards, lines, regions, tunnels or flows to add, change or remove")
    conn = db()
    with conn.transaction():
        d = planner.make(design, agents=True) if new else planner.design_called(design)
        if not d["agents"]:
            raise ValueError(f"{d['name']!r} is the user's own design, which agents only read. Draw in one made for agents: give a new name and new=true")
        conn.execute("SELECT id FROM plan_design WHERE id = %s FOR UPDATE", (d["id"],))
        d = planner.design(d["id"])   # as it is now that no one else can change it
        s = _Sheet(d, by)
        before, joins, called = s.says(), lambda x: f"{x.source} to {x.target}", lambda what: lambda x: f"{what} {x if isinstance(x, str) else x.name}"
        s.each(remove_flows, called("flow"), s.unflow)
        s.each(remove_lines, joins, s.cut)
        s.each(remove_cards, str, s.drop)
        s.each(remove_tunnels, called("tunnel"), s.untunnel)
        s.each(remove_regions, called("region"), s.unregion)
        s.each(regions, called("region"), s.region)
        s.each(tunnels, called("tunnel"), s.tunnel)
        s.each(cards, lambda c: c.id or c.name or "a card with no name", s.put)
        s.each(lines, joins, s.wire)
        s.each(flows, called("flow"), s.flow)
        s.tidy()
        s.arrange(d)
        if before != s.says():
            d = planner.save(d["id"], d["rev"], d["name"], s.cards, s.lines, s.regions, s.kinds, s.flows, None, s.tunnels, s.groups, by=by)
    joined, names = {i for w in d["lines"] for i in (w["a"], w["b"])}, lambda ids: [f"{c['id']} {c['method']}" for c in d["cards"] if c["id"] in ids]
    return DrawAnswer(design=d["name"], made=new, drawn=[DrawnCard(id=c.id, name=c.method) for c in s.drawn.values()], removed=s.gone, refused=s.refused,
                      cards=len(d["cards"]), lines=len(d["lines"]), regions=len(d["regions"]), tunnels=len(d["tunnels"]), flows=len(d["flows"]),
                      not_joined=names({c["id"] for c in d["cards"]} - joined),
                      not_matching=[f"{x.source} to {x.target}: {x.why}" for x in planner.for_agent(d["name"]).lines if x.matches is False],
                      in_no_region=names({c["id"] for c in d["cards"] if not planner.region_of(c, d["regions"])}) if d["regions"] else [], flow_gaps=s.gaps())
