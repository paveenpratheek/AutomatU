/* Kinds of line: made, chosen, changed, removed, and what the legend shows. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addKind, COLORS, draftKind, dropKind, kindItems, legendHtml, setKind, usedBy } from './kinds.js';
import { join, linesHtml, menuHtml, paint, swapCard, windowHtml } from './planner.js';

const card = (id, x, over = {}) => ({ id, x, y: 0, job: 'j', method: id, tools: '', takes: [], gives: [], boxes: [], protocols: [], ...over });
const base = () => ({ id: 1, name: 'D', cards: [card('a', 0), card('b', 400), card('c', 800)], lines: [{ a: 'a', b: 'b' }] });
const made = () => addKind(base(), { name: ' Plan words ', color: 'green', dash: 'dash' });

test('a kind is made with a name, a colour and a dash, and the next starts unlike it', () => {
  const { d, id } = made();
  assert.deepEqual(d.kinds, [{ id: 'k1', name: 'Plan words', color: 'green', dash: 'dash' }]);
  assert.equal(id, 'k1');
  const next = draftKind(d);
  assert.ok(next.color !== 'green' && next.dash !== 'solid' && COLORS[next.color]);
  assert.equal(addKind(dropKind(addKind(d, next).d, 'k1'), next).id, 'k1', 'an id no other has');
});

test('cards are joined in a kind, and joined again a line takes the new one', () => {
  const { d } = made(), x = join(d, 'b', 'c', '', '', 'k1');
  assert.deepEqual(x.lines[1], { a: 'b', b: 'c', k: 'k1' });
  assert.deepEqual(join(x, 'a', 'b', '', '', 'k1').lines[0], { a: 'a', b: 'b', k: 'k1' });
  assert.equal(join(x, 'a', 'b', '', '', 'k1').lines.length, 2, 'still one line');
  assert.deepEqual(join(x, 'b', 'c', '', '', '').lines[1], { a: 'b', b: 'c' }, 'or becomes plain');
  assert.equal(join(x, 'b', 'c'), x, 'joined with nothing in hand, it stays');
  assert.deepEqual(paint(x, 'b', 'c', '', '', '').lines[1], { a: 'b', b: 'c' });
  assert.equal(swapCard(x, 'b', { id: 4, job: 'j', method: 'new' }).lines[1].k, 'k1', 'a swapped card keeps what its lines mean');
});

test('a removed kind leaves its lines, plain', () => {
  const { d } = made(), x = join(d, 'b', 'c', '', '', 'k1');
  assert.equal(usedBy(x, 'k1'), 1);
  assert.deepEqual(dropKind(x, 'k1').lines, [{ a: 'a', b: 'b' }, { a: 'b', b: 'c' }]);
});

test('a line is drawn in its kind, and one whose ends do not match keeps it with a mark', () => {
  let { d } = made();
  d = join(d, 'a', 'b', '', '', 'k1');
  assert.match(linesHtml(d), /pl-line kind" style="--c:#17795E;--d:calc\(8px \* var\(--s, 1\)\) [^"]*"><path [^>]*url\(#pl-arr-green\)/);
  assert.match(linesHtml(d), /<title>Plan words: a to b\. Right-click to change or erase it\./);
  assert.doesNotMatch(linesHtml(d), /class="mark"/);
  const off = { ...d, cards: [card('a', 0, { gives: ['rows'] }), card('b', 400, { takes: ['text'] }), card('c', 800)] };
  assert.match(linesHtml(off), /pl-line bad kind" style="--c:#17795E.*url\(#pl-arr-green\).*class="mark"/);
  assert.match(linesHtml(off, { drag: { a: off.cards[0], p: '', x: 300, y: 200 }, kind: 'k1' }), /pl-drag" style="--c:#17795E;--d:calc/);
});

test('the bar opens with Connect, and stays as the legend once there is a kind', () => {
  const P = { d: base(), tool: 'select' };
  assert.equal(legendHtml(P), '');
  const empty = legendHtml({ ...P, tool: 'connect', kindEdit: draftKind(P.d) });
  assert.match(empty, /Plain line/); assert.match(empty, /What it means<input/); assert.match(empty, /Add line/);
  assert.equal(empty.split('data-color=').length - 1, 8); assert.equal(empty.split('data-dash=').length - 1, 4);
  const { d } = made(), legend = legendHtml({ d, tool: 'select' });
  assert.match(legend, /data-pl="kind" data-k="k1" aria-pressed="false"/);
  assert.doesNotMatch(legend, /Plain line|New line|Change/, 'only what there is');
  const on = legendHtml({ d, tool: 'connect', kind: 'k1' });
  assert.match(on, /data-k="k1" aria-pressed="true"/); assert.match(on, /New line/); assert.match(on, /Change Plan words/);
  const E = { ...d.kinds[0], sure: true };
  assert.match(legendHtml({ d: join(d, 'a', 'b', '', '', 'k1'), tool: 'connect', kind: 'k1', kindEdit: E }), /1 line will become plain.*Remove anyway/s);
});

test("a line's menu offers the kinds under Erase, and a card's window says what its lines mean", () => {
  const { d } = made(), x = join(d, 'a', 'b', '', '', 'k1'), menu = { kind: 'line', a: 'a', b: 'b', p: '', q: '' };
  const html = menuHtml({ d: x, menu });
  assert.match(html, /Erase<\/button><hr>.*data-pl="paint" data-k="" aria-checked="false".*data-k="k1" aria-checked="true"/);
  assert.doesNotMatch(menuHtml({ d: base(), menu }), /<hr>/, 'with no kinds, only Erase');
  assert.equal(kindItems(x, undefined), '');
  assert.match(windowHtml({ d: x, sel: 'a', ribbon: 'info', cards: [] }), /pl-means">.*Plan words/);
});

test('a name cannot put markup on the page', () => {
  const evil = '"><img src=x>', d = setKind(made().d, 'k1', { name: evil });
  for (const html of [legendHtml({ d, tool: 'connect', kindEdit: { ...d.kinds[0] } }), linesHtml(join(d, 'a', 'b', '', '', 'k1')), menuHtml({ d, menu: { kind: 'line', a: 'a', b: 'b', p: '', q: '' } })]) assert.doesNotMatch(html, /<img/);
});
