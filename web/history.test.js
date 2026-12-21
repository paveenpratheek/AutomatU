/* Undo and redo of a design. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { go, history, keyOf, recite, remember } from './history.js';
import { dropCard, join, setCard } from './planner.js';

const card = (id, x, over = {}) => ({ id, card: null, x, y: 0, job: 'j', method: id, tools: '', takes: [], gives: [], boxes: [], cited: {}, protocols: [], ...over });
const base = () => ({ id: 1, rev: 5, name: 'D', cards: [card('a', 0, { boxes: ['h:C/t/1'], cited: { 'h:C/t/1': 'haiku' } }), card('b', 400)], lines: [{ a: 'a', b: 'b', k: 'k1', f: { f1: 1 } }], regions: [], kinds: [{ id: 'k1' }], flows: [{ id: 'f1' }], groups: [], tunnels: [] });
const change = (h, d, tag, at) => { remember(h, d, tag, at); return d; };

test('a removed card comes back with its lines, flow and plan boxes, and goes again', () => {
  const d = base(), h = history(d), less = change(h, dropCard(d, 'a'));
  const u = go(h, less);
  assert.deepEqual(u.d, d);
  assert.deepEqual(u.gone, ['a'], 'the store is told it was gone');
  const r = go(h, u.d, true);
  assert.deepEqual([r.d.cards.length, r.d.lines.length, r.gone], [1, 0, []]);
  assert.equal(go(h, r.d, true), null);
  assert.deepEqual(go(h, r.d).d, d);
});

test('steps go back one by one, and a new change ends what could be redone', () => {
  let d = base(); const h = history(d);
  d = change(h, setCard(d, 'b', { x: 10 })); d = change(h, setCard(d, 'b', { x: 20 }));
  d = go(h, d).d; assert.equal(d.cards[1].x, 10);
  d = change(h, setCard(d, 'b', { x: 99 }));
  assert.equal(go(h, d, true), null);
  d = go(h, d).d; assert.equal(d.cards[1].x, 10);
  d = go(h, d).d; assert.equal(d.cards[1].x, 400);
  assert.equal(go(h, d), null);
  assert.equal(d.rev, 5, "the store's own revision is not taken back");
});

test('a card dragged in place, and a word typed, are one step each', () => {
  const d = base(), h = history(d);
  d.cards[1].x = 700; remember(h, d);
  assert.equal(go(h, d).d.cards[1].x, 400);
  let t = base(); const k = history(t);
  for (const [i, w] of ['N', 'Ne', 'New'].entries()) t = change(k, setCard(t, 'b', { method: w }), 'b method', 1000 + i * 200);
  t = change(k, setCard(t, 'b', { job: 'x' }), 'b job', 1700);
  t = change(k, setCard(t, 'b', { job: 'xy' }), 'b job', 9000);
  assert.equal(k.past.length, 3, 'the name, the job, and the job again much later');
  remember(k, t); assert.equal(k.past.length, 3, 'nothing changed is no step');
});

test('undo leaves what agents cited meanwhile', () => {
  const d = base(), h = history(d), moved = change(h, setCard(d, 'b', { x: 5 }));
  moved.cards[1].boxes = ['h:C/t/2']; moved.cards[1].cited = { 'h:C/t/2': 'haiku' }; recite(h, moved);
  const u = go(h, moved).d;
  assert.deepEqual([u.cards[1].x, u.cards[1].boxes, u.cards[1].cited], [400, ['h:C/t/2'], { 'h:C/t/2': 'haiku' }]);
  const gone = change(h, dropCard(u, 'b'));
  assert.deepEqual(go(h, gone).d.cards[1].boxes, ['h:C/t/2'], 'and a card back has those it had last');
});

test('only so many steps are kept, and the keys are the usual ones', () => {
  let d = base(); const h = history(d);
  for (let i = 1; i <= 130; i++) d = change(h, setCard(d, 'b', { x: i }));
  assert.equal(h.past.length, 100);
  const key = (k, over) => keyOf({ key: k, ctrlKey: true, ...over });
  assert.deepEqual([key('z'), key('y'), key('Z', { shiftKey: true }), key('z', { ctrlKey: false }), key('z', { altKey: true }), key('a'), key('z', { ctrlKey: false, metaKey: true })], ['undo', 'redo', 'redo', '', '', '', 'undo']);
  assert.equal(join(d, 'b', 'a').lines.length, 2);
});
