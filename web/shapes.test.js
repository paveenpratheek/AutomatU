/* The shapes of cards, and lines that reach their edges. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { setShape, SHAPES, shapeItems, toEdges } from './shapes.js';
import { cardsHtml, duplicate, H, heightOf, linesHtml, menuHtml, swapCard, W } from './planner.js';

const card = (id, x, over = {}) => ({ id, x, y: 0, job: 'j', method: id, tools: '', takes: [], gives: [], boxes: [], protocols: [], ...over });
const base = () => ({ id: 1, name: 'D', cards: [card('a', 0), card('b', 400)], lines: [{ a: 'a', b: 'b' }] });

test("a card's menu offers the shapes, with its own ticked", () => {
  const d = setShape(base(), 'a', 'store'), html = menuHtml({ d, sel: 'a', menu: { kind: 'card' } });
  assert.deepEqual([...html.matchAll(/data-shape="(\w*)" aria-checked="(\w+)"/g)].map((m) => m[1] + ' ' + m[2]), [' false', 'store true', 'files false', 'person false']);
  for (const name of Object.values(SHAPES)) assert.match(html, new RegExp(`<span>${name}</span>`));
  assert.match(html, /Duplicate.*Remove.*<hr>/s);
  assert.equal(shapeItems(undefined), '');
});

test('a shape is drawn, taken back, and goes with a duplicate and a swap', () => {
  const d = setShape(base(), 'a', 'store');
  assert.match(cardsHtml({ d }), /pl-card own s-store" data-cid="a"/);
  assert.doesNotMatch(cardsHtml({ d }), /s-\w+" data-cid="b"/);
  assert.doesNotMatch(cardsHtml({ d: setShape(d, 'a', '') }), /s-store/);
  assert.equal(setShape(d, 'a', 'star').cards[0].shape, '', 'only a shape there is');
  assert.doesNotMatch(cardsHtml({ d: { ...d, cards: [card('a', 0, { shape: '"><img>' })] } }), /<img/);
  assert.equal(duplicate(d, 'a').d.cards[2].shape, 'store');
  assert.equal(swapCard(d, 'a', { id: 4, project: 'P', job: 'j', method: 'new' }).cards[0].shape, 'store');
});

test('changing a shape moves no line, but lines run on to a round or folded edge', () => {
  const d = base(), go = (x) => linesHtml(x).match(/<path d="([^"]+)"/)[1];
  assert.equal(go(setShape(d, 'a', 'person')), go(d), 'at the middle of a side it already meets it');
  const round = card('a', 0, { shape: 'person' }), b = card('b', 400);
  const [p, q] = toEdges([[W, 13], [400, 13]], round, b, W, heightOf);
  assert.ok(Math.abs(p[0] - (W - 46 + Math.sqrt(46 ** 2 - 33 ** 2))) < 0.01, 'in from the box, by how round it is there');
  assert.deepEqual(q, [400, 13]);
  assert.deepEqual(toEdges([[W - 8, 0], [W - 8, -90]], card('a', 0, { shape: 'files' }), b, W, heightOf)[0], [W - 8, 10]);
  assert.deepEqual(toEdges([[W, H + 15], [400, H + 15]], card('a', 0, { shape: 'person', protocols: [{ id: 'p1', kind: 'MCP', tools: [] }] }), b, W, heightOf)[0], [W, H + 15], 'a protocol below is as it was');
});
