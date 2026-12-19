/*
 * The Build Planner (box 45, t-4350e5719a): the parts of projects already
 * built, as cards, and designs made by placing them in a space and joining
 * them. A card shows only its name, as a path (t-861054f778): the project and
 * job above, the method large, the tools below. A card placed in a design is
 * the design's own copy (t-9b763d34c1); one is swapped for another with the
 * same job and keeps its place and its lines, and a line whose ends do not
 * match is marked, never refused (t-cb5d066e79). Under its name a card lists
 * the protocols it is joined through, MCP and A2A, and a line can leave one of
 * them (t-9d737027b0).
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
import { foldRow } from './repotree.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const W = 224, H = 92, ROW = 30;   // a card's face, and one protocol under it
const GAP_X = 72, GAP_Y = 36, PER_ROW = 3;

const project = (c) => (c.project === c.method ? '' : c.project);   // a whole project is named once
export const pathOf = (c) => [project(c), c.job, c.method, c.tools].filter(Boolean).join(' > ');
const said = (c) => [pathOf(c), c.works_on, ...(c.takes || []), ...(c.gives || []), ...(c.finds || []),
  ...protocols(c).flatMap((p) => [p.kind, p.name, ...p.tools])].join(' ').toLowerCase();

/* ------------------------------------------------------------ protocols */

const KINDS = { MCP: 'Tools an agent calls', A2A: 'One agent asks another' };
const TYPES = { stdio: 'stdio', sse: 'SSE', http: 'Streamable HTTP' };
const protocols = (c) => c.protocols || [];
export const heightOf = (c) => H + ROW * protocols(c).length;
const protocolOf = (c, p) => (p ? protocols(c).find((x) => x.id === p) : undefined);

/* Whether the words hold a token itself and not the name of its place
   (t-15abc68b56); planner.py judges the same way. */
export function looksSecret(text) {
  const t = String(text || '');
  if (/\bAU-(?!XXXX-XXXX\b)[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}\b/.test(t)) return true;
  return (t.match(/[A-Za-z0-9_-]{20,}/g) || []).some((x) => /\d/.test(x) && /[A-Za-z]/.test(x) && !/^[A-Z][A-Z0-9]*(_[A-Z0-9]+)+$/.test(x));
}

/* With over, it arrives filled in: an MCP read from a repository brings its type and tools. */
export function addProtocol(d, id, kind, over) {
  const c = d.cards.find((x) => x.id === id);
  let n = 1;
  while (protocols(c).some((p) => p.id === 'p' + n)) n++;
  const p = { id: 'p' + n, kind, name: '', tools: [], type: kind === 'MCP' ? 'stdio' : '', bearer: false, token: '' };
  const next = setCard(d, id, { protocols: protocols(c).concat(p) });
  return { d: makeRoom(over ? setProtocol(next, id, p.id, over) : next, id), p: p.id };
}
/* Over stdio an MCP runs on this PC, with no header to carry a token (t-306b6ea05a). */
export function setProtocol(d, id, p, over) {
  const was = protocolOf(d.cards.find((c) => c.id === id), p), next = { ...was, ...over };
  if (next.type === 'stdio') next.bearer = false;
  if (!next.bearer) next.token = '';
  return setCard(d, id, { protocols: protocols(d.cards.find((c) => c.id === id)).map((x) => (x.id === p ? next : x)) });
}
export function dropProtocol(d, id, p) {
  const kept = setCard(d, id, { protocols: protocols(d.cards.find((c) => c.id === id)).filter((x) => x.id !== p) });
  return { ...kept, lines: kept.lines.filter((l) => l.a !== id || l.p !== p) };
}
/* A card that grew moves down those it would now cover. */
export function makeRoom(d, id) {
  const cards = d.cards.map((c) => ({ ...c })), grew = [cards.find((c) => c.id === id)];
  while (grew.length) {
    const a = grew.shift(), end = a.y + heightOf(a);
    for (const c of cards) if (c !== a && Math.abs(c.x - a.x) < W && c.y > a.y && c.y < end + 12) { c.y = end + GAP_Y; grew.push(c); }
  }
  return { ...d, cards };
}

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
export function freeSpot(cards, h = H) {
  for (let i = 0; ; i++) {
    const x = (i % PER_ROW) * (W + GAP_X), y = Math.floor(i / PER_ROW) * (H + GAP_Y);
    if (!cards.some((c) => Math.abs(c.x - x) < W && y < c.y + heightOf(c) && c.y < y + h)) return { x, y };
  }
}

/* The design's own copy of a library card. */
export const copyOf = (card, id, at) => ({
  id, card: card.id, project: card.project, job: card.job, method: card.method, tools: card.tools || '', works_on: card.works_on || '',
  takes: [...(card.takes || [])], gives: [...(card.gives || [])], boxes: [...(card.boxes || [])], was: pathOf(card), x: at.x, y: at.y,
  protocols: protocols(card).map((p) => ({ ...p, tools: [...p.tools] })),
});
export const ownCard = (id, at) => ({
  id, card: null, project: '', job: 'New job', method: 'New card', tools: '', works_on: '', takes: [], gives: [], boxes: [], protocols: [], was: '', x: at.x, y: at.y,
});

export function place(d, card, at) {
  const spot = at || freeSpot(d.cards, heightOf(card || {})), id = newId(d.cards);
  return { d: { ...d, cards: d.cards.concat(card ? copyOf(card, id, spot) : ownCard(id, spot)) }, id };
}
/* The card swapped in keeps the lines. One that left by a protocol leaves by the new card's own of that kind, or else by the card itself. */
export function swapCard(d, id, card) {
  const was = d.cards.find((c) => c.id === id), next = { ...d, cards: d.cards.map((c) => (c.id === id ? copyOf(card, id, c) : c)), lines: [] };
  const by = (l) => { const old = l.a === id && protocolOf(was, l.p), p = old ? protocols(card).find((x) => x.kind === old.kind) : null; return old ? (p ? p.id : '') : l.p; };
  return makeRoom(d.lines.reduce((x, l) => join(x, l.a, l.b, by(l)), next), id);
}
export const dropCard = (d, id) => ({ ...d, cards: d.cards.filter((c) => c.id !== id), lines: d.lines.filter((l) => l.a !== id && l.b !== id) });
export const setCard = (d, id, over) => ({ ...d, cards: d.cards.map((c) => (c.id === id ? { ...c, ...over } : c)) });
const same = (l, a, b, p) => l.a === a && l.b === b && (l.p || '') === (p || '');
export function join(d, a, b, p = '') {
  if (a === b || d.lines.some((l) => same(l, a, b, p))) return d;
  return { ...d, lines: d.lines.concat(p ? { a, b, p } : { a, b }) };
}
export const cut = (d, a, b, p = '') => ({ ...d, lines: d.lines.filter((l) => !same(l, a, b, p)) });

/* The other library cards that do the same job. */
export const swaps = (cards, c) => (cards || []).filter((x) => x.job.toLowerCase() === c.job.trim().toLowerCase() && x.id !== c.card);
export const words = (s) => String(s || '').split(',').map((x) => x.trim()).filter(Boolean);

/* ------------------------------------------------------------ drawing */

/* A line leaves the right side for a card further right. To a card under or
   over it, it leaves the bottom or top instead, or it would loop behind both.
   It ends short of the dot it reaches, so its arrow shows. A line that leaves a
   protocol always leaves the right side, where the protocol's dot is. */
export function linePath(a, b, p) {
  const across = b.x - (a.x + W), down = b.y - (a.y + heightOf(a)), up = a.y - (b.y + heightOf(b));
  if (protocolOf(a, p)) {
    if (across >= 24) return reach(exit(a, p), b.x - 8, b.y + H / 2);
    const s = exit(a, p), x2 = b.x + W + 8, y2 = b.y + H / 2, k = Math.max(s.x, x2) + 56;
    return `M${s.x} ${s.y} C${k} ${s.y} ${k} ${y2} ${x2} ${y2}`;
  }
  if (across < 24 && (down >= 0 || up >= 0)) {
    const s = down >= 0 ? 1 : -1, x1 = a.x + W / 2, x2 = b.x + W / 2;
    const y1 = down >= 0 ? a.y + heightOf(a) : a.y, y2 = (down >= 0 ? b.y : b.y + heightOf(b)) - 2 * s;
    const k = s * Math.max(18, Math.min(90, Math.abs(y2 - y1) / 2));
    return `M${x1} ${y1} C${x1} ${y1 + k} ${x2} ${y2 - k} ${x2} ${y2}`;
  }
  return reach(exit(a), b.x - 8, b.y + H / 2);
}
/* Where a line leaves: the middle of the card's face, or of the protocol's row. */
const exit = (a, p) => ({ x: a.x + W, y: a.y + (protocolOf(a, p) ? H + ROW * (protocols(a).findIndex((x) => x.id === p) + 0.5) : H / 2) });
function reach({ x: x1, y: y1 }, x2, y2) {
  const k = Math.max(24, Math.min(160, Math.abs(x2 - x1) / 2));
  return `M${x1} ${y1} C${x1 + k} ${y1} ${x2 - k} ${y2} ${x2} ${y2}`;
}
const ARROWS = ['pl-arr', 'pl-arr-bad'].map((id) =>
  `<marker id="${id}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0.5 0.5 7.5 4 0.5 7.5Z"/></marker>`).join('');
/* The view that shows every card, never larger than life. */
export function fitTo(cards, w, h) {
  if (!cards.length) return { tx: 40, ty: 40, z: 1 };
  const l = Math.min(...cards.map((c) => c.x)), t = Math.min(...cards.map((c) => c.y));
  const r = Math.max(...cards.map((c) => c.x)) + W, b = Math.max(...cards.map((c) => c.y + heightOf(c)));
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

const names = (c) => `<span class="pl-job">${esc([project(c), c.job].filter(Boolean).join(' > '))}</span><b>${esc(c.method)}</b>` +
  (c.tools ? `<span class="pl-tools">${esc(c.tools)}</span>` : '');

/* A protocol in a few words: whose it is, its type, how many tools, and whether a token is needed. */
export function protocolSaid(p) {
  const n = p.tools.length, what = p.kind === 'MCP' ? 'tool' : 'skill';
  return [p.name, (TYPES[p.type] || '').replace(' HTTP', ''), n ? `${n} ${what}${n === 1 ? '' : 's'}` : '', p.bearer ? 'token' : ''].filter(Boolean).join(' · ');
}

/* Blank protocols, and the cards by job, each folding under its name. */
export function libraryHtml(P) {
  const open = !!P.d, fold = (k) => !P.open || P.open.has(k);
  const kinds = P.q ? '' : `<section class="pl-sec">${foldRow('blank', fold('blank'), '<b>Blank protocols</b>', '', 'top')}` + (!fold('blank') ? '' : `<div class="pl-kinds">${Object.keys(KINDS).map((k) =>
    `<button type="button" class="pl-lib" data-pl="protocol" data-kind="${k}" draggable="${open}"${open ? '' : ' disabled'} ` +
    `title="${open ? `${KINDS[k]}. Drag onto a card, or pick a card and click.` : 'Open a design first'}"><b>${k}</b></button>`).join('')}</div>`) + '</section>';
  const groups = byJob(findCards(P.cards, P.q)).map((g) => `<section><h3>${esc(g.job)}</h3>` + g.cards.map((c) =>
    `<button type="button" class="pl-lib" data-pl="add" data-id="${c.id}" draggable="${open}"${open ? '' : ' disabled'} ` +
    `title="${esc(open ? 'Add ' + pathOf(c) + ' to the design' : 'Open a design first')}">${names(c)}</button>`).join('') + '</section>').join('');
  if (P.q && !groups && P.found) return '';   // the repositories answered it
  const none = !P.cards ? 'Reading the cards…' : P.cards.length ? (P.repos ? 'No card, repository or tool holds all of those words.' : 'No card holds all of those words.') : 'No cards yet. An agent adds the cards of a project you built.';
  const shown = !!P.q || fold('cards');
  return kinds + `<section class="pl-sec">${foldRow('cards', shown, '<b>Cards</b>', P.cards && !P.q ? String(P.cards.length) : '', 'top')}${shown ? groups || `<p class="pl-none">${none}</p>` : ''}</section>`;
}

export function cardsHtml(P) {
  return P.d.cards.map((c) =>
    `<div class="pl-card${P.sel === c.id ? ' on' : ''}${c.card == null ? ' own' : ''}" data-cid="${c.id}" style="left:${c.x}px;top:${c.y}px;height:${heightOf(c)}px">` +
    `<button type="button" class="pl-face" data-pl="pick" data-id="${c.id}" aria-pressed="${P.sel === c.id}" title="${esc(pathOf(c))}. Double-click to open.">${names(c)}</button>` +
    `<span class="pl-dot in" aria-hidden="true"></span>` +
    `<span class="pl-dot out" data-out="${c.id}" aria-hidden="true" title="Drag to another card to connect"></span>` +
    protocols(c).map((p) => `<div class="pl-row"><button type="button" data-pl="port" data-id="${c.id}" data-p="${esc(p.id)}" aria-pressed="${P.sel === c.id && P.port === p.id}" ` +
      `title="${esc([p.kind, protocolSaid(p), p.tools.join(', ')].filter(Boolean).join(' · '))}"><b>${p.kind}</b><span>${esc(protocolSaid(p))}</span></button>` +
      `<span class="pl-dot out" data-out="${c.id}" data-p="${esc(p.id)}" aria-hidden="true" title="Drag to a card it reaches through ${p.kind}"></span></div>`).join('') +
    '</div>').join('');
}

/* Every line, marked when its ends do not match, and the one being drawn. */
export function linesHtml(d, drag) {
  const by = new Map(d.cards.map((c) => [c.id, c]));
  const drawn = d.lines.map((l) => {
    const a = by.get(l.a), b = by.get(l.b), over = protocolOf(a, l.p), bad = !over && matches(a, b) === false, p = linePath(a, b, l.p);
    const why = `${a.method} to ${b.method}` + (over ? ` through ${over.kind}` : '') + (bad ? `: gives ${a.gives.join(', ')}, takes ${b.takes.join(', ')}` : '');
    return `<g class="pl-line${bad ? ' bad' : ''}"><path d="${p}" marker-end="url(#pl-arr${bad ? '-bad' : ''})"/><path class="hit" d="${p}" data-pl="line" data-a="${l.a}" data-b="${l.b}" data-p="${esc(l.p || '')}">` +
      `<title>${esc(why)}. Click to remove.</title></path></g>`;
  }).join('');
  return `<defs>${ARROWS}</defs>` + drawn + (drag ? `<path class="pl-drag" d="${reach(exit(drag.a, drag.p), drag.x, drag.y)}"/>` : '');
}

export const spaceHint = (P) => (!P.d ? '' : P.d.cards.length ? (P.sel && P.dialog !== 'card' ? '<p class="pl-tip">Double-click the card to open it.</p>' : '') :
  '<p class="pl-empty">Click a card on the left to bring it in, then drag from its right dot to the next card.</p>');

/* One protocol's options: the MCP's type, its tools, and where its token is kept. */
function protocolHtml(c, p, free) {
  const type = p.kind !== 'MCP' ? '' : `<label>Type<select data-ptf="type">${Object.entries(TYPES).map(([k, v]) =>
    `<option value="${k}"${p.type === k ? ' selected' : ''}>${v}${k === 'sse' ? ' (older)' : ''}</option>`).join('')}</select></label>`;
  const token = p.type === 'stdio' ? '<p class="pl-none">It runs on your PC, so it needs no bearer token.</p>'
    : `<label class="pl-check"><input type="checkbox" data-ptf="bearer"${p.bearer ? ' checked' : ''}>Needs a bearer token</label>` +
      (p.bearer ? `<label>Token is kept in<input data-ptf="token" value="${esc(p.token)}" maxlength="120" autocomplete="off" placeholder="AUTOMATU_TOKEN" aria-describedby="pltoken"></label>` +
        '<p class="pl-none" id="pltoken">Write its name or place, never the token. Agents can read this.</p>' : '');
  return `<div class="pl-form pl-proto">${type}<label>${p.kind === 'MCP' ? 'Tools' : 'Skills'}<textarea data-ptf="tools" rows="3" maxlength="6000" ` +
    `placeholder="${p.kind === 'MCP' ? 'ask, read' : 'write a resume'}">${esc(p.tools.join(', '))}</textarea></label>${token}` +
    (free.length ? `<label>Connect through ${p.kind} to<select data-ptf="connect"><option value="">Pick a card</option>` +
      `${free.map((x) => `<option value="${x.id}">${esc(x.method)}</option>`).join('')}</select></label>` : '') +
    `<button type="button" class="kbtn quiet" data-pl="unprotocol" data-p="${esc(p.id)}">Remove ${p.kind}</button></div>`;
}

/* A card opened by a double click, in a window with two ribbons: its
   protocols, and Info, which is all the rest - its names, what it joins, where
   it came from, and what it can be swapped for. */
const RIBBONS = { protocols: 'Protocols', info: 'Info' };
export function windowHtml(P) {
  const c = P.d && P.d.cards.find((x) => x.id === P.sel), on = RIBBONS[P.ribbon] ? P.ribbon : 'protocols';
  if (!c) return '';
  return `<header class="pl-wh"><div><h2>${esc(c.method)}</h2><p class="pl-from">${c.was ? `From <span>${esc(c.was)}</span>. Changes stay in this design.` : 'Your own card.'}</p></div>` +
    '<span class="pl-said" role="status"></span><button type="button" class="ch-x" data-pl="nodialog" aria-label="Close">×</button></header>' +
    `<div class="pl-ribbon" role="tablist" aria-label="What to change">${Object.entries(RIBBONS).map(([k, v]) =>
      `<button type="button" role="tab" id="plr-${k}" data-pl="ribbon" data-ribbon="${k}" aria-selected="${k === on}" aria-controls="plbody">${v}</button>`).join('')}</div>` +
    `<div class="pl-wb ${on}" id="plbody" role="tabpanel" aria-labelledby="plr-${on}">${on === 'info' ? infoHtml(P, c) : protocolsHtml(P, c)}</div>`;
}
const linesOf = (P, c) => ({ from: P.d.lines.filter((l) => l.b === c.id), to: P.d.lines.filter((l) => l.a === c.id) });
const freeBy = (P, c, p) => P.d.cards.filter((x) => x.id !== c.id && !P.d.lines.some((l) => l.a === c.id && l.b === x.id && (l.p || '') === p));

function protocolsHtml(P, c) {
  const all = protocols(c), p = protocolOf(c, P.port) || all[0];
  const list = all.map((x) => `<button type="button" class="pl-open" data-pl="port" data-id="${c.id}" data-p="${esc(x.id)}" aria-pressed="${x === p}"><b>${x.kind}</b><span>${esc(protocolSaid(x))}</span></button>`).join('');
  const add = Object.keys(KINDS).map((k) => `<button type="button" class="kbtn quiet" data-pl="protocol" data-kind="${k}" title="${KINDS[k]}">Add ${k}</button>`).join('');
  return `<div class="pl-plist">${list}<div class="pl-kinds">${add}</div></div>` +
    (p ? protocolHtml(c, p, freeBy(P, c, p.id)) : '<p class="pl-none">This card has no protocol yet. Add MCP or A2A to say how other systems reach it.</p>');
}

function infoHtml(P, c) {
  const other = (id) => P.d.cards.find((x) => x.id === id);
  const field = (k, label, v, hint = '') =>
    `<label>${label}<input data-plf="${k}" value="${esc(v)}" maxlength="120" autocomplete="off"${hint ? ` placeholder="${hint}"` : ''}></label>`;
  const over = (l) => protocolOf(other(l.a), l.p);
  const wire = (l, way, x) => `<li><i>${way}</i><span>${esc(x.method)}</span>${over(l) ? `<i>through ${over(l).kind}</i>` : matches(other(l.a), other(l.b)) === false ? '<em>does not match</em>' : ''}` +
    `<button type="button" data-pl="cut" data-a="${l.a}" data-b="${l.b}" data-p="${esc(l.p || '')}" aria-label="Remove the line from ${esc(other(l.a).method)} to ${esc(other(l.b).method)}">Remove</button></li>`;
  const { from, to } = linesOf(P, c), free = freeBy(P, c, ''), alt = swaps(P.cards, c);
  return `<div class="pl-form">${field('method', 'Method', c.method)}${field('job', 'Job', c.job)}${field('tools', 'Tools', c.tools)}` +
    `${field('works_on', 'Works on', c.works_on, 'documents')}${field('takes', 'Takes', (c.takes || []).join(', '), 'question, passages')}` +
    `${field('gives', 'Gives', (c.gives || []).join(', '), 'answer')}</div>` +
    '<h3>Connections</h3>' + (from.length + to.length
      ? `<ul class="pl-wires">${from.map((l) => wire(l, 'from', other(l.a))).join('')}${to.map((l) => wire(l, 'to', other(l.b))).join('')}</ul>`
      : '<p class="pl-none">Not connected yet.</p>') +
    (free.length ? `<label class="pl-sel">Connect to<select data-plf="connect"><option value="">Pick a card</option>` +
      `${free.map((x) => `<option value="${x.id}">${esc(x.method)}</option>`).join('')}</select></label>` : '') +
    (alt.length ? `<h3>Swap for</h3><div class="pl-swaps">${alt.map((x) => `<button type="button" class="pl-lib" data-pl="swap" data-id="${x.id}">${names(x)}</button>`).join('')}</div>` : '') +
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
  'each card, and tell me for every card whether it fits, fits with changes or does not fit, and why. Check the protocols it goes through too. Then say what the design is missing; look in ' +
  "AutomatU's cards tool first for parts I have already built. Change nothing.";
