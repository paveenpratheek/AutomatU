/*
 * The Build Planner (box 45, t-4350e5719a): the parts of projects already
 * built, as cards, and designs made by placing them in a space and joining
 * them. A card shows only its name, as a path (t-861054f778): the project and
 * job above, the method large, the tools below. A card placed in a design is
 * the design's own copy (t-9b763d34c1); one is swapped for another with the
 * same job and keeps its place and its lines, and a line whose ends do not
 * match is marked, never refused (t-cb5d066e79). Under its name a card lists
 * the protocols it is joined through, MCP, A2A and ACP, and a line can leave one of
 * them (t-9d737027b0) and end at one (t-70852f365b). An MCP is a client, which
 * has one point and only calls, a server, or a host, with a point on both sides
 * (t-1fe58d8ce1).
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
import { boxesHtml, canvasesOf, citesHtml, peekHtml, refOf } from './cites.js';
import { byHtml, drawnSaid, inksOf } from './drawn.js';
import { flowTip, shownBy } from './flows.js';
import { COLORS, PLAIN, kindItems, kindOf, kindsOf, ofKind, sample, styleOf } from './kinds.js';
import { outlines, regionOf, regionsOf, stretch, TOOLS } from './regions.js';
import { foldRow } from './repotree.js';
import { longest, pathOfPoints, routes } from './routes.js';
import { shapeItems, shapeOf, toEdges } from './shapes.js';
import { endsOf, looseAt, rowAt, toMiddle, tunnelItems, tunnelsOf, unitOf } from './tunnels.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const W = 224, H = 92, ROW = 30;   // a card's face, and one protocol under it
const GAP_X = 72, GAP_Y = 36, PER_ROW = 3;

const project = (c) => (c.project === c.method ? '' : c.project);   // a whole project is named once
export const pathOf = (c) => [project(c), c.job, c.method, c.tools].filter(Boolean).join(' > ');
const said = (c) => [pathOf(c), c.works_on, ...(c.takes || []), ...(c.gives || []), ...(c.finds || []),
  ...protocols(c).flatMap((p) => [p.kind, p.name, ...p.tools])].join(' ').toLowerCase();

/* ------------------------------------------------------------ protocols */

/* Each protocol: the roles it can have (t-1fe58d8ce1, t-6210cbf1fa), how it can be
   carried, and what is listed under it. ACP is the Agent Client Protocol (t-575b36d351). */
const KINDS = {
  MCP: { says: 'Tools an agent calls', types: ['stdio', 'sse', 'http'], unsaid: 'Client only calls, server only answers, host does both.', one: 'tool', list: (p) => (p.role === 'client' ? ['Tools it calls', 'ask, read'] : ['Tools', 'ask, read']), roles: {
    client: { name: 'Client', says: 'It only calls. It has one point, on the right.' },
    host: { name: 'Host', says: 'Agents connect to it, and it connects on to others. It has a point on both sides.' },
    server: { name: 'Server', says: 'It only answers. It has one point, on the left.' },
  } },
  A2A: { says: 'One agent asks another', types: [], one: 'skill', list: () => ['Skills', 'write a resume'], roles: {} },
  ACP: { says: 'An app runs a coding agent', types: ['stdio', 'http'], unsaid: 'Client starts the agent, agent answers it.', list: (p) => (p.role === 'agent' ? ['Program it runs as', 'claude-agent-acp'] : ['Agents it starts', 'claude, agy']), roles: {
    client: { name: 'Client', says: 'An app that starts an agent and sends it prompts. It has one point, on the right.' },
    agent: { name: 'Agent', says: 'A client starts it, and it answers. It has one point, on the left.' },
  } },
};
const BLANK = Object.entries(KINDS).flatMap(([kind, k]) => (Object.keys(k.roles).length ? Object.entries(k.roles).map(([role, r]) => ({ kind, role, says: r.says })) : [{ kind, role: '', says: k.says + '.' }]));
const label = (p) => [p.kind, p.role].filter(Boolean).join(' ');
/* Whether a line can leave it, and end at it. One with no role chosen does both (t-c4c3e1ed14). */
const sends = (p) => p.role !== 'server' && p.role !== 'agent', answers = (p) => p.role !== 'client';
const TYPES = { stdio: 'stdio', sse: 'SSE', http: 'Streamable HTTP' };
const protocols = (c) => c.protocols || [];
/* Why a line over protocols cannot work, or nothing; planner.py judges the same way (t-4060fbece0). */
export function against(a, b, l) {
  const out = protocolOf(a, l.p), into = protocolOf(b, l.q);
  if (out && !sends(out)) return out.kind === 'ACP' ? `${a.method}'s ACP is an agent, which a client starts. Make it a client to start another.` : `${a.method}'s MCP is a server and only answers. Make it a host to connect on.`;
  if (into && !answers(into)) return into.kind === 'ACP' ? `${b.method}'s ACP is a client, which starts the agent, so nothing connects to it.` : `${b.method}'s MCP is a client and only calls, so nothing connects to it.`;
  if (out && into && out.kind !== into.kind) return `${out.kind} and ${into.kind} do not speak to each other.`;
  return '';
}
/* What a line let go over a card's protocol ends at: that protocol, unless nothing can connect to it. */
export const endsAt = (c, p) => { const x = protocolOf(c, p); return x && answers(x) ? x.id : ''; };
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
  const p = { id: 'p' + n, kind, role: '', name: '', tools: [], type: KINDS[kind].types[0] || '', bearer: false, token: '' };
  const next = setCard(d, id, { protocols: protocols(c).concat(p) });
  return { d: makeRoom(over ? setProtocol(next, id, p.id, over) : next, id), p: p.id };
}
/* Over stdio an MCP or ACP runs on this PC, with no header to carry a token (t-306b6ea05a). */
export function setProtocol(d, id, p, over) {
  const was = protocolOf(d.cards.find((c) => c.id === id), p), next = { ...was, ...over };
  if (next.type === 'stdio') next.bearer = false;
  if (!next.bearer) next.token = '';
  return setCard(d, id, { protocols: protocols(d.cards.find((c) => c.id === id)).map((x) => (x.id === p ? next : x)) });
}
export function dropProtocol(d, id, p) {
  const kept = setCard(d, id, { protocols: protocols(d.cards.find((c) => c.id === id)).filter((x) => x.id !== p) });
  return { ...kept, lines: kept.lines.filter((l) => !(l.a === id && l.p === p) && !(l.b === id && l.q === p)) };
}
/* A card that grew moves down those it would now cover. */
export function makeRoom(d, id) {
  const cards = d.cards.map((c) => ({ ...c })), grew = [cards.find((c) => c.id === id)], moved = new Set([id]);
  while (grew.length) {
    const a = grew.shift(), end = a.y + heightOf(a);
    for (const c of cards) if (c !== a && Math.abs(c.x - a.x) < W && c.y > a.y && c.y < end + 12) { c.y = end + GAP_Y; grew.push(c); moved.add(c.id); }
  }
  return regionsOf(d).length ? stretch(d, { ...d, cards }, [...moved], heightOf) : { ...d, cards };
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

/* The first free place: three to a row, skipping any a card already covers, and the regions, which say whose a card is. */
export function freeSpot(cards, h = H, regions = []) {
  for (let i = 0; ; i++) {
    const x = (i % PER_ROW) * (W + GAP_X), y = Math.floor(i / PER_ROW) * (H + GAP_Y);
    if (!cards.some((c) => Math.abs(c.x - x) < W && y < c.y + heightOf(c) && c.y < y + h) &&
      !regions.some((r) => x < r.x + r.w && r.x < x + W && y < r.y + r.h && r.y < y + h)) return { x, y };
  }
}

/* The design's own copy of a library card. */
export const copyOf = (card, id, at) => ({
  id, card: card.id, project: card.project, job: card.job, method: card.method, tools: card.tools || '', works_on: card.works_on || '',
  takes: [...(card.takes || [])], gives: [...(card.gives || [])], boxes: [...(card.boxes || [])], cited: {}, was: pathOf(card), x: at.x, y: at.y,
  protocols: protocols(card).map((p) => ({ ...p, tools: [...p.tools] })),
});
export const ownCard = (id, at) => ({
  id, card: null, project: '', job: 'New job', method: 'New card', tools: '', works_on: '', takes: [], gives: [], boxes: [], cited: {}, protocols: [], was: '', x: at.x, y: at.y,
});

export function place(d, card, at) {
  const spot = at || freeSpot(d.cards, heightOf(card || {}), outlines(d).concat(endsOf(d))), id = newId(d.cards);
  return { d: { ...d, cards: d.cards.concat(card ? copyOf(card, id, spot) : ownCard(id, spot)) }, id };
}
/* A second card just like it, beside it and in the same region; its lines are the first one's alone (t-af21611212). */
export function duplicate(d, id) {
  const c = d.cards.find((x) => x.id === id), h = heightOf(c), home = regionOf(d, c);
  const free = (at) => !d.cards.some((x) => Math.abs(x.x - at.x) < W && at.y < x.y + heightOf(x) && x.y < at.y + h) && regionOf(d, at) === home;
  let at = [[0, h + GAP_Y], [W + GAP_X, 0], [-W - GAP_X, 0], [0, -h - GAP_Y]].map(([x, y]) => ({ x: c.x + x, y: c.y + y })).find(free);
  for (let n = 1; !at; n++) if (!d.cards.some((x) => x.x === c.x + 24 * n && x.y === c.y + 24 * n)) at = { x: c.x + 24 * n, y: c.y + 24 * n };   // no room: over its corner
  const { by, edited, held, ...rest } = JSON.parse(JSON.stringify(c)), twin = { ...rest, id: newId(d.cards), ...at };   // the user made it, whoever drew the first
  return { d: { ...d, cards: d.cards.concat(twin) }, id: twin.id };
}
/* The card swapped in keeps the lines. One at a protocol moves to the new card's own of that kind, or else to the card itself. */
export function swapCard(d, id, card) {
  const was = d.cards.find((c) => c.id === id), next = { ...d, cards: d.cards.map((c) => (c.id === id ? { ...copyOf(card, id, c), shape: shapeOf(c) } : c)), lines: [] };
  const its = (here, p) => { const old = here && protocolOf(was, p), now = old && protocols(card).find((x) => x.kind === old.kind); return old ? (now ? now.id : '') : p; };
  const lines = [];
  for (const l of d.lines) {
    const { p, q, ...rest } = l, np = its(l.a === id, p), nq = its(l.b === id, q);
    if (!lines.some((m) => same(m, l.a, l.b, np, nq, unitOf(l)))) lines.push({ ...rest, ...(np && { p: np }), ...(nq && { q: nq }) });
  }
  return makeRoom({ ...next, lines }, id);
}
export const dropCard = (d, id) => ({ ...d, cards: d.cards.filter((c) => c.id !== id), lines: d.lines.filter((l) => l.a !== id && l.b !== id) });
export const setCard = (d, id, over) => ({ ...d, cards: d.cards.map((c) => (c.id === id ? { ...c, ...over } : c)) });
export const same = (l, a, b, p, q, u = '') => l.a === a && l.b === b && (l.p || '') === (p || '') && (l.q || '') === (q || '') && unitOf(l) === (u || '');   // u: the tunnel it goes through
/* p is the protocol of a it leaves by, q the one of b it ends at, k its kind.
   Joined again, a line takes the kind it is joined with now (t-a20623ae33). */
export function join(d, a, b, p = '', q = '', k) {
  if (a === b) return d;
  if (d.lines.some((l) => same(l, a, b, p, q))) return k === undefined ? d : paint(d, a, b, p, q, k);
  return { ...d, lines: d.lines.concat(ofKind({ a, b, ...(p && { p }), ...(q && { q }) }, k)) };
}
export const paint = (d, a, b, p, q, k, u) => ({ ...d, lines: d.lines.map((l) => (same(l, a, b, p, q, u) ? ofKind(l, k) : l)) });
export const cut = (d, a, b, p = '', q = '', u = '') => ({ ...d, lines: d.lines.filter((l) => !same(l, a, b, p, q, u)) });

/* The other library cards that do the same job. */
export const swaps = (cards, c) => (cards || []).filter((x) => x.job.toLowerCase() === c.job.trim().toLowerCase() && x.id !== c.card);
export const words = (s) => String(s || '').split(',').map((x) => x.trim()).filter(Boolean);

/* ------------------------------------------------------------ drawing */

/* Where each line runs, worked out again only when a card or a line has changed
   its place. While cards are held, only their own lines are (t-40f4e35f9a). */
let last = { key: '', wires: [], ways: [], out: [], whole: false };
const BOTH = ['left', 'right'];
export function routesOf(d, held = []) {
  const level = (id, p) => { const c = d.cards.find((x) => x.id === id), n = p ? protocols(c).findIndex((x) => x.id === p) : -1; return n < 0 ? null : c.y + H + ROW * (n + 0.5); };
  const boxes = d.cards.map((c) => ({ id: c.id, x: c.x, y: c.y, w: W, h: heightOf(c), face: H })).concat(endsOf(d).map((e) => ({ ...e, face: e.h })));
  /* One through a tunnel is two ways: to the end it goes in by, and from the other, when it is joined there. */
  const wires = [], legs = d.lines.map((l) => {
    const first = wires.length, out = { a: l.a, out: level(l.a, l.p) };
    if (!l.t) { wires.push({ ...out, b: l.b, into: level(l.b, l.q) }); return [first]; }
    wires.push({ ...out, b: `${l.t}:${l.e}`, into: rowAt(d, l, l.e), intoBy: BOTH });
    if (l.b) wires.push({ a: `${l.t}:${1 - l.e}`, out: rowAt(d, l, 1 - l.e), outBy: BOTH, b: l.b, into: level(l.b, l.q) });
    return l.b ? [first, first + 1] : [first];
  });
  const key = JSON.stringify([boxes, wires, legs]);
  if (key === last.key && (held.length || last.whole)) return last.out;
  const alike = held.length && last.wires.length === wires.length;
  const kept = alike ? wires.map((w, i) => (!held.includes(w.a) && !held.includes(w.b) && JSON.stringify(w) === JSON.stringify(last.wires[i]) ? last.ways[i] : undefined)) : [];
  const ways = routes(boxes, wires, kept);
  last = { key, wires, ways, out: legs.map(([i, j]) => (j === undefined ? ways[i] : { ...ways[i], far: ways[j] })), whole: !held.length };
  return last.out;
}
const arrow = (id, color) => `<marker id="${id}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="4.6" markerHeight="4.6" orient="auto"><path d="M0.5 0.5 7.5 4 0.5 7.5Z" style="fill:${color}"/></marker>`;
export const arrowsHtml = (pre = 'pl-arr') => arrow(pre, PLAIN) + arrow(pre + '-bad', 'var(--hot)') + Object.entries(COLORS).map(([k, v]) => arrow(`${pre}-${k}`, v)).join('');
const ARROWS = arrowsHtml();
/* The view that shows every card and region below the tool ribbon, never larger than life. */
const RIBBON = 56;
export const LEAST_ZOOM = 0.05;   // far enough out to see both sides of a long tunnel
export function fitTo(cards, w, h, regions = []) {
  const all = cards.map((c) => ({ x: c.x, y: c.y, w: W, h: heightOf(c) })).concat(regions);
  if (!all.length) return { tx: 40, ty: 40 + RIBBON, z: 1 };
  const l = Math.min(...all.map((c) => c.x)), t = Math.min(...all.map((c) => c.y));
  const r = Math.max(...all.map((c) => c.x + c.w)), b = Math.max(...all.map((c) => c.y + c.h));
  const z = Math.max(LEAST_ZOOM, Math.min(1, (w - 80) / (r - l), (h - RIBBON - 100) / (b - t)));
  return { z, tx: (w - (r - l) * z) / 2 - l * z, ty: RIBBON + (h - RIBBON - (b - t) * z) / 2 - t * z };
}

/* A space of another size shows a design fitted to it whole again, and keeps the middle of one moved or zoomed by hand. */
export const roomFor = (V, was, now) => (!V || V.fit ? null : { ...V, tx: V.tx + (now.w - was.w) / 2, ty: V.ty + (now.h - was.h) / 2 });

const plus = '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M7 2.5v9M2.5 7h9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>';

/* The sidebar under Build Planner: the designs by name, and New design. */
export function sideHtml(P) {
  const rows = (P.designs || []).map((d) =>
    `<button type="button" class="sl-row${P.d && P.d.id === d.id ? ' on' : ''}" data-pl="open" data-id="${d.id}" title="${esc(d.name)}">` +
    `<span class="nm">${esc(d.name)}</span><span class="n"${d.agents ? ' title="Made for agents to draw in"' : ''}>${d.agents ? 'agents · ' : ''}${d.cards} card${d.cards === 1 ? '' : 's'}</span></button>`).join('');
  const none = P.failed ? 'The designs could not be read.' : P.designs ? 'No design yet.' : 'Reading the designs…';
  return `<span class="sl-h">Designs</span>${rows || `<span class="sl-empty">${none}</span>`}` +
    `<button type="button" class="sl-add" data-pl="new">${plus}New design</button>`;
}

const names = (c) => `<span class="pl-job">${esc([project(c), c.job].filter(Boolean).join(' > '))}</span><b>${esc(c.method)}</b>` +
  (c.tools ? `<span class="pl-tools">${esc(c.tools)}</span>` : '');

/* A protocol in a few words: whose it is, its type, how many tools, and whether a token is needed. */
export function protocolSaid(p) {
  const n = p.tools.length, what = KINDS[p.kind].one, listed = !n ? '' : what ? `${n} ${what}${n === 1 ? '' : 's'}` : p.tools.join(', ');
  return [p.name, (TYPES[p.type] || '').replace(' HTTP', ''), listed, p.bearer ? 'token' : ''].filter(Boolean).join(' · ');
}

/* Blank protocols, and the cards by job, each folding under its name. */
export function libraryHtml(P) {
  const open = !!P.d, fold = (k) => !P.open || P.open.has(k);
  const kinds = P.q ? '' : `<section class="pl-sec">${foldRow('blank', fold('blank'), '<b>Blank protocols</b>', '', 'top')}` + (!fold('blank') ? '' : `<div class="pl-kinds">${BLANK.map((x) =>
    `<button type="button" class="pl-lib" data-pl="protocol" data-kind="${x.kind}" data-role="${x.role}" draggable="${open}"${open ? '' : ' disabled'} ` +
    `title="${open ? `${x.says} Drag onto a card, or pick a card and click.` : 'Open a design first'}"><b>${label(x)}</b></button>`).join('')}</div>`) + '</section>';
  const groups = byJob(findCards(P.cards, P.q)).map((g) => `<section><h3>${esc(g.job)}</h3>` + g.cards.map((c) =>
    `<button type="button" class="pl-lib" data-pl="add" data-id="${c.id}" draggable="${open}"${open ? '' : ' disabled'} ` +
    `title="${esc(open ? 'Add ' + pathOf(c) + ' to the design' : 'Open a design first')}">${names(c)}</button>`).join('') + '</section>').join('');
  if (P.q && !groups && P.found) return '';   // the repositories answered it
  const none = !P.cards ? 'Reading the cards…' : P.cards.length ? (P.repos ? 'No card, repository or tool holds all of those words.' : 'No card holds all of those words.') : 'No cards yet. An agent adds the cards of a project you built.';
  const shown = !!P.q || fold('cards');
  return kinds + `<section class="pl-sec">${foldRow('cards', shown, '<b>Cards</b>', P.cards && !P.q ? String(P.cards.length) : '', 'top')}${shown ? groups || `<p class="pl-none">${none}</p>` : ''}</section>`;
}

export function cardsHtml(P) {
  const named = canvasesOf(P.d).size > 1, flow = shownBy(P.d, P.flow), inks = inksOf(P.d);
  return P.d.cards.map((c) =>
    `<div class="pl-card${P.sel === c.id ? ' on' : ''}${flow && !flow.cards.has(c.id) && P.sel !== c.id ? ' off' : ''}${c.card == null && !c.by ? ' own' : ''}${shapeOf(c) ? ` s-${shapeOf(c)}` : ''}${P.fresh && P.fresh.has(c.id) ? ' fresh' : ''}" data-cid="${c.id}" style="left:${c.x}px;top:${c.y}px;height:${heightOf(c)}px">` +
    `<button type="button" class="pl-face" data-pl="pick" data-id="${c.id}" aria-pressed="${P.sel === c.id}" title="${esc(pathOf(c))}. ${esc(drawnSaid(c))}${c.by ? ' ' : ''}Double-click to open, right-click to duplicate, remove or change its shape.">${names(c)}</button>${citesHtml(c, named)}${byHtml(c, inks)}` +
    `<span class="pl-dot in" data-in="${c.id}" aria-hidden="true"></span>` +
    `<span class="pl-dot out" data-out="${c.id}" aria-hidden="true" title="Drag to another card to connect"></span>` +
    protocols(c).map((p) => `<div class="pl-row">${answers(p) ? `<span class="pl-dot in" data-in="${c.id}" data-p="${esc(p.id)}" aria-hidden="true"></span>` : ''}<button type="button" data-pl="port" data-id="${c.id}" data-p="${esc(p.id)}" aria-pressed="${P.sel === c.id && P.port === p.id}" ` +
      `title="${esc([label(p), protocolSaid(p), KINDS[p.kind].one && p.tools.join(', ')].filter(Boolean).join(' · '))}"><b>${label(p)}</b><span>${esc(protocolSaid(p))}</span></button>` +
      (sends(p) ? `<span class="pl-dot out" data-out="${c.id}" data-p="${esc(p.id)}" aria-hidden="true" title="Drag to a card it reaches through ${p.kind}, or to that card's ${p.kind}"></span>` : '') + '</div>').join('') +
    '</div>').join('');
}

/* How a line goes, in words, and whether its ends suit each other. Over a protocol only the roles are judged (t-da7ff76f72). */
function judge(a, b, l) {
  if (!b) return { over: '', why: '', bad: false };   // loose: it is joined to nothing yet
  const out = protocolOf(a, l.p), into = protocolOf(b, l.q);
  const over = [out && `through ${label(out)}`, into && `into its ${label(into)}`].filter(Boolean).join(' ');
  const why = over ? against(a, b, l) : matches(a, b) === false ? `gives ${a.gives.join(', ')}, takes ${b.takes.join(', ')}` : '';
  return { over, why, bad: !!why };
}
/* The SVG path of one line from the flat view's routes, shared with the 3D layers
   view (t-5d81ad7411). For a tunnel line, leg may be 'near' (into the tunnel),
   'far' (out of the other side), or 'both'. */
export function linePath(d, l, way, leg = 'both') {
  const a = d.cards.find((c) => c.id === l.a), b = l.b ? d.cards.find((c) => c.id === l.b) : null;
  const { points, dot, far } = way;
  if (!l.t) return pathOfPoints(toEdges(points, a, b, W, heightOf), dot ? 7 : 1);
  const near = pathOfPoints(toMiddle(toEdges(points, a, null, W, heightOf), d, l, l.e), 0);
  if (leg === 'near') return near;
  const out = !l.b ? looseAt(d, l) : null;
  const other = far ? pathOfPoints(toMiddle(toEdges(far.points, null, b, W, heightOf), d, l, 1 - l.e, true), far.dot ? 7 : 1) : `M${out.from} ${out.y}H${out.to}`;
  return leg === 'far' ? other : near + other;
}
/* Every line in its kind's colour and dash, with a small mark when its ends do
   not match (t-d32066435a), the one a menu is open on, and the one being drawn.
   A click on a line does nothing (t-1151cb233d), but with the Flow tool it goes
   into the chosen flow or out of it. A chosen flow shows only its lines; while
   lines are picked for it, the others are faint. */
export function linesHtml(d, { drag, menu, held, kind, flow, picking } = {}) {
  const by = new Map(d.cards.map((c) => [c.id, c])), ways = routesOf(d, held), only = shownBy(d, flow);
  const drawn = d.lines.map((l, i) => {
    const no = only ? only.no.get(l) : 0;
    if (only && !no && !picking) return '';
    const a = by.get(l.a), b = by.get(l.b), { over, bad, why: wrong } = judge(a, b, l), k = kindOf(d, l), { points } = ways[i], tunnel = l.t && tunnelsOf(d).find((t) => t.id === l.t);
    /* Into a tunnel it stops in the middle of the opening, and out of the other it starts there. */
    const out = l.t && !l.b ? looseAt(d, l) : null, p = linePath(d, l, ways[i]);
    const why = (k ? k.name + ': ' : '') + `${a.method} to ${b ? b.method : 'nothing yet'}` + (tunnel ? ` through the tunnel ${tunnel.name}` : '') + (over ? ` ${over}` : '') + (bad ? `: ${wrong}` : ''), { x, y } = bad ? longest(points) : {};
    return `<g class="pl-line${bad ? ' bad' : ''}${k ? ' kind' : ''}${picking && flow && !no ? ' faint' : ''}${menu && menu.kind === 'line' && same(l, menu.a, menu.b, menu.p, menu.q, menu.u) ? ' on' : ''}"${k ? ` style="${styleOf(k)}"` : ''}><path d="${p}" marker-end="url(#pl-arr${k ? '-' + k.color : bad ? '-bad' : ''})"/>` +
      (bad ? `<g class="mark" transform="translate(${x} ${y})"><circle r="8"/><path d="M0 -4V1M0 3.6V4"/></g>` : '') +
      `<path class="hit" d="${p}" data-a="${l.a}" data-b="${l.b}" data-p="${esc(l.p || '')}" data-q="${esc(l.q || '')}" data-u="${esc(unitOf(l))}">` +
      `<title>${esc(why.replace(/\.$/, ''))}. ${picking ? (no ? 'Click to take it out of the flow' : 'Click to add it to the flow') : `Right-click to ${kindsOf(d).length ? 'change or erase it' : 'erase'}`}.</title></path>${!out ? '' : `<path class="hit pull" d="M${out.right} ${out.y}H${out.to + 8}" data-loose="1" data-a="${l.a}" data-b="" data-p="${esc(l.p || '')}" data-q="" data-u="${esc(unitOf(l))}"><title>From ${esc(a.method)}. Drag it to a card to join it.</title></path>` +
      `<g class="pl-whence" transform="translate(${out.to + 8} ${out.y})"><text dy="3.8">${esc(a.method)}</text></g>`}</g>`;
  }).join('');
  return `<defs>${ARROWS}</defs>` + drawn + (drag ? `<path class="pl-drag" style="${styleOf(kindsOf(d).find((k) => k.id === kind))}" d="${dragPath(drag)}"/>` : '');
}
/* The number of each step of the chosen flow, over the cards. On a short line it stands beside, where it does not hide the arrow. */
export function numbersHtml(d, flow, held) {
  const only = shownBy(d, flow), ways = only && routesOf(d, held);
  return !only ? '' : d.lines.map((l, i) => {
    const no = only.no.get(l);
    if (!no) return '';
    const k = kindOf(d, l), bad = judge(d.cards.find((c) => c.id === l.a), d.cards.find((c) => c.id === l.b), l).bad;
    return [ways[i], ways[i].far].filter(Boolean).map((w) => { const { x, y, long, flat } = longest(w.points); return `<g class="step${long < 80 || bad ? (flat ? ' above' : ' beside') : ''}" transform="translate(${x} ${y})"${k ? ` style="${styleOf(k)}"` : ''}><g><circle r="10"/><text text-anchor="middle" dy="3.8">${no}</text></g></g>`; }).join('');   // on both sides of a tunnel
  }).join('');
}
/* The line being drawn: out of the side nearer to the pointer, then to it. */
function dragPath({ a, p, x, y, from }) {
  if (from) { const m = from.right ? Math.max(from.x + 12, (from.x + x) / 2) : Math.min(from.x - 12, (from.x + x) / 2); return `M${from.x} ${from.y}H${m}V${y}H${x}`; }   // a loose line, from its row
  const c = protocolOf(a, p), n = c ? protocols(a).indexOf(c) : 0, right = c || x >= a.x + W / 2;
  const x1 = right ? a.x + W : a.x, y1 = c ? a.y + H + ROW * (n + 0.5) : a.y + H / 2, m = right ? Math.max(x1 + 16, (x1 + x) / 2) : Math.min(x1 - 16, (x1 + x) / 2);
  return `M${x1} ${y1}H${m}V${y}H${x}`;
}

/* What a right click offers: Erase on a line, Duplicate and Remove on a card; and, under the dots beside a design's name, Rename and Delete. */
const MENUS = { tunnel: 'This tunnel', line: 'This line', card: 'This card', design: 'This design', cite: 'This plan box' };
export function menuHtml(P) {
  const M = P.menu;
  if (!M) return '';
  const item = (pl, text, more = '') => `<button type="button" role="menuitem" tabindex="-1" data-pl="${pl}"${more}>${text}</button>`;
  const items = M.kind === 'cite' ? peekHtml(M, P.d.cards.find((c) => c.id === P.sel)) + item('box', 'Open the box', ` data-ref="${esc(M.ref)}"`) + item('uncite', 'Remove', ` class="hot" data-ref="${esc(M.ref)}"`)
    : M.kind === 'line' ? item('cut', 'Erase', ` data-a="${esc(M.a)}" data-b="${esc(M.b)}" data-p="${esc(M.p)}" data-q="${esc(M.q)}" data-u="${esc(M.u)}"`) + kindItems(P.d, P.d.lines.find((l) => same(l, M.a, M.b, M.p, M.q, M.u))) + tunnelItems(P.d, P.d.lines.find((l) => same(l, M.a, M.b, M.p, M.q, M.u)))
    : M.kind === 'tunnel' ? item('travel', 'Go to the other side', ` data-id="${M.id}" data-end="${1 - M.end}"`) + item('nametunnel', 'Rename') + item('untunnel', 'Remove', ' class="hot"')
    : M.kind === 'design' ? item('rename', 'Rename') + item('copy', 'Duplicate') + item('delete', 'Delete', ' class="hot"') : item('twin', 'Duplicate') + item('drop', 'Remove', ' class="hot"') + shapeItems(P.d && P.d.cards.find((c) => c.id === P.sel));
  return `<div class="pl-menu" role="menu" aria-label="${MENUS[M.kind]}">${items}</div>`;
}
/* The dots beside the design's name: on the page, or in the bar of the full screen, where the page's name is covered. */
export function moreHtml(P, bar) {
  if (!P.d) return '';
  const open = !!P.menu && P.menu.kind === 'design' && !!P.full === bar;
  return `<button type="button" class="sidebtn" data-pl="more" aria-haspopup="menu" aria-expanded="${open}" aria-label="More for ${esc(P.d.name)}" title="Rename, duplicate or delete">` +
    `<svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="currentColor"><circle cx="3" cy="8" r="1.4"/><circle cx="8" cy="8" r="1.4"/><circle cx="13" cy="8" r="1.4"/></svg></button>${open ? menuHtml(P) : ''}`;
}

/* What a duplicate is called at first: the first such name no design has, short enough to be one. */
export function copyName(name, all) {
  const has = (n) => all.some((x) => x.toLowerCase() === n.toLowerCase()), base = name.replace(/ \(copy(?: \d+)?\)$/, '').slice(0, 108);
  for (let n = 1; ; n++) { const x = `${base} (copy${n > 1 ? ' ' + n : ''})`; if (!has(x)) return x; }
}
const tip = (P) => {
  const p = protocolOf(P.d.cards.find((c) => c.id === P.sel) || {}, P.port);
  return p && p.role === 'agent' ? 'This ACP is an agent, which a client starts. Drag from the client to it.' : p && p.role === 'server' ? 'This MCP only answers. Double-click it to make it a host, which can connect on.' : 'Double-click the card to open it. Right-click it to duplicate it, remove it or change its shape.';
};
const now = (P) => (P.dialog === 'card' ? '' : P.tool === 'tunnel' && P.dig ? 'Now click where it comes out. Drag or scroll to get there, as far away as you like.' : (TOOLS[P.tool] || {}).tip || flowTip(P) || (P.tunnel ? 'Double-click the tunnel to go to the other side. There, drag a loose arrow to a card. Drag the tunnel to move this end.' : '') || (P.region && P.locked ? 'The design is locked. Press K to move things again.' : P.region ? 'Drag its name to move it with everything in it, or its corner to resize it. Double-click the name to rename it.' : P.sel ? tip(P) : ''));
export const spaceHint = (P) => (!P.d ? '' : P.d.cards.length || regionsOf(P.d).length || (P.tool || 'select') !== 'select' ? (now(P) ? `<p class="pl-tip">${now(P)}</p>` : '') :
  P.d.agents ? '<p class="pl-empty">Agents draw in this design. What they draw shows here within seconds.</p>' : '<p class="pl-empty">Click a card on the left to bring it in, then drag from its right dot to the next card.</p>');

/* One protocol's options: an MCP's or ACP's role and type, what it lists, and where its token is kept. */
function protocolHtml(c, p, free, ro = false) {
  const K = KINDS[p.kind], [named, such] = K.list(p), dis = ro ? ' disabled' : '', read = ro ? ' readonly' : '';
  const role = !Object.keys(K.roles).length ? '' : `<label>Role<select data-ptf="role" aria-describedby="plrole"${dis}>${p.role ? '' : '<option value="" selected>Not chosen</option>'}${Object.entries(K.roles).map(([k, v]) =>
    `<option value="${k}"${p.role === k ? ' selected' : ''}>${v.name}</option>`).join('')}</select></label>` +
    `<p class="pl-none" id="plrole">${p.role ? K.roles[p.role].says : K.unsaid}</p>`;
  const type = !K.types.length ? '' : `<label>Type<select data-ptf="type"${dis}>${K.types.map((k) =>
    `<option value="${k}"${p.type === k ? ' selected' : ''}>${TYPES[k]}${k === 'sse' ? ' (older)' : p.kind === 'ACP' && k === 'http' ? ' (draft)' : ''}</option>`).join('')}</select></label>`;
  const token = p.type === 'stdio' ? '<p class="pl-none">It runs on your PC, so it needs no bearer token.</p>'
    : `<label class="pl-check"><input type="checkbox" data-ptf="bearer"${p.bearer ? ' checked' : ''}${dis}>Needs a bearer token</label>` +
      (p.bearer ? `<label>Token is kept in<input data-ptf="token" value="${esc(p.token)}" maxlength="120" autocomplete="off" placeholder="AUTOMATU_TOKEN" aria-describedby="pltoken"${read}></label>` +
        '<p class="pl-none" id="pltoken">Write its name or place, never the token. Agents can read this.</p>' : '');
  return `<div class="pl-form pl-proto">${role}${type}<label>${named}<textarea data-ptf="tools" rows="3" maxlength="6000" ` +
    `placeholder="${such}"${read}>${esc(p.tools.join(', '))}</textarea></label>${token}` +
    (!ro && sends(p) && free.length ? `<label>Connect through ${p.kind} to<select data-ptf="connect"><option value="">Pick a card</option>${targets(free)}</select></label>` : '') +
    (ro ? '' : `<button type="button" class="kbtn quiet" data-pl="unprotocol" data-p="${esc(p.id)}">Remove ${p.kind}</button>`) + '</div>';
}

/* A card opened by a double click, in a window with three ribbons: its
   protocols, the plan boxes it cites, and Info, which is all the rest - its names, what it joins, where
   it came from, and what it can be swapped for. In 3D Layers mode it is viewing-only (t-669ac96a9f). */
const RIBBONS = { protocols: 'Protocols', boxes: 'Plan boxes', info: 'Info' };
export function windowHtml(P) {
  const c = P.d && P.d.cards.find((x) => x.id === P.sel), on = RIBBONS[P.ribbon] ? P.ribbon : 'protocols';
  if (!c) return '';
  const ro = !!(P.layers && P.layers.on && P.layers.mode === '3d');
  const from = ro
    ? `${c.was ? `From <span>${esc(c.was)}</span>. ` : ''}Viewing only in 3D. Switch to 2D to edit.`
    : c.was ? `From <span>${esc(c.was)}</span>. Changes stay in this design.` : esc(drawnSaid(c)) || 'Your own card.';
  return `<header class="pl-wh"><div><h2>${esc(c.method)}</h2><p class="pl-from">${from}</p></div>` +
    '<span class="pl-said" role="status"></span><button type="button" class="ch-x" data-pl="nodialog" aria-label="Close">×</button></header>' +
    `<div class="pl-ribbon" role="tablist" aria-label="${ro ? 'Card details' : 'What to change'}">${Object.entries(RIBBONS).map(([k, v]) =>
      `<button type="button" role="tab" id="plr-${k}" data-pl="ribbon" data-ribbon="${k}" aria-selected="${k === on}" aria-controls="plbody">${v}</button>`).join('')}</div>` +
    `<div class="pl-wb ${on}" id="plbody" role="tabpanel" aria-labelledby="plr-${on}">${on === 'info' ? infoHtml(P, c, ro) : on === 'boxes' ? boxesHtml(P, c, ro) : protocolsHtml(P, c, ro)}</div>`;
}
const linesOf = (P, c) => ({ from: P.d.lines.filter((l) => l.b === c.id), to: P.d.lines.filter((l) => l.a === c.id) });
/* What a new line from here can end at: every other card, and each protocol of it that answers and speaks the same. */
function freeBy(P, c, p) {
  const out = protocolOf(c, p);
  return P.d.cards.filter((x) => x.id !== c.id).flatMap((x) => [{ c: x, q: '' }, ...protocols(x).filter((y) => answers(y) && (!out || y.kind === out.kind)).map((y) => ({ c: x, q: y.id, y }))])
    .filter((t) => !P.d.lines.some((l) => same(l, c.id, t.c.id, p, t.q)));
}
const targets = (free) => free.map((t) => `<option value="${esc(`${t.c.id}|${t.q}`)}">${esc(t.c.method)}${t.y ? `, its ${esc([label(t.y), t.y.name].filter(Boolean).join(' '))}` : ''}</option>`).join('');

function protocolsHtml(P, c, ro = false) {
  const all = protocols(c), p = protocolOf(c, P.port) || all[0];
  const list = all.map((x) => `<button type="button" class="pl-open" data-pl="port" data-id="${c.id}" data-p="${esc(x.id)}" aria-pressed="${x === p}"><b>${label(x)}</b><span>${esc(protocolSaid(x))}</span></button>`).join('');
  const add = ro ? '' : `<div class="pl-kinds">${Object.keys(KINDS).map((k) => `<button type="button" class="kbtn quiet" data-pl="protocol" data-kind="${k}" aria-label="Add ${k}" title="Add ${k}. ${KINDS[k].says}">+ ${k}</button>`).join('')}</div>`;
  return `<div class="pl-plist">${list}${add}</div>` +
    (p ? protocolHtml(c, p, freeBy(P, c, p.id), ro) : `<p class="pl-none">${ro ? 'This card has no protocol.' : 'This card has no protocol yet. Add MCP, A2A or ACP to say how other systems reach it.'}</p>`);
}

function infoHtml(P, c, ro = false) {
  const other = (id) => P.d.cards.find((x) => x.id === id);
  const field = (k, label, v, hint = '') =>
    `<label>${label}<input data-plf="${k}" value="${esc(v)}" maxlength="120" autocomplete="off"${hint ? ` placeholder="${hint}"` : ''}${ro ? ' readonly' : ''}></label>`;
  const wire = (l, way, x) => { const { over, bad, why } = judge(other(l.a), other(l.b), l); const k = kindOf(P.d, l); return `<li><i>${way}</i><span>${x ? esc(x.method) : 'loose in a tunnel'}</span>${k ? `<i class="pl-means">${sample(k, 26)}${esc(k.name)}</i>` : ''}${over ? `<i>${over}</i>` : ''}${bad ? `<em>${over ? esc(why) : 'does not match'}</em>` : ''}` +
    (ro ? '' : `<button type="button" data-pl="cut" data-a="${l.a}" data-b="${l.b}" data-p="${esc(l.p || '')}" data-q="${esc(l.q || '')}" data-u="${esc(unitOf(l))}" aria-label="Remove the line from ${esc(other(l.a).method)} to ${esc((other(l.b) || { method: 'nothing' }).method)}">Remove</button>`) + '</li>'; };
  const { from, to } = linesOf(P, c), free = ro ? [] : freeBy(P, c, ''), alt = ro ? [] : swaps(P.cards, c);
  return `<div class="pl-form">${field('method', 'Method', c.method)}${field('job', 'Job', c.job)}${field('tools', 'Tools', c.tools)}` +
    `${field('works_on', 'Works on', c.works_on, 'documents')}${field('takes', 'Takes', (c.takes || []).join(', '), 'question, passages')}` +
    `${field('gives', 'Gives', (c.gives || []).join(', '), 'answer')}</div>` +
    '<h3>Connections</h3>' + (from.length + to.length
      ? `<ul class="pl-wires">${from.map((l) => wire(l, 'from', other(l.a))).join('')}${to.map((l) => wire(l, 'to', other(l.b))).join('')}</ul>`
      : '<p class="pl-none">Not connected yet.</p>') +
    (free.length ? `<label class="pl-sel">Connect to<select data-plf="connect"><option value="">Pick a card</option>${targets(free)}</select></label>` : '') +
    (alt.length ? `<h3>Swap for</h3><div class="pl-swaps">${alt.map((x) => `<button type="button" class="pl-lib" data-pl="swap" data-id="${x.id}">${names(x)}</button>`).join('')}</div>` : '') +
    (ro ? '' : '<button type="button" class="kbtn quiet pl-rm" data-pl="drop">Remove from the design</button>');
}

export { refOf };

/* What Ask an agent copies, to paste into Claude or Gemini. */
export const requestText = (name) =>
  `Check my design "${name}" in AutomatU's Build Planner. Read it with AutomatU's design tool (name: "${name}"), open the plan boxes and decisions behind ` +
  'each card, and tell me for every card whether it fits, fits with changes or does not fit, and why. Check the protocols it goes through too. Then say what the design is missing; look in ' +
  "AutomatU's cards tool first for parts I have already built. Change nothing.";
