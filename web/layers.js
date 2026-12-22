/*
 * The Build Planner's 3D Layers view (box 45.21, t-47373f3e39, t-5d81ad7411,
 * t-c1c1bdcfe0): a design read like a multi-layer circuit, drawn as an exploded
 * CSS 3D stack for viewing only, one group of flows at a time in the place in
 * view. Layers are ordered deterministically middle-out by distinct card count;
 * every card stands once on its home layer nearest the middle (or on the base
 * plane if no layer touches it); traces reaching a card on another level travel
 * vertically along a coloured, dashed riser with the arrowhead at the card;
 * tunnel openings rise as vertical shafts through every layer.
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
import { flowsHtml, flowsOf, groupAt, groupsOf, linesIn } from './flows.js';
import { kindOf, styleOf } from './kinds.js';
import { H, W, arrowsHtml, heightOf, linePath } from './planner.js';
import { outlines, regionsOf } from './regions.js';
import { longest } from './routes.js';
import { shapeOf, toEdges } from './shapes.js';
import { endRect, looseAt, placeAt, places, tunnelsOf } from './tunnels.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const LAYERS_KEY = '3';
export const MAX_LAYERS = 12;
export const DEFAULT_LAYERS = { on: false, mode: '2d', group: '', only: '', rx: 58, rz: -38, spread: 90 };
export const LIMITS = { rx: [0, 85], rz: [-180, 180], spread: [40, 160], z: [0.08, 2.2] };
const PAD = 40;
const REGION_NAME = 34;
const RIBBON = 56;
const BAR_W = 314;

export const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
export const clampLayers = (L) => ({
  ...DEFAULT_LAYERS,
  ...L,
  mode: L && L.mode === '3d' ? '3d' : '2d',
  rx: clamp(Number.isFinite(L && L.rx) ? L.rx : DEFAULT_LAYERS.rx, ...LIMITS.rx),
  rz: clamp(Number.isFinite(L && L.rz) ? L.rz : DEFAULT_LAYERS.rz, ...LIMITS.rz),
  spread: clamp(Number.isFinite(L && L.spread) ? L.spread : DEFAULT_LAYERS.spread, ...LIMITS.spread),
});

/* The group the stack shows for the place in view. The place decides (t-605c2549b2):
   the wanted group only while its layers are here, else the group that is at home
   here, else one with a line here. With none, no group: the place has no layers. */
export function pickGroup(d, wanted, cardIds) {
  const gs = groupsOf(d), held = new Set(gs.map((g) => g.id)), all = places(d, heightOf, outlines(d));
  const home = new Map(['', ...held].map((g) => [g, homeCard(d, g, all)])), here = (g) => !!home.get(g) && cardIds.has(home.get(g).id);
  if (wanted && held.has(wanted) && (here(wanted) || !home.get(wanted))) return wanted;   // a group with no line yet is at home anywhere
  const byPlace = groupAt({ ...d, groups: gs.filter((g) => here(g.id)) }, cardIds);
  if (byPlace) return byPlace;
  if (here('')) return '';
  const reaching = groupAt(d, cardIds);
  if (reaching) return reaching;
  const ungrouped = flowsOf(d).some((f) => !f.g || !held.has(f.g));
  return ungrouped || [...home.values()].some(Boolean) ? '' : gs[0]?.id || '';
}

/* A card of the place, one of `all` (tunnels.js places), that holds the most cards touched by a group's flows; none when they have no lines. */
function homeCard(d, groupId, all) {
  const gs = new Set(groupsOf(d).map((g) => g.id));
  const fs = flowsOf(d).filter((f) => (groupId ? f.g === groupId : !f.g || !gs.has(f.g)));
  const touched = new Set(fs.flatMap((f) => linesIn(d, f.id).flatMap((l) => [l.a, l.b]).filter(Boolean)));
  if (!touched.size) return null;
  let best = null, most = 0;
  for (const pl of all) {
    const cards = pl.filter((x) => x.card).map((x) => x.card);
    const hits = cards.filter((c) => touched.has(c.id)).length;
    if (hits > most) { most = hits; best = cards[0]; }
  }
  return best;
}
/* Where that place is, when the design has more than one. */
export function placeForGroup(d, groupId) {
  const all = places(d, heightOf, outlines(d)), c = all.length > 1 && homeCard(d, groupId, all);
  return c ? { x: c.x + W / 2, y: c.y + H / 2 } : null;
}

/* Cards, regions and tunnel ends belonging to the place in view. */
function scopeOf(d, cards) {
  const allCards = (d && d.cards) || [], allRegions = regionsOf(d), allTunnels = tunnelsOf(d);
  const allPlaces = places(d, heightOf, outlines(d));
  let inPlace;
  if (cards instanceof Set) {
    inPlace = new Set(cards);
  } else if (Array.isArray(cards)) {
    inPlace = new Set(cards);
  } else {
    const first = placeAt(allPlaces, null);
    inPlace = new Set(first.filter((x) => x.card).map((x) => x.card.id));
  }
  const placeCards = allCards.filter((c) => inPlace.has(c.id));

  /* Any place cluster holding one of the cards gives its regions and tunnel ends. */
  const matched = allPlaces.filter((pl) => pl.some((x) => x.card && inPlace.has(x.card.id)));
  const endIds = new Set();
  for (const pl of matched) {
    for (const x of pl) if (!x.card && x.id && x.id.includes(':')) endIds.add(x.id);
  }
  for (const l of (d && d.lines) || []) {
    if (!l.t) continue;
    if (inPlace.has(l.a)) endIds.add(`${l.t}:${l.e}`);
    if (l.b && inPlace.has(l.b)) endIds.add(`${l.t}:${1 - l.e}`);
  }
  const shafts = [];
  for (const t of allTunnels) {
    for (const i of [0, 1]) {
      const id = `${t.id}:${i}`;
      if (!endIds.has(id)) continue;
      const r = endRect(d, t, i);
      shafts.push({ id: t.id, end: i, other: 1 - i, key: id, name: t.name, x: r.x, y: r.y, w: r.w, h: r.h });
    }
  }

  /* Regions belonging to the place: either matched in places() or holding a card in the place. */
  const matchedOutlines = new Set(matched.flatMap((pl) => pl.filter((x) => !x.card && !x.id)));
  const outs = outlines(d);
  const placeRegions = allRegions.filter((r, idx) => {
    if (matchedOutlines.has(outs[idx])) return true;
    return placeCards.some((c) => {
      const mx = c.x + W / 2, my = c.y + H / 2;
      return mx >= r.x && mx <= r.x + r.w && my >= r.y && my <= r.y + r.h;
    });
  });

  return { inPlace, endIds, cards: placeCards, regions: placeRegions, shafts };
}

/* Which leg of line l is drawn inside this place: 'both', 'near', 'far', or ''. */
function legOf(l, inPlace, endIds) {
  if (!l.t) return inPlace.has(l.a) && inPlace.has(l.b) ? 'both' : '';
  const near = inPlace.has(l.a);
  const far = l.b ? inPlace.has(l.b) : endIds.has(`${l.t}:${1 - l.e}`);
  return near && far ? 'both' : near ? 'near' : far ? 'far' : '';
}

/* The plane's bounding box in world coordinates, with Fit's 40px of room around it. */
function boundsOf(cards, regions, shafts) {
  const boxes = [
    ...cards.map((c) => ({ x: c.x, y: c.y, w: W, h: heightOf(c) })),
    ...regions.map((r) => ({ x: r.x, y: r.y - REGION_NAME, w: r.w, h: r.h + REGION_NAME })),
    ...shafts.map((s) => ({ x: s.x, y: s.y, w: s.w, h: s.h })),
  ];
  if (!boxes.length) return { x: 0, y: 0, w: 480, h: 320 };
  const l = Math.min(...boxes.map((b) => b.x)) - PAD;
  const t = Math.min(...boxes.map((b) => b.y)) - PAD;
  const r = Math.max(...boxes.map((b) => b.x + b.w)) + PAD;
  const b = Math.max(...boxes.map((b) => b.y + b.h)) + PAD;
  return { x: Math.round(l), y: Math.round(t), w: Math.round(r - l), h: Math.round(b - t) };
}

/* Deterministic middle-out ordering (t-c1c1bdcfe0): busiest layer in the middle,
   2nd-busiest just above, 3rd just below, 4th above 2nd, and so on outward.
   Ties break by original group flow order. Returns bottom-to-top (level 1..n). */
export function middleOut(items) {
  const ranked = items
    .map((item, idx) => ({ item, idx, count: item.cardCount ?? (item.touched ? item.touched.size : 0) }))
    .sort((a, b) => b.count - a.count || a.idx - b.idx);
  if (!ranked.length) return [];
  const out = [ranked[0].item];
  for (let i = 1; i < ranked.length; i++) {
    if (i % 2 === 1) out.push(ranked[i].item);
    else out.unshift(ranked[i].item);
  }
  return out;
}

/* Build the 3D stack data for one group of flows in the place in view:
   layers ordered middle-out by distinct cards (capped at 12), one home level
   per card (nearest middle; ties: more cards; untouched cards stay on base 0),
   signed vertical risers where a trace meets a card homed on another level,
   tunnel shafts, and plane bounds (t-c1c1bdcfe0). */
export function stackOf(d, group = '', cards) {
  const safe = d || { cards: [], lines: [], regions: [], flows: [], groups: [], tunnels: [], kinds: [] };
  const { inPlace, endIds, cards: placeCards, regions: placeRegions, shafts } = scopeOf(safe, cards);
  const gs = groupsOf(safe), valid = new Set(gs.map((g) => g.id));
  const picked = group && valid.has(group) ? gs.find((g) => g.id === group) : null;
  const matching = picked
    ? flowsOf(safe).filter((f) => f.g === picked.id)
    : flowsOf(safe).filter((f) => !f.g || !valid.has(f.g));
  const kept = matching.slice(0, MAX_LAYERS);
  const omitted = Math.max(0, matching.length - MAX_LAYERS);

  const lineIndex = new Map((safe.lines || []).map((l, i) => [l, i]));
  const raw = kept.map((f, flowIndex) => {
    const ordered = linesIn(safe, f.id);
    const lines = [];
    const touched = new Set();
    ordered.forEach((l, stepIdx) => {
      const leg = legOf(l, inPlace, endIds);
      if (!leg) return;
      const index = lineIndex.get(l);
      lines.push({ line: l, index, step: stepIdx + 1, leg });
      if ((leg === 'both' || leg === 'near') && inPlace.has(l.a)) touched.add(l.a);
      if (l.b && (leg === 'both' || leg === 'far') && inPlace.has(l.b)) touched.add(l.b);
    });
    return { id: f.id, name: f.name, flowIndex, lines, own: ordered.length, touched, cardCount: touched.size };
  });
  /* Never a stack whose layers all have their lines elsewhere: this place has none (t-605c2549b2). */
  const strays = raw.some((x) => x.own) && !raw.some((x) => x.lines.length);

  const layers = middleOut(strays ? [] : raw).map((entry, idx) => ({ ...entry, level: idx + 1, cards: [] }));
  const midLevel = layers.length ? Math.ceil(layers.length / 2) : 0;

  /* One home per card: touching layer nearest midLevel (ties: more distinct cards, then flow order); untouched stay on base (0). */
  const homeOf = new Map();
  const baseCards = [];
  for (const c of placeCards) {
    const touching = layers.filter((L) => L.touched.has(c.id));
    if (!touching.length) {
      homeOf.set(c.id, 0);
      baseCards.push(c);
      continue;
    }
    touching.sort((a, b) =>
      Math.abs(a.level - midLevel) - Math.abs(b.level - midLevel) ||
      b.cardCount - a.cardCount ||
      a.flowIndex - b.flowIndex,
    );
    const home = touching[0];
    homeOf.set(c.id, home.level);
    home.cards.push(c);
  }

  /* Vertical risers: whenever a trace's card end is homed on a different level from this plane. */
  const risers = [];
  for (const layer of layers) {
    for (const { line: l, index, leg } of layer.lines) {
      const k = kindOf(safe, l) || null;
      if ((leg === 'both' || leg === 'near') && inPlace.has(l.a)) {
        const to = homeOf.get(l.a);
        if (to && to !== layer.level) {
          risers.push({ layer: layer.id, card: l.a, end: 'a', from: layer.level, to, delta: to - layer.level, line: l, index, kind: k });
        }
      }
      if (l.b && (leg === 'both' || leg === 'far') && inPlace.has(l.b)) {
        const to = homeOf.get(l.b);
        if (to && to !== layer.level) {
          risers.push({ layer: layer.id, card: l.b, end: 'b', from: layer.level, to, delta: to - layer.level, line: l, index, kind: k });
        }
      }
    }
  }

  const top = layers.length;
  const fullShafts = shafts.map((s) => ({ ...s, top }));
  const bounds = boundsOf(placeCards, placeRegions, fullShafts);
  const groupInfo = strays || (!picked && gs.length && !raw.length) ? { id: '', name: 'This part of the design' }
    : picked ? { id: picked.id, name: picked.name } : { id: '', name: gs.length ? 'Ungrouped' : 'Flows' };

  return {
    group: groupInfo,
    layers,
    midLevel,
    omitted,
    cards: placeCards,
    baseCards,
    homeOf,
    regions: placeRegions,
    risers,
    shafts: fullShafts,
    bounds,
  };
}

/* ------------------------------------------------------------ camera fit */

/* Fit the tilted stack (base plane + vertical rise) into the space, leaving room
   for the ribbon at the top and the right bar when wide. Uniform scale3d(z, z, z)
   keeps pins, vias and shafts aligned; zScale keeps large boards' layer gaps clear. */
export function fitStack(stack, w, h, L = DEFAULT_LAYERS, hasBar = true) {
  const { w: bw, h: bh } = stack.bounds;
  const rx = (L.rx ?? DEFAULT_LAYERS.rx) * Math.PI / 180;
  const rz = (L.rz ?? DEFAULT_LAYERS.rz) * Math.PI / 180;
  const spread = L.spread ?? DEFAULT_LAYERS.spread;
  const crz = Math.abs(Math.cos(rz)), srz = Math.abs(Math.sin(rz));
  const crx = Math.cos(rx), srx = Math.sin(rx);
  const projW = Math.max(1, bw * crz + bh * srz);
  const projBaseH = Math.max(1, (bw * srz + bh * crz) * crx);
  const bar = hasBar && w > 520 ? BAR_W : 0;
  const availW = Math.max(220, w - bar - 84);
  const availH = Math.max(200, h - RIBBON - 104);
  const persp = 1.14;   // perspective enlarges the closer front and upper layers
  const flatZ = Math.min(1, availW / (projW * persp), availH / (projBaseH * persp));
  const zScale = clamp(0.55 / Math.max(0.08, flatZ), 1, 3.2);
  const rise = Math.max(1, stack.layers.length) * spread * zScale * srx;
  const z = clamp(Math.min(1, availW / (projW * persp), availH / ((projBaseH + rise) * persp)), LIMITS.z[0], 1);
  const tx = Math.round(-bar / 2);
  const ty = Math.round(RIBBON / 2 + 6);
  return { z, tx, ty, zScale, fit: true };
}

/* The flat (rx=0, rz=0, spread=0) 3D stack camera that places the stack's bounds
   directly over the flat 2D view's pixels for a seamless 2D <-> 3D transition. */
export function flatMatch(stack, view, w, h) {
  if (!stack || !view || !w || !h) return null;
  const { x: ox, y: oy, w: bw, h: bh } = stack.bounds;
  const z = clamp(view.z, LIMITS.z[0], LIMITS.z[1]);
  return {
    z,
    tx: Math.round(view.tx + (ox + bw / 2) * z - w / 2),
    ty: Math.round(view.ty + (oy + bh / 2) * z - h / 2),
  };
}

/* ------------------------------------------------------------ drawing */

const STACK_ICON = '<path d="M12 3 3 8l9 5 9-5-9-5ZM3 12.5 12 17.5l9-5M3 17 12 22l9-5"/>';
const GO_ICON = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8h9M8.5 4.5 12 8l-3.5 3.5"/></svg>';

/* The Layers switch beside Lock in the tool ribbon, key 3 (box 45.21, t-05eaee7e54). */
export function layersBtnHtml(on = false) {
  return `<button type="button" class="pl-layers-btn" data-pl="layers" aria-pressed="${!!on}" aria-label="Layers" ` +
    `title="${on ? 'Close the Layers bar (3)' : 'Open the Layers bar, 2D or 3D (3)'}">` +
    `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${STACK_ICON}</svg>Layers</button>`;
}

/* Where a vertical riser meets its card: the trace's exact endpoint on that card's
   edge, falling back near the card's middle if no route is given. */
function endPoint(d, r, way, cardMap) {
  const c = cardMap.get(r.card);
  if (!c) return [0, 0];
  if (way) {
    const a = cardMap.get(r.line.a) || d.cards.find((x) => x.id === r.line.a);
    const b = r.line.b ? (cardMap.get(r.line.b) || d.cards.find((x) => x.id === r.line.b)) : null;
    if (r.end === 'a' && way.points && way.points.length >= 2) {
      const pts = toEdges(way.points, a, r.line.t ? null : b, W, heightOf);
      return pts[0];
    }
    if (r.end === 'b') {
      const src = r.line.t ? way.far && way.far.points : way.points;
      if (src && src.length >= 2) {
        const pts = toEdges(src, r.line.t ? null : a, b, W, heightOf);
        return pts[pts.length - 1];
      }
    }
  }
  return [c.x + W / 2, c.y + H / 2];
}

/* Step badge SVG for one line on a layer, on whichever leg(s) are drawn here. */
function stepBadgeHtml(d, l, way, leg, stepNo, k) {
  if (!way) return '';
  const segs = [];
  if (!l.t) {
    segs.push(way.points);
  } else {
    if ((leg === 'both' || leg === 'near') && way.points) segs.push(way.points);
    if (leg === 'both' || leg === 'far') {
      if (way.far && way.far.points) segs.push(way.far.points);
      else if (!l.b) {
        const out = looseAt(d, l);
        segs.push([[out.from, out.y], [out.to, out.y]]);
      }
    }
  }
  return segs.map((pts) => {
    const { x, y, long, flat } = longest(pts);
    return `<g class="step${long < 80 ? (flat ? ' above' : ' beside') : ''}" transform="translate(${x} ${y})"${k ? ` style="${styleOf(k)}"` : ''}><g><circle r="11"/><text text-anchor="middle" dy="3.9">${stepNo}</text></g></g>`;
  }).join('');
}

/* The 3D stack HTML and SVG (t-c1c1bdcfe0): base plane of regions and untouched
   cards, one clear flow plane per flow holding its own homed cards and flat
   traces, vertical coloured/dashed risers connecting traces to cards homed on
   other levels (with arrowheads at the card), and tunnel shafts. */
export function layersHtml(P, stack, ways = []) {
  const d = P.d || { cards: [], lines: [] };
  const L = clampLayers(P.layers || DEFAULT_LAYERS);
  const { x: ox, y: oy, w: bw, h: bh } = stack.bounds;
  const only = L.only || '';
  const hover = (P.layers && P.layers.hover) || '';
  const view = (P.layers && P.layers.view) || { z: 0.7, tx: 0, ty: 0, zScale: 1 };
  const zScale = view.zScale || 1;
  const strokeS = Math.max(1, 0.85 / Math.max(0.15, view.z));
  const cardMap = new Map(stack.cards.map((c) => [c.id, c]));

  /* Active focus layer (isolated takes precedence over hover): its own cards,
     the cards it reaches on other levels, and its risers stay visible while
     everything else fades. */
  const focusId = only || hover || '';
  const focusLayer = focusId ? stack.layers.find((x) => x.id === focusId) : null;
  const activeCards = focusLayer ? focusLayer.touched : null;

  /* 1. Base plane: regions as soft outlines, plus only cards touched by no layer. */
  const regions = stack.regions.slice().sort((a, b) => b.w * b.h - a.w * a.h).map((r) =>
    `<div class="pl-r3" style="left:${r.x - ox}px;top:${r.y - oy}px;width:${r.w}px;height:${r.h}px"><span>${esc(r.name)}</span></div>`).join('');

  const chipHtml = (c, ownerLayerId) => {
    const sh = shapeOf(c);
    const dim = !!activeCards && !activeCards.has(c.id);
    const reached = !!activeCards && activeCards.has(c.id) && ownerLayerId !== focusId;
    const tip = `${c.method}${c.job ? ` — ${c.job}` : ''}. Double-click to read.`;
    return `<div class="pl-chip${ownerLayerId ? ' on-layer' : ''}${sh ? ` s-${sh}` : ''}${dim ? ' dim' : ''}${reached ? ' reached' : ''}" ` +
      `data-pl="chip" data-cid="${esc(c.id)}" data-layer="${esc(ownerLayerId)}" tabindex="0" role="button" ` +
      `style="left:${c.x - ox}px;top:${c.y - oy}px;width:${W}px;height:${H}px" title="${esc(tip)}">` +
      `<b>${esc(c.method)}</b>${c.job ? `<span>${esc(c.job)}</span>` : ''}</div>`;
  };
  const baseChips = (stack.baseCards || []).map((c) => chipHtml(c, '')).join('');

  /* 2. Flow planes: clear layers ordered middle-out, each holding its flat traces
     and only the cards homed on it. Traces ending at a card homed elsewhere drop
     their flat arrowhead so the arrowhead sits on the vertical riser at the card. */
  const planes = stack.layers.map((layer) => {
    const isOnly = only === layer.id;
    const isDim = (only && !isOnly) || (!only && hover && hover !== layer.id);
    const isHover = !only && hover === layer.id;
    const traces = layer.lines.map(({ line: l, index, step, leg }) => {
      const way = ways[index];
      if (!way) return '';
      const k = kindOf(d, l);
      const arr = k ? `pl3-arr-${k.color}` : 'pl3-arr';
      const styleAttr = k ? ` style="${styleOf(k)}"` : '';
      const bRemote = !!(l.b && (leg === 'both' || leg === 'far') && stack.homeOf && stack.homeOf.get(l.b) && stack.homeOf.get(l.b) !== layer.level);
      let paths;
      if (l.t && leg === 'both') {
        const nearP = linePath(d, l, way, 'near');
        const farP = linePath(d, l, way, 'far');
        paths = `<path d="${nearP}" marker-end="url(#${arr})"/><path class="hit" d="${nearP}"/>` +
          `<path d="${farP}"${bRemote ? '' : ` marker-end="url(#${arr})"`}/><path class="hit" d="${farP}"/>`;
      } else {
        const p = linePath(d, l, way, leg);
        paths = `<path d="${p}"${bRemote ? '' : ` marker-end="url(#${arr})"`}/><path class="hit" d="${p}"/>`;
      }
      return `<g class="pl-line${k ? ' kind' : ''}"${styleAttr}>${paths}</g>` +
        stepBadgeHtml(d, l, way, leg, step, k);
    }).join('');
    const emptyTag = !layer.lines.length ? `<span class="pl-lempty">${layer.own ? 'Its lines are in another part' : 'No lines yet'}</span>` : '';
    const layerChips = (layer.cards || []).map((c) => chipHtml(c, layer.id)).join('');
    const tip = `${layer.name} (layer ${layer.level}): click to ${isOnly ? 'show all layers' : 'isolate this layer'}`;
    return `<div class="pl-plane flow${isOnly ? ' on' : ''}${isDim ? ' dim' : ''}${isHover ? ' hover' : ''}" ` +
      `data-pl="layer" data-f="${esc(layer.id)}" data-lvl="${layer.level}" style="--lvl:${layer.level}">` +
      `<button type="button" class="pl-lname" data-pl="layer" data-f="${esc(layer.id)}" aria-pressed="${isOnly}" title="${esc(tip)}">` +
      `<i>${layer.level}</i>${esc(layer.name)}</button>${emptyTag}` +
      `<svg class="pl-trace" width="${bw}" height="${bh}" viewBox="${ox} ${oy} ${bw} ${bh}">${traces}</svg>${layerChips}` +
      '</div>';
  }).join('');

  /* 3. Vertical risers: travel in the line's kind colour and dash between this
     plane and a card homed on another level, with the arrowhead at the card. */
  const risers = (stack.risers || []).map((r) => {
    const [rx, ry] = endPoint(d, r, ways[r.index], cardMap);
    const low = Math.min(r.from, r.to), span = Math.abs(r.delta);
    const dir = r.delta > 0 ? 'up' : 'down';
    const y1 = dir === 'up' ? '0%' : '100%', y2 = dir === 'up' ? '100%' : '0%';
    const dim = !!focusId && r.layer !== focusId;
    const st = r.kind ? styleOf(r.kind) + ';' : '';
    const arr = r.kind ? `pl3-arr-${r.kind.color}` : 'pl3-arr';
    const c = cardMap.get(r.card);
    const tip = `${c ? c.method : r.card}: layer ${r.from} ${dir} to layer ${r.to}`;
    return `<div class="pl-riser ${dir}${r.kind ? ' kind' : ''}${r.end === 'b' ? ' to-card' : ' from-card'}${dim ? ' dim' : ''}" ` +
      `data-layer="${esc(r.layer)}" data-cid="${esc(r.card)}" data-end="${r.end}" data-from="${r.from}" data-to="${r.to}" data-delta="${r.delta}" ` +
      `style="${st}left:${Math.round(rx - ox)}px;top:${Math.round(ry - oy)}px;--low:${low};--span:${span}" title="${esc(tip)}">` +
      `<svg width="100%" height="100%" aria-hidden="true">` +
      `<line x1="50%" y1="${y1}" x2="50%" y2="${y2}"${r.end === 'b' ? ` marker-end="url(#${arr})"` : ''}/>` +
      `<circle cx="50%" cy="${y1}" r="4"/>` +
      (r.end === 'a' ? `<circle cx="50%" cy="${y2}" r="4"/>` : '') +
      '</svg></div>';
  }).join('');

  /* 4. Tunnel shafts: translucent vertical openings piercing every layer; double-click or Enter crosses. */
  const shafts = stack.shafts.map((s) => {
    const top = Math.max(1, s.top);
    const lx = s.x - ox, ly = s.y - oy;
    const label = `Tunnel ${s.name}: double-click or press Enter to go to the other side`;
    return `<div class="pl-shaft" data-shaft="${esc(s.id)}" data-end="${s.end}" data-other="${s.other}" style="left:${lx}px;top:${ly}px;width:${s.w}px;height:${s.h}px;--top:${top}">` +
      `<div class="pl-shaft-base" title="${esc(label)}"></div>` +
      `<div class="pl-shaft-wall south" style="width:${s.w}px"></div>` +
      `<div class="pl-shaft-wall north" style="width:${s.w}px"></div>` +
      `<div class="pl-shaft-wall west" style="width:${s.h}px"></div>` +
      `<div class="pl-shaft-wall east" style="width:${s.h}px"></div>` +
      `<button type="button" class="pl-shaft-cap" data-pl="shaft" data-id="${esc(s.id)}" data-end="${s.other}" aria-label="${esc(label)}" title="${esc(label)}">` +
      `<span class="pl-shaft-name">${esc(s.name)}${GO_ICON}</span></button>` +
      '</div>';
  }).join('');

  const emptyStack = !stack.layers.length
    ? `<p class="pl-stack-empty">${esc(stack.group.name)} has no layers yet. Click + New layer at the right, or switch to 2D.</p>`
    : '';

  const baseCount = (stack.baseCards || []).length;
  const baseTag = baseCount ? `Base · ${baseCount} card${baseCount === 1 ? '' : 's'}` : 'Base';

  const spreadPx = Math.round(L.spread * zScale);
  const halfZ = Math.round((stack.layers.length * spreadPx) / 2);
  const stackStyle = `width:${bw}px;height:${bh}px;margin-left:${-bw / 2}px;margin-top:${-bh / 2}px;` +
    `--rx:${L.rx}deg;--rz:${L.rz}deg;--spread:${spreadPx}px;--z:${view.z};--s:${strokeS};` +
    `transform:translate(${view.tx}px,${view.ty}px) scale3d(${view.z},${view.z},${view.z}) rotateX(${L.rx}deg) rotateZ(${L.rz}deg) translateZ(${-halfZ}px)`;

  return `<div class="pl-stage3d" tabindex="0" aria-label="3D Layers view of ${esc(stack.group.name)}">` +
    `<svg class="pl-defs" width="0" height="0" aria-hidden="true"><defs>${arrowsHtml('pl3-arr')}</defs></svg>` +
    `<div class="pl-stack${only ? ' isolated' : ''}${hover && !only ? ' hovering' : ''}" style="${stackStyle}">` +
    `<div class="pl-plane base"><span class="pl-lname base-tag">${baseTag}</span>${regions}${baseChips}</div>` +
    planes + risers + shafts +
    `</div>${emptyStack}</div>`;
}

/* The right Layers bar for both 2D and 3D (t-05eaee7e54): 2D | 3D toggle at top,
   Spread slider in 3D, and flowsHtml reusing groups, folding, + New layer and + New group. */
export function layersBarHtml(P, stack) {
  const d = P.d;
  if (!d) return '';
  const L = clampLayers(P.layers || DEFAULT_LAYERS);
  const three = L.mode === '3d';
  const slider = three
    ? `<label class="pl-spread"><span>Spread<i>${L.spread} px</i></span>` +
      `<input type="range" min="${LIMITS.spread[0]}" max="${LIMITS.spread[1]}" step="2" value="${L.spread}" data-plspread ` +
      `aria-label="Room between layers" title="Room between layers (${LIMITS.spread[0]} to ${LIMITS.spread[1]} px)"></label>`
    : '';
  const head = `<div class="pl-lhead"><h2>Layers</h2><div class="pl-lmode" role="group" aria-label="Layers view mode">` +
    `<button type="button" data-pl="lmode" data-mode="2d" aria-pressed="${!three}" title="Flat 2D view with editing">2D</button>` +
    `<button type="button" data-pl="lmode" data-mode="3d" aria-pressed="${three}" title="3D stacked layers (viewing only)">3D</button>` +
    `</div></div>${slider}`;
  const capNote = three && stack && stack.omitted > 0
    ? `<p class="pl-lcap">${stack.omitted} more layer${stack.omitted === 1 ? '' : 's'} left out (at most ${MAX_LAYERS} layers). Split this group to see them.</p>`
    : '';
  return flowsHtml(P, { layers: true, mode: L.mode, stack: three ? stack : null, head, capNote });
}

/* The hint line at the bottom left while viewing the 3D stack. */
export function layersHint(P, stack) {
  const L = P.layers || DEFAULT_LAYERS;
  const only = L.only && stack.layers.find((x) => x.id === L.only);
  const text = L.added
    ? `Added "${L.added}". Switch to 2D and press F to click its lines.`
    : only
      ? `Showing only ${only.name}. Drag to tilt/turn (down to top view), arrow keys or Shift/right-drag to move around. Click again or Escape for all layers.`
      : !stack.layers.length
        ? `${stack.group.name} has no layers yet. Click + New layer at the right, or switch to 2D to add lines.`
        : 'Drag to change perspective (down to top view), arrow keys or Shift/right-drag to move around, scroll to zoom. Click a layer to isolate, double-click a card to read it.';
  return `<p class="pl-tip">${esc(text)}</p>`;
}
