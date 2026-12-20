/*
 * Kinds of line in a design (t-b21c8e1989): each has a colour, a dash and a
 * name, which is what a line of it means. They are made in the bar the Connect
 * tool opens at the right, and stay there as the design's legend; the one
 * chosen there is what joining two cards draws (t-e4177b6697). A line names its
 * kind by id, and one that names none is plain.
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const PLAIN = '#9A9993';
export const COLORS = { rust: '#B5512F', green: '#17795E', violet: '#5A4BC7', blue: '#2E6FB7', amber: '#B27A12', pink: '#B23F7E', black: '#1F1E1D', grey: '#77756E' };
/* In the space's own units, but longer when zoomed far out, as the line gets thicker there: --s is the page's. */
const dashes = (...n) => n.map((x) => `calc(${x}px * var(--s, 1))`).join(' ');
export const DASHES = { solid: { name: 'Solid', at: '' }, dash: { name: 'Dashed', at: dashes(8, 5) }, dot: { name: 'Dotted', at: dashes(2.5, 4) }, dashdot: { name: 'Dash and dot', at: dashes(10, 4, 2.5, 4) } };
const MOST = 24;

export const kindsOf = (d) => (d && d.kinds) || [];
export const kindOf = (d, l) => (l.k ? kindsOf(d).find((k) => k.id === l.k) : undefined);

/* A new one starts in a colour no other has, and with the next dash, so two are never alike by accident. */
export function draftKind(d) {
  const used = kindsOf(d).map((k) => k.color), n = kindsOf(d).length, all = Object.keys(COLORS);
  return { id: '', name: '', color: all.find((c) => !used.includes(c)) || all[n % all.length], dash: ['solid', 'dash', 'dot', 'dashdot'][n % 4] };
}
export const fullOf = (d) => kindsOf(d).length >= MOST;
export function addKind(d, { name, color, dash }) {
  let n = 1;
  while (kindsOf(d).some((k) => k.id === 'k' + n)) n++;
  return { d: { ...d, kinds: kindsOf(d).concat({ id: 'k' + n, name: name.trim(), color, dash }) }, id: 'k' + n };
}
export const setKind = (d, id, over) => ({ ...d, kinds: kindsOf(d).map((k) => (k.id === id ? { ...k, ...over } : k)) });
const plain = ({ k, ...l }) => l;
/* Its lines stay, as plain ones (t-4d93387372). */
export const dropKind = (d, id) => ({ ...d, kinds: kindsOf(d).filter((k) => k.id !== id), lines: d.lines.map((l) => (l.k === id ? plain(l) : l)) });
export const ofKind = (l, k) => (k ? { ...l, k } : plain(l));
export const usedBy = (d, id) => d.lines.filter((l) => l.k === id).length;

export const styleOf = (k) => (k ? `--c:${COLORS[k.color] || PLAIN};--d:${(DASHES[k.dash] || DASHES.solid).at || 'none'}` : '');
export const sample = (k, w = 34) => `<svg class="pl-sample" width="${w}" height="8" viewBox="0 0 ${w} 8" style="${styleOf(k)}" aria-hidden="true"><path d="M1 4H${w - 1}"/></svg>`;

export const pencil = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" aria-hidden="true"><path d="M3 13l.7-3L10.6 3.1a1.2 1.2 0 0 1 1.7 0l.6.6a1.2 1.2 0 0 1 0 1.7L6 12.3z"/></svg>';

/* Making one, or changing one: what it means, its colour and its dash. */
function formHtml(P) {
  const E = P.kindEdit, n = E.id ? usedBy(P.d, E.id) : 0;
  const pick = (what, key, on, title, inner) => `<button type="button" role="radio" data-pl="kindset" data-${what}="${key}" aria-checked="${on}" aria-label="${title}" title="${title}">${inner}</button>`;
  return `<div class="pl-kform"><label>What it means<input data-plk="name" value="${esc(E.name)}" maxlength="60" autocomplete="off" placeholder="Vectors, plan words, answers"></label>` +
    `<div class="pl-swatches" role="radiogroup" aria-label="Colour">${Object.entries(COLORS).map(([k, v]) => pick('color', k, E.color === k, k[0].toUpperCase() + k.slice(1), `<i style="background:${v}"></i>`)).join('')}</div>` +
    `<div class="pl-dashes" role="radiogroup" aria-label="Dash">${Object.entries(DASHES).map(([k, v]) => pick('dash', k, E.dash === k, v.name, sample({ color: E.color, dash: k }, 38))).join('')}</div>` +
    (E.sure ? `<p>${n} line${n === 1 ? '' : 's'} will become plain.</p>` : '') +
    `<div class="pl-kacts">${E.id ? `<button type="button" class="kbtn" data-pl="kindclose">Done</button><button type="button" class="kbtn quiet${E.sure ? ' hot' : ''}" data-pl="unkind">${E.sure ? 'Remove anyway' : 'Remove'}</button>`
      : '<button type="button" class="kbtn" data-pl="kindadd">Add line</button><button type="button" class="kbtn quiet" data-pl="kindclose">Cancel</button>'}</div></div>`;
}

/* The bar at the right: with Connect taken it makes and changes them; otherwise it is the legend, once there is one. */
export const legendShown = (P) => !!P.d && (P.tool === 'connect' || kindsOf(P.d).length > 0);
export function legendHtml(P) {
  if (!legendShown(P)) return '';
  const on = P.tool === 'connect', E = on ? P.kindEdit : null, now = P.kind || '';
  const row = (k) => `<li><button type="button" class="pl-kind" data-pl="kind" data-k="${k ? esc(k.id) : ''}" aria-pressed="${k ? now === k.id : !now}" title="${k ? `Join cards in this line: ${esc(k.name)}` : 'Join cards in a line with no meaning of its own'}">` +
    `${sample(k)}<span>${k ? esc(k.name) : 'Plain line'}</span></button>` +
    (k && on ? `<button type="button" class="pl-kchange" data-pl="kindedit" data-k="${esc(k.id)}" aria-label="Change ${esc(k.name)}" title="Change it">${pencil}</button>` : '') + '</li>' +
    (k && E && E.id === k.id ? `<li>${formHtml(P)}</li>` : '');
  return `<h2>Lines</h2><ul>${on || now ? row(null) : ''}${kindsOf(P.d).map(row).join('')}</ul>` +
    (!on ? '' : E && !E.id ? formHtml(P) : fullOf(P.d) ? '' : '<button type="button" class="pl-knew" data-pl="kindnew">+ New line</button>');
}
/* In a line's menu, under Erase: the kinds it can take, its own marked (t-a20623ae33). */
export function kindItems(d, l) {
  if (!kindsOf(d).length || !l) return '';
  const item = (k) => `<button type="button" role="menuitemradio" tabindex="-1" data-pl="paint" data-k="${k ? esc(k.id) : ''}" aria-checked="${(l.k || '') === (k ? k.id : '')}">${sample(k, 26)}<span>${k ? esc(k.name) : 'Plain line'}</span></button>`;
  return `<hr>${[null, ...kindsOf(d)].map(item).join('')}`;
}
