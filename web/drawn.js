/*
 * What agents draw in the Build Planner, on the page (t-b863bda6fc): the name
 * on each card, and an agent's drawing put together with what the user is
 * changing at the same moment (t-f3dcd470af). A card, line, region or kind is
 * the user's in each part the user changed since the page last had it from the
 * store, and the agent's in every other.
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
import { unitOf } from './tunnels.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* ------------------------------------------------------------ who drew it */

const INKS = ['#2E6FB7', '#B27A12', '#5A4BC7', '#17795E', '#B23F7E', '#77756E'];
/* Each agent's colour in a design, by when it first drew there. */
export function inksOf(d) {
  const names = [...new Set(d.cards.map((c) => c.by).filter(Boolean))];
  return new Map(names.map((n, i) => [n, INKS[i % INKS.length]]));
}
const changer = (c) => (c.edited === 'user' ? 'you' : c.edited);
/* Drawn by Antigravity, changed by Claude. */
export const drawnSaid = (c) => (c.by ? `Drawn by ${c.by}${c.edited ? `, changed by ${changer(c)}` : ''}.` : '');
export const byHtml = (c, inks) => (c.by ? `<span class="pl-by" style="--who:${inks.get(c.by)}" title="${esc(drawnSaid(c))}"><b>${esc(c.by)}</b>${c.edited ? `<i>changed by ${esc(changer(c))}</i>` : ''}</span>` : '');

/* ------------------------------------------------------------ two drawings into one */

const STORES = new Set(['project', 'was', 'boxes', 'cited', 'by', 'edited', 'held']);   // what only the store says of a card
const lineKey = (l) => [l.a, l.b, l.p || '', l.q || '', unitOf(l)].join('|');
const PARTS = { cards: (c) => c.id, lines: lineKey, kinds: (k) => k.id };
const USERS = ['regions', 'flows', 'groups', 'tunnels'];   // what no agent draws: one of these is taken whole, as the order of flows is said by it too

/* As text, in one order and without what says nothing, since the store and the page write the same thing differently. */
function told(v) {
  if (Array.isArray(v)) return '[' + v.map(told).join() + ']';
  if (v && typeof v === 'object') return '{' + Object.keys(v).sort().filter((k) => !['""', '0', 'false', '[]', '{}'].includes(told(v[k]))).map((k) => k + ':' + told(v[k])).join() + '}';
  return JSON.stringify(v ?? '');
}
/* One thing as the user has it where the user changed it, and as the agent has it elsewhere. */
function both(base, mine, theirs) {
  const out = { ...theirs };
  for (const k of new Set([...Object.keys(base), ...Object.keys(mine)])) {
    if (STORES.has(k) || told(mine[k]) === told(base[k])) continue;
    if (k in mine) out[k] = mine[k]; else delete out[k];
  }
  if (('x' in out) && (out.x !== theirs.x || out.y !== theirs.y)) { out.x = mine.x; out.y = mine.y; }   // a place is both of them
  return out;
}
const own = (x) => told(Object.fromEntries(Object.entries(x).filter(([k]) => !STORES.has(k))));

/* The design with both in it, and the cards kept though an agent removed them, as the user had changed them. */
export function merge(base, mine, theirs) {
  const d = { ...theirs, name: mine.name !== base.name ? mine.name : theirs.name }, kept = [];
  for (const [part, key] of Object.entries(PARTS)) {
    const at = (x) => new Map((x[part] || []).map((v) => [key(v), v])), B = at(base), M = at(mine), T = at(theirs), out = [];
    for (const [id, t] of T) if (M.has(id)) out.push(both(B.get(id) || {}, M.get(id), t)); else if (!B.has(id)) out.push(t);
    for (const [id, m] of M) {
      if (T.has(id) || (B.has(id) && own(m) === own(B.get(id)))) continue;
      out.push(m);
      if (part === 'cards' && B.has(id)) kept.push(id);
    }
    d[part] = out;
  }
  for (const part of USERS) d[part] = (told(mine[part] || []) === told(base[part] || []) ? theirs : mine)[part] || [];
  const cards = new Set(d.cards.map((c) => c.id));
  d.lines = d.lines.filter((l) => cards.has(l.a) && (!l.b || cards.has(l.b)));
  for (const k of mine.kinds || []) if (!d.kinds.some((x) => x.id === k.id) && d.lines.some((l) => l.k === k.id)) d.kinds.push(k);   // it went with the agent's last line, but the user has one of it
  d.lines = d.lines.map(({ k, ...l }) => (k && d.kinds.some((x) => x.id === k) ? { ...l, k } : l));
  return { d, kept };
}
/* Whether two designs say the same, whoever of the page and the store wrote them. */
export const sameDesign = (a, b) => a.name === b.name && USERS.every((part) => told(a[part] || []) === told(b[part] || [])) && Object.entries(PARTS).every(([part, key]) => {
  const say = (x) => (x[part] || []).map((v) => key(v) + own(v)).sort().join();
  return say(a) === say(b);
});

/* ------------------------------------------------------------ what is new */

const many = (n, what) => `${n} ${what}${n === 1 ? '' : 's'}`;
/* What agents did between two looks, in a line, with the cards that are new: Antigravity drew 3 cards and 2 lines */
export function newsOf(was, now) {
  const had = new Map(was.cards.map((c) => [c.id, c])), lines = new Set(was.lines.map(lineKey)), words = ({ x, y, boxes, cited, held, ...c }) => told(c);
  const cards = now.cards.filter((c) => c.by && !had.has(c.id)), wires = now.lines.filter((l) => l.by && !lines.has(lineKey(l)));
  const changed = now.cards.filter((c) => had.has(c.id) && c.by && c.edited !== 'user' && words(c) !== words(had.get(c.id))), gone = was.cards.filter((c) => !now.cards.some((x) => x.id === c.id)).length;
  const who = [...new Set([...cards, ...wires].map((x) => x.by).concat(changed.map((c) => c.edited || c.by)))].join(' and ') || 'An agent';
  const did = [cards.length + wires.length ? 'drew ' + [cards.length && many(cards.length, 'card'), wires.length && many(wires.length, 'line')].filter(Boolean).join(' and ') : '',
    changed.length ? 'changed ' + many(changed.length, 'card') : '', gone ? 'removed ' + many(gone, 'card') : ''].filter(Boolean).join(', ');
  return { said: did ? `${who} ${did}` : '', fresh: new Set(cards.map((c) => c.id)) };
}
