/* The plan boxes a card cites, with no page (t-1fce88864f). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { boxesHtml, citesHtml, findBoxes, numberOf, peekHtml, refOf } from './cites.js';
import { cardsHtml, duplicate, menuHtml, ownCard, windowHtml } from './planner.js';

const A = 'h:AutomatU/tm-1/45.3 Regions', B = 'h:AutomatU/tm-1/13. Notices and agents', G = 'h:GitX/tm-9/2. The record';
const card = (boxes, over = {}) => ({ ...ownCard('c1', { x: 0, y: 0 }), boxes, ...over });
const design = (...cards) => ({ id: 1, name: 'D', rev: 1, lines: [], regions: [], cards: cards.map((c, i) => ({ ...c, id: 'c' + (i + 1) })) });
const texts = (html) => [...html.matchAll(/<button[^>]*>(.*?)<\/button>/g)].map((m) => m[1].replace(/<i>(.*?)<\/i>/, '$1 '));

test("a box is shown by its number, and by the start of its name when it has none", () => {
  assert.deepEqual(['45.3 Regions', '13. Notices and agents', '7', '10.1. Word', 'Test by hand', 'How placement works', '3D view'].map(numberOf),
    ['45.3', '13', '7', '10.1', 'Test by hand', 'How placement…', '3D view']);
  assert.deepEqual(refOf('h:C/tm-1/a / b'), { canvas: 'C', totem: 'tm-1', box: 'a / b' });
});

test('the numbers sit at the top of the card, with the canvas named once a design cites two', () => {
  const one = cardsHtml({ d: design(card([A, B]), card([])), sel: null });
  assert.deepEqual(texts(one.slice(one.indexOf('pl-cites'), one.indexOf('pl-dot'))), ['45.3', '13']);
  assert.equal(one.split('pl-cites').length, 2, 'a card that cites nothing has none');
  const two = cardsHtml({ d: design(card([A, G, B])), sel: null });
  assert.deepEqual(texts(two.slice(two.indexOf('pl-cites'), two.indexOf('pl-dot'))), ['AutomatU 45.3', '13', 'GitX 2']);
});

test('what does not fit on the card is counted, and opens the whole list', () => {
  const many = card(Array.from({ length: 9 }, (_, i) => `h:AutomatU/tm-1/45.${i + 1} Part`)), html = citesHtml(many, true), shown = texts(html);
  assert.equal(shown.length - 1 + +shown.at(-1).slice(1), 9);
  assert.ok(shown.length > 2 && shown.length < 9);
  assert.match(html, /data-pl="cites" data-id="c1"[^>]*>\+\d</);
});

test('a click on a number says its box and who cited it, before anything opens', () => {
  const c = card([A], { cited: { [A]: 'haiku' } }), P = { d: design(c), sel: 'c1', menu: { kind: 'cite', ref: A } };
  assert.match(citesHtml(c), /data-pl="peek"[^>]*title="AutomatU: 45.3 Regions. Cited by haiku"/);
  assert.match(peekHtml(P.menu, c), /<b>45.3 Regions<\/b><span>AutomatU · cited by haiku/);
  assert.match(menuHtml(P), /data-pl="box"[^>]*>Open the box<.*data-pl="uncite"[^>]*>Remove</);
});

test("the window's ribbon lists what a card cites, and finds boxes by number or words", () => {
  const list = [{ ref: A, canvas: 'AutomatU', totem: 'Plan', name: '45.3 Regions', plan: true }, { ref: B, canvas: 'AutomatU', totem: 'Plan', name: '13. Notices and agents', plan: true },
    { ref: G, canvas: 'GitX', totem: 'Plan', name: '2. The record', plan: true }];
  const names = (q, have) => findBoxes(list, q, have).map((b) => numberOf(b.name));
  assert.deepEqual([names('45'), names('45.3'), names('5.3'), names('gitx'), names('agents notices'), names(''), names('a', [A])], [['45.3'], ['45.3'], [], ['2'], ['13'], [], ['13', '2']]);
  const P = { d: design(card([A], { cited: { [A]: 'haiku' } })), sel: 'c1', ribbon: 'boxes', boxes: { list, problem: '' }, bq: '13' }, html = windowHtml(P);
  assert.match(html, /aria-selected="true"[^>]*>Plan boxes</);
  assert.match(html, /cited by haiku.*data-pl="uncite"/);
  assert.match(html, /data-pl="addcite"[^>]*><b>13. Notices and agents</);
  assert.match(boxesHtml({ ...P, boxes: { list: [], problem: "NoteX's engine is not running" } }, P.d.cards[0]), /NoteX&#39;s engine is not running/);
  assert.match(boxesHtml({ ...P, boxes: null }, card([])), /cites no plan box yet.*Reading the plan boxes/s);
});

test('a duplicate cites what the first one does, as a list of its own', () => {
  const r = duplicate(design(card([A], { cited: { [A]: 'haiku' } })), 'c1'), twin = r.d.cards[1];
  assert.deepEqual([twin.boxes, twin.cited], [[A], { [A]: 'haiku' }]);
  twin.boxes.push(B);
  assert.deepEqual(r.d.cards[0].boxes, [A]);
});
