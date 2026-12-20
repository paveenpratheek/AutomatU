/*
 * How a design's lines run (t-40f4e35f9a): at right angles, round the cards in
 * their way, and apart from each other. Each line first takes the sides of its
 * two cards that give the shortest clear way; the lines on one side are then
 * spread along it in the order of where they go, and each is drawn in turn,
 * the shortest first, by the cheapest of the ways that follow a card's edge, the
 * middle between, or the side of a line already drawn. One that still lies on
 * another is then drawn again, now that the rest are there (t-305d2e20f7). A line at a protocol leaves by the right, or ends at the
 * left, at that protocol's row.
 * No DOM here, so it is tested in Node.
 */
const STUB = 16, TIGHT = 10, CLEAR = 8;   // how far it runs straight out of a card, the least where room is short, and the room it leaves beside one
const TURN = 40, THROUGH = 5000, CROSS = 25, SHARE = 400, NEAR = 7;   // what a turn, a card run through, a crossing and a shared way cost, in pixels of length
const BESIDE = 9, ROUNDS = 3;   // how far from a line the next one runs, and how often those on each other are drawn again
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
  const ok = (p, v) => p.s * (v - p.at[p.k]) >= stubs[0];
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
/* A way with one straight part moved sideways; none when that part is at a card, or would leave it too little to run out of one. */
const NUDGES = [0, 3, -3, 6, -6, 9, -9, 12, -12];
function shifted(w, part, by) {
  if (!by) return w;
  if (part < 1 || part > w.length - 3) return null;
  const k = w[part][0] === w[part + 1][0] ? 0 : 1, out = w.map((x) => [...x]);
  out[part][k] += by; out[part + 1][k] += by;
  for (const [i, j] of [[0, 1], [w.length - 1, w.length - 2]]) {
    const was = w[j][k] - w[i][k], now = out[j][k] - out[i][k];
    if (was && (Math.sign(now) !== Math.sign(was) || Math.abs(now) < TIGHT)) return null;
  }
  return out;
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
/* What it costs to cross lines already drawn, or to run on top of one: less the further beside it, so that in a tight gap they still part. */
function beside(w, drawn) {
  let n = 0;
  eachPart(w, (flat, at, from, to) => {
    for (const d of drawn) {
      if (d.flat === flat) { const both = Math.min(to, d.to) - Math.max(from, d.from); const gap = Math.abs(at - d.at); if (both > 2 && gap < NEAR) n += (SHARE + both * 3) * (1 - gap / NEAR); }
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
function edges(boxes, lanes, first = STUB) {
  const at = [new Set(), new Set()];
  for (const c of boxes) for (let i = 0; i < lanes; i++) {
    const off = first + 10 * i;
    at[0].add(c.x - off).add(c.x + c.w + off); at[1].add(c.y - off).add(c.y + c.h + off);
  }
  return at.map((s) => [...s]);
}
/* The middle comes first, so of ways that cost the same the one turning there is taken, with room on both sides of it. */
const around = (at, pa, pb, steps) => at.map((all, k) => { const m = Math.round((pa.at[k] + pb.at[k]) / 2); return Array.from({ length: 2 * steps + 1 }, (_, i) => m + 10 * (i % 2 ? (i + 1) / 2 : -i / 2)).concat(all); });

/*
 * boxes: the cards, { id, x, y, w, h, face }, face being the height of the part
 * above its protocols. wires: { a, b, out, into }, out and into the level of
 * the protocol it leaves by or ends at, or null; outBy and intoBy the sides it
 * may then use, the right and the left when not said. Gives each wire its points, in
 * the order given, and whether it ends at the dot in the middle of its side.
 * kept: wires to leave as they were drawn, by their place in the list, so that
 * a card being dragged costs only its own lines.
 */
export function routes(boxes, wires, kept = []) {
  const by = new Map(boxes.map((b) => [b.id, b])), close = edges(boxes, 1), far = edges(boxes, 3);
  const plan = wires.map((w, i) => ({ w, i })).filter(({ i }) => !kept[i]).map(({ w, i }) => {
    const a = by.get(w.a), b = by.get(w.b);
    let best = null;
    for (const from of w.outBy || (w.out != null ? ['right'] : Object.keys(SIDES))) for (const to of w.intoBy || (w.into != null ? ['left'] : Object.keys(SIDES))) {
      const side = SIDES[from].cost + SIDES[to].cost + (from === 'left' ? 60 : 0) + (to === 'right' ? 60 : 0);
      const pa = portOf(a, from, 0, w.out), pb = portOf(b, to, 0, w.into);
      const got = cheapest(a, b, pa, pb, boxes, around(close, pa, pb, 0), [STUB], [], best ? best.cost - side : Infinity);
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
  const tight = kept.some(Boolean) ? null : edges(boxes, 1, TIGHT);
  const parts = new Map(), near = (m, d) => m.flat === d.flat && Math.abs(m.at - d.at) < NEAR && Math.min(m.to, d.to) - Math.max(m.from, d.from) > 2;
  const draw = (p, under) => {
    const [pa, pb] = ports(p), others = drawn.concat(...[...parts].filter(([q]) => q !== p).map(([, x]) => x)), turns = around(under ? tight : far, pa, pb, 4);
    for (const d of under || []) turns[d.flat ? 1 : 0].push(d.at - BESIDE, d.at + BESIDE, d.at - 2 * BESIDE, d.at + 2 * BESIDE);
    const { way } = cheapest(p.a, p.b, pa, pb, boxes, turns, under ? [TIGHT, STUB, STUB + 10] : [STUB, STUB + 10, STUB + 20], others), mine = [];
    eachPart(way, (flat, at, from, to) => mine.push({ flat, at, from, to }));
    parts.set(p, mine);
    out[p.i] = { points: way, dot: SIDES[p.to].k === 0 && Math.abs(p.offB) < 9 };
  };
  const order = plan.slice().sort((x, y) => x.cost - y.cost || x.i - y.i);
  for (const p of order) draw(p);
  /* Again for those on another, with the lanes beside it to choose from. While a card is held there is no time for it. */
  for (let round = 0; round < ROUNDS && tight; round++) {
    let moved = false;
    for (const p of order) {
      const under = [...parts].filter(([q]) => q !== p).flatMap(([, x]) => x.filter((d) => parts.get(p).some((m) => near(m, d))));
      if (!under.length) continue;
      const was = String(out[p.i].points);
      draw(p, under);
      moved = moved || String(out[p.i].points) !== was;
    }
    if (!moved) break;
  }
  /* In a narrow gap neither may have room to move until the other has: both are nudged at once. */
  const set = (p, points) => { const mine = []; eachPart(points, (flat, at, from, to) => mine.push({ flat, at, from, to })); parts.set(p, mine); out[p.i] = { ...out[p.i], points }; };
  for (const p of tight ? order : []) for (const q of order) {
    if (p.i >= q.i) continue;
    const hit = parts.get(p).flatMap((m, i) => parts.get(q).map((d, j) => [m, d, i, j])).find(([m, d]) => near(m, d));
    if (!hit) continue;
    const rest = [...parts].filter(([x]) => x !== p && x !== q).flatMap(([, x]) => x), [wp, wq] = [out[p.i].points, out[q.i].points];
    let best = null, least = Infinity;
    for (const a of NUDGES) for (const b of NUDGES) {
      const np = shifted(wp, hit[2], a), nq = np && shifted(wq, hit[3], b);
      if (!nq) continue;
      const mine = [];
      eachPart(np, (flat, at, from, to) => mine.push({ flat, at, from, to }));
      const cost = THROUGH * (through(np, boxes, p.a, p.b) + through(nq, boxes, q.a, q.b)) + beside(np, rest) + beside(nq, rest.concat(mine)) + Math.abs(a) + Math.abs(b);
      if (cost < least) { least = cost; best = [np, nq]; }
    }
    if (best) { set(p, best[0]); set(q, best[1]); }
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
