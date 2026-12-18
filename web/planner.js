/*
 * The Build Planner (box 45, t-4350e5719a): the parts of projects already
 * built, as cards, and designs made by placing them in a space and joining
 * them. A card shows only its name, as a path (t-861054f778): the project and
 * job above, the method large, the tools below. A card placed in a design is
 * the design's own copy (t-9b763d34c1); one is swapped for another with the
 * same job and keeps its place and its lines, and a line whose ends do not
 * match is marked, never refused (t-cb5d066e79).
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const W = 224, H = 92;
const GAP_X = 72, GAP_Y = 36, PER_ROW = 3;

export const pathOf = (c) => [c.project, c.job, c.method, c.tools].filter(Boolean).join(' > ');
const said = (c) => [pathOf(c), c.works_on, ...(c.takes || []), ...(c.gives || []), ...(c.finds || [])].join(' ').toLowerCase();

/* The cards holding every word typed, as the agents' cards tool finds them. */
export function findCards(cards, q) {
  const words = String(q || '').toLowerCase().match(/[\p{L}\p{N}_]+/gu) || [];
  return (cards || []).filter((c) => { const t = said(c); return words.every((w) => t.includes(w)); });
}
export function byJob(cards) {
  const out = new Map();
  for (const c of cards) {
    const k = c.job.toLowerCase();
    if (!out.has(k)) out.set(k, { job: c.job, cards: [] });
    out.get(k).cards.push(c);
  }
  return [...out.values()];
}

/* Whether what one card gives is something the next takes; null when one does not say. */
export function matches(a, b) {
  if (!(a.gives || []).length || !(b.takes || []).length) return null;
  const t = b.takes.map((x) => x.toLowerCase());
  return a.gives.some((g) => t.includes(g.toLowerCase()));
}

/* ------------------------------------------------------------ a design and its changes */

export const newId = (cards) => { let n = 1; while (cards.some((c) => c.id === 'c' + n)) n++; return 'c' + n; };

/* The first free place: three to a row, skipping any a card already covers. */
export function freeSpot(cards) {
  for (let i = 0; ; i++) {
    const x = (i % PER_ROW) * (W + GAP_X), y = Math.floor(i / PER_ROW) * (H + GAP_Y);
    if (!cards.some((c) => Math.abs(c.x - x) < W && Math.abs(c.y - y) < H)) return { x, y };
  }
}

/* The design's own copy of a library card. */
export const copyOf = (card, id, at) => ({
  id, card: card.id, project: card.project, job: card.job, method: card.method, tools: card.tools || '', works_on: card.works_on || '',
  takes: [...(card.takes || [])], gives: [...(card.gives || [])], boxes: [...(card.boxes || [])], was: pathOf(card), x: at.x, y: at.y,
});
export const ownCard = (id, at) => ({
  id, card: null, project: '', job: 'New job', method: 'New card', tools: '', works_on: '', takes: [], gives: [], boxes: [], was: '', x: at.x, y: at.y,
});

export function place(d, card, at) {
  const spot = at || freeSpot(d.cards), id = newId(d.cards);
  return { d: { ...d, cards: d.cards.concat(card ? copyOf(card, id, spot) : ownCard(id, spot)) }, id };
}
export const swapCard = (d, id, card) => ({ ...d, cards: d.cards.map((c) => (c.id === id ? copyOf(card, id, c) : c)) });
export const dropCard = (d, id) => ({ ...d, cards: d.cards.filter((c) => c.id !== id), lines: d.lines.filter((l) => l.a !== id && l.b !== id) });
export const setCard = (d, id, over) => ({ ...d, cards: d.cards.map((c) => (c.id === id ? { ...c, ...over } : c)) });
export function join(d, a, b) {
  if (a === b || d.lines.some((l) => l.a === a && l.b === b)) return d;
  return { ...d, lines: d.lines.concat({ a, b }) };
}
export const cut = (d, a, b) => ({ ...d, lines: d.lines.filter((l) => l.a !== a || l.b !== b) });

/* The other library cards that do the same job. */
export const swaps = (cards, c) => (cards || []).filter((x) => x.job.toLowerCase() === c.job.trim().toLowerCase() && x.id !== c.card);
export const words = (s) => String(s || '').split(',').map((x) => x.trim()).filter(Boolean);

/* ------------------------------------------------------------ drawing */

/* A line leaves the right side for a card further right. To a card under or
   over it, it leaves the bottom or top instead, or it would loop behind both.
   It ends short of the dot it reaches, so its arrow shows. */
export function linePath(a, b) {
  const across = b.x - (a.x + W), down = b.y - (a.y + H), up = a.y - (b.y + H);
  if (across < 24 && (down >= 0 || up >= 0)) {
    const s = down >= 0 ? 1 : -1, x1 = a.x + W / 2, x2 = b.x + W / 2;
    const y1 = down >= 0 ? a.y + H : a.y, y2 = (down >= 0 ? b.y : b.y + H) - 2 * s;
    const k = s * Math.max(18, Math.min(90, Math.abs(y2 - y1) / 2));
    return `M${x1} ${y1} C${x1} ${y1 + k} ${x2} ${y2 - k} ${x2} ${y2}`;
  }
  return reach(a, b.x - 8, b.y + H / 2);
}
function reach(a, x2, y2) {
  const x1 = a.x + W, y1 = a.y + H / 2, k = Math.max(24, Math.min(160, Math.abs(x2 - x1) / 2));
  return `M${x1} ${y1} C${x1 + k} ${y1} ${x2 - k} ${y2} ${x2} ${y2}`;
}
const ARROWS = ['pl-arr', 'pl-arr-bad'].map((id) =>
  `<marker id="${id}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0.5 0.5 7.5 4 0.5 7.5Z"/></marker>`).join('');
/* The view that shows every card, never larger than life. */
export function fitTo(cards, w, h) {
  if (!cards.length) return { tx: 40, ty: 40, z: 1 };
  const l = Math.min(...cards.map((c) => c.x)), t = Math.min(...cards.map((c) => c.y));
  const r = Math.max(...cards.map((c) => c.x)) + W, b = Math.max(...cards.map((c) => c.y)) + H;
  const z = Math.max(0.3, Math.min(1, (w - 80) / (r - l), (h - 120) / (b - t)));
  return { z, tx: (w - (r - l) * z) / 2 - l * z, ty: (h - (b - t) * z) / 2 - t * z };
}

const plus = '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M7 2.5v9M2.5 7h9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>';

/* The sidebar under Build Planner: the designs by name, and New design. */
export function sideHtml(P) {
  const rows = (P.designs || []).map((d) =>
    `<button type="button" class="sl-row${P.d && P.d.id === d.id ? ' on' : ''}" data-pl="open" data-id="${d.id}" title="${esc(d.name)}">` +
    `<span class="nm">${esc(d.name)}</span><span class="n">${d.cards} card${d.cards === 1 ? '' : 's'}</span></button>`).join('');
  const none = P.failed ? 'The designs could not be read.' : P.designs ? 'No design yet.' : 'Reading the designs…';
  return `<span class="sl-h">Designs</span>${rows || `<span class="sl-empty">${none}</span>`}` +
    `<button type="button" class="sl-add" data-pl="new">${plus}New design</button>`;
}

const names = (c) => `<span class="pl-job">${esc([c.project, c.job].filter(Boolean).join(' > '))}</span><b>${esc(c.method)}</b>` +
  (c.tools ? `<span class="pl-tools">${esc(c.tools)}</span>` : '');

export function libraryHtml(P) {
  const open = !!P.d;
  const groups = byJob(findCards(P.cards, P.q)).map((g) => `<section><h3>${esc(g.job)}</h3>` + g.cards.map((c) =>
    `<button type="button" class="pl-lib" data-pl="add" data-id="${c.id}" draggable="${open}"${open ? '' : ' disabled'} ` +
    `title="${esc(open ? 'Add ' + pathOf(c) + ' to the design' : 'Open a design first')}">${names(c)}</button>`).join('') + '</section>').join('');
  const none = !P.cards ? 'Reading the cards…' : P.cards.length ? 'No card holds all of those words.' : 'No cards yet. An agent adds the cards of a project you built.';
  return groups || `<p class="pl-none">${none}</p>`;
}

export function cardsHtml(P) {
  return P.d.cards.map((c) =>
    `<div class="pl-card${P.sel === c.id ? ' on' : ''}${c.card == null ? ' own' : ''}" data-cid="${c.id}" style="left:${c.x}px;top:${c.y}px">` +
    `<button type="button" class="pl-face" data-pl="pick" data-id="${c.id}" aria-pressed="${P.sel === c.id}" title="${esc(pathOf(c))}">${names(c)}</button>` +
    `<span class="pl-dot in" aria-hidden="true"></span>` +
    `<span class="pl-dot out" data-out="${c.id}" aria-hidden="true" title="Drag to another card to connect"></span></div>`).join('');
}

/* Every line, marked when its ends do not match, and the one being drawn. */
export function linesHtml(d, drag) {
  const by = new Map(d.cards.map((c) => [c.id, c]));
  const drawn = d.lines.map((l) => {
    const a = by.get(l.a), b = by.get(l.b), bad = matches(a, b) === false, p = linePath(a, b);
    const why = `${a.method} to ${b.method}` + (bad ? `: gives ${a.gives.join(', ')}, takes ${b.takes.join(', ')}` : '');
    return `<g class="pl-line${bad ? ' bad' : ''}"><path d="${p}" marker-end="url(#pl-arr${bad ? '-bad' : ''})"/><path class="hit" d="${p}" data-pl="line" data-a="${l.a}" data-b="${l.b}">` +
      `<title>${esc(why)}. Click to remove.</title></path></g>`;
  }).join('');
  return `<defs>${ARROWS}</defs>` + drawn + (drag ? `<path class="pl-drag" d="${reach(drag.a, drag.x, drag.y)}"/>` : '');
}

export const spaceHint = (P) => (!P.d || P.d.cards.length ? '' :
  '<p class="pl-empty">Click a card on the left to bring it in, then drag from its right dot to the next card.</p>');

/* Picking a card opens it here: its name to change, what it joins, where it
   came from, and what it can be swapped for. */
export function inspectorHtml(P) {
  const c = P.d && P.d.cards.find((x) => x.id === P.sel);
  if (!c) return '';
  const other = (id) => P.d.cards.find((x) => x.id === id);
  const field = (k, label, v, hint = '') =>
    `<label>${label}<input data-plf="${k}" value="${esc(v)}" maxlength="120" autocomplete="off"${hint ? ` placeholder="${hint}"` : ''}></label>`;
  const wire = (l, way, x) => `<li><i>${way}</i><span>${esc(x.method)}</span>${matches(other(l.a), other(l.b)) === false ? '<em>does not match</em>' : ''}` +
    `<button type="button" data-pl="cut" data-a="${l.a}" data-b="${l.b}" aria-label="Remove the line from ${esc(other(l.a).method)} to ${esc(other(l.b).method)}">Remove</button></li>`;
  const from = P.d.lines.filter((l) => l.b === c.id), to = P.d.lines.filter((l) => l.a === c.id);
  const free = P.d.cards.filter((x) => x.id !== c.id && !to.some((l) => l.b === x.id));
  const alt = swaps(P.cards, c);
  return `<div class="pl-ih"><h2>${esc(c.method)}</h2><button type="button" class="ch-x" data-pl="close" aria-label="Close">×</button></div>` +
    `<p class="pl-from">${c.was ? `From <span>${esc(c.was)}</span>. Changes stay in this design.` : 'Your own card.'}</p>` +
    `<div class="pl-form">${field('job', 'Job', c.job)}${field('method', 'Method', c.method)}${field('tools', 'Tools', c.tools)}` +
    `${field('works_on', 'Works on', c.works_on, 'documents')}${field('takes', 'Takes', (c.takes || []).join(', '), 'question, passages')}` +
    `${field('gives', 'Gives', (c.gives || []).join(', '), 'answer')}</div>` +
    '<h3>Connections</h3>' + (from.length + to.length
      ? `<ul class="pl-wires">${from.map((l) => wire(l, 'from', other(l.a))).join('')}${to.map((l) => wire(l, 'to', other(l.b))).join('')}</ul>`
      : '<p class="pl-none">Not connected yet.</p>') +
    (free.length ? `<label class="pl-sel">Connect to<select data-plf="connect"><option value="">Pick a card</option>` +
      `${free.map((x) => `<option value="${x.id}">${esc(x.method)}</option>`).join('')}</select></label>` : '') +
    (alt.length ? `<h3>Swap for</h3>${alt.map((x) => `<button type="button" class="pl-lib" data-pl="swap" data-id="${x.id}">${names(x)}</button>`).join('')}` : '') +
    ((c.boxes || []).length ? `<h3>Built in</h3><div class="pl-boxes">${c.boxes.map((r) =>
      `<button type="button" data-pl="box" data-ref="${esc(r)}" title="Open it on the map">${esc((refOf(r) || { box: r }).box)}</button>`).join('')}</div>` : '') +
    '<button type="button" class="kbtn quiet pl-rm" data-pl="drop">Remove from the design</button>';
}

/* A hex ref names its canvas first and its box last. */
export function refOf(ref) {
  const m = /^h:([^/]+)\/([^/]+)\/(.+)$/.exec(String(ref));
  return m ? { canvas: m[1], totem: m[2], box: m[3] } : null;
}

/* What Ask an agent copies, to paste into Claude or Gemini. */
export const requestText = (name) =>
  `Check my design "${name}" in AutomatU's Build Planner. Read it with AutomatU's design tool (name: "${name}"), open the plan boxes and decisions behind ` +
  'each card, and tell me for every card whether it fits, fits with changes or does not fit, and why. Then say what the design is missing; look in ' +
  "AutomatU's cards tool first for parts I have already built. Change nothing.";
