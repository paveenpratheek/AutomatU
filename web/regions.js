/*
 * Regions in a design (t-f38685b4c8): named areas behind the cards, showing
 * which system each card belongs to, and the tool ribbon they are drawn from
 * (t-2f7a990e43). A card is in a region by lying in it: its middle inside the
 * area (t-e521152d53). planner.py tells where a card is the same way.
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const CARD = { w: 224, h: 92 };   // a card's face; its protocols hang below, so adding one never moves its middle
export const LEAST = { w: 160, h: 110 };
const PAD = 20, NAME = 34;

export const regionsOf = (d) => (d && d.regions) || [];
const size = (r) => r.w * r.h;
const holds = (r, c) => { const x = c.x + CARD.w / 2, y = c.y + CARD.h / 2; return x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h; };
const within = (a, b) => a.id !== b.id && size(a) < size(b) && a.x >= b.x && a.y >= b.y && a.x + a.w <= b.x + b.w && a.y + a.h <= b.y + b.h;

/* What lies in a region, and moves with it. */
export const heldBy = (d, id) => {
  const r = regionsOf(d).find((x) => x.id === id);
  const ends = (d.tunnels || []).flatMap((t) => t.ends.map((p, i) => ({ id: `${t.id}:${i}`, ...p })));   // a tunnel's end goes with the region it is in
  return r ? { ends: ends.filter((p) => holds(r, p)).map((p) => p.id), cards: d.cards.filter((c) => holds(r, c)).map((c) => c.id), regions: regionsOf(d).filter((x) => within(x, r)).map((x) => x.id) } : { ends: [], cards: [], regions: [] };
};
/* The innermost region a card lies in. */
export const regionOf = (d, c) => regionsOf(d).filter((r) => holds(r, c)).sort((a, b) => size(a) - size(b))[0] || null;

/* A box drawn from any corner to any other, never too small to take hold of. */
export function boxOf(x1, y1, x2, y2) {
  return { x: Math.round(Math.min(x1, x2)), y: Math.round(Math.min(y1, y2)), w: Math.max(LEAST.w, Math.round(Math.abs(x2 - x1))), h: Math.max(LEAST.h, Math.round(Math.abs(y2 - y1))) };
}
export function addRegion(d, box) {
  let n = 1;
  while (regionsOf(d).some((r) => r.id === 'r' + n)) n++;
  return { d: { ...d, regions: regionsOf(d).concat({ id: 'r' + n, name: 'New region', ...box }) }, id: 'r' + n };
}
export const setRegion = (d, id, over) => ({ ...d, regions: regionsOf(d).map((r) => (r.id === id ? { ...r, ...over } : r)) });
export const dropRegion = (d, id) => ({ ...d, regions: regionsOf(d).filter((r) => r.id !== id) });
/* Moved by its name, with what lay in it when it was taken hold of. */
export function moveRegion(d, id, held, dx, dy) {
  const by = (x) => ({ ...x, x: Math.round(x.x + dx), y: Math.round(x.y + dy) });
  const ends = held.ends || [], tunnels = ends.length && { tunnels: d.tunnels.map((t) => ({ ...t, ends: t.ends.map((p, i) => (ends.includes(`${t.id}:${i}`) ? by(p) : p)) })) };
  return { ...d, ...tunnels, cards: d.cards.map((c) => (held.cards.includes(c.id) ? by(c) : c)), regions: regionsOf(d).map((r) => (r.id === id || held.regions.includes(r.id) ? by(r) : r)) };
}
/* A card that grew, and those it pushed down, stay inside the regions they were in: each stretches, and so do those around it. */
export function stretch(was, d, ids, heightOf) {
  const regions = regionsOf(d).map((r) => ({ ...r }));
  for (const r of regions.slice().sort((a, b) => size(a) - size(b))) {
    const old = regionsOf(was).find((x) => x.id === r.id), reach = (x, y) => { r.w = Math.max(r.w, x + PAD - r.x); r.h = Math.max(r.h, y + PAD - r.y); };
    for (const c of d.cards) if (ids.includes(c.id) && holds(old, was.cards.find((x) => x.id === c.id))) reach(c.x + CARD.w, c.y + heightOf(c));
    for (const x of regions) if (within(regionsOf(was).find((y) => y.id === x.id), old) && !within(x, r)) reach(x.x + x.w, x.y + x.h);
  }
  return { ...d, regions };
}
/* Each region's whole outline, its name with it, for the view that shows everything. */
export const outlines = (d) => regionsOf(d).map((r) => ({ x: r.x, y: r.y - NAME, w: r.w, h: r.h + NAME }));

/* The larger behind the smaller. */
export function regionsHtml(P) {
  const how = P.locked ? 'Locked in its place. Double-click to rename.' : 'Drag to move it with everything in it. Double-click to rename.';
  return regionsOf(P.d).slice().sort((a, b) => size(b) - size(a)).map((r) => {
    const on = P.region === r.id, named = P.naming === r.id;
    return `<div class="pl-region${on ? ' on' : ''}" style="left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px"><div class="pl-rname">` +
      (named ? `<input data-plr value="${esc(r.name)}" maxlength="120" autocomplete="off" aria-label="The region's name">`
        : `<button type="button" data-pl="region" data-id="${esc(r.id)}" data-rid="${esc(r.id)}" aria-pressed="${on}" title="${how}">${esc(r.name)}</button>` +
          (on ? `<button type="button" class="x" data-pl="unregion" data-id="${esc(r.id)}" aria-label="Remove the region ${esc(r.name)}" title="Remove the region. Its cards stay.">×</button>` : '')) +
      `</div>${P.locked ? '' : `<span class="pl-corner" data-corner="${esc(r.id)}" aria-hidden="true" title="Drag to resize"></span>`}</div>`;
  }).join('') + (P.drag && P.drag.kind === 'region' && P.drag.box ? (({ x, y, w, h }) => `<div class="pl-region draft" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px"></div>`)(P.drag.box) : '');
}

/* The tool ribbon, drawn and keyed as CanvasX's where it has the same tool (t-645c7225a8). */
const ICON = {
  select: '<path d="M5 9l-3 3 3 3M9 5l3-3 3 3M19 9l3 3-3 3M9 19l3 3 3-3M2 12h20M12 2v20"/>',
  pan: '<path d="M18 11V6a2 2 0 0 0-4 0v4M14 11V4a2 2 0 0 0-4 0v6M10 11V5a2 2 0 0 0-4 0v7M6 14v-2a2 2 0 0 0-4 0v6a8 8 0 0 0 8 8h2a8 8 0 0 0 8-8v-7a2 2 0 0 0-4 0"/>',
  card: '<rect x="2" y="6" width="20" height="12" rx="3"/><path d="M6 10.5h6M6 13.5h9"/>',
  connect: '<circle cx="5" cy="19" r="2.5"/><circle cx="19" cy="5" r="2.5"/><path d="M7 17 17 7"/>',
  region: '<rect x="3" y="3" width="18" height="18" rx="2" stroke-dasharray="4 3"/>',
  tunnel: '<path d="M3 20v-8a5 5 0 0 1 10 0v8zM16 8.5A5 5 0 0 1 21 13.5V20h-4"/><path d="M6.5 20v-7a1.5 1.5 0 0 1 3 0v7"/>',
  flow: '<path d="M12 3 2.5 8 12 13l9.5-5zM2.5 12.5 12 17.5l9.5-5M2.5 17 12 22l9.5-5"/>',
};
export const TOOLS = {
  select: { key: 'v', name: 'Select', tip: '' },
  pan: { key: 'h', name: 'Pan', tip: 'Drag anywhere to move the space. Press V to select again.' },
  card: { key: 'c', name: 'Card', label: true, tip: 'Click where your own card should go.' },
  connect: { key: 'l', name: 'Connect', label: true, tip: 'Choose a line at the right, then drag from a card to another. Press V when done.' },
  region: { key: 'r', name: 'Region', label: true, tip: 'Drag over the cards that belong together.' },
  flow: { key: 'f', name: 'Flow', label: true, tip: '' },
  tunnel: { key: 't', name: 'Tunnel', label: true, tip: 'Click where the tunnel starts. Drag to move the view.' },
};
export const toolFor = (key) => Object.keys(TOOLS).find((t) => TOOLS[t].key === String(key).toLowerCase()) || '';
/* The lock is no tool: it stays on whichever is taken, so cards and regions are not moved by a slip (t-9a66529fea). */
export const LOCK = 'k';
const VIEW_TIP = 'The stack is for viewing. Press 3 for the flat view to edit.';
const lockHtml = (on, viewing = false) => `<span class="sep" aria-hidden="true"></span><button type="button" class="pl-lock" data-pl="lock" aria-pressed="${on}"${viewing ? ' disabled' : ''} aria-label="Lock the design" title="${viewing ? VIEW_TIP : on ? 'Locked: cards and regions stay where they are. Press to unlock (K)' : 'Lock cards and regions where they are (K)'}">` +
  `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="${on ? 'M8 11V7a4 4 0 0 1 8 0v4' : 'M8 11V7a4 4 0 0 1 7.6-1.7'}"/></svg>${on ? 'Locked' : 'Lock'}</button>`;
export function ribbonHtml(tool, locked = false, viewing = false) {
  return Object.entries(TOOLS).map(([k, t]) => `${k === 'card' ? '<span class="sep" aria-hidden="true"></span>' : ''}<button type="button" data-pl="tool" data-tool="${k}" aria-pressed="${!viewing && k === tool}"${viewing ? ' disabled' : ''} ` +
    `title="${viewing ? VIEW_TIP : `${t.name} (${t.key.toUpperCase()})`}" aria-label="${t.name}"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[k]}</svg>${t.label ? t.name : ''}</button>`).join('') + lockHtml(locked, viewing);
}
