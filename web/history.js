/*
 * Undo and redo in the Build Planner (t-2a8fdee478). Each change leaves behind
 * the design as it was, as text, since a card being dragged is changed in place.
 * It lives in the open page and not in the store (t-44e149363b). Citations are
 * not part of it: an agent may be citing meanwhile, so a card keeps those it has
 * now, and only one that was gone comes back with its own (t-35a46c4980).
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
const MOST = 100, SAME = 1500;   // how many steps are kept, and how soon after the last letter typing is still one step

const textOf = (d) => JSON.stringify({ name: d.name, cards: d.cards, lines: d.lines, regions: d.regions || [], kinds: d.kinds || [], flows: d.flows || [], groups: d.groups || [], tunnels: d.tunnels || [] });
export const history = (d) => ({ past: [], next: [], now: textOf(d), tag: '', at: 0 });

/* A change was made. With a tag, such as the field typed in, it joins the step before it when that had the same one just now. */
export function remember(h, d, tag = '', at = 0) {
  const now = textOf(d);
  if (now === h.now) return;
  if (!(tag && tag === h.tag && at - h.at < SAME && h.past.length)) h.past = h.past.concat(h.now).slice(-MOST);
  Object.assign(h, { next: [], now, tag, at });
}
/* An agent drew in the design: every step of the user's keeps to it, as `into` puts the two together, and one that then changes nothing goes (t-f3dcd470af). */
export function rebase(h, d, into) {
  h.now = textOf(d);
  h.past = h.past.map((t) => textOf(into(JSON.parse(t))));
  h.next = h.next.map((t) => textOf(into(JSON.parse(t))));
  for (const way of ['past', 'next']) h[way] = h[way].filter((t, i, all) => t !== (i + 1 < all.length ? all[i + 1] : h.now));
  h.tag = '';
}
/* What each card cites changed, which is no step of its own. */
export const recite = (h, d) => { h.now = textOf(d); };

function back(text, d) {
  const then = JSON.parse(text), here = new Map(d.cards.map((c) => [c.id, c])), gone = [];
  const cards = then.cards.map((c) => {
    const n = here.get(c.id);
    if (n && n.card === c.card) return { ...c, boxes: n.boxes, cited: n.cited };
    gone.push(c.id);
    return c;
  });
  return { d: { ...d, ...then, cards }, gone };
}
/* One step back, or with `again` one forward: the design then, and which of its cards were gone. Nothing when there is no such step. */
export function go(h, d, again = false) {
  const from = again ? h.next : h.past;
  if (!from.length) return null;
  const r = back(from.at(-1), d), here = textOf(d);
  if (again) { h.next = h.next.slice(0, -1); h.past = h.past.concat(here); } else { h.past = h.past.slice(0, -1); h.next = h.next.concat(here); }
  Object.assign(h, { now: textOf(r.d), tag: '' });
  return r;
}
/* Which way a key goes: Ctrl+Z back, Ctrl+Y or Ctrl+Shift+Z forward. */
export function keyOf(e) {
  if (!(e.ctrlKey || e.metaKey) || e.altKey) return '';
  const k = String(e.key).toLowerCase();
  return k === 'z' ? (e.shiftKey ? 'redo' : 'undo') : k === 'y' && !e.shiftKey ? 'redo' : '';
}
