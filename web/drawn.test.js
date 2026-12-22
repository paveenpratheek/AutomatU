/* An agent's drawing on the page: whose each card is, and two drawings put together. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { byHtml, inksOf, merge, newsOf, sameDesign } from './drawn.js';
import { go, history, rebase, remember } from './history.js';
import { cardsHtml, dropCard, duplicate, join, setCard, sideHtml, windowHtml } from './planner.js';

const card = (id, x, over = {}) => ({ id, card: null, x, y: 0, job: 'j', method: id, tools: '', takes: [], gives: [], boxes: [], cited: {}, protocols: [], by: 'Antigravity', edited: '', held: false, ...over });
const base = () => ({ id: 1, rev: 5, agents: true, name: 'D', cards: [card('a1', 0), card('a2', 400), card('a3', 800)], lines: [{ a: 'a1', b: 'a2', k: 'ak1', by: 'Antigravity' }, { a: 'a2', b: 'a3', by: 'Antigravity' }],
  regions: [], kinds: [{ id: 'ak1', name: 'rows', color: 'green', dash: 'solid', by: 'Antigravity' }], flows: [], groups: [], tunnels: [] });
const design = (cards, lines, over) => ({ ...base(), kinds: [], cards, lines, ...over });
const drew = (d, over) => ({ ...structuredClone(d), rev: d.rev + 1, ...over });
const at = (d, id) => d.cards.find((c) => c.id === id);
const ids = (d) => d.cards.map((c) => c.id).join();

test('what the user did not touch is the agent\'s, in full', () => {
  const b = base(), theirs = drew(b, { cards: [card('a1', 50), card('a2', 500, { tools: 'SQL', edited: 'Claude' }), card('a4', 900)], lines: [{ a: 'a1', b: 'a4', by: 'Claude' }], kinds: [] });
  const r = merge(b, structuredClone(b), theirs);
  assert.ok(sameDesign(r.d, theirs)); assert.deepEqual(r.d, theirs); assert.deepEqual(r.kept, []);
});

test('a card moved by the user keeps its place and takes the agent\'s words, and the other way round', () => {
  const b = base(), mine = setCard(setCard(b, 'a1', { x: 7, y: 9 }), 'a2', { method: 'Mine' }), theirs = drew(b, { cards: [card('a1', 60, { tools: 'SQL', edited: 'Claude' }), card('a2', 460), card('a3', 860)] });
  const { d } = merge(b, mine, theirs);
  assert.deepEqual([at(d, 'a1').x, at(d, 'a1').y, at(d, 'a1').tools, at(d, 'a1').edited], [7, 9, 'SQL', 'Claude']);
  assert.deepEqual([at(d, 'a2').method, at(d, 'a2').x, at(d, 'a3').x], ['Mine', 460, 860]);
  assert.ok(!sameDesign(d, theirs), 'so it is saved again');
  const one = merge(b, setCard(b, 'a1', { y: 9 }), drew(b, { cards: [card('a1', 60), card('a2', 400), card('a3', 800)] })).d;
  assert.deepEqual([at(one, 'a1').x, at(one, 'a1').y], [0, 9], 'a place is both its numbers');
});

test('what each added stays, and what each removed is gone', () => {
  const b = base();
  let mine = { ...b, cards: b.cards.concat(card('c1', 0, { by: '' })), lines: b.lines };
  mine = join(dropCard(mine, 'a3'), 'c1', 'a1');
  const theirs = drew(b, { cards: b.cards.filter((c) => c.id !== 'a1').concat(card('a4', 900)), lines: [b.lines[1], { a: 'a3', b: 'a4', by: 'Claude' }] });
  const r = merge(b, mine, theirs);
  assert.equal(ids(r.d), 'a2,a4,c1');
  assert.deepEqual(r.d.lines, [], 'no line is left without its cards');
});

test('a card the user changed stays though an agent removed it, and is told of', () => {
  const b = base(), theirs = drew(b, { cards: b.cards.slice(1), lines: [b.lines[1]] });
  assert.equal(ids(merge(b, b, theirs).d), 'a2,a3');
  const r = merge(b, setCard(b, 'a1', { tools: 'mine' }), theirs);
  assert.deepEqual([ids(r.d), r.kept], ['a2,a3,a1', ['a1']]);
});

test('a line the user gave a meaning keeps it, with the meaning, and one of a meaning the user removed is plain', () => {
  const b = base(), mine = { ...b, lines: [b.lines[0], { ...b.lines[1], k: 'ak1' }] }, theirs = drew(b, { lines: [{ a: 'a1', b: 'a2', by: 'Antigravity' }, b.lines[1]], kinds: [] });
  const { d } = merge(b, mine, theirs);
  assert.deepEqual([d.lines.map((l) => l.k), d.kinds.map((k) => k.name)], [[undefined, 'ak1'], ['rows']]);
  const less = { ...b, kinds: [], lines: b.lines.map(({ k, ...l }) => l) };
  assert.deepEqual(merge(b, less, drew(b, { lines: [...b.lines, { a: 'a1', b: 'a3', k: 'ak1', by: 'Claude' }] })).d.lines.map((l) => l.k), [undefined, undefined, undefined]);
});

test('regions, flows and their order are the user\'s', () => {
  const b = { ...base(), flows: [{ id: 'f1', name: 'One' }, { id: 'f2', name: 'Two' }] }, mine = { ...b, name: 'New', flows: [b.flows[1], b.flows[0]], regions: [{ id: 'r1', name: 'App', x: 0, y: 0, w: 9, h: 9 }] };
  const theirs = drew(b, { cards: b.cards.concat(card('a4', 900)) }), { d } = merge(b, mine, theirs);
  assert.deepEqual([d.name, d.flows.map((f) => f.id), d.regions.length, d.cards.length, d.rev], ['New', ['f2', 'f1'], 1, 4, 6]);
  assert.ok(!sameDesign(d, { ...d, flows: b.flows }));
});

test('a region, tunnel or flow is the user\'s where the user changed it, and the agent\'s elsewhere', () => {
  const card = (id) => ({ id, method: id, x: 0, y: 0, by: 'Claude' }), region = (id, over) => ({ id, name: id, x: 0, y: 0, w: 300, h: 200, by: 'Claude', ...over });
  const base = design([card('a1'), card('a2'), card('a3')], [{ a: 'a1', b: 'a2', f: { af1: 1 } }, { a: 'a2', b: 'a3', f: { af1: 2 }, t: 'at1', e: 0 }],
    { regions: [region('ar1'), region('ar2')], tunnels: [{ id: 'at1', name: 'Way', by: 'Claude', at: ['', 'far'], ends: [{ x: 0, y: 0 }, { x: 9, y: 9 }] }], groups: [{ id: 'ag1', name: 'Flows' }], flows: [{ id: 'af1', name: 'Ask', g: 'ag1' }] });
  const mine = structuredClone(base), theirs = structuredClone(base);
  Object.assign(mine.regions[0], { x: 40, y: 50 }); mine.regions[1].name = 'Mine'; mine.regions.push({ id: 'r1', name: 'New', x: 0, y: 0, w: 200, h: 200 });
  mine.flows[0].name = 'Asked'; mine.lines[0].f = { af1: 1, f1: 1 }; mine.flows.push({ id: 'f1', name: 'Of the user' });
  Object.assign(theirs.regions[0], { w: 700, name: 'Reader' }); theirs.regions[1].h = 900; theirs.regions.push(region('ar3'));
  theirs.lines[0].f = { af1: 1, af2: 1 }; theirs.flows.push({ id: 'af2', name: 'Pin', g: 'ag1', by: 'Claude' }); theirs.tunnels[0].ends[1] = { x: 5, y: 5 };
  const { d } = merge(base, mine, theirs), at = (id) => d.regions.find((r) => r.id === id);
  assert.deepEqual([at('ar1').x, at('ar1').y, at('ar1').w, at('ar1').name], [40, 50, 700, 'Reader']);
  assert.deepEqual([at('ar2').name, at('ar2').h, !!at('ar3'), !!at('r1')], ['Mine', 900, true, true]);
  assert.deepEqual([d.flows.map((f) => f.name), d.lines[0].f, d.tunnels[0].ends[1]], [['Asked', 'Pin', 'Of the user'], { af1: 1, af2: 1, f1: 1 }, { x: 5, y: 5 }]);
});

test('what an agent took away while the user still uses it stays, and nothing names what is gone', () => {
  const card = (id) => ({ id, method: id, x: 0, y: 0, by: 'Claude' }), way = { id: 'at1', name: 'Way', by: 'Claude', at: ['', 'far'], ends: [{ x: 0, y: 0 }, { x: 9, y: 9 }] };
  const base = design([card('a1'), card('a2')], [{ a: 'a1', b: 'a2' }], { tunnels: [way], flows: [{ id: 'af1', name: 'Ask', g: 'ag1' }, { id: 'af2', name: 'Pin' }], groups: [{ id: 'ag1', name: 'Flows' }] });
  const mine = structuredClone(base), theirs = { ...structuredClone(base), tunnels: [], flows: [], groups: [] };
  Object.assign(mine.lines[0], { t: 'at1', e: 0, f: { af1: 1 } });
  const { d } = merge(base, mine, theirs);
  assert.deepEqual([d.tunnels.map((t) => t.id), d.flows, d.groups.map((g) => g.id), d.lines], [['at1'], [{ id: 'af1', name: 'Ask', g: 'ag1' }], ['ag1'], [{ a: 'a1', b: 'a2', t: 'at1', e: 0, f: { af1: 1 } }]]);
  const plain = merge(base, base, theirs).d;
  assert.deepEqual([plain.tunnels, plain.flows, plain.groups], [[], [], []]);
});

test('the store and the page writing one design differently is no change', () => {
  const b = base(), page = { ...b, cards: b.cards.map(({ by, edited, held, tools, ...c }) => ({ ...c, tools: '' })), lines: b.lines.map((l) => ({ f: {}, ...l, p: '' })) };
  assert.ok(sameDesign(page, b));
});

test('undo goes back over the user\'s own steps and never takes the agent\'s cards away', () => {
  const b = base(), h = history(b), moved = setCard(b, 'a1', { x: 70 });
  remember(h, moved);
  const theirs = drew(moved, { cards: [card('a1', 70), card('a2', 450), card('a3', 800), card('a4', 900)] }), d = merge(moved, moved, theirs).d;
  rebase(h, d, (then) => merge(moved, then, theirs).d);
  const u = go(h, d);
  assert.deepEqual([ids(u.d), at(u.d, 'a1').x, at(u.d, 'a2').x], ['a1,a2,a3,a4', 0, 450]);
  assert.equal(at(go(h, u.d, true).d, 'a1').x, 70, 'and forward again');
  const h2 = history(b); remember(h2, moved);
  const without = drew(moved, { cards: moved.cards.slice(1), lines: [b.lines[1]] }), left = merge(moved, moved, without).d;
  rebase(h2, left, (then) => merge(moved, then, without).d);
  assert.ok(h2.past.length <= 1);
});

test('what is new is said in a line', () => {
  const b = base(), r = newsOf(b, drew(b, { cards: b.cards.slice(1).map((c) => (c.id === 'a2' ? { ...c, tools: 'SQL', edited: 'Claude' } : { ...c, x: 999 })).concat(card('a4', 1), card('a5', 2)), lines: [...b.lines, { a: 'a4', b: 'a5', by: 'Antigravity' }] }));
  assert.equal(r.said, 'Antigravity and Claude drew 2 cards and 1 line, changed 1 card, removed 1 card');
  assert.deepEqual([...r.fresh], ['a4', 'a5']);
  assert.equal(newsOf(b, drew(b, { cards: b.cards.map((c) => ({ ...c, x: c.x + 9 })) })).said, '', 'a card put elsewhere is no news');
});

test('each card says who drew it, in the agent\'s own colour, and who changed it', () => {
  const d = { ...base(), cards: [card('a1', 0), card('a2', 1, { by: 'Claude', edited: 'user' }), card('a3', 2, { by: '' })] }, inks = inksOf(d);
  assert.equal(new Set(inks.values()).size, 2);
  assert.match(byHtml(d.cards[1], inks), /<b>Claude<\/b><i>changed by you<\/i>/);
  assert.equal(byHtml(d.cards[2], inks), '');
  assert.ok(!byHtml(card('x', 0, { by: '<img>' }), new Map()).includes('<img>'));
  const P = { d, sel: 'a2', fresh: new Set(['a1']), designs: [{ id: 1, name: 'D', cards: 3, agents: true }, { id: 2, name: 'E', cards: 1 }] }, html = cardsHtml(P);
  assert.deepEqual([(html.match(/class="pl-by"/g) || []).length, (html.match(/ fresh"/g) || []).length, (html.match(/pl-card[^"]* own/g) || []).length], [2, 1, 1]);
  assert.match(windowHtml(P), /Drawn by Claude, changed by you\./);
  assert.match(sideHtml(P), /agents · 3 cards/); assert.match(sideHtml(P), />1 card</);
});

test('a duplicate of an agent\'s card is the user\'s', () => {
  const r = duplicate(base(), 'a1');
  assert.deepEqual([at(r.d, r.id).by, r.id], [undefined, 'c1'], 'and its number is never one an agent\'s card gets');
});
