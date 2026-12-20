/*
 * The shapes a card can have (t-33c8d39f29), each saying what the card is: a
 * step, a data store, files, or a person or agent. All take the same room, so
 * changing one moves no card and no line (t-1f21fed948); where a shape is cut
 * or round, a line runs on to its edge.
 * No DOM here, so it is tested in Node; app.css draws them.
 */
export const SHAPES = { '': 'Step', store: 'Data store', files: 'Files', person: 'Person or agent' };
export const shapeOf = (c) => (SHAPES[c.shape] ? c.shape : '');
export const setShape = (d, id, shape) => ({ ...d, cards: d.cards.map((c) => (c.id === id ? { ...c, shape: SHAPES[shape] ? shape : '' } : c)) });

const DRAWN = {
  '': '<rect x="1" y="2" width="20" height="12" rx="3"/>',
  store: '<rect x="1" y="2" width="20" height="12" rx="1.5"/><path d="M1 5h20"/>',
  files: '<path d="M2.5 2H16l5 5v5.5A1.5 1.5 0 0 1 19.5 14h-17A1.5 1.5 0 0 1 1 12.5v-9A1.5 1.5 0 0 1 2.5 2ZM16 2v5h5"/>',
  person: '<rect x="1" y="2" width="20" height="12" rx="6"/>',
};
export const shapeItems = (c) => (!c ? '' : `<hr>${Object.entries(SHAPES).map(([k, name]) =>
  `<button type="button" role="menuitemradio" tabindex="-1" data-pl="shape" data-shape="${k}" aria-checked="${shapeOf(c) === k}"><svg width="22" height="16" viewBox="0 0 22 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" aria-hidden="true">${DRAWN[k]}</svg><span>${name}</span></button>`).join('')}`);

const ROUND = 46, FOLD = 18;   // as app.css has them
/* How far inside the card's box its edge lies, where a line meets one of its sides. */
function inset(c, w, h, [x, y], across) {
  const round = (into) => (into >= ROUND ? 0 : ROUND - Math.sqrt(ROUND ** 2 - (ROUND - into) ** 2)), rows = (c.protocols || []).length > 0;
  if (c.shape === 'person') return across ? (y < c.y + ROUND ? round(y - c.y) : rows ? 0 : round(c.y + h - y)) : rows && y > c.y ? 0 : round(Math.min(x - c.x, c.x + w - x));
  if (c.shape === 'files') return across ? (x > c.x && y < c.y + FOLD ? FOLD - (y - c.y) : 0) : y <= c.y && x > c.x + w - FOLD ? FOLD - (c.x + w - x) : 0;
  return 0;
}
/* A line's points with both ends drawn on to the edges of its two cards. */
export function toEdges(points, a, b, w, heightOf) {
  const on = (c, p, next) => {
    if (!c) return p;   // a tunnel's end is as wide as its box
    const across = p[1] === next[1], far = inset(c, w, heightOf(c), p, across);
    return far < 0.5 ? p : across ? [p[0] - Math.sign(next[0] - p[0]) * far, p[1]] : [p[0], p[1] - Math.sign(next[1] - p[1]) * far];
  };
  return [on(a, points[0], points[1]), ...points.slice(1, -1), on(b, points.at(-1), points.at(-2))];
}
