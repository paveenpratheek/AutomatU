"""Where the cards of an agents' drawing go (t-433bbecb98), and the regions and
tunnels round them (t-11fdaa9c8f). An agent says what the parts are, what joins
them and what is in what; every spot and size is worked out here.

spread() puts any number of boxes, joined by lines, in columns left to right
along the lines, and goes on in a next row when that gets too wide to read
(t-2cf93ec52e). arrange() does it with cards. lay() does it from the inside out:
the cards and regions in a region, then the regions, loose cards and tunnel ends
of a place, then the places, far apart.

What the user put, moved or drew stays where it is, and nothing is put on it.
"""
from __future__ import annotations

from math import ceil, sqrt
from statistics import median

from . import planner
from .models import PlacedCard, PlanLine, PlanRegion, PlanTunnel

W, H, ROW = planner.FACE[0], planner.FACE[1], 30   # a card's face, and one protocol under it, as web/planner.js has them
GAP_X, GAP_Y, NEAR, GAP_ROW = 88, 44, 24, 96
ROOM = (1000, 620)   # about what a screen shows of a design at its full size
PAD, NAME = 32, 34   # round what a region holds, and its name above it, as web/regions.js has it
WIDE_X, WIDE_Y = 150, 90   # between regions
FAR = 1000   # between places: web/tunnels.js takes what is nearer than 520 for one place
END, END_ROOM = 72, 150   # a tunnel's end, and the room its name takes
Box = tuple[float, float, float, float]


def tall(c: PlacedCard) -> int:
    return H + ROW * len(c.protocols)


def _columns(ids: list[str], nexts: dict[str, list[str]]) -> dict[str, int]:
    """Each one's column: past every one that comes before it. A line that goes
    back round a loop is not counted: which one that is follows from the order they
    were drawn in, as an agent tells a loop from its start. One that only gives stands next to what takes from it."""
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

    for i in ids:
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


def _rows(high: list[float], wide: list[float], gap: float) -> int:
    """How many columns go in a row before the drawing goes on in the next, as
    text does: one row while it can be read when shown whole (t-2cf93ec52e)."""
    def size(n: int) -> float:
        rows = [(high[i:i + n], wide[i:i + n]) for i in range(0, len(high), n)]
        return min(1, ROOM[0] / max(sum(w) + gap * len(w) for _, w in rows), ROOM[1] / sum(max(h) + GAP_ROW for h, _ in rows))
    best = len(high)
    for n in range(len(high) - 1, 1, -1):
        if size(n) > (1.35 if best == len(high) else 1.05) * size(best):
            best = n
    return best


def spread(size: dict[str, tuple[float, float]], nexts: dict[str, list[str]], gap_x: float = GAP_X, gap_y: float = GAP_Y) -> tuple[dict[str, tuple[float, float]], int]:
    """A spot for each box that is joined to another, and how many columns a row has."""
    near = {i: nexts[i] + [j for j in size if i in nexts[j]] for i in size}
    joined = [i for i in size if near[i]]
    if not joined:
        return {}, 0
    high = lambda i: size[i][1]
    col = _columns(joined, nexts)
    columns = [[i for i in joined if col[i] == n] for n in range(max(col.values()) + 1)]
    place = {i: float(k) for ids in columns for k, i in enumerate(ids)}
    for _ in range(4):   # each next to those it is joined to, so that few lines cross
        for ids in (*columns, *reversed(columns)):
            ids.sort(key=lambda i: (sum(place[j] for j in near[i]) / len(near[i]), place[i]))
            place.update({i: k - (len(ids) - 1) / 2 for k, i in enumerate(ids)})
    broad = [max((size[i][0] for i in ids), default=0) for ids in columns]
    mid, wide = {}, _rows([sum(high(i) + gap_y for i in ids) for ids in columns], broad, gap_x) or 1
    beside = {i: [j for j in near[i] if col[j] // wide == col[i] // wide] or [i] for i in joined}
    for ids in columns:
        y = -sum(high(i) + gap_y for i in ids) / 2
        for i in ids:
            mid[i] = y + high(i) / 2
            y += high(i) + gap_y
    for _ in range(4):   # and level with them, so that lines run straight
        for ids in (*columns, *reversed(columns)):
            want, low, put = [sum(mid[j] for j in beside[i]) / len(beside[i]) for i in ids], None, []
            for k, (i, y) in enumerate(zip(ids, want)):
                put.append(max(y, low) if low is not None else y)
                low = put[-1] + (high(i) + (high(ids[k + 1]) if k + 1 < len(ids) else 0)) / 2 + gap_y
            off = sum(p - w for p, w in zip(put, want)) / len(ids) if ids else 0
            mid.update({i: p - off for i, p in zip(ids, put)})
    spot, top = {}, 0
    for n in range(0, len(columns), wide):
        row = [i for ids in columns[n:n + wide] for i in ids]
        up = min(mid[i] - high(i) / 2 for i in row)
        spot.update({i: (sum(broad[n:col[i]]) + gap_x * (col[i] - n), top + mid[i] - high(i) / 2 - up) for i in row})
        top += max(mid[i] + high(i) / 2 for i in row) - up + max(GAP_ROW, gap_y)
    return spot, min(wide, len(columns))


def _free(x: float, y: float, w: float, h: float, full: list[Box], near: float, down: float) -> tuple[float, float]:
    """There, or under what is there already."""
    while hit := next((f for f in full if x < f[0] + f[2] + near and f[0] < x + w + near and y < f[1] + f[3] + near and f[1] < y + h + near), None):
        y = hit[1] + hit[3] + down
    return x, y


def arrange(cards: list[PlacedCard], lines: list[PlanLine], regions: list[dict] = (), new: set[str] = frozenset()) -> None:
    """Places the cards that are AutomatU's to place, in a design where no agent drew a region or tunnel; a new one is nowhere yet, so in no region."""
    fixed = [c for c in cards if c.held or (c.id not in new and planner.region_of(c.model_dump(), regions))]
    free = [c for c in cards if c not in fixed]
    if not free:
        return
    at = {c.id: c for c in cards}
    spot, wide = spread({i: (W, tall(c)) for i, c in at.items()}, {i: list(dict.fromkeys(x.b for x in lines if x.a == i and x.b)) for i in at})
    moved = [c for c in fixed if c.id in spot]
    dx, dy = (median(c.x - spot[c.id][0] for c in moved), median(c.y - spot[c.id][1] for c in moved)) if len(moved) * 2 > len(spot) else (0, 0)   # the user moved the drawing: go along
    full = [(c.x, c.y, W, tall(c)) for c in fixed] + [(r["x"], r["y"], r["w"], r["h"]) for r in regions]

    def settle(c: PlacedCard, x: float, y: float) -> None:
        c.x, c.y = (round(v) for v in _free(x, y, W, tall(c), full, NEAR, GAP_Y))
        full.append((c.x, c.y, W, tall(c)))

    for c in sorted((c for c in free if c.id in spot), key=lambda c: spot[c.id][::-1]):
        settle(c, spot[c.id][0] + dx, spot[c.id][1] + dy)
    alone, under = [c for c in free if c.id not in spot], max((f[1] + f[3] for f in full), default=-GAP_ROW) + GAP_ROW
    left = min((f[0] for f in full), default=0)
    for n, c in enumerate(alone):   # those joined to nothing yet, in rows under the rest
        settle(c, left + n % max(3, wide) * (W + GAP_X), under)


# ------------------------------------------------------------- regions, tunnels and places

def end_tall(lines: int) -> int:
    """As endRect in web/tunnels.js."""
    return max(END, 24 + 12 * (lines + 1))


def nest(cards: list[PlacedCard], regions: list[PlanRegion]) -> tuple[dict[str, str], dict[str, str]]:
    """What is in what as it is drawn: the innermost region of each card, and the one round each region; empty for none."""
    area = lambda r: r.w * r.h
    within = lambda a, b: a.id != b.id and area(a) < area(b) and a.x >= b.x and a.y >= b.y and a.x + a.w <= b.x + b.w and a.y + a.h <= b.y + b.h
    least = lambda rs: min(rs, key=area).id if rs else ""
    mid = lambda c: (c.x + W / 2, c.y + H / 2)
    return ({c.id: least([r for r in regions if r.x <= mid(c)[0] <= r.x + r.w and r.y <= mid(c)[1] <= r.y + r.h]) for c in cards},
            {r.id: least([x for x in regions if within(r, x)]) for r in regions})


def _gap(a: Box, b: Box) -> float:
    return max(b[0] - a[0] - a[2], a[0] - b[0] - b[2], b[1] - a[1] - a[3], a[1] - b[1] - b[3])


def places(cards: list[PlacedCard], regions: list[PlanRegion], tunnels: list[PlanTunnel], inside: dict[str, str], around: dict[str, str], new: set[str] = frozenset()) -> dict[str, str]:
    """The place each card, region and tunnel end is in, by the name an agent gave
    it; empty for the main one. What is in an agent's region is in the place of its
    outermost one. What is in none is where it lies, in the place nearest to it, or
    in the main one when it is new and lies nowhere yet."""
    out = {r.id: r.place for r in regions if r.by and not around[r.id]}
    known = [((r.x, r.y, r.w, r.h), r.place) for r in regions if r.id in out and r.id not in new]
    known += [((p.x, p.y, END, END), t.at[i]) for t in tunnels if t.at and f"{t.id}:0" not in new for i, p in enumerate(t.ends)]

    def lies(x: float, y: float, w: float, h: float) -> str:
        return min(((_gap((x, y, w, h), b), p) for b, p in known), default=(0, ""))[1]

    for r in regions:
        if not r.by and not around[r.id]:
            out[r.id] = lies(r.x, r.y, r.w, r.h)
    for r in regions:
        top = r.id
        while around[top]:
            top = around[top]
        out[r.id] = out[top]
    for c in cards:
        out[c.id] = out[inside[c.id]] if inside[c.id] else "" if c.id in new else lies(c.x, c.y, W, H)
    for t in tunnels:
        for i, p in enumerate(t.ends):
            out[f"{t.id}:{i}"] = t.at[i] if t.at else lies(p.x, p.y, END, END)
    return out


class _Lay:
    """One laying out of a design, from the inside of its regions outwards."""

    def __init__(self, cards, lines, regions, tunnels, inside, around, new):
        self.card = {c.id: c for c in cards}
        self.region = {r.id: r for r in regions}
        self.inside, self.around, self.new = inside, around, new   # the region of each card, the one round each region, and what this call added
        self.wires = []   # of a line through a tunnel, its two parts
        used = {t.id: sum(x.t == t.id for x in lines) for t in tunnels}
        self.ends = {f"{t.id}:{i}": (t, i, end_tall(used[t.id])) for t in tunnels for i in (0, 1)}
        for x in lines:
            if x.t in used:
                self.wires += [(x.a, f"{x.t}:{x.e}")] + ([(f"{x.t}:{1 - x.e}", x.b)] if x.b else [])
            elif x.b:
                self.wires.append((x.a, x.b))

    # what is in what

    def chain(self, i: str) -> list[str]:
        """The thing and every region round it, the innermost first."""
        out = [i]
        while up := (self.inside if out[-1] in self.card else self.around).get(out[-1], ""):
            out.append(up)
        return out

    def kids(self, rid: str) -> list[str]:
        return [i for i in self.region if self.around[i] == rid] + [i for i in self.card if self.inside[i] == rid]

    def nexts(self, units: list[str]) -> dict[str, list[str]]:
        """The lines between these, each standing for all it holds."""
        of = {}
        for i in (*self.card, *self.ends):
            of[i] = next((u for u in self.chain(i) if u in units), None)
        out = {u: [] for u in units}
        for a, b in self.wires:
            u, v = of[a], of[b]
            if u and v and u != v and v not in out[u]:
                out[u].append(v)
        return out

    def stays(self, i: str) -> bool:
        """The user put it, or something in it, where it is."""
        if i in self.new:
            return False
        if i in self.ends:
            t = self.ends[i][0]
            return t.held or not t.by
        if i in self.card:
            return self.card[i].held
        r = self.region[i]
        return r.held or not r.by or any(self.stays(k) for k in self.kids(i))

    # sizes and spots

    def box(self, i: str) -> Box:
        """The room a thing takes, with the name above it."""
        if i in self.card:
            c = self.card[i]
            return c.x, c.y, W, tall(c)
        if i in self.ends:
            t, n, high = self.ends[i]
            return t.ends[n].x - (END_ROOM - END) / 2, t.ends[n].y - NAME, END_ROOM, high + NAME
        r = self.region[i]
        return r.x, r.y - NAME, r.w, r.h + NAME

    def move(self, i: str, x: float, y: float) -> None:
        """Puts it with the corner of its room there, and what it holds with it."""
        was = self.box(i)
        dx, dy = round(x - was[0]), round(y - was[1])
        if i in self.card or i in self.region:
            it = self.card.get(i) or self.region[i]
            it.x, it.y = it.x + dx, it.y + dy
            for k in self.kids(i) if i in self.region else ():
                self.move(k, self.box(k)[0] + dx, self.box(k)[1] + dy)
        else:
            t, n, _ = self.ends[i]
            t.ends[n].x, t.ends[n].y = t.ends[n].x + dx, t.ends[n].y + dy

    def put(self, units: list[str], x: float, y: float, gap_x: float, gap_y: float) -> None:
        """These beside each other from a corner on, but for those that stay."""
        size = {u: self.box(u)[2:] for u in units}
        spot, wide = spread(size, self.nexts(units), gap_x, gap_y)
        fixed = [u for u in units if self.stays(u)]
        led = [u for u in fixed if u in spot]
        if led:
            x, y = median(self.box(u)[0] - spot[u][0] for u in led), median(self.box(u)[1] - spot[u][1] for u in led)
        full = [self.box(u) for u in fixed]
        for u in sorted((u for u in units if u in spot and u not in fixed), key=lambda u: spot[u][::-1]):
            self.move(u, *_free(x + spot[u][0], y + spot[u][1], *size[u], full, NEAR, gap_y))
            full.append(self.box(u))
        alone = [u for u in units if u not in spot and u not in fixed]
        if not alone:
            return
        broad, high = max(size[u][0] for u in alone), max(size[u][1] for u in alone)
        across = max(wide, ceil(sqrt(1.6 * len(alone) * (high + gap_y) / (broad + gap_x))), 1)
        x = min((f[0] for f in full), default=x)
        y = max((f[1] + f[3] for f in full), default=y - gap_y) + gap_y
        for n in range(0, len(alone), across):   # those no line joins to the rest here, in rows under it
            row, left = alone[n:n + across], x
            for u in row:
                self.move(u, left, y)
                left += size[u][0] + gap_x
            y += max(size[u][1] for u in row) + gap_y

    def fill(self, rid: str) -> None:
        """What a region holds, then the region round it. One the user moved, or moved something in, keeps its corner and grows to the right and down."""
        r, kids = self.region[rid], self.kids(rid)
        if not r.by:
            return self.hold(r, kids)
        kept = self.stays(rid)
        for k in kids:
            if k in self.region:
                self.fill(k)
        gaps = (GAP_X + 32, GAP_Y + 12) if any(k in self.region for k in kids) else (GAP_X, GAP_Y)
        self.put(kids, r.x + PAD, r.y + PAD, *gaps)
        boxes = [self.box(k) for k in kids] or [(r.x + PAD, r.y + PAD, W, H)]
        right, low = max(b[0] + b[2] for b in boxes) + PAD, max(b[1] + b[3] for b in boxes) + PAD
        if kept:
            r.w, r.h = max(r.w, right - r.x), max(r.h, low - r.y)
        else:
            r.x, r.y = min(b[0] for b in boxes) - PAD, min(b[1] for b in boxes) - PAD
            r.w, r.h = right - r.x, low - r.y


    def hold(self, r: PlanRegion, kids: list[str]) -> None:
        """The user's own region: nothing in it moves, but for an agents' region that grew over another, and it reaches round what it held."""
        full: list[Box] = []
        for k in sorted((k for k in kids if k in self.region), key=lambda k: self.region[k].y):
            self.fill(k)
            if not self.stays(k):
                self.move(k, *_free(*self.box(k), full, NEAR, GAP_Y))
            full.append(self.box(k))
        r.w, r.h = max([r.w, *(b[0] + b[2] + PAD - r.x for b in full)]), max([r.h, *(b[1] + b[3] + PAD - r.y for b in full)])


def lay(cards: list[PlacedCard], lines: list[PlanLine], regions: list[PlanRegion], tunnels: list[PlanTunnel],
        inside: dict[str, str], around: dict[str, str], new: set[str] = frozenset()) -> None:
    """Every region, card and tunnel of the design where it goes. inside and around say what is in what, as nest() does; new, what was not there before or goes elsewhere."""
    it = _Lay(cards, lines, regions, tunnels, inside, around, new)
    tops = [r.id for r in regions if not around[r.id]]
    at = places(cards, regions, tunnels, inside, around, new)
    units = tops + [c.id for c in cards if not inside[c.id]] + list(it.ends)
    was = {u: it.box(u) for u in units if u not in new}
    for u in tops:
        it.fill(u)
    done: list[Box] = []
    for name in dict.fromkeys(["", *(at[u] for u in units)]):
        here = [u for u in units if at[u] == name]
        if not here:
            continue
        old = [was[u] for u in here if u in was]
        it.put(here, min((b[0] for b in old), default=0), min((b[1] for b in old), default=0), WIDE_X, WIDE_Y)
        boxes = [it.box(u) for u in here]
        x, y = min(b[0] for b in boxes), min(b[1] for b in boxes)
        whole = (x, y, max(b[0] + b[2] for b in boxes) - x, max(b[1] + b[3] for b in boxes) - y)
        if done and not any(it.stays(u) for u in here):   # a place comes under the ones before it when it would be near them
            to = _free(*whole, done, FAR - 100, FAR) if old else (min(b[0] for b in done), max(b[1] + b[3] for b in done) + FAR)
            for u in here:
                b = it.box(u)
                it.move(u, b[0] + to[0] - x, b[1] + to[1] - y)
            whole = (*to, *whole[2:])
        done.append(whole)
