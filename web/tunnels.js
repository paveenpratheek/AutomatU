/*
 * Tunnels in a design (t-deb71e8186): two ends, however far apart, so that a
 * system drawn whole in a place of its own is still joined to the rest. A line
 * joined to one end comes out of the other as a loose line, to be joined to a
 * card there. It is one line from its first card to its last (t-ade0c40d04):
 * { a, b, t: the tunnel, e: the end it goes in by }, with no b while it is
 * loose, and then n, which tells it from others out of the same card.
 * An end is an opening, a thick frame around light blue (t-1744297082): a line
 * runs over the frame to its middle and stops, and on the other side starts in
 * the middle, at the same place from the top, and comes out as an arrow.
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
import { CARD } from './regions.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const END = { size: 72, frame: 12, gap: 12, loose: 40 };   // gap: between two lines; loose: how far one not joined yet comes out
const APART = 520;   // cards and regions nearer to each other than this are one place

export const tunnelsOf = (d) => (d && d.tunnels) || [];
/* What tells two lines between the same cards apart: the tunnel, and the number of a loose one. */
export const unitOf = (l) => (l.t ? l.t + (l.b ? '' : ':' + (l.n || 1)) : '');
export const through = (d, id) => d.lines.filter((l) => l.t === id);
export const endRect = (d, t, i) => ({ id: `${t.id}:${i}`, x: t.ends[i].x, y: t.ends[i].y, w: END.size, h: Math.max(END.size, 2 * END.frame + END.gap * (through(d, t.id).length + 1)) });
export const endsOf = (d) => tunnelsOf(d).flatMap((t) => [0, 1].map((i) => endRect(d, t, i)));
/* The height at which a line goes through an end, the lines evenly about its middle. */
export const rowAt = (d, l, i) => { const t = tunnelsOf(d).find((x) => x.id === l.t), all = through(d, t.id), r = endRect(d, t, i); return r.y + r.h / 2 + END.gap * (all.indexOf(l) - (all.length - 1) / 2); };
/* A way that stops at an end's side, drawn on to its middle: the last point of it, or the first. */
export const toMiddle = (points, d, l, i, first) => { const x = tunnelsOf(d).find((t) => t.id === l.t).ends[i].x + END.size / 2, at = first ? 0 : points.length - 1; return points.map((p, n) => (n === at ? [x, p[1]] : p)); };
/* A loose line where it comes out: from the middle to a little outside. */
export const looseAt = (d, l) => { const i = 1 - l.e, { x } = tunnelsOf(d).find((t) => t.id === l.t).ends[i]; return { from: x + END.size / 2, left: x, right: x + END.size, to: x + END.size + END.loose, y: rowAt(d, l, i) }; };
/* The end under a point, with a little around it. */
export function endAt(d, p, by = 6) {
  const r = endsOf(d).find((e) => p.x > e.x - by && p.x < e.x + e.w + by && p.y > e.y - by && p.y < e.y + e.h + by), [id, i] = r ? r.id.split(':') : [];
  return r ? { id, end: +i, x: r.x, y: r.y } : null;
}

export function addTunnel(d, from, to) {
  let n = 1;
  while (tunnelsOf(d).some((t) => t.id === 't' + n)) n++;
  const at = (p) => ({ x: Math.round(p.x - END.size / 2), y: Math.round(p.y - END.size / 2) });
  return { d: { ...d, tunnels: tunnelsOf(d).concat({ id: 't' + n, name: 'New tunnel', ends: [at(from), at(to)] }) }, id: 't' + n };
}
export const setTunnel = (d, id, over) => ({ ...d, tunnels: tunnelsOf(d).map((t) => (t.id === id ? { ...t, ...over } : t)) });
export const moveEnd = (d, id, i, x, y) => ({ ...d, tunnels: tunnelsOf(d).map((t) => (t.id === id ? { ...t, ends: t.ends.map((p, j) => (j === i ? { x: Math.round(x), y: Math.round(y) } : p)) } : t)) });

const direct = ({ t, e, n, ...l }) => l;
const twin = (l, m) => l.a === m.a && l.b === m.b && (l.p || '') === (m.p || '') && (l.q || '') === (m.q || '') && unitOf(l) === unitOf(m);
/* The lines with one of them changed, and left out where it would then be another that is there. */
const changed = (d, is, fn) => { const l = d.lines.find(is), next = l && fn(l); return !l ? d : { ...d, lines: next && !d.lines.some((x) => x !== l && twin(x, next)) ? d.lines.map((x) => (x === l ? next : x)) : d.lines.filter((x) => x !== l) }; };
function loosened(d, l) {
  let n = 1;
  while (d.lines.some((x) => x !== l && twin(x, { ...l, n }))) n++;
  return { ...l, n };
}
/* A line from a card into a tunnel, loose at the other end. */
export const enter = (d, a, p, t, e, over = {}) => { const l = loosened(d, { a, b: '', ...(p && { p }), t, e, ...over }); return { d: { ...d, lines: d.lines.concat(l) }, l }; };
/* A loose line joined to a card at the far side, or one joined there to another card. */
export const joinFar = (d, is, b, q = '') => { const was = d.lines.find(is); return !was || was.a === b ? d : changed(d, is, ({ n, q: old, ...l }) => ({ ...l, b, ...(q && { q }) })); };
/* A line already drawn goes in by the end nearer to its first card. It stays joined when its last card is at the other, and is loose there when not. */
export function sendThrough(d, is, id) {
  const t = tunnelsOf(d).find((x) => x.id === id), mid = (c) => ({ x: c.x + CARD.w / 2, y: c.y + CARD.h / 2 });
  const near = (cid) => { const c = mid(d.cards.find((x) => x.id === cid)), far = t.ends.map((p) => Math.hypot(p.x + END.size / 2 - c.x, p.y + END.size / 2 - c.y)); return far[0] <= far[1] ? 0 : 1; };
  return changed(d, is, (l) => { const e = near(l.a); if (near(l.b) !== e) return { ...direct(l), t: id, e }; const { b, q, ...rest } = direct(l); return loosened(d, { ...rest, b: '', t: id, e }); });
}
/* Let go at the far side, to be joined to another card there. */
export const loosen = (d, is) => changed(d, is, ({ q, ...l }) => loosened(d, { ...l, b: '' }));
/* Out of its tunnel a joined line is an ordinary one again; a loose one joins nothing and goes. */
export const takeOut = (d, is) => changed(d, is, (l) => (l.b ? direct(l) : null));
export const dropTunnel = (d, id) => { const out = through(d, id).reduce((x, l) => takeOut(x, (m) => m === l), d); return { ...out, tunnels: tunnelsOf(d).filter((t) => t.id !== id) }; };

/* ------------------------------------------------------------ places */

/* What lies together, as boxes with what each is: cards, regions and ends nearer to each other than a screen's gap, and an end with the cards joined to it. */
export function places(d, heightOf, outlines) {
  const all = [...d.cards.map((c) => ({ x: c.x, y: c.y, w: CARD.w, h: heightOf(c), card: c })), ...outlines, ...endsOf(d)], group = all.map((_, i) => i);
  const root = (i) => (group[i] === i ? i : (group[i] = root(group[i])));
  const gap = (a, b) => Math.max(b.x - a.x - a.w, a.x - b.x - b.w, b.y - a.y - a.h, a.y - b.y - b.h);
  for (let i = 0; i < all.length; i++) for (let j = 0; j < i; j++) if (gap(all[i], all[j]) < APART) group[root(i)] = root(j);
  const at = new Map(all.map((x, i) => [x.card ? x.card.id : x.id, i])), one = (a, b) => { if (at.has(a) && at.has(b)) group[root(at.get(a))] = root(at.get(b)); };
  for (const l of d.lines) if (l.t) { one(l.a, `${l.t}:${l.e}`); if (l.b) one(l.b, `${l.t}:${1 - l.e}`); }
  const out = new Map();
  all.forEach((x, i) => { const r = root(i); if (!out.has(r)) out.set(r, []); out.get(r).push(x); });
  return [...out.values()];
}
/* The place a point is in or nearest to; with no point, the one the design was started in, where its first card is (t-808a9fe229). */
export function placeAt(all, at) {
  if (!at) return all[0] || [];
  const far = (x) => Math.hypot(Math.max(x.x - at.x, 0, at.x - x.x - x.w), Math.max(x.y - at.y, 0, at.y - x.y - x.h));
  return all.slice().sort((p, q) => Math.min(...p.map(far)) - Math.min(...q.map(far)))[0] || [];
}

/* ------------------------------------------------------------ drawing */

const GO = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8h9M8.5 4.5 12 8l-3.5 3.5"/></svg>';
/* The openings, behind the lines that run into them, each with the tunnel's name above it. */
export function tunnelsHtml(P, seen) {
  return tunnelsOf(P.d).map((t) => [0, 1].map((i) => {
    const r = endRect(P.d, t, i), on = P.tunnel === t.id, named = P.naming === t.id && P.end === i, off = seen && !through(P.d, t.id).some(seen);
    return `<div class="pl-end${on ? ' on' : ''}${off ? ' off' : ''}" data-tunnel="${t.id}" data-end="${i}" style="left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px" title="${esc(t.name)}: join lines here. Double-click to go to the other side, drag to move."><div class="pl-tname">` +
      (named ? `<input data-plr value="${esc(t.name)}" maxlength="60" autocomplete="off" aria-label="The tunnel's name">`
        : `<button type="button" data-pl="tunnel" data-id="${t.id}" data-end="${i}" aria-pressed="${on}" title="Double-click to rename, right-click for more.">${esc(t.name)}</button>` +
          `<button type="button" class="pl-go" data-pl="travel" data-id="${t.id}" data-end="${1 - i}" aria-label="Go to the other side of ${esc(t.name)}" title="Go to the other side">${GO}</button>`) + '</div></div>';
  }).join('')).join('') + (P.dig ? `<div class="pl-end dig" style="left:${P.dig.x - END.size / 2}px;top:${P.dig.y - END.size / 2}px;width:${END.size}px;height:${END.size}px"></div>` : '');
}
/* In a line's menu: the tunnels it can be sent through, or the way out of the one it is in. */
export function tunnelItems(d, l) {
  if (!l || !tunnelsOf(d).length) return '';
  const item = (pl, text, more = '') => `<button type="button" role="menuitem" tabindex="-1" data-pl="${pl}"${more}>${text}</button>`;
  return `<hr>${l.t ? (l.b ? item('loosen', 'Join it to another card there') + item('outof', 'Take out of the tunnel') : '') : tunnelsOf(d).map((t) => item('through', `Through ${esc(t.name)}`, ` data-id="${t.id}"`)).join('')}`.replace(/^<hr>$/, '');
}
