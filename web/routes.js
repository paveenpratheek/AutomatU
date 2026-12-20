/*
 * How a design's lines run (t-40f4e35f9a): at right angles, round the cards in
 * their way, and apart from each other. Each line first takes the sides of its
 * two cards that give the shortest clear way; the lines on one side are then
 * spread along it in the order of where they go, and each is drawn in turn,
 * the shortest first, by the cheapest of the ways that follow a card's edge or
 * the middle between. A line at a protocol leaves by the right, or ends at the
 * left, at that protocol's row.
 * No DOM here, so it is tested in Node.
 */
const STUB = 16, CLEAR = 8;            // the least it runs straight out of a card, and the room it leaves beside one
const TURN = 40, THROUGH = 5000, CROSS = 25, SHARE = 160;   // what a turn, a card run through, a crossing and a shared way cost, in pixels of length
const SIDES = { right: { k: 0, s: 1, cost: 0 }, left: { k: 0, s: -1, cost: 0 }, bottom: { k: 1, s: 1, cost: 30 }, top: { k: 1, s: -1, cost: 30 } };

const mid = (b) => [b.x + b.w / 2, b.y + b.face / 2];
/* Where on a side a line meets the card: off from the middle of its face, or at a protocol's own level. */
function portOf(b, side, off = 0, level = null) {
  const { k, s } = SIDES[side], at = k === 0 ? [s > 0 ? b.x + b.w : b.x, level ?? b.y + b.face / 2 + off] : [b.x + b.w / 2 + off, s > 0 ? b.y + b.h : b.y];
  return { at, k, s };
}
const point = (k, u, v) => (k === 0 ? [u, v] : [v, u]);

/* The ways from one port to another worth looking at. On each axis they may turn at the places in `turns`. */
function* ways(a, b, turns, stubs) {
  const ok = (p, v) => p.s * (v - p.at[p.k]) >= STUB;
  const k = a.k, o = 1 - k;
  if (k === b.k) {
    if (a.at[o] === b.at[o] && a.s * (b.at[k] - a.at[k]) > 0 && b.s * (a.at[k] - b.at[k]) > 0) yield [a.at, b.at];
    for (const v of turns[k]) if (ok(a, v) && ok(b, v)) yield [a.at, point(k, v, a.at[o]), point(k, v, b.at[o]), b.at];
    for (const u of turns[o]) for (const i of stubs) for (const j of stubs) {
      const p = a.at[k] + a.s * i, q = b.at[k] + b.s * j;
      yield [a.at, point(k, p, a.at[o]), point(k, p, u), point(k, q, u), point(k, q, b.at[o]), b.at];
    }
    return;
  }
  if (ok(a, b.at[k]) && ok(b, a.at[o])) yield [a.at, point(k, b.at[k], a.at[o]), b.at];
  for (const u of turns[o]) if (ok(b, u)) {
    for (const i of stubs) { const p = a.at[k] + a.s * i; yield [a.at, point(k, p, a.at[o]), point(k, p, u), point(k, b.at[k], u), b.at]; }
  }
  for (const v of turns[k]) if (ok(a, v)) {
    for (const j of stubs) { const q = b.at[o] + b.s * j; yield [a.at, point(k, v, a.at[o]), point(k, v, q), point(k, b.at[k], q), b.at]; }
  }
}

const long = (w) => { let n = 0; for (let i = 1; i < w.length; i++) n += Math.abs(w[i][0] - w[i - 1][0]) + Math.abs(w[i][1] - w[i - 1][1]); return n; };
function eachPart(w, fn) {
  for (let i = 1; i < w.length; i++) {
    const [x1, y1] = w[i - 1], [x2, y2] = w[i], flat = y1 === y2;
    fn(flat, flat ? y1 : x1, flat ? Math.min(x1, x2) : Math.min(y1, y2), flat ? Math.max(x1, x2) : Math.max(y1, y2));
  }
}
/* How many cards a way runs through or too close beside. Its own two it may touch, where it starts and ends. */
function through(w, boxes, a, b) {
  let n = 0;
  eachPart(w, (flat, at, from, to) => {
    for (const c of boxes) {
      const r = c === a || c === b ? -1 : CLEAR, l = c.x - r, t = c.y - r, e = c.x + c.w + r, f = c.y + c.h + r;
      if (flat ? at > t && at < f && to > l && from < e : at > l && at < e && to > t && from < f) n++;
    }
  });
  return n;
}
/* What it costs to cross lines already drawn, or to run on top of one. */
function beside(w, drawn) {
  let n = 0;
  eachPart(w, (flat, at, from, to) => {
    for (const d of drawn) {
      if (d.flat === flat) { const both = Math.min(to, d.to) - Math.max(from, d.from); if (both > 2 && Math.abs(at - d.at) < 7) n += SHARE + both * 2; }
      else if (at > d.from && at < d.to && d.at > from && d.at < to) n += CROSS;
    }
  });
  return n;
}
function cheapest(a, b, pa, pb, boxes, turns, stubs, drawn, most = Infinity) {
  let best = null, least = most;
  for (const w of ways(pa, pb, turns, stubs)) {
    let cost = long(w) + TURN * (w.length - 2);
    if (cost >= least) continue;
    cost += THROUGH * through(w, boxes, a, b);
    if (cost >= least) continue;
    cost += beside(w, drawn);
    if (cost < least) { least = cost; best = w; }
  }
  return best && { way: best, cost: least };
}
/* Places to turn: beside every card, in as many lanes as asked, and round the middle of the gap between the two. */
function edges(boxes, lanes) {
  const at = [new Set(), new Set()];
  for (const c of boxes) for (let i = 0; i < lanes; i++) {
    const off = STUB + 10 * i;
    at[0].add(c.x - off).add(c.x + c.w + off); at[1].add(c.y - off).add(c.y + c.h + off);
  }
  return at.map((s) => [...s]);
}
/* The middle comes first, so of ways that cost the same the one turning there is taken, with room on both sides of it. */
const around = (at, pa, pb, steps) => at.map((all, k) => { const m = Math.round((pa.at[k] + pb.at[k]) / 2); return Array.from({ length: 2 * steps + 1 }, (_, i) => m + 10 * (i % 2 ? (i + 1) / 2 : -i / 2)).concat(all); });

/*
 * boxes: the cards, { id, x, y, w, h, face }, face being the height of the part
 * above its protocols. wires: { a, b, out, into }, out and into the level of
 * the protocol it leaves by or ends at, or null. Gives each wire its points, in
 * the order given, and whether it ends at the dot in the middle of its side.
 * kept: wires to leave as they were drawn, by their place in the list, so that
 * a card being dragged costs only its own lines.
 */
export function routes(boxes, wires, kept = []) {
  const by = new Map(boxes.map((b) => [b.id, b])), near = edges(boxes, 1), far = edges(boxes, 3);
  const plan = wires.map((w, i) => ({ w, i })).filter(({ i }) => !kept[i]).map(({ w, i }) => {
    const a = by.get(w.a), b = by.get(w.b);
    let best = null;
    for (const from of w.out != null ? ['right'] : Object.keys(SIDES)) for (const to of w.into != null ? ['left'] : Object.keys(SIDES)) {
      const side = SIDES[from].cost + SIDES[to].cost + (from === 'left' ? 60 : 0) + (to === 'right' ? 60 : 0);
      const pa = portOf(a, from, 0, w.out), pb = portOf(b, to, 0, w.into);
      const got = cheapest(a, b, pa, pb, boxes, around(near, pa, pb, 0), [STUB], [], best ? best.cost - side : Infinity);
      if (got) best = { from, to, cost: got.cost + side };
    }
    return { i, w, a, b, from: best.from, to: best.to, cost: best.cost, offA: 0, offB: 0, aloneA: w.out == null, aloneB: w.into == null };
  });

  const sides = new Map();
  const on = (box, side, end) => { const k = box.id + ' ' + side; if (!sides.has(k)) sides.set(k, []); sides.get(k).push(end); };
  for (const p of plan) {
    if (p.w.out == null) on(p.a, p.from, { p, key: 'offA', alone: 'aloneA', to: mid(p.b)[1 - SIDES[p.from].k], side: p.from });
    if (p.w.into == null) on(p.b, p.to, { p, key: 'offB', alone: 'aloneB', to: mid(p.a)[1 - SIDES[p.to].k], side: p.to });
  }
  for (const ends of sides.values()) {
    if (ends.length < 2) continue;
    const flat = SIDES[ends[0].side].k === 1, gap = Math.min(flat ? 24 : 16, (flat ? 170 : 66) / (ends.length - 1));
    ends.sort((x, y) => x.to - y.to || x.p.i - y.p.i).forEach((e, i) => { e.p[e.key] = Math.round((i - (ends.length - 1) / 2) * gap); e.p[e.alone] = false; });
  }
  const ports = (p) => [portOf(p.a, p.from, p.offA, p.w.out), portOf(p.b, p.to, p.offB, p.w.into)];
  /* Two cards nearly in line are joined straight, when one end is free to move. */
  for (const p of plan) {
    const [pa, pb] = ports(p), o = 1 - pa.k, off = pb.at[o] - pa.at[o];
    if (pa.k !== pb.k || pa.s === pb.s || pa.s * (pb.at[pa.k] - pa.at[pa.k]) <= 0 || !off || Math.abs(off) > 30) continue;
    if (p.aloneB) p.offB -= off; else if (p.aloneA) p.offA += off;
  }

  const drawn = [], out = wires.map((_, i) => kept[i]);
  for (const k of kept) if (k) eachPart(k.points, (flat, at, from, to) => drawn.push({ flat, at, from, to }));
  for (const p of plan.slice().sort((x, y) => x.cost - y.cost || x.i - y.i)) {
    const [pa, pb] = ports(p);
    const way = cheapest(p.a, p.b, pa, pb, boxes, around(far, pa, pb, 4), [STUB, STUB + 10, STUB + 20], drawn).way;
    eachPart(way, (flat, at, from, to) => drawn.push({ flat, at, from, to }));
    out[p.i] = { points: way, dot: SIDES[p.to].k === 0 && Math.abs(p.offB) < 9 };
  }
  return out;
}

/* The points as a path with its corners rounded, ending `short` of the last one so that its arrow shows. */
export function pathOfPoints(points, short = 1) {
  const p = points.filter((x, i) => !i || x[0] !== points[i - 1][0] || x[1] !== points[i - 1][1]).map((x) => [...x]), n = p.length - 1;
  const [x1, y1] = p[n - 1], [x2, y2] = p[n];
  p[n] = [x2 - Math.sign(x2 - x1) * short, y2 - Math.sign(y2 - y1) * short];
  let d = `M${p[0][0]} ${p[0][1]}`;
  for (let i = 1; i < n; i++) {
    const [a, c, b] = [p[i - 1], p[i], p[i + 1]], la = Math.hypot(c[0] - a[0], c[1] - a[1]), lb = Math.hypot(b[0] - c[0], b[1] - c[1]), r = Math.min(7, la / 2, lb / 2);
    const to = (q, l) => `${c[0] + (q[0] - c[0]) / l * r} ${c[1] + (q[1] - c[1]) / l * r}`;
    d += `L${to(a, la)}Q${c[0]} ${c[1]} ${to(b, lb)}`;
  }
  return `${d}L${p[n][0]} ${p[n][1]}`;
}
/* Its longest straight part: the middle of it, where a mark sits best, how long it is, and whether it runs across. */
export function longest(points) {
  let best = [points[0], points[1]], most = -1;
  for (let i = 1; i < points.length; i++) { const l = long([points[i - 1], points[i]]); if (l > most) { most = l; best = [points[i - 1], points[i]]; } }
  return { x: (best[0][0] + best[1][0]) / 2, y: (best[0][1] + best[1][1]) / 2, long: most, flat: best[0][1] === best[1][1] };
}
