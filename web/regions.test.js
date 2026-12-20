/* Regions in a design and the tool ribbon, with no page (t-f38685b4c8, t-2f7a990e43). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addRegion, boxOf, dropRegion, heldBy, LEAST, LOCK, moveRegion, outlines, regionOf, regionsHtml, ribbonHtml, setRegion, toolFor } from './regions.js';
import { H, ROW, W, addProtocol, fitTo, heightOf, place, spaceHint } from './planner.js';

const card = (id, x, y) => ({ id, x, y, job: 'Job', method: id, protocols: [] });
const region = (id, x, y, w, h) => ({ id, name: id, x, y, w, h });
/* a and b in the region r1, c beside it, and r2 inside r1 around b. */
const design = () => ({ id: 1, name: 'D', lines: [], cards: [card('a', 20, 20), card('b', 320, 20), card('c', 900, 20)], regions: [region('r1', 0, 0, 600, 200), region('r2', 300, 5, 280, 150)] });

test('a card is in the region its middle lies in, the innermost first', () => {
  const d = design(), [a, b, c] = d.cards;
  assert.deepEqual([regionOf(d, a).id, regionOf(d, b).id, regionOf(d, c)], ['r1', 'r2', null]);
  assert.equal(regionOf(d, { ...a, x: 600 - W / 2 - 1 }).id, 'r1', 'half out is still in');
  assert.equal(regionOf(d, { ...a, x: 600 - W / 2 + 1 }), null);
  assert.equal(regionOf({ cards: [] }, a), null, 'a design from before regions has none');
});

test('a region takes what lies in it along, and nothing else', () => {
  const d = design(), held = heldBy(d, 'r1');
  assert.deepEqual(held, { ends: [], cards: ['a', 'b'], regions: ['r2'] });
  assert.deepEqual(heldBy(d, 'r2'), { ends: [], cards: ['b'], regions: [] });
  const m = moveRegion(d, 'r1', held, 10.4, -5);
  assert.deepEqual(m.cards.map((x) => [x.x, x.y]), [[30, 15], [330, 15], [900, 20]]);
  assert.deepEqual(m.regions.map((r) => [r.x, r.y]), [[10, -5], [310, 0]]);
  assert.equal(d.cards[0].x, 20, 'the design it was taken from is left alone');
});

test('a region is drawn from any corner, named, and removed without its cards', () => {
  assert.deepEqual(boxOf(500, 400, 100, 50), { x: 100, y: 50, w: 400, h: 350 });
  assert.deepEqual(boxOf(0, 0, 5, 5), { x: 0, y: 0, ...LEAST });
  const r = addRegion({ cards: [], lines: [] }, boxOf(0, 0, 300, 200)), again = addRegion(r.d, boxOf(0, 0, 300, 200));
  assert.deepEqual([r.id, again.id, r.d.regions[0].name], ['r1', 'r2', 'New region']);
  assert.equal(setRegion(r.d, 'r1', { name: 'Sources' }).regions[0].name, 'Sources');
  const d = dropRegion(design(), 'r1');
  assert.deepEqual([d.regions.map((x) => x.id), d.cards.length], [['r2'], 3]);
});

test('a card that grows stretches the regions around it, and no other', () => {
  let d = { ...design(), regions: [region('r1', 0, 0, 600, 170), region('r2', 300, 5, 280, 120), region('far', 880, 0, 300, 150)] };
  for (let i = 0; i < 3; i++) d = addProtocol(d, 'b', 'MCP').d;
  const [r1, r2, far] = d.regions, bottom = 20 + H + 3 * ROW;
  assert.ok(r2.y + r2.h >= bottom + 10 && r1.y + r1.h >= r2.y + r2.h, 'and the one around that');
  assert.equal(far.h, 150);
  assert.equal(heightOf(d.cards[1]), H + 3 * ROW);
});

test('a new card lands outside the regions, and the view shows them whole', () => {
  const d = { ...design(), cards: [], regions: [region('r1', -10, -10, 700, 300)] }, p = place(d, null).d.cards[0];
  assert.equal(regionOf(d, p), null);
  const v = fitTo(d.cards, 800, 600, outlines(d));
  assert.ok(v.tx + -10 * v.z >= 0 && v.tx + 690 * v.z <= 800 && v.ty + (-10 - 30) * v.z >= 56, 'below the ribbon, with its name');
});

test('the larger region lies behind, and a name cannot put markup on the page', () => {
  const d = design(), html = regionsHtml({ d: { ...d, regions: d.regions.slice().reverse() }, region: 'r2' });
  assert.ok(html.indexOf('data-rid="r1"') < html.indexOf('data-rid="r2"'));
  assert.match(html, /Its cards stay/);
  assert.equal(html.match(/data-pl="unregion"/g).length, 1, 'only the picked one can be removed');
  const evil = '<img src=x onerror=alert(1)>', P = { d: { cards: [], regions: [{ ...region(evil, 0, 0, 200, 200) }] } };
  assert.doesNotMatch(regionsHtml(P), /<img/);
  assert.match(regionsHtml({ ...P, naming: evil }), /<input data-plr value="&lt;img/);
  assert.match(regionsHtml({ d, drag: { kind: 'region', box: boxOf(0, 0, 200, 200) } }), /pl-region draft/);
});

test('the ribbon shows the tool in use, and one letter takes another', () => {
  const html = ribbonHtml('region');
  assert.deepEqual([...html.matchAll(/data-tool="(\w+)" aria-pressed="(\w+)"/g)].map((m) => m[1] + ' ' + m[2]), ['select false', 'pan false', 'card false', 'connect false', 'region true', 'flow false', 'tunnel false']);
  assert.deepEqual(['v', 'h', 'c', 'l', 'R', 'f', 't', 'x', 'Enter'].map(toolFor), ['select', 'pan', 'card', 'connect', 'region', 'flow', 'tunnel', '', '']);
  const P = { d: design(), tool: 'region' };
  assert.match(spaceHint(P), /Drag over the cards/);
  assert.equal(spaceHint({ ...P, tool: 'select' }), '');
  assert.match(spaceHint({ ...P, tool: 'select', region: 'r1' }), /Drag its name/);
  assert.match(spaceHint({ d: { cards: [] }, tool: 'card' }), /Click where/, 'in an empty design the tool speaks first');
});

test('the lock is a switch beside the tools, and a locked region has no corner to resize it by', () => {
  assert.match(ribbonHtml('select'), /data-pl="lock" aria-pressed="false"[^>]*>.*Lock<\/button>$/s);
  assert.match(ribbonHtml('pan', true), /data-tool="pan" aria-pressed="true".*data-pl="lock" aria-pressed="true"[^>]*>.*Locked<\/button>$/s);
  assert.equal(toolFor(LOCK), '', 'no tool has its key');
  const P = { d: design(), region: 'r1' };
  assert.match(regionsHtml(P), /data-corner="r1".*Drag to resize/s);
  const held = regionsHtml({ ...P, locked: true });
  assert.doesNotMatch(held, /data-corner|Drag to move/);
  assert.match(held, /data-rid="r1".*data-pl="unregion"/s, 'it can still be picked, renamed and removed');
  assert.match(spaceHint({ ...P, tool: 'select', locked: true }), /Press K/);
});
