/* Tunnels: two places of a design, joined by lines that go through. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addTunnel, dropTunnel, endsOf, enter, joinFar, moveEnd, placeAt, places, sendThrough, setTunnel, takeOut, unitOf } from './tunnels.js';
import { cardsHtml, cut, dropCard, heightOf, linesHtml, menuHtml, numbersHtml, paint, routesOf, same, swapCard, windowHtml } from './planner.js';
import { heldBy, moveRegion } from './regions.js';

const card = (id, x, y = 0, over = {}) => ({ id, x, y, job: 'j', method: id, tools: '', takes: [], gives: [], boxes: [], protocols: [], ...over });
const base = () => ({ id: 1, name: 'D', cards: [card('agent', 0), card('gitx', 400), card('record', 5400), card('search', 5400, 300)], regions: [], flows: [], kinds: [{ id: 'k1', name: 'GitX', color: 'violet', dash: 'solid' }], lines: [{ a: 'agent', b: 'gitx', k: 'k1', f: { f1: 1 } }] });
const dug = () => addTunnel(base(), { x: 800, y: 60 }, { x: 5000, y: 60 }).d;
const L = (d, l) => (x) => same(x, l.a, l.b, l.p, l.q, unitOf(l));

test('a line into one end is loose at the other, and is joined there to a card', () => {
  const r = enter(dug(), 'agent', '', 't1', 0, { k: 'k1' });
  assert.deepEqual(r.l, { a: 'agent', b: '', t: 't1', e: 0, k: 'k1', n: 1 });
  const two = enter(r.d, 'agent', '', 't1', 0);
  assert.equal(two.l.n, 2, 'a second one out of the same card is another');
  const d = joinFar(two.d, L(two.d, r.l), 'record');
  assert.deepEqual(d.lines[1], { a: 'agent', b: 'record', t: 't1', e: 0, k: 'k1' });
  assert.equal(joinFar(d, L(d, two.l), 'agent'), d, 'never back to its own card');
  assert.equal(joinFar(d, L(d, two.l), 'record').lines.length, 2, 'joined where one already goes, it is that one');
  assert.deepEqual(joinFar(d, L(d, d.lines[1]), 'search').lines[1].b, 'search', 'and one joined can be taken to another card');
});

test('a line drawn before goes through, and out again', () => {
  const d = dug(), is = L(d, d.lines[0]), far = { ...d, lines: [{ a: 'record', b: 'agent', k: 'k1' }] };
  const loose = sendThrough(d, is, 't1');
  assert.deepEqual(loose.lines[0], { a: 'agent', k: 'k1', f: { f1: 1 }, b: '', t: 't1', e: 0, n: 1 }, 'its card is on this side, so it is loose on the other');
  assert.deepEqual(sendThrough(far, L(far, far.lines[0]), 't1').lines[0], { a: 'record', b: 'agent', k: 'k1', t: 't1', e: 1 }, 'joined across, it stays joined');
  assert.equal(takeOut(loose, L(loose, loose.lines[0])).lines.length, 0);
  const joined = joinFar(loose, L(loose, loose.lines[0]), 'record');
  assert.deepEqual(takeOut(joined, L(joined, joined.lines[0])).lines[0], { a: 'agent', b: 'record', k: 'k1', f: { f1: 1 } });
  const both = enter(joined, 'agent', '', 't1', 0).d, gone = dropTunnel(both, 't1');
  assert.deepEqual([gone.tunnels.length, gone.lines], [0, [{ a: 'agent', b: 'record', k: 'k1', f: { f1: 1 } }]], 'a removed tunnel leaves its joined lines');
});

test('both ends have a row for each line, and the line meets its row', () => {
  let d = enter(dug(), 'agent', '', 't1', 0, { k: 'k1' }).d;
  d = joinFar(enter(d, 'gitx', '', 't1', 0).d, (l) => l.a === 'gitx', 'search');
  const [a, b] = endsOf(d), ways = routesOf(d);
  assert.deepEqual([a.id, b.id, a.h === b.h, a.x], ['t1:0', 't1:1', true, 708]);
  assert.equal(ways[1].points.at(-1)[0], a.x); assert.ok(!ways[1].far, 'a loose one has no way yet on the other side');
  assert.equal(ways[2].points.at(-1)[1] - a.y, ways[2].far.points[0][1] - b.y, 'the same row on both sides');
  assert.equal(ways[2].far.points.at(-1)[0], 5400);
  const html = cardsHtml({ d, tunnel: 't1' });
  assert.equal(html.split('class="pl-end').length - 1, 2);
  assert.match(html, /data-end="1".*from agent.*<b aria-hidden.*from gitx/s); assert.match(html, /loose at the other side/); assert.match(html, /to search/);
  assert.match(linesHtml(d), /agent to nothing yet through the tunnel New tunnel/);
  assert.match(linesHtml(d, { menu: { kind: 'line', a: 'agent', b: '', p: '', q: '', u: 't1:1' } }), /pl-line kind on/);
  assert.doesNotMatch(cardsHtml({ d: setTunnel(d, 't1', { name: '"><img>' }) }), /<img/);
});

test('lines through a tunnel are erased, painted, swapped and numbered as others are', () => {
  const r = enter(dug(), 'agent', '', 't1', 0), d = joinFar({ ...r.d, flows: [{ id: 'f1', name: 'F' }] }, L(r.d, r.l), 'gitx');
  assert.equal(d.lines.length, 2, 'beside the one drawn straight');
  assert.equal(cut(d, 'agent', 'gitx', '', '', 't1').lines.length, 1); assert.ok(!cut(d, 'agent', 'gitx', '', '', 't1').lines[0].t);
  assert.equal(paint(d, 'agent', 'gitx', '', '', 'k1', 't1').lines[1].k, 'k1');
  assert.equal(swapCard(d, 'gitx', { id: 3, job: 'j', method: 'new' }).lines[1].t, 't1');
  assert.equal(dropCard(d, 'gitx').lines.length, 0);
  const f = { ...d, lines: [{ ...d.lines[1], f: { f1: 1 } }] };
  assert.equal(numbersHtml(f, 'f1').split('class="step').length - 1, 2, 'its number is on both sides');
  assert.match(cardsHtml({ d: f, flow: 'f1' }), /class="pl-end"/);
  assert.match(menuHtml({ d, menu: { kind: 'line', a: 'agent', b: 'gitx', p: '', q: '', u: '' } }), /data-pl="through" data-id="t1">Through New tunnel/);
  assert.match(menuHtml({ d, menu: { kind: 'line', a: 'agent', b: 'gitx', p: '', q: '', u: 't1' } }), /data-pl="outof"/);
  assert.match(menuHtml({ d, menu: { kind: 'tunnel', id: 't1', end: 0 } }), /data-pl="travel" data-id="t1" data-end="1".*Rename.*Remove/s);
  assert.match(windowHtml({ d: r.d, sel: 'agent', ribbon: 'info', cards: [] }), /loose in a tunnel/);
});

test('each side is a place, and an end goes with the region it is in', () => {
  const d = dug(), all = places(d, heightOf, []);
  assert.equal(all.length, 2);
  assert.deepEqual(placeAt(all, { x: 5100, y: 100 }).filter((x) => x.card).map((x) => x.card.id), ['record', 'search']);
  assert.deepEqual(placeAt(all, null).filter((x) => x.card).length, 2);
  const far = { ...d, cards: d.cards.map((c) => (c.id === 'record' ? { ...c, x: 9000 } : c)) };
  assert.equal(places(far, heightOf, []).length, 3);
  assert.equal(places({ ...far, lines: [{ a: 'agent', b: 'record', t: 't1', e: 0 }] }, heightOf, []).length, 2, 'a card joined to an end is in its place, however far');
  const r = { ...d, regions: [{ id: 'r1', name: 'GitX', x: 4800, y: -100, w: 900, h: 700 }] }, held = heldBy(r, 'r1');
  assert.deepEqual([held.ends, held.cards], [['t1:1'], ['record', 'search']]);
  const m = moveRegion(r, 'r1', held, 100, 10);
  assert.deepEqual([m.tunnels[0].ends[0], m.tunnels[0].ends[1].x - r.tunnels[0].ends[1].x], [r.tunnels[0].ends[0], 100]);
  assert.deepEqual(moveEnd(d, 't1', 0, 5.4, 6).tunnels[0].ends[0], { x: 5, y: 6 });
});
