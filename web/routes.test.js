/* How lines run: at right angles, round cards, and apart. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { longest, pathOfPoints, routes } from './routes.js';

const box = (id, x, y, h = 92) => ({ id, x, y, w: 224, h, face: 92 });
const wire = (a, b, out = null, into = null) => ({ a, b, out, into });
const square = (p) => p.every((q, i) => !i || q[0] === p[i - 1][0] || q[1] === p[i - 1][1]);
const over = (p, b) => p.some((q, i) => i && Math.max(q[0], p[i - 1][0]) > b.x && Math.min(q[0], p[i - 1][0]) < b.x + b.w && Math.max(q[1], p[i - 1][1]) > b.y && Math.min(q[1], p[i - 1][1]) < b.y + b.h);

test('cards side by side are joined straight, and nearly in line too', () => {
  const [a] = routes([box('a', 0, 0), box('b', 400, 0)], [wire('a', 'b')]);
  assert.deepEqual(a, { points: [[224, 46], [400, 46]], dot: true });
  assert.equal(routes([box('a', 0, 0), box('b', 400, 22)], [wire('a', 'b')])[0].points.length, 2);
  assert.ok(routes([box('a', 0, 0), box('b', 400, 60)], [wire('a', 'b')])[0].points.length > 2);
});

test('a card under another is joined bottom to top', () => {
  assert.deepEqual(routes([box('a', 0, 0), box('b', 0, 300)], [wire('a', 'b')])[0].points, [[112, 92], [112, 300]]);
  assert.deepEqual(routes([box('a', 0, 300), box('b', 0, 0)], [wire('a', 'b')])[0].points, [[112, 300], [112, 92]]);
});

test('a line goes round a card in its way, at right angles', () => {
  const between = box('m', 400, -20, 140), [r] = routes([box('a', 0, 0), between, box('b', 800, 0)], [wire('a', 'b')]);
  assert.ok(square(r.points) && !over(r.points, between), JSON.stringify(r.points));
});

test('lines that share a side or a gap keep apart', () => {
  const boxes = [box('a', 0, 0), box('b', 0, 200), box('c', 500, 0), box('e', 500, 200)];
  const all = routes(boxes, [wire('a', 'c'), wire('a', 'e'), wire('b', 'c'), wire('b', 'e'), wire('c', 'a')]);
  const ends = all.flatMap((r) => [r.points[0], r.points.at(-1)]).map(String);
  assert.equal(new Set(ends).size, ends.length, 'no two meet a card at one place');
  const parts = all.flatMap((r, i) => r.points.slice(1).map((q, j) => ({ i, p: r.points[j], q })));
  for (const x of parts) for (const y of parts) {
    if (x.i >= y.i) continue;
    for (const [k, o] of [[0, 1], [1, 0]]) {
      if (x.p[k] !== x.q[k] || y.p[k] !== y.q[k] || x.p[k] !== y.p[k]) continue;
      assert.ok(Math.min(Math.max(x.p[o], x.q[o]), Math.max(y.p[o], y.q[o])) - Math.max(Math.min(x.p[o], x.q[o]), Math.min(y.p[o], y.q[o])) <= 2, `${x.i} runs on ${y.i}`);
    }
  }
});

test('two lines through one narrow gap are moved apart, though neither had room alone', () => {
  const boxes = [box('top', 0, 0), box('low', 0, 121), box('x', 900, 400), box('y', 900, -400)];
  const [p, q] = routes(boxes, [wire('x', 'top'), wire('y', 'low')]).map((r) => r.points);
  for (const b of boxes.slice(0, 2)) for (const w of [p, q]) assert.ok(square(w) && !over(w, b), JSON.stringify(w));
  const flat = (w) => w.slice(1).map((c, i) => [w[i], c]).filter(([a, c]) => a[1] === c[1]);
  for (const [a, b] of flat(p)) for (const [c, d] of flat(q)) {
    const both = Math.min(Math.max(a[0], b[0]), Math.max(c[0], d[0])) - Math.max(Math.min(a[0], b[0]), Math.min(c[0], d[0]));
    assert.ok(both <= 2 || Math.abs(a[1] - c[1]) >= 7, `${a[1]} and ${c[1]}`);
  }
});

test('a line at a protocol leaves by its row and ends at the left of another', () => {
  const [r] = routes([box('a', 600, 0, 122), box('b', 0, 0, 122)], [wire('a', 'b', 107, 107)]);
  assert.deepEqual([r.points[0], r.points.at(-1)], [[824, 107], [0, 107]]);
  assert.ok(square(r.points) && !over(r.points, box('b', 1, 1, 120)));
});

test('a kept line stays as it was, and others keep off it', () => {
  const boxes = [box('a', 0, 0), box('b', 400, 0), box('c', 400, 300)], was = { points: [[224, 46], [400, 46]], dot: true };
  const all = routes(boxes, [wire('a', 'b'), wire('a', 'c')], [was]);
  assert.equal(all[0], was);
  assert.ok(square(all[1].points));
});

test('cards on top of each other still get a line, and none at all gives none', () => {
  assert.equal(routes([box('a', 0, 0), box('b', 10, 10)], [wire('a', 'b')]).length, 1);
  assert.deepEqual(routes([box('a', 0, 0)], []), []);
});

test('a path has round corners, stops short for its arrow, and has a middle', () => {
  assert.equal(pathOfPoints([[0, 0], [100, 0]], 7), 'M0 0L93 0');
  assert.equal(pathOfPoints([[0, 0], [50, 0], [50, 80]]), 'M0 0L43 0Q50 0 50 7L50 79');
  assert.deepEqual(longest([[0, 0], [50, 0], [50, 80]]), { x: 50, y: 40, long: 80, flat: false });
});
