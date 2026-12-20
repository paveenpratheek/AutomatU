/* Flows: layers of a design's lines, in order. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addFlow, dropFlow, flowsHtml, flowTip, linesIn, raise, setFlow, shownBy, step } from './flows.js';
import { cardsHtml, cut, dropCard, join, linesHtml, numbersHtml, paint, routesOf, same, swapCard } from './planner.js';

const card = (id, x, y = 0) => ({ id, x, y, job: 'j', method: id, tools: '', takes: [], gives: [], boxes: [], protocols: [] });
const is = (a, b) => (l) => same(l, a, b, '', '');
const base = () => ({ id: 1, name: 'D', cards: [card('a', 0), card('b', 400), card('c', 800), card('e', 0, 300)], lines: [{ a: 'a', b: 'b' }, { a: 'b', b: 'c', k: 'k1' }, { a: 'a', b: 'e' }], kinds: [{ id: 'k1', name: 'Vectors', color: 'violet', dash: 'dot' }] });
const ask = () => { const r = addFlow(base(), ' You ask '); return step(step(r.d, r.id, is('b', 'c')), r.id, is('a', 'b')); };
const order = (d, id = 'f1') => linesIn(d, id).map((l) => l.a + l.b);

test('lines go into a flow in the order they are picked, and one picked again leaves it', () => {
  const d = ask();
  assert.deepEqual(d.flows, [{ id: 'f1', name: 'You ask' }]);
  assert.deepEqual(order(d), ['bc', 'ab']);
  const out = step(d, 'f1', is('b', 'c'), true);
  assert.deepEqual(order(out), ['ab']);
  assert.ok(!('f' in out.lines[1]), 'nothing is left on it');
  assert.deepEqual(order(step(out, 'f1', is('b', 'c'))), ['ab', 'bc'], 'picked anew it is the last step');
  assert.deepEqual(step(d, 'f1', is('a', 'b')), d, 'joined again, a line stays at its step');
});

test('a step moves up, and the first stays first', () => {
  const d = step(ask(), 'f1', is('a', 'e'));
  assert.deepEqual(order(raise(d, 'f1', 3)), ['bc', 'ae', 'ab']);
  assert.equal(raise(d, 'f1', 1), d);
  const form = flowsHtml({ d, tool: 'flow', flow: 'f1', flowEdit: { ...d.flows[0] } });
  assert.match(form, /<b>1<\/b><span>b to c<\/span><\/li><li><b>2<\/b><span>a to b<\/span><button[^>]*data-n="2"/);
});

test('a line can be in several flows, and a removed flow leaves the rest', () => {
  let { d, id } = addFlow(ask(), 'Other');
  assert.equal(id, 'f2');
  d = step(d, 'f2', is('a', 'b'));
  assert.deepEqual(d.lines[0].f, { f1: 2, f2: 1 });
  const gone = dropFlow(d, 'f1');
  assert.deepEqual([gone.flows.length, gone.lines.length, gone.lines[0].f, gone.lines[1].f], [1, 3, { f2: 1 }, undefined]);
  assert.equal(setFlow(d, 'f2', { name: 'New' }).flows[1].name, 'New');
});

test('a flow follows its lines when a line or card goes, changes kind or is swapped', () => {
  const d = ask();
  assert.deepEqual(order(cut(d, 'a', 'b')), ['bc']);
  assert.deepEqual(order(dropCard(d, 'c')), ['ab']);
  assert.deepEqual(order(paint(d, 'a', 'b', '', '', 'k1')), ['bc', 'ab']);
  assert.deepEqual(order(join(d, 'a', 'b', '', '', 'k1')), ['bc', 'ab']);
  const s = swapCard(d, 'b', { id: 4, job: 'j', method: 'new' });
  assert.deepEqual(order(s), ['bc', 'ab']);
  assert.equal(s.lines[2].f, undefined);
});

test('a chosen flow shows only its lines, numbered, and nothing moves', () => {
  const d = ask(), all = linesHtml(d), one = linesHtml(d, { flow: 'f1' });
  assert.equal(all.split('<g class="pl-line').length - 1, 3); assert.equal(numbersHtml(d, ''), '', 'with everything shown there are no numbers');
  assert.equal(one.split('<g class="pl-line').length - 1, 2);
  assert.deepEqual([...numbersHtml(d, 'f1').matchAll(/<text[^>]*>(\d+)</g)].map((m) => m[1]), ['2', '1']);
  for (const p of [...one.matchAll(/class="hit" d="([^"]+)"/g)]) assert.ok(all.includes(p[1]), 'each runs where it ran');
  assert.deepEqual(routesOf(d).length, 3);
  const off = [...cardsHtml({ d, flow: 'f1' }).matchAll(/class="pl-card([^"]*)" data-cid="(\w+)"/g)].filter((m) => / off/.test(m[1])).map((m) => m[2]);
  assert.deepEqual(off, ['e']);
  assert.doesNotMatch(cardsHtml({ d, flow: 'f1', sel: 'e' }), / off/, 'the picked card is not faded');
});

test('while lines are picked the others are faint, and an empty flow fades nothing', () => {
  const d = ask(), html = linesHtml(d, { flow: 'f1', picking: true });
  assert.equal(html.split('<g class="pl-line').length - 1, 3); assert.equal(html.split(' faint').length - 1, 1);
  assert.match(html, /Click to add it to the flow/); assert.match(html, /Click to take it out of the flow/);
  const { d: e, id } = addFlow(d, 'Empty');
  assert.equal(shownBy(e, id), null);
  assert.equal(linesHtml(e, { flow: id }).split('<g class="pl-line').length - 1, 3);
  assert.match(flowTip({ d: e, flow: id, tool: 'select' }), /no lines yet/);
});

test('the flows are at the right to choose, and made there with the Flow tool', () => {
  assert.equal(flowsHtml({ d: base(), tool: 'select' }), '');
  const start = flowsHtml({ d: base(), tool: 'flow', flowEdit: { id: '', name: '' } });
  assert.match(start, /What flows<input/); assert.match(start, /Add flow/); assert.doesNotMatch(start, /Everything/);
  const P = { d: ask(), tool: 'select', flow: 'f1' }, html = flowsHtml(P);
  assert.match(html, /data-f="" aria-pressed="false"[^>]*><span>Everything/); assert.match(html, /data-f="f1" aria-pressed="true"[^>]*><span>You ask<\/span><i>2</);
  assert.doesNotMatch(html, /New flow|flowedit/);
  assert.match(flowsHtml({ ...P, tool: 'flow' }), /Change You ask.*New flow/s);
  assert.match(flowsHtml({ ...P, tool: 'flow', flowEdit: { ...P.d.flows[0], sure: true } }), /Its 2 lines stay in the design.*Remove anyway/s);
  assert.doesNotMatch(flowsHtml({ ...P, d: setFlow(P.d, 'f1', { name: '"><img>' }), tool: 'flow', flowEdit: { id: 'f1', name: '"><img>' } }), /<img/);
});
