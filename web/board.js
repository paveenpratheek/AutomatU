/*
 * The Canvas tab: a bound canvas opened as the prototype's board
 * (t-fe66324005) - each totem a coloured frame, its own boxes in columns,
 * its sub-totems in dashed frames, every box a card with its notes and texts
 * and the boxes inside it. The canvas's links are drawn as wires routed
 * through the gaps, measured from the page so they meet the real boxes.
 */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* An image on the canvas, at its own proportions so the board's layout (and
   the wires measured from it) is right before the picture arrives; a click
   opens it large. */
export function picHtml(c, cls) {
  return `<img class="${cls}" src="${esc(c.src)}" alt="${esc(c.name)}" title="Click to enlarge" draggable="false" loading="lazy" ` +
    `data-pic="${esc(c.src)}" data-picname="${esc(c.name)}"${c.ratio ? ` style="aspect-ratio:${esc(c.ratio)}"` : ''}>`;
}

/* The board's HTML for one canvas. hot(item) says whether an item holds a
   keyword switched on, so its box can be ringed. */
export function boardHtml(m, cid, palOf, hot, term) {
  const reg = m.reg;
  const itemV = (c) => {
    const note = c.type === 'note', file = c.type === 'file';
    const bg = note ? '#FFF8E1' : (file ? '#F1EFE8' : 'transparent'), border = note ? '1px solid #EEDFB0' : (file ? '1px solid #E2DED3' : '0'), pad = note || file ? '8px 10px' : '0';
    return `<div class="bitem" style="padding:${pad};background:${bg};border:${border}">` +
      (note || file ? `<div class="bhead"><span class="blab">${esc(c.label)}</span><span class="bname">${esc(c.name)}</span>${c.edited ? '<span class="bed">edited by you</span>' : ''}</div>` : '') +
      (c.src ? picHtml(c, 'bimg') : '') +
      (c.text ? `<div class="btext">${esc(c.text)}</div>` : '') + `</div>`;
  };
  const boxV = (id, depth) => {
    const x = reg[id], p = palOf(reg, id), h = x.content.filter(hot).length;
    const kids = depth < 3 ? x.children.map((c) => boxV(c, depth + 1)).join('') : '';
    const line = h ? '#E39B0B' : (depth === 1 ? '#E2DED3' : '#E6E2D8');
    return `<div class="bbox d${depth}" data-bid="${id}" style="border:${h ? 2 : 1}px solid ${line}">` +
      `<div class="btitle">${depth < 3 ? `<span class="bdot" style="background:${p.swatch}"></span>` : ''}<span>${esc(x.name)}</span>${h ? `<span class="bheat">${esc(term)} · ${h}</span>` : ''}</div>` +
      x.content.map(itemV).join('') + kids + `</div>`;
  };
  const groupV = (owner, own, p) => {
    const bx = reg[owner].children, cols = Math.max(1, Math.min(own ? 3 : 2, bx.length)), bw = cols * 300 + (cols - 1) * 20;
    const text = own ? '' : reg[owner].text;
    return { titled: !own, w: own ? bw : bw + 43,
      html: `<div class="bgroup${own ? ' own' : ''}" data-gid="${owner}" style="${own ? 'flex:0 0 100%' : `flex:0 0 auto;border:1.5px dashed ${p.ring}`}">` +
        (own ? '' : `<div class="bgt" data-obst="1"><span class="bgn" style="color:${p.ink}">${esc(reg[owner].name)}</span><span class="bkind">Sub-totem</span></div>`) +
        (text ? `<p class="bgtext" data-obst="1" style="width:${bw}px">${esc(text)}</p>` : '') +
        `<div class="bcols" style="column-count:${cols};width:${bw}px">${bx.map((b) => boxV(b, 1)).join('')}</div></div>` };
  };
  const totems = [];
  const html = reg[cid].children.map((t) => {
    const x = reg[t], p = palOf(reg, t), groups = [];
    if (x.children.length || x.content.length) groups.push(groupV(t, true, p));
    for (const s of x.subs) groups.push(groupV(s, false, p));
    const subWs = groups.filter((g) => g.titled).map((g) => g.w).slice(0, 3);
    const row = subWs.reduce((a, b) => a + b, 0) + Math.max(0, subWs.length - 1) * 32;
    const ownW = groups.length && !groups[0].titled ? groups[0].w : 0;
    totems.push({ id: t, name: x.name, swatch: p.swatch });
    const owner = x.owner ? (x.owner === 'user' ? 'yours' : 'written by ' + x.owner + ', an agent') : '';
    const plans = x.plans && x.plans.length ? 'the plan of ' + x.plans.join(', ') : '';
    return `<section class="btotem" data-tid="${t}" style="border-color:${p.ring};background:${p.soft}">` +
      `<div class="bth" data-obst="1"><span class="btn_" style="color:${p.ink}">${esc(x.name)}</span><span class="bkind">Totem</span>` +
      (owner ? `<span class="bowner">${esc(owner)}</span>` : '') + (plans ? `<span class="bowner plan">${esc(plans)}</span>` : '') + `</div>` +
      (x.text ? `<p class="bttext" data-obst="1">${esc(x.text)}</p>` : '') +
      (x.content.length && !x.children.length ? `<div class="bcols" style="width:640px">${x.content.map(itemV).join('')}</div>` : '') +
      `<div class="bgroups" style="width:${Math.max(ownW, row, 640)}px">${groups.map((g) => g.html).join('')}</div></section>`;
  }).join('');
  return { html, totems };
}

/* A box, totem or the whole board in the board's own unzoomed pixels. */
export function worldRect(world, z, sel) {
  if (!sel) return { l: 0, t: 0, w: world.offsetWidth, h: world.offsetHeight };
  const el = world.querySelector(sel);
  if (!el) return null;
  const wr = world.getBoundingClientRect(), r = el.getBoundingClientRect();
  return { l: (r.left - wr.left) / z, t: (r.top - wr.top) / z, w: r.width / z, h: r.height / z };
}

/* An orthogonal route drawn with rounded corners, a dot where it leaves and an
   arrow where it arrives. */
export function polyWire(pts, color) {
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const L = Math.min(...xs) - 12, T = Math.min(...ys) - 12, W = Math.max(...xs) + 12 - L, H = Math.max(...ys) + 12 - T;
  const f = (p) => (p[0] - L).toFixed(1) + ' ' + (p[1] - T).toFixed(1);
  const n = pts.length, last = pts[n - 1], prev = pts[n - 2];
  let dx = last[0] - prev[0], dy = last[1] - prev[1];
  const dl = Math.hypot(dx, dy) || 1; dx /= dl; dy /= dl;
  const endP = [last[0] - dx * 10, last[1] - dy * 10];
  let d = 'M ' + f(pts[0]);
  for (let i = 1; i < n - 1; i++) {
    const a = pts[i - 1], b = pts[i], c = i === n - 2 ? endP : pts[i + 1];
    const l1 = Math.hypot(b[0] - a[0], b[1] - a[1]), l2 = Math.hypot(c[0] - b[0], c[1] - b[1]);
    const r = Math.min(10, l1 / 2, l2 / 2);
    const u = [b[0] - (b[0] - a[0]) / (l1 || 1) * r, b[1] - (b[1] - a[1]) / (l1 || 1) * r];
    const v = [b[0] + (c[0] - b[0]) / (l2 || 1) * r, b[1] + (c[1] - b[1]) / (l2 || 1) * r];
    d += ' L ' + f(u) + ' Q ' + f(b) + ' ' + f(v);
  }
  d += ' L ' + f(endP);
  const tip = [last[0] - L, last[1] - T], back = [tip[0] - dx * 12, tip[1] - dy * 12];
  const arrow = [tip, [back[0] - dy * 6, back[1] + dx * 6], [back[0] + dy * 6, back[1] - dx * 6]].map((p) => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ');
  return { l: L, t: T, w: W, h: H, d, sx: (pts[0][0] - L).toFixed(1), sy: (pts[0][1] - T).toFixed(1), arrow, color };
}

/* Links run through the gaps: a grid search around every box and heading,
   with a cost for each turn and for sharing a lane with a link already drawn,
   so links neither cross boxes nor stack on each other (t-fe66324005).
   all: the board's own rectangle; obs: every box and heading on it. A way is
   looked for near its two ends first and wider only if there is none, in
   search arrays kept from one link to the next, as one search over the whole
   board for every link froze the page for a minute (t-da5e4f768f,
   t-c1e4e51c6a, t-aca29e3921). */
export function wireRouter(all, obs, C = 6) {
  const PAD = 3, M = 90;
  const GX = Math.ceil((all.w + 2 * M) / C), GY = Math.ceil((all.h + 2 * M) / C), N = GX * GY;
  const cx = (i) => -M + (i + 0.5) * C, cell = (v) => Math.floor((v + M) / C);
  const cnt = new Uint16Array(N), used = new Uint8Array(N);
  const span = (r) => ({ x0: Math.max(0, Math.floor((r.l - PAD + M) / C)), x1: Math.min(GX - 1, Math.floor((r.l + r.w + PAD + M) / C)),
    y0: Math.max(0, Math.floor((r.t - PAD + M) / C)), y1: Math.min(GY - 1, Math.floor((r.t + r.h + PAD + M) / C)) });
  const near = (r, px, py) => px >= r.l - PAD && px <= r.l + r.w + PAD && py >= r.t - PAD && py <= r.t + r.h + PAD;
  const mark = (r, dv) => {
    const s = span(r);
    for (let y = s.y0; y <= s.y1; y++) for (let x = s.x0; x <= s.x1; x++) if (near(r, cx(x), cx(y))) cnt[y * GX + x] += dv;
  };
  obs.forEach((o) => mark(o, 1));
  const inside = (a, b) => a.l <= b.l + 0.5 && a.t <= b.t + 0.5 && a.l + a.w >= b.l + b.w - 0.5 && a.t + a.h >= b.t + b.h - 0.5;
  const same = (a, b) => Math.abs(a.l - b.l) < 0.5 && Math.abs(a.t - b.t) < 0.5 && Math.abs(a.w - b.w) < 0.5 && Math.abs(a.h - b.h) < 0.5;
  /* Whatever holds either end is open to its link; everything else is in its way. */
  const opened = (A, B, fn) => {
    const holders = holdersOf(A, B);
    holders.forEach((o) => mark(o, -1));
    try { return fn(); } finally { holders.forEach((o) => mark(o, 1)); }
  };
  const ports = (R, Tg) => {
    const s = span(R), list = [], mx = R.l + R.w / 2, my = R.t + R.h / 2, tx = Tg.l + Tg.w / 2, ty = Tg.t + Tg.h / 2;
    const away = [tx > R.l, tx < R.l + R.w, ty > R.t, ty < R.t + R.h];
    const push = (x, y, side) => {
      if (x < 0 || y < 0 || x >= GX || y >= GY) return;
      const i = y * GX + x; if (cnt[i]) return;
      const off = side < 2 ? Math.abs(cx(y) - Math.min(my, R.t + 40)) : Math.abs(cx(x) - mx);
      list.push({ x, y, cost: off / C * 0.35 + (away[side] ? 10 : 0) });
    };
    for (let y = s.y0; y <= s.y1; y++) { if (cx(y) < R.t || cx(y) > R.t + R.h) continue; push(s.x0 - 1, y, 0); push(s.x1 + 1, y, 1); }
    for (let x = s.x0; x <= s.x1; x++) { if (cx(x) < R.l || cx(x) > R.l + R.w) continue; push(x, s.y0 - 1, 2); push(x, s.y1 + 1, 3); }
    return list;
  };
  /* The search's arrays, grown when a window needs more and never cleared:
     a stamp says which search wrote a slot. */
  let cap = 0, g, from, gs, cs, goal, stamp = 0;
  const grow = (cells) => {
    if (cells <= cap) return;
    cap = Math.max(cells, Math.min(N, cap * 2));
    g = new Float32Array(cap * 5); from = new Int32Array(cap * 5); gs = new Uint32Array(cap * 5); cs = new Uint32Array(cap * 5); goal = new Uint32Array(cap);
  };
  let hcap = 4096, hs = new Int32Array(hcap), hf = new Float64Array(hcap), hn = 0;
  const hpush = (st, f) => {
    if (hn === hcap) { hcap *= 2; const a = new Int32Array(hcap); a.set(hs); hs = a; const b = new Float64Array(hcap); b.set(hf); hf = b; }
    let j = hn++;
    while (j > 0) { const p = (j - 1) >> 1; if (hf[p] <= f) break; hs[j] = hs[p]; hf[j] = hf[p]; j = p; }
    hs[j] = st; hf[j] = f;
  };
  const hpop = () => {
    const top = hs[0];
    if (--hn > 0) {
      const ls = hs[hn], lf = hf[hn]; let j = 0;
      for (;;) {
        let c = 2 * j + 1; if (c >= hn) break;
        if (c + 1 < hn && hf[c + 1] < hf[c]) c++;
        if (hf[c] >= lf) break;
        hs[j] = hs[c]; hf[j] = hf[c]; j = c;
      }
      hs[j] = ls; hf[j] = lf;
    }
    return top;
  };
  const DX = [1, -1, 0, 0], DY = [0, 0, 1, -1];
  /* One search inside the window x0..x1, y0..y1: the cells of the way, or
     null. It stops for breath every few thousand steps (a yield), so one long
     link does not hold the page (t-17fcf39027); equal costs go to the cell
   nearer the end (t-19b4c60e79). */
  const TIE = 1.001;
  const search = function* (src, dst, bs, x0, y0, x1, y1) {
    const W = x1 - x0 + 1;
    grow(W * (y1 - y0 + 1));
    const s = ++stamp;
    let goals = 0;
    for (const p of dst) if (p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1) { goal[(p.y - y0) * W + p.x - x0] = s; goals++; }
    if (!goals) return null;
    const bx0 = bs.x0 - 1, bx1 = bs.x1 + 1, by0 = bs.y0 - 1, by1 = bs.y1 + 1;
    const h = (x, y) => (Math.max(0, bx0 - x, x - bx1) + Math.max(0, by0 - y, y - by1)) * TIE;
    hn = 0;
    for (const p of src) {
      if (p.x < x0 || p.x > x1 || p.y < y0 || p.y > y1) continue;
      const st = ((p.y - y0) * W + p.x - x0) * 5 + 4;
      if (gs[st] !== s || p.cost < g[st]) { g[st] = p.cost; gs[st] = s; from[st] = -1; hpush(st, p.cost + h(p.x, p.y)); }
    }
    let end = -1, guard = 0;
    while (hn && guard++ < 900000) {
      if ((guard & 8191) === 0) yield;
      const st = hpop();
      if (cs[st] === s) continue;
      cs[st] = s;
      const li = (st / 5) | 0, dir = st - li * 5;
      if (goal[li] === s) { end = st; break; }
      const lx = li % W, x = lx + x0, y = (li - lx) / W + y0, gst = g[st];
      for (let k = 0; k < 4; k++) {
        const nx = x + DX[k], ny = y + DY[k];
        if (nx < x0 || ny < y0 || nx > x1 || ny > y1) continue;
        const ni = ny * GX + nx; if (cnt[ni]) continue;
        const ng = gst + 1 + (dir !== 4 && dir !== k ? 6 : 0) + used[ni] * 3, ns = ((ny - y0) * W + nx - x0) * 5 + k;
        if (gs[ns] !== s || ng < g[ns]) { g[ns] = ng; gs[ns] = s; from[ns] = st; hpush(ns, ng + h(nx, ny)); }
      }
    }
    if (end < 0) return null;
    const cells = [];
    for (let st = end; st >= 0; st = from[st]) { const li = (st / 5) | 0, lx = li % W; cells.push(((li - lx) / W + y0) * GX + lx + x0); }
    return cells.reverse();
  };
  const clampTo = (p, R) => {
    const x = Math.max(R.l, Math.min(R.l + R.w, p[0])), y = Math.max(R.t, Math.min(R.t + R.h, p[1]));
    const dl = Math.abs(p[0] - R.l), dr = Math.abs(p[0] - R.l - R.w), dt = Math.abs(p[1] - R.t), db = Math.abs(p[1] - R.t - R.h), mn = Math.min(dl, dr, dt, db);
    return mn === dl ? [R.l, y] : mn === dr ? [R.l + R.w, y] : mn === dt ? [x, R.t] : [x, R.t + R.h];
  };
  /* Windows around the two ends: 300 px, then 1200 px, then the whole board. */
  const WINDOWS = [50, 200, Infinity];
  const holdersOf = (A, B) => obs.filter((o) => !same(o, A) && !same(o, B) && (inside(o, A) || inside(o, B)));
  const steps = function* (A, B) {
    const holders = holdersOf(A, B);
    holders.forEach((o) => mark(o, -1));
    try { return yield* way(A, B); } finally { holders.forEach((o) => mark(o, 1)); }
  };
  const way = function* (A, B) {
    const src = ports(A, B), dst = ports(B, A);
    if (!src.length || !dst.length) return null;
    const sa = span(A), sb = span(B);
    let cells = null;
    for (const m of WINDOWS) {
      const x0 = Math.max(0, Math.min(sa.x0, sb.x0) - 1 - m), x1 = Math.min(GX - 1, Math.max(sa.x1, sb.x1) + 1 + m);
      const y0 = Math.max(0, Math.min(sa.y0, sb.y0) - 1 - m), y1 = Math.min(GY - 1, Math.max(sa.y1, sb.y1) + 1 + m);
      cells = yield* search(src, dst, sb, x0, y0, x1, y1);
      if (cells || (x0 === 0 && y0 === 0 && x1 === GX - 1 && y1 === GY - 1)) break;
    }
    if (!cells) return null;
    cells.forEach((c) => { used[c] = Math.min(used[c] + 1, 3); });
    const pts = cells.map((c) => [cx(c % GX), cx((c / GX) | 0)]);
    pts.unshift(clampTo(pts[0], A)); pts.push(clampTo(pts[pts.length - 1], B));
    const simple = [pts[0]];
    for (let q = 1; q < pts.length - 1; q++) {
      const a0 = simple[simple.length - 1], b0 = pts[q], c0 = pts[q + 1];
      if (Math.abs((b0[0] - a0[0]) * (c0[1] - b0[1]) - (b0[1] - a0[1]) * (c0[0] - b0[0])) > 0.01) simple.push(b0);
    }
    simple.push(pts[pts.length - 1]);
    return simple;
  };
  const route = (A, B) => { const it = steps(A, B); let r; do r = it.next(); while (!r.done); return r.value; };
  /* A way found before, kept if its two boxes stand where they stood and no
     box or heading has come onto it since: its corners, or null (t-c619ec0ae9). */
  const reuse = (was, A, B) => {
    if (!was || !was.a || !was.b || !Array.isArray(was.pts) || was.pts.length < 2 || !same(was.a, A) || !same(was.b, B)) return null;
    if (!was.pts.every((p) => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]))) return null;
    /* The stretch from a box's edge out to the grid is inside that box's span,
       and slanted when it leaves near a corner (t-dd7e29a192). */
    const sa = span(A), sb = span(B);
    const inEnd = (x, y) => (x >= sa.x0 && x <= sa.x1 && y >= sa.y0 && y <= sa.y1) || (x >= sb.x0 && x <= sb.x1 && y >= sb.y0 && y <= sb.y1);
    return opened(A, B, () => {
      const pts = was.pts, last = pts.length - 2, cells = new Set();
      const free = (x, y) => {
        if (x < 0 || y < 0 || x >= GX || y >= GY) return false;
        if (inEnd(x, y)) return true;
        const i = y * GX + x; if (cnt[i]) return false;
        cells.add(i); return true;
      };
      for (let q = 0; q <= last; q++) {
        let x = cell(pts[q][0]), y = cell(pts[q][1]);
        const x1 = cell(pts[q + 1][0]), y1 = cell(pts[q + 1][1]);
        if (x !== x1 && y !== y1) {
          if (q === 0 && free(x1, y1)) continue;
          if (q === last && q > 0 && free(x, y)) continue;
          return null;
        }
        const dx = Math.sign(x1 - x), dy = Math.sign(y1 - y);
        for (;;) { if (!free(x, y)) return null; if (x === x1 && y === y1) break; x += dx; y += dy; }
      }
      cells.forEach((c) => { used[c] = Math.min(used[c] + 1, 3); });
      return pts;
    });
  };
  return { route, steps, reuse };
}

/* Every box and heading on the board, measured once in the board's own
   pixels, and each box by its id. */
export function measureBoard(world, z, obstacleSel) {
  const wr0 = world.getBoundingClientRect(), obs = [], boxes = new Map();
  const at = (rr) => ({ l: (rr.left - wr0.left) / z, t: (rr.top - wr0.top) / z, w: rr.width / z, h: rr.height / z });
  /* One obstacle per fragment: a group that flows into the next column is two boxes. */
  for (const el of world.querySelectorAll(obstacleSel)) {
    for (const rr of el.getClientRects()) if (rr.width >= 1 && rr.height >= 1) obs.push(at(rr));
    if (el.dataset.bid) boxes.set(el.dataset.bid, at(el.getBoundingClientRect()));
  }
  return { all: worldRect(world, z, null), obs, boxes };
}

const pause = () => new Promise((ok) => { const ch = new MessageChannel(); ch.port1.onmessage = () => { ch.port1.close(); ok(); }; ch.port2.postMessage(0); });
const r2 = (v) => Math.round(v * 100) / 100;
const kept = (r) => ({ l: r2(r.l), t: r2(r.t), w: r2(r.w), h: r2(r.h) });

/* The links of a measured board, a few at a time so the page stays live: the
   ways remembered in memo that still fit come first and at once, then the
   rest as they are found, each batch handed to onWires(wires, done, total).
   pairs: [{ a, b: box ids, color, key }]. keep is filled with the way each
   link took, by its key, to remember for the next draw. live() false stops it
   (t-17fcf39027, t-c619ec0ae9). */
export async function wireBoard(board, pairs, { C = 6, memo = {}, keep = {}, onWires = () => {}, live = () => true, slice = 12 } = {}) {
  const R = wireRouter(board.all, board.obs, C);
  const ends = pairs.map((p) => ({ ...p, A: board.boxes.get(p.a), B: board.boxes.get(p.b) })).filter((p) => p.A && p.B);
  const now = [], rest = [];
  for (const p of ends) {
    const pts = R.reuse(memo[p.key], p.A, p.B);
    if (pts) { keep[p.key] = memo[p.key]; now.push(polyWire(pts, p.color)); } else rest.push(p);
  }
  if (now.length) onWires(now, now.length, ends.length);
  if (rest.length) await pause();
  let done = now.length, batch = [], t0 = Date.now();
  for (const p of rest) {
    if (!live()) return done;
    const it = R.steps(p.A, p.B);
    let r = it.next();
    while (!r.done) {
      if (Date.now() - t0 >= slice) {
        if (batch.length) { done += batch.length; onWires(batch, done, ends.length); batch = []; }
        await pause(); t0 = Date.now();
        if (!live()) return done;
      }
      r = it.next();
    }
    const pts = r.value;
    if (pts && pts.length >= 2) { keep[p.key] = { a: kept(p.A), b: kept(p.B), pts: pts.map((q) => [r2(q[0]), r2(q[1])]) }; batch.push(polyWire(pts, p.color)); }
    else batch.push(polyWire([[p.A.l + p.A.w, p.A.t + 20], [p.B.l, p.B.t + 20]], p.color));
    if (Date.now() - t0 >= slice) {
      done += batch.length; onWires(batch, done, ends.length); batch = [];
      await pause(); t0 = Date.now();
    }
  }
  if (batch.length) { done += batch.length; onWires(batch, done, ends.length); }
  return done;
}

export function wiresHtml(wires) {
  return wires.map((w) => `<svg class="bwire" aria-hidden="true" width="${w.w}" height="${w.h}" style="left:${w.l}px;top:${w.t}px">` +
    `<path d="${w.d}" fill="none" stroke="${w.color}" stroke-width="2.5" stroke-linecap="round" opacity="0.85"></path>` +
    `<circle cx="${w.sx}" cy="${w.sy}" r="5" fill="#FFFFFF" stroke="${w.color}" stroke-width="2.5"></circle><polygon points="${w.arrow}" fill="${w.color}"></polygon></svg>`).join('');
}
