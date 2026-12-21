/*
 * The plan boxes a card cites (t-1fce88864f): small tabs with the boxes'
 * numbers at the card's top, what a click on one says (t-b2ab6c7c94), and the
 * ribbon of the card's window where the user cites and takes back.
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* A hex ref names its canvas first and its box last. */
export function refOf(ref) {
  const m = /^h:([^/]+)\/([^/]+)\/(.+)$/.exec(String(ref));
  return m ? { canvas: m[1], totem: m[2], box: m[3] } : null;
}
/* A box's number, or the start of its name when it has none. */
export function numberOf(box) {
  const m = /^(\d+(?:\.\d+)*)\.?(?=\s|$)/.exec(box);
  return m ? m[1] : box.length > 14 ? box.slice(0, 13).trimEnd() + '…' : box;
}
const all = (d) => d.cards.flatMap((c) => c.boxes || []);
/* The canvases a design cites: with one, numbers alone are clear. */
export const canvasesOf = (d) => new Set(all(d).map((r) => (refOf(r) || {}).canvas).filter(Boolean));

/* As many tabs as the card is wide, and how many more there are. A canvas is named once, before its first number. */
const ROOM = 34;
export function citesHtml(c, named) {
  const refs = (c.boxes || []).map((ref) => ({ ref, ...refOf(ref) })).filter((r) => r.box).sort((a, b) => a.canvas.localeCompare(b.canvas));
  if (!refs.length) return '';
  let room = ROOM, last = '';
  const out = [];
  for (const r of refs) {
    const tag = named && r.canvas !== last ? r.canvas : '', no = numberOf(r.box);
    room -= tag.length + no.length + 3;
    if (out.length && room < 0) break;
    last = r.canvas;
    const by = (c.cited || {})[r.ref];
    out.push(`<button type="button" class="pl-cite" data-pl="peek" data-id="${c.id}" data-ref="${esc(r.ref)}" title="${esc(`${r.canvas}: ${r.box}${by ? `. Cited by ${by}` : ''}`)}">${tag ? `<i>${esc(tag)}</i>` : ''}${esc(no)}</button>`);
  }
  const left = refs.length - out.length;
  return `<div class="pl-cites">${out.join('')}${left ? `<button type="button" class="pl-cite" data-pl="cites" data-id="${c.id}" title="Every plan box this card cites">+${left}</button>` : ''}</div>`;
}

/* What a click on a tab says, over what can be done. */
export function peekHtml(M, c) {
  const r = refOf(M.ref), by = ((c && c.cited) || {})[M.ref];
  return r ? `<p class="pl-peek"><b>${esc(r.box)}</b><span>${esc(r.canvas)}${by ? ` · cited by ${esc(by)}` : ''}</span></p>` : '';
}

/* The boxes holding every word typed; a number finds the boxes that start with it. Those of a build plan come first, as the server sorts them. */
export function findBoxes(boxes, q, have = []) {
  const words = String(q || '').toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const holds = (b, w) => (/^\d[\d.]*$/.test(w) ? `${numberOf(b.name)}.`.startsWith(w) : `${b.name} ${b.canvas} ${b.totem}`.toLowerCase().includes(w));
  return (boxes || []).filter((b) => !have.includes(b.ref) && words.every((w) => holds(b, w)));
}
const SHOWN = 8;
export function foundHtml(P, c) {
  const K = P.boxes;
  if (!K) return '<p class="pl-none">Reading the plan boxes…</p>';
  if (K.problem) return `<p class="pl-none bad">${esc(K.problem)}</p>`;
  if (!K.list.length) return '<p class="pl-none">No canvas is in AutomatU yet. Add one with Canvases in the sidebar.</p>';
  if (!String(P.bq || '').trim()) return '';
  const hits = findBoxes(K.list, P.bq, c.boxes);
  return (hits.slice(0, SHOWN).map((b) => `<button type="button" class="pl-open" data-pl="addcite" data-ref="${esc(b.ref)}"><b>${esc(b.name)}</b><span>${esc(`${b.canvas} > ${b.totem}`)}</span></button>`).join('') ||
    '<p class="pl-none">No plan box holds all of that.</p>') + (hits.length > SHOWN ? `<p class="pl-none">${hits.length - SHOWN} more. Type more of the name.</p>` : '');
}
export function boxesHtml(P, c, ro = false) {
  const rows = (c.boxes || []).map((ref) => ({ ref, r: refOf(ref), by: (c.cited || {})[ref] })).filter((x) => x.r).map(({ ref, r, by }) =>
    `<li><span><b>${esc(r.box)}</b><i>${esc(r.canvas)}${by ? ` · cited by ${esc(by)}` : ''}</i></span><button type="button" data-pl="box" data-ref="${esc(ref)}">Open</button>` +
    (ro ? '' : `<button type="button" data-pl="uncite" data-ref="${esc(ref)}" aria-label="Stop citing ${esc(r.box)}">Remove</button>`) + '</li>').join('');
  return (rows ? `<ul class="pl-wires pl-cited">${rows}</ul>` : `<p class="pl-none">${ro ? 'This card cites no plan box.' : 'This card cites no plan box yet.'}</p>`) +
    (ro ? '' : `<div class="pl-form"><label>Cite a plan box<input data-plbox type="search" autocomplete="off" maxlength="120" placeholder="Its number, or words of its name" value="${esc(P.bq || '')}"></label></div><div class="pl-hits">${foundHtml(P, c)}</div>`);
}
