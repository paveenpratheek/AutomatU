import { test } from 'node:test';
import assert from 'node:assert/strict';
import { boardHtml, polyWire, wireBoard, wireRouter } from './board.js';
import { model } from './hexmain.js';

const m = model([{ name: 'Plan', agent: true, repos: [{ repo: 'E:/x/A', name: 'A', totem: 'Build' }], totems: [
  { name: 'Build', owner: 'agent', text: 'About the plan', items: [], links: [], subs: [{ name: 'Later', text: '', items: [], boxes: [{ name: 'Agents', items: [], boxes: [] }] }],
    boxes: [{ name: '1. Read', items: [{ type: 'note', label: 'Note', name: 'Files', text: 'read the files' }], boxes: [{ name: 'Inner', items: [], boxes: [] }] }] },
] }]);
const pal = () => ({ ring: '#000', soft: '#fff', ink: '#111', swatch: '#222', fill: '#eee' });

test('a totem is a frame with its boxes, its notes and its sub-totems', () => {
  const cid = m.reg.root.children[0];
  const { html, totems } = boardHtml(m, cid, pal, () => false, '');
  assert.deepEqual(totems.map((t) => t.name), ['Build']);
  for (const s of ['Build', 'About the plan', '1. Read', 'Files', 'read the files', 'Inner', 'Later', 'Sub-totem', 'the plan of A']) assert.ok(html.includes(s), s);
  assert.equal((html.match(/data-bid=/g) || []).length, 3, 'every box, inside boxes too, can be a wire end');
});

test('a box holding a keyword is ringed and says so', () => {
  const cid = m.reg.root.children[0];
  const { html } = boardHtml(m, cid, pal, (it) => it.text.includes('files'), 'files');
  assert.ok(html.includes('files · 1'));
});

test('an image on the canvas is shown at its own proportions and opens large', () => {
  const mi = model([{ name: 'Plan', agent: true, repos: [], totems: [
    { name: 'Build', owner: 'agent', text: '', items: [], links: [], subs: [],
      boxes: [{ name: 'Shapes', items: [{ type: 'file', label: 'Image', name: 'flow', text: '', image: true, id: 'f1', src: '/api/canvas-image?canvas=Plan&id=f1', ratio: '480 / 720' }], boxes: [] }] },
  ] }]);
  const { html } = boardHtml(mi, mi.reg.root.children[0], pal, () => false, '');
  assert.ok(html.includes('<img class="bimg" src="/api/canvas-image?canvas=Plan&amp;id=f1"'));
  assert.ok(html.includes('aspect-ratio:480 / 720'));
  assert.ok(html.includes('data-pic='));
});

test('a wire leaves from a dot and arrives with an arrow, its corners rounded', () => {
  const w = polyWire([[0, 0], [100, 0], [100, 80]], '#B0447A');
  assert.ok(w.d.startsWith('M ') && w.d.includes(' Q '));
  assert.equal(w.arrow.split(' ').length, 3);
  assert.equal(w.color, '#B0447A');
});

/* Box 50: the links' ways, found near their ends, remembered, and drawn a few at a time. */
const A = { l: 100, t: 200, w: 120, h: 80 }, B = { l: 700, t: 200, w: 120, h: 80 }, wall = { l: 400, t: 100, w: 60, h: 400 };
const onEdge = (p, r) => (Math.abs(p[0] - r.l) < 0.01 || Math.abs(p[0] - r.l - r.w) < 0.01 || Math.abs(p[1] - r.t) < 0.01 || Math.abs(p[1] - r.t - r.h) < 0.01);
const crosses = (pts, r) => pts.slice(0, -1).some((p, i) => {
  const q = pts[i + 1], lo = (a, b) => Math.min(a, b), hi = (a, b) => Math.max(a, b);
  return lo(p[0], q[0]) < r.l + r.w && hi(p[0], q[0]) > r.l && lo(p[1], q[1]) < r.t + r.h && hi(p[1], q[1]) > r.t;
});

test('a link goes round a box in its way, from the edge of one end to the edge of the other', () => {
  const pts = wireRouter({ l: 0, t: 0, w: 1200, h: 600 }, [A, B, wall]).route(A, B);
  assert.ok(pts && pts.length >= 4, 'it turns to get round');
  assert.ok(onEdge(pts[0], A) && onEdge(pts[pts.length - 1], B));
  assert.ok(!crosses(pts, wall), 'it crosses no box');
});

test('a wall longer than the windows near the ends is gone round over the whole board', () => {
  const all = { l: 0, t: 0, w: 1200, h: 3000 }, a = { ...A, t: 1200 }, b = { ...B, t: 1200 }, tall = { l: 400, t: -100, w: 60, h: 2700 };
  const pts = wireRouter(all, [a, b, tall]).route(a, b);
  assert.ok(pts, 'a way is found');
  assert.ok(Math.max(...pts.map((p) => p[1])) > 2600, 'under the wall, 1400 px from the ends');
  assert.ok(!crosses(pts, tall));
});

test('a way found before is used again only while its boxes stand where they stood and nothing has come onto it', () => {
  const all = { l: 0, t: 0, w: 1200, h: 600 };
  const pts = wireRouter(all, [A, B, wall]).route(A, B), was = { a: A, b: B, pts };
  assert.deepEqual(wireRouter(all, [A, B, wall]).reuse(was, A, B), pts);
  const mid = pts[Math.floor(pts.length / 2)], onIt = { l: mid[0] - 10, t: mid[1] - 10, w: 20, h: 20 };
  assert.equal(wireRouter(all, [A, B, wall, onIt]).reuse(was, A, B), null, 'a box now on it');
  assert.equal(wireRouter(all, [A, B, wall]).reuse(was, { ...A, l: A.l + 30 }, B), null, 'an end moved');
  assert.equal(wireRouter(all, [A, B, wall]).reuse(undefined, A, B), null);
});

test('the links come a few at a time, and the remembered ones at once on the next draw', async () => {
  const C2 = { l: 700, t: 450, w: 120, h: 80 };
  const board = { all: { l: 0, t: 0, w: 1200, h: 600 }, obs: [A, B, C2, wall], boxes: new Map([['a', A], ['b', B], ['c', C2]]) };
  const pairs = [{ a: 'a', b: 'b', key: 'ab', color: '#B0447A' }, { a: 'a', b: 'c', key: 'ac', color: '#2F5BD3' }, { a: 'a', b: 'gone', key: 'ax', color: '#000' }];
  const calls = [], keep = {};
  const done = await wireBoard(board, pairs, { keep, slice: 0, onWires: (w, n, total) => calls.push([w.length, n, total]) });
  assert.equal(done, 2, 'a link to a box not on the board is left out');
  assert.deepEqual(calls, [[1, 1, 2], [1, 2, 2]], 'one batch per pause');
  assert.deepEqual(Object.keys(keep).sort(), ['ab', 'ac']);
  const again = [], keep2 = {};
  await wireBoard(board, pairs, { memo: JSON.parse(JSON.stringify(keep)), keep: keep2, onWires: (w, n, total) => again.push([w.length, n, total]) });
  assert.deepEqual(again, [[2, 2, 2]], 'both remembered, drawn together at once');
  assert.deepEqual(keep2, keep);
  const stopped = [];
  assert.equal(await wireBoard(board, pairs, { live: () => false, onWires: (w) => stopped.push(w) }), 0);
  assert.deepEqual(stopped, [], 'a board no longer shown stops');
});
