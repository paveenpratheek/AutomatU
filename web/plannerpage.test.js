/* The Build Planner's page, driven by its own clicks with a stand-in for the
   browser: what the 3D Layers view draws after each step a user takes (box 45.21). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addFlow, addGroup, putIn, step } from './flows.js';
import { same } from './planner.js';
import { addTunnel, enter, joinFar, unitOf } from './tunnels.js';

/* One element for each selector asked for, kept, holding only what is put in it. */
function element() {
  const within = new Map(), el = { innerHTML: '', textContent: '', value: '', hidden: false, dataset: {}, offsetWidth: 0, offsetHeight: 0, scrollTop: 0 };
  el.style = { setProperty() {}, removeProperty() {} };
  el.classList = { add() {}, remove() {}, toggle() {}, contains: () => false };
  Object.assign(el, { focus() {}, select() {}, scrollIntoView() {}, setAttribute() {}, removeAttribute() {}, addEventListener() {}, matches: () => false, contains: () => false, closest: () => null, querySelectorAll: () => [],
    querySelector: (s) => { if (!within.has(s)) within.set(s, element()); return within.get(s); },
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 1200, height: 800, right: 1200, bottom: 800 }) });
  return el;
}
const els = new Map(), heard = {}, kept = new Map();
const $ = (s) => { if (!els.has(s)) els.set(s, element()); return els.get(s); };
globalThis.document = { querySelector: $, querySelectorAll: () => [], getElementById: (id) => $('#' + id), addEventListener: (k, fn) => { (heard[k] ||= []).push(fn); }, activeElement: null, body: element(), documentElement: element() };
globalThis.window = globalThis;
globalThis.addEventListener = () => {};
globalThis.localStorage = { getItem: (k) => (kept.has(k) ? kept.get(k) : null), setItem: (k, v) => kept.set(k, String(v)), removeItem: (k) => kept.delete(k) };
globalThis.matchMedia = () => ({ matches: true });      // reduced motion: each step is drawn at once
globalThis.requestAnimationFrame = () => 0;
globalThis.setInterval = () => 0;                        // the page looks for newer copies on its own; a test ends
globalThis.cancelAnimationFrame = () => {};
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };

$('.app').dataset.tab = 'plan';

const card = (id, x, y = 0) => ({ id, x, y, job: '', method: id, tools: '', takes: [], gives: [], boxes: [], protocols: [] });
const is = (a, b, u = '') => (l) => same(l, a, b, '', '', u);
/* Two systems and a part with no flow, each a tunnel away: Main's flow is all in its own place, GitX's reaches Main through the tunnel. */
function twoSystems() {
  let d = { id: 1, name: 'Two systems', regions: [], kinds: [], flows: [], groups: [], tunnels: [],
    cards: [card('m1', 0), card('m2', 400), card('m3', 800), card('g1', 9000), card('g2', 9400), card('g3', 9800), card('g4', 10200), card('n1', 20000)],
    lines: [{ a: 'm1', b: 'm2' }, { a: 'm2', b: 'm3' }, { a: 'g1', b: 'g2' }, { a: 'g2', b: 'g3' }, { a: 'g3', b: 'g4' }] };
  d = addTunnel(d, { x: 1150, y: 40 }, { x: 8800, y: 40 }).d;
  d = addTunnel(d, { x: 1150, y: 300 }, { x: 19800, y: 40 }).d;
  const into = enter(d, 'm3', '', 't1', 0);
  d = joinFar(into.d, (l) => same(l, into.l.a, into.l.b, '', '', unitOf(into.l)), 'g1');
  let r = addGroup(d, 'Main'); d = r.d; const main = r.id;
  r = addGroup(d, 'GitX'); d = r.d; const gitx = r.id;
  r = addFlow(d, 'Opens', main); d = step(step(r.d, r.id, is('m1', 'm2')), r.id, is('m2', 'm3')); const opens = r.id;
  r = addFlow(d, 'Records', gitx); d = step(step(r.d, r.id, is('m3', 'g1', 't1')), r.id, is('g1', 'g2'));
  r = addFlow(d, 'Asks why', gitx); const asks = r.id; d = step(step(step(r.d, r.id, is('g1', 'g2')), r.id, is('g2', 'g3')), r.id, is('g3', 'g4'));
  return { d, main, gitx, opens, asks };
}
const T = twoSystems();
let store = T.d;
globalThis.fetch = async (url) => ({ ok: true, status: 200, json: async () => (url.includes('/design?id=2') ? { id: 2, name: 'Another', cards: [], lines: [] } : url.includes('/design?id=') ? structuredClone(store) : url.endsWith('/api/planner') ? { cards: [], designs: [{ id: 1, name: store.name, cards: store.cards.length }] } : { repos: [], boxes: [], version: 1 }) });

const { planner } = await import('./plannerpage.js');
const press = async (dataset) => { await planner.click({ dataset, closest: () => null, matches: () => false, getBoundingClientRect: () => ({ left: 0, top: 0, width: 10, height: 10 }) }); };
const settled = () => new Promise((r) => setTimeout(r, 5));
/* The design opened from another one, with what this browser remembers of its Layers. */
const fresh = async (over, d = T.d) => {
  store = d;
  await planner.load(); await press({ pl: 'open', id: '2' }); await settled();
  kept.set('automatu.planner.layers', JSON.stringify({ 1: over }));
  await press({ pl: 'open', id: '1' }); await settled();
  assert.equal(planner.title(), 'Two systems');
};
/* Something done with the mouse or the keyboard on what `on` names. */
const act = (kind, on, over = {}) => {
  const target = { value: '', dataset: {}, matches: (s) => s in on, closest: (s) => on[s] || null, ...over };
  for (const fn of heard[kind]) fn({ target, preventDefault() {}, stopPropagation() {}, clientX: 600, clientY: 400, deltaY: 0, ...over });
};
/* What the stack shows: its layers' names, how many say they have no lines, and whose cards are in it. */
const shown = () => {
  const html = $('#pllayers').innerHTML;
  return { layers: [...html.matchAll(/<\/i>([^<]+)<\/button>/g)].map((m) => m[1]).sort(), noLines: (html.match(/No lines yet/g) || []).length, cards: [...new Set([...html.matchAll(/data-pl="chip" data-cid="(\w)/g)].map((m) => m[1]))].join('') };
};
const MAIN = { layers: ['Opens'], noLines: 0, cards: 'm' }, GITX = { layers: ['Asks why', 'Records'], noLines: 0, cards: 'g' };

test('through a tunnel in 2D and then 3D shows the layers of the place gone to, whichever group was seen before', async () => {
  await fresh({ on: true, mode: '3d', group: T.main });
  assert.deepEqual(shown(), MAIN);
  await press({ pl: 'lmode', mode: '2d' });
  await press({ pl: 'travel', id: 't1', end: '1' });
  await press({ pl: 'lmode', mode: '3d' });
  assert.deepEqual(shown(), GITX);
  await press({ pl: 'lmode', mode: '2d' });
  await press({ pl: 'travel', id: 't1', end: '0' });
  await press({ pl: 'lmode', mode: '3d' });
  assert.deepEqual(shown(), MAIN);
});

test('the same when Layers is closed for the way through, and opens in 3D again', async () => {
  await fresh({ on: true, mode: '3d', group: T.main });
  await press({ pl: 'layers' });
  await press({ pl: 'travel', id: 't1', end: '1' });
  await press({ pl: 'layers' });
  assert.deepEqual(shown(), GITX);
});

test('a design opened again in 2D and then turned to 3D shows the place in view, not the group seen last time', async () => {
  await fresh({ on: true, mode: '2d', group: T.gitx });
  await press({ pl: 'lmode', mode: '3d' });
  assert.deepEqual(shown(), MAIN);
});

test('opened again in 3D it shows the group seen last time, at its own place', async () => {
  await fresh({ on: true, mode: '3d', group: T.gitx });
  assert.deepEqual(shown(), GITX);
});

test('a group chosen in the bar takes the stack to its place, and back', async () => {
  await fresh({ on: true, mode: '3d', group: T.main });
  await press({ pl: 'fgroup', g: T.gitx });
  assert.deepEqual(shown(), GITX);
  await press({ pl: 'fgroup', g: T.main });
  assert.deepEqual(shown(), MAIN);
});

test('a tunnel crossed in 3D shows the other side, and a part with no flow says it has no layers', async () => {
  await fresh({ on: true, mode: '3d', group: T.main });
  act('dblclick', { '.pl-shaft': { dataset: { shaft: 't1', other: '1' } } });
  assert.deepEqual(shown(), GITX);
  act('dblclick', { '.pl-shaft': { dataset: { shaft: 't1', other: '0' } } });
  assert.deepEqual(shown(), MAIN);
  act('dblclick', { '.pl-shaft': { dataset: { shaft: 't2', other: '1' } } });
  assert.deepEqual(shown(), { layers: [], noLines: 0, cards: 'n' });
  assert.match($('#pllayers').innerHTML, /This part of the design has no layers yet/);
});

test('a layer whose lines are all in another part says so, and only one with none says it has no lines yet', async () => {
  let d = putIn(T.d, T.opens, T.gitx);
  d = addFlow(d, 'Not drawn', T.gitx).d;
  await fresh({ on: true, mode: '3d', group: T.gitx }, d);
  assert.deepEqual(shown(), { layers: ['Asks why', 'Not drawn', 'Opens', 'Records'], noLines: 1, cards: 'g' });
  assert.equal(($('#pllayers').innerHTML.match(/Its lines are in another part/g) || []).length, 1);
});

test('the flat view moved by hand to another part and then 3D shows the part on the screen', async () => {
  await fresh({ on: true, mode: '3d', group: T.main });
  await press({ pl: 'lmode', mode: '2d' });
  const space = { '#plspace': $('#plspace') };
  act('wheel', space, { clientX: 0, deltaY: 5000 });       // all the way out: GitX's cards are 480 px from the left
  act('wheel', space, { clientX: 480, deltaY: -1500 });    // and in on them
  await press({ pl: 'lmode', mode: '3d' });
  assert.deepEqual(shown(), GITX);
});

test('a layer put in another group, or made in one, takes the stack to that group', async () => {
  await fresh({ on: true, mode: '3d', group: T.gitx });
  await press({ pl: 'flowedit', f: T.asks });
  act('change', { '[data-plfgroup]': true }, { value: T.main });
  assert.deepEqual(shown(), { layers: ['Asks why', 'Opens'], noLines: 0, cards: 'g' }, 'the group is now mostly where that layer is');

  await fresh({ on: true, mode: '3d', group: T.main });
  await press({ pl: 'flownew' });
  act('change', { '[data-plfgroup]': true }, { value: T.gitx });
  act('input', { '[data-plflow]': true }, { value: 'New one' });
  await press({ pl: 'flowadd' });
  assert.deepEqual(shown(), { layers: ['Asks why', 'New one', 'Records'], noLines: 1, cards: 'g' });
});
