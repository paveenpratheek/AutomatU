/*
 * The Build Planner's 3D Layers view (box 45.21, t-47373f3e39, t-5d81ad7411):
 * a design read like a multi-layer circuit, drawn as an exploded CSS 3D stack
 * for viewing only, one group of flows at a time in the place in view.
 * Each flow is a see-through plane above the base plane of cards and regions;
 * a card's pin rises to the highest layer its lines touch; a line shared by
 * several flows of the group ties those layers together with a via at each of
 * its cards; a tunnel opening is a vertical shaft through every layer.
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
import { flowsOf, groupAt, groupsOf, linesIn } from './flows.js';
import { kindOf, styleOf } from './kinds.js';
import { H, W, arrowsHtml, heightOf, linePath, pathOf } from './planner.js';
import { outlines, regionsOf } from './regions.js';
import { longest } from './routes.js';
import { shapeOf, toEdges } from './shapes.js';
import { endRect, looseAt, placeAt, places, tunnelsOf } from './tunnels.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const LAYERS_KEY = '3';
export const MAX_LAYERS = 12;
export const DEFAULT_LAYERS = { on: false, group: '', only: '', rx: 58, rz: -38, spread: 90 };
export const LIMITS = { rx: [35, 70], rz: [-75, 75], spread: [40, 160], z: [0.08, 2.2] };
const PAD = 40;
const REGION_NAME = 34;
const RIBBON = 56;
const BAR_W = 314;

export const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
export const clampLayers = (L) => ({
  ...DEFAULT_LAYERS,
  ...L,
  rx: clamp(Number.isFinite(L && L.rx) ? L.rx : DEFAULT_LAYERS.rx, ...LIMITS.rx),
  rz: clamp(Number.isFinite(L && L.rz) ? L.rz : DEFAULT_LAYERS.rz, ...LIMITS.rz),
  spread: clamp(Number.isFinite(L && L.spread) ? L.spread : DEFAULT_LAYERS.spread, ...LIMITS.spread),
});

/* The group the stack should show for a place: the user's chosen group if still
   valid, else the group of the place in view, else the first group (or '' if ungrouped). */
export function pickGroup(d, wanted, cardIds) {
  const gs = groupsOf(d), held = new Set(gs.map((g) => g.id));
  if (wanted && held.has(wanted)) return wanted;
  const byPlace = groupAt(d, cardIds);
  if (byPlace && held.has(byPlace)) return byPlace;
  const ungrouped = flowsOf(d).some((f) => !f.g || !held.has(f.g));
  if (!gs.length) return '';
  if (wanted === '' && ungrouped) return '';
  return gs[0].id;
}

/* The place (from tunnels.js places) that holds the most cards touched by a group's flows. */
export function placeForGroup(d, groupId) {
  const all = places(d, heightOf, outlines(d));
  if (all.length < 2) return null;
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
  return best ? { x: best.x + W / 2, y: best.y + H / 2 } : null;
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

/* Build the 3D stack data for one group of flows in the place in view:
   layers (first flow lowest, capped at 12), pins per card (reaching the highest
   layer one of its lines touches), vias per shared line at each of its cards in
   view, tunnel shafts, and plane bounds. */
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
  const cardLevels = new Map();
  const lineLevels = new Map();
  const touch = (cid, lvl) => {
    if (!inPlace.has(cid)) return;
    if (!cardLevels.has(cid)) cardLevels.set(cid, new Set());
    cardLevels.get(cid).add(lvl);
  };

  const layers = kept.map((f, idx) => {
    const level = idx + 1;
    const ordered = linesIn(safe, f.id);
    const lines = [];
    ordered.forEach((l, stepIdx) => {
      const leg = legOf(l, inPlace, endIds);
      if (!leg) return;
      const index = lineIndex.get(l);
      lines.push({ line: l, index, step: stepIdx + 1, leg });
      if (leg === 'both' || leg === 'near') touch(l.a, level);
      if (l.b && (leg === 'both' || leg === 'far')) touch(l.b, level);
      if (!lineLevels.has(index)) lineLevels.set(index, { line: l, leg, levels: [] });
      lineLevels.get(index).levels.push(level);
    });
    return { id: f.id, name: f.name, level, lines };
  });

  const pins = placeCards
    .filter((c) => cardLevels.has(c.id))
    .map((c) => {
      const levels = [...cardLevels.get(c.id)].sort((a, b) => a - b);
      return { card: c.id, top: levels[levels.length - 1], levels, x: c.x + W / 2, y: c.y + H / 2 };
    });

  const vias = [];
  for (const [index, entry] of lineLevels) {
    const lvls = entry.levels;
    if (lvls.length < 2) continue;
    const l = entry.line, k = kindOf(safe, l);
    for (let i = 0; i < lvls.length - 1; i++) {
      const from = lvls[i], to = lvls[i + 1];
      if (entry.leg === 'both' || entry.leg === 'near') {
        vias.push({ card: l.a, end: 'a', from, to, line: l, index, kind: k || null });
      }
      if (l.b && (entry.leg === 'both' || entry.leg === 'far')) {
        vias.push({ card: l.b, end: 'b', from, to, line: l, index, kind: k || null });
      }
    }
  }

  const top = layers.length;
  const fullShafts = shafts.map((s) => ({ ...s, top }));
  const bounds = boundsOf(placeCards, placeRegions, fullShafts);
  const groupInfo = picked ? { id: picked.id, name: picked.name } : { id: '', name: gs.length ? 'Ungrouped' : 'Flows' };

  return {
    group: groupInfo,
    layers,
    omitted,
    cards: placeCards,
    regions: placeRegions,
    pins,
    vias,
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
  const bar = hasBar && w > 640 ? BAR_W : 0;
  const availW = Math.max(220, w - bar - 116);
  const availH = Math.max(200, h - RIBBON - 104);
  const persp = 1.14;   // perspective enlarges the closer front and upper layers
  const flatZ = Math.min(1, availW / (projW * persp), availH / (projBaseH * persp));
  const zScale = clamp(0.55 / Math.max(0.08, flatZ), 1, 3.2);
  const rise = Math.max(1, stack.layers.length) * spread * zScale * srx;
  const z = clamp(Math.min(1, availW / (projW * persp), availH / ((projBaseH + rise) * persp)), LIMITS.z[0], 1);
  const tx = Math.round(-bar / 2 + 10);
  const ty = Math.round((rise * z) / 2 + RIBBON / 2 + 6);
  return { z, tx, ty, zScale, fit: true };
}

/* ------------------------------------------------------------ drawing */

const STACK_ICON = '<path d="M12 3 3 8l9 5 9-5-9-5ZM3 12.5 12 17.5l9-5M3 17 12 22l9-5"/>';
const GO_ICON = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8h9M8.5 4.5 12 8l-3.5 3.5"/></svg>';

/* The Layers switch beside Lock in the tool ribbon, key 3 (box 45.21). */
export function layersBtnHtml(on = false) {
  return `<button type="button" class="pl-layers-btn" data-pl="layers" aria-pressed="${!!on}" aria-label="3D Layers view" ` +
    `title="${on ? 'Back to the flat view to edit (3)' : 'See flows stacked as 3D layers (3)'}">` +
    `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${STACK_ICON}</svg>Layers</button>`;
}

/* Where a shared-line via meets its card: the trace's exact endpoint on that card,
   falling back near the card's middle if no route is given. */
function viaPoint(d, v, way, cardMap) {
  const c = cardMap.get(v.card);
  if (!c) return [0, 0];
  if (way) {
    const a = cardMap.get(v.line.a) || d.cards.find((x) => x.id === v.line.a);
    const b = v.line.b ? (cardMap.get(v.line.b) || d.cards.find((x) => x.id === v.line.b)) : null;
    if (v.end === 'a' && way.points && way.points.length >= 2) {
      const pts = toEdges(way.points, a, v.line.t ? null : b, W, heightOf);
      return pts[0];
    }
    if (v.end === 'b') {
      const src = v.line.t ? way.far && way.far.points : way.points;
      if (src && src.length >= 2) {
        const pts = toEdges(src, v.line.t ? null : a, b, W, heightOf);
        return pts[pts.length - 1];
      }
    }
  }
  return [c.x + W / 2 + 10, c.y + H / 2];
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

/* The 3D stack HTML and SVG: base plane of regions and flat white card chips,
   vertical card pins, vertical shared-line vias, tunnel shafts, and one see-through
   flow plane per flow with its flat-view traces and step numbers. */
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

  /* Cards touched by the isolated layer (when one is isolated), so others softly dim. */
  const onlyLayer = only ? stack.layers.find((x) => x.id === only) : null;
  const activeCards = onlyLayer
    ? new Set(onlyLayer.lines.flatMap(({ line: l, leg }) => [
        ...(leg === 'both' || leg === 'near' ? [l.a] : []),
        ...(l.b && (leg === 'both' || leg === 'far') ? [l.b] : []),
      ]))
    : null;

  /* 1. Base plane: regions as soft outlines, cards as flat white chips, base tunnel pads. */
  const regions = stack.regions.slice().sort((a, b) => b.w * b.h - a.w * a.h).map((r) =>
    `<div class="pl-r3" style="left:${r.x - ox}px;top:${r.y - oy}px;width:${r.w}px;height:${r.h}px"><span>${esc(r.name)}</span></div>`).join('');

  const chips = stack.cards.map((c) => {
    const dim = activeCards && !activeCards.has(c.id);
    const sh = shapeOf(c);
    return `<div class="pl-chip${sh ? ` s-${sh}` : ''}${dim ? ' dim' : ''}" data-cid="${esc(c.id)}" style="left:${c.x - ox}px;top:${c.y - oy}px;width:${W}px;height:${H}px" title="${esc(pathOf(c))}">` +
      `<b>${esc(c.method)}</b>${c.job ? `<span>${esc(c.job)}</span>` : ''}</div>`;
  }).join('');

  /* 2. Pins: thin near-black vertical rods rising from each touched card's middle. */
  const pins = stack.pins.map((p) => {
    const dim = activeCards && !activeCards.has(p.card);
    const top = onlyLayer && activeCards.has(p.card) ? onlyLayer.level : p.top;
    const c = cardMap.get(p.card);
    const tip = c ? `${c.method}: layers ${p.levels.join(', ')}` : '';
    return `<div class="pl-pin${dim ? ' dim' : ''}" data-cid="${esc(p.card)}" style="left:${p.x - ox}px;top:${p.y - oy}px;--top:${top}" title="${esc(tip)}"></div>`;
  }).join('');

  /* 3. Vias: short vertical ties joining layers that share a line, at each of its cards. */
  const vias = stack.vias.map((v) => {
    const [vx, vy] = viaPoint(d, v, ways[v.index], cardMap);
    const span = v.to - v.from;
    const dim = !!onlyLayer;   // vias bridge two layers, so they step back when a single layer is isolated
    const st = v.kind ? styleOf(v.kind) + ';' : '';
    const c = cardMap.get(v.card);
    return `<div class="pl-via${dim ? ' dim' : ''}" data-cid="${esc(v.card)}" data-from="${v.from}" data-to="${v.to}" ` +
      `style="${st}left:${Math.round(vx - ox)}px;top:${Math.round(vy - oy)}px;--from:${v.from};--span:${span}" ` +
      `title="${esc(`${c ? c.method : v.card}: via joining layer ${v.from} and layer ${v.to}`)}"></div>`;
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

  /* 5. Flow planes: one see-through layer per flow, first flow lowest. */
  const planes = stack.layers.map((layer) => {
    const isOnly = only === layer.id;
    const isDim = (only && !isOnly) || (!only && hover && hover !== layer.id);
    const isHover = !only && hover === layer.id;
    const traces = layer.lines.map(({ line: l, index, step, leg }) => {
      const way = ways[index];
      if (!way) return '';
      const k = kindOf(d, l);
      const p = linePath(d, l, way, leg);
      const arr = k ? `pl3-arr-${k.color}` : 'pl3-arr';
      return `<g class="pl-line${k ? ' kind' : ''}"${k ? ` style="${styleOf(k)}"` : ''}><path d="${p}" marker-end="url(#${arr})"/></g>` +
        stepBadgeHtml(d, l, way, leg, step, k);
    }).join('');
    const emptyTag = !layer.lines.length ? '<span class="pl-lempty">No lines yet</span>' : '';
    return `<div class="pl-plane flow${isOnly ? ' on' : ''}${isDim ? ' dim' : ''}${isHover ? ' hover' : ''}" ` +
      `data-pl="layer" data-f="${esc(layer.id)}" data-lvl="${layer.level}" style="--lvl:${layer.level}" ` +
      `role="button" tabindex="0" aria-pressed="${isOnly}" ` +
      `title="${esc(layer.name)} (layer ${layer.level}): click to ${isOnly ? 'show all layers' : 'isolate this layer'}">` +
      `<span class="pl-lname"><i>${layer.level}</i>${esc(layer.name)}</span>${emptyTag}` +
      `<svg class="pl-trace" width="${bw}" height="${bh}" viewBox="${ox} ${oy} ${bw} ${bh}">${traces}</svg>` +
      '</div>';
  }).join('');

  const emptyStack = !stack.layers.length
    ? `<p class="pl-stack-empty">${esc(stack.group.name)} has no flows yet. Press 3 for the flat view and F to make one.</p>`
    : '';

  const stackStyle = `width:${bw}px;height:${bh}px;margin-left:${-bw / 2}px;margin-top:${-bh / 2}px;` +
    `--rx:${L.rx}deg;--rz:${L.rz}deg;--spread:${Math.round(L.spread * zScale)}px;--z:${view.z};--s:${strokeS};` +
    `transform:translate(${view.tx}px,${view.ty}px) scale3d(${view.z},${view.z},${view.z}) rotateX(${L.rx}deg) rotateZ(${L.rz}deg)`;

  return `<div class="pl-stage3d" tabindex="0" aria-label="3D Layers view of ${esc(stack.group.name)}">` +
    `<svg class="pl-defs" width="0" height="0" aria-hidden="true"><defs>${arrowsHtml('pl3-arr')}</defs></svg>` +
    `<div class="pl-stack${only ? ' isolated' : ''}${hover && !only ? ' hovering' : ''}" style="${stackStyle}">` +
    `<div class="pl-plane base"><span class="pl-lname base-tag">Base · ${stack.cards.length} card${stack.cards.length === 1 ? '' : 's'}</span>${regions}${chips}</div>` +
    pins + vias + planes + shafts +
    `</div>${emptyStack}</div>`;
}

/* The right bar while in 3D Layers mode: active group's flows top-to-bottom,
   Spread slider (40 to 160 px), omitted-flows notice over 12, and other group headers. */
export function layersBarHtml(P, stack) {
  const d = P.d;
  if (!d) return '';
  const L = clampLayers(P.layers || DEFAULT_LAYERS);
  const only = L.only || '';
  const gs = groupsOf(d), held = new Set(gs.map((g) => g.id));
  const looseCount = flowsOf(d).filter((f) => !f.g || !held.has(f.g)).length;

  const rows = stack.layers.slice().reverse().map((layer) => {
    const isOnly = only === layer.id;
    const n = layer.lines.length;
    return `<li><button type="button" class="pl-kind pl-lrow${isOnly ? ' on' : ''}" data-pl="layer" data-f="${esc(layer.id)}" ` +
      `aria-pressed="${isOnly}" title="${esc(layer.name)} (layer ${layer.level}): click to ${isOnly ? 'show all layers' : 'isolate'}">` +
      `<b class="pl-lnum">${layer.level}</b><span>${esc(layer.name)}</span><i>${n}</i></button></li>`;
  }).join('');

  const list = rows
    ? `<ul class="pl-llist">${rows}</ul>`
    : `<p class="pl-none">${esc(stack.group.name)} has no flows yet. Press 3 for the flat view and F to make one.</p>`;

  const capNote = stack.omitted > 0
    ? `<p class="pl-lcap">${stack.omitted} more flow${stack.omitted === 1 ? '' : 's'} left out (at most ${MAX_LAYERS} layers). Split this group to see them.</p>`
    : '';

  const slider = `<label class="pl-spread"><span>Spread<i>${L.spread} px</i></span>` +
    `<input type="range" min="${LIMITS.spread[0]}" max="${LIMITS.spread[1]}" step="2" value="${L.spread}" data-plspread ` +
    `aria-label="Room between layers" title="Room between layers (${LIMITS.spread[0]} to ${LIMITS.spread[1]} px)"></label>`;

  const otherGroups = gs.filter((g) => g.id !== stack.group.id).map((g) => {
    const n = flowsOf(d).filter((f) => f.g === g.id).length;
    return `<li class="pl-ghead"><button type="button" class="pl-group" data-pl="lgroup" data-g="${esc(g.id)}" title="Switch 3D Layers to ${esc(g.name)}">` +
      `<span>${esc(g.name)}</span><i>${n}</i></button></li>`;
  }).join('');

  const looseRow = stack.group.id && looseCount
    ? `<li class="pl-ghead"><button type="button" class="pl-group" data-pl="lgroup" data-g="" title="Switch 3D Layers to ungrouped flows"><span>Ungrouped</span><i>${looseCount}</i></button></li>`
    : '';

  const others = otherGroups || looseRow ? `<h2>Other groups</h2><ul>${otherGroups}${looseRow}</ul>` : '';

  return `<div class="pl-lhead"><h2>${esc(stack.group.name)}</h2><i>${stack.layers.length} layer${stack.layers.length === 1 ? '' : 's'}</i></div>` +
    slider + list + capNote + others;
}

/* The hint line at the bottom left while viewing the 3D stack. */
export function layersHint(P, stack) {
  const L = P.layers || DEFAULT_LAYERS;
  const only = L.only && stack.layers.find((x) => x.id === L.only);
  const text = only
    ? `Showing only ${only.name}. Click it again or press Escape for all layers. Drag to turn, Shift+drag to move.`
    : !stack.layers.length
      ? `${stack.group.name} has no flows yet. Press 3 for the flat view to add flows.`
      : 'Drag to turn, Shift+drag to move, scroll to zoom. Hover a layer to lift, click to isolate, double-click a shaft to cross. Press 3 for flat view.';
  return `<p class="pl-tip">${esc(text)}</p>`;
}
