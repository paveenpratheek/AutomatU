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
const looks = [];
globalThis.setInterval = (fn) => { looks.push(fn); return 0; };   // the page looks for what agents did on its own; a test does it when it wants to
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

/* ------------------------------------------------------------ an agent drawing in the open design (t-f3dcd470af) */

const drawn = (id, x, over = {}) => ({ ...card(id, x), by: 'Antigravity', edited: '', held: false, ...over });
/* A stand-in store: a save on an older copy is refused, as the real one does. */
function agentsStore() {
  const S = { d: { id: 7, name: 'SQL', rev: 1, agents: true, cards: [drawn('a1', 0), drawn('a2', 400)], lines: [{ a: 'a1', b: 'a2', by: 'Antigravity' }], regions: [], kinds: [], flows: [], groups: [], tunnels: [] }, designs: null, saves: 0, asked: [], slow: null };
  S.draws = (...cards) => { S.d = { ...S.d, rev: S.d.rev + 1, cards: S.d.cards.concat(cards) }; };
  globalThis.fetch = async (url, o) => {
    S.asked.push(url);
    if (S.slow) await S.slow;
    const answer = () => {
      if (url.endsWith('/save')) {
        const b = JSON.parse(o.body);
        if (b.rev !== S.d.rev) return { design: null, problem: 'changed in another window', stale: true };
        S.saves++; S.d = { ...S.d, ...b, back: undefined, rev: b.rev + 1 };
        return { design: structuredClone(S.d), problem: '', stale: false };
      }
      const list = S.designs || [{ id: 7, name: S.d.name, cards: S.d.cards.length, agents: true }];
      if (url.includes('/cites')) return { cards: Object.fromEntries(S.d.cards.map((c) => [c.id, { boxes: [], cited: {} }])), rev: S.d.rev, designs: list };
      return url.includes('/design?id=') ? structuredClone(S.d) : url.endsWith('/api/planner') ? { cards: [], designs: list } : { repos: [] };
    };
    return { ok: true, status: 200, json: async () => answer() };
  };
  return S;
}
const onPage = () => [...$('.pl-set').innerHTML.matchAll(/data-cid="(\w+)" style="left:([\d.-]+)px/g)].map((m) => m[1] + '@' + m[2]).join(' ');
const looksNow = () => looks[0]();
const waited = (ms) => new Promise((r) => setTimeout(r, ms));
const opened = async () => { const S = agentsStore(); await planner.load(); await press({ pl: 'open', id: '7' }); await settled(); return S; };

test('what an agent draws shows without opening the design again, and a new design shows in the list', async () => {
  const S = await opened();
  assert.equal(onPage(), 'a1@0 a2@400');
  S.draws(drawn('a3', 800));
  S.designs = [{ id: 7, name: 'SQL', cards: 3, agents: true }, { id: 8, name: 'Newer', cards: 0, agents: true }];
  await looksNow();
  assert.equal(onPage(), 'a1@0 a2@400 a3@800');
  assert.match(planner.side(), /Newer/);
  assert.equal(S.saves, 0, 'nothing of the user\'s was in it, so nothing is saved');
  assert.match($('.pl-set').innerHTML, /fresh/);
});

test('a card the user moves while an agent draws keeps both, and is saved', async () => {
  const S = await opened(), at = { '#plspace': $('#plspace'), '.pl-card': { dataset: { cid: 'a1' }, style: {} } };
  act('pointerdown', at, { button: 0 });
  S.draws(drawn('a3', 800));
  await looksNow();
  assert.equal(onPage(), 'a1@0 a2@400', 'nothing is drawn again under the hand');
  act('pointermove', at, { clientX: 700, clientY: 400 });
  act('pointerup', at, { clientX: 700, clientY: 400 });
  await press({ pl: 'pick', id: 'a1' });   // the click that ends a move
  await waited(1200);
  assert.equal(S.saves, 1);
  const a1 = S.d.cards.find((c) => c.id === 'a1');
  assert.ok(a1.x > 0 && S.d.cards.length === 3, 'the move and the agent\'s card are both in the store');
  assert.equal(onPage(), S.d.cards.map((c) => `${c.id}@${c.x}`).join(' '));
});

test('one look is over before the next', async () => {
  const S = await opened();
  let go; S.slow = new Promise((r) => { go = r; }); S.asked.length = 0;
  const first = looksNow(); looksNow(); looksNow();
  assert.equal(S.asked.length, 1);
  go(); await first; S.slow = null;
  await looksNow();
  assert.equal(S.asked.filter((u) => u.includes('/cites')).length, 2);
});

test('the design is left with what the user just did, though an agent drew in it', async () => {
  const S = await opened();
  await press({ pl: 'pick', id: 'a1' }); await press({ pl: 'twin' });
  S.draws(drawn('a3', 800));
  await press({ pl: 'open', id: '7' });
  await waited(100);
  assert.deepEqual(S.d.cards.map((c) => c.id).sort(), ['a1', 'a2', 'a3', 'c1']);
});

test('the list of repos and cards folds in the normal view and in the full screen, each remembering its own', async () => {
  const on = new Set(), page = $('.plpage'), side = $('[data-pl=side]'), said = {}, was = page.classList;
  page.classList = { ...was, toggle: (c, yes) => { yes ? on.add(c) : on.delete(c); } };
  side.setAttribute = (k, v) => { said[k] = String(v); };
  document.documentElement.requestFullscreen = async () => {};
  const S = await opened(), folded = () => on.has('tucked');
  assert.equal(folded(), false);
  await press({ pl: 'side' });
  assert.deepEqual([folded(), said['aria-expanded'], kept.get('automatu.planner.side.page')], [true, 'false', 'folded']);
  await press({ pl: 'full' });
  assert.deepEqual([on.has('full'), folded(), said['aria-expanded']], [true, false, 'true'], 'the full screen was never folded');
  await press({ pl: 'side' });
  assert.deepEqual([folded(), kept.get('automatu.planner.side')], [true, 'folded']);
  await press({ pl: 'side' }); await press({ pl: 'full' });
  assert.deepEqual([on.has('full'), folded()], [false, true], 'back in the normal view it is as it was left');
  await press({ pl: 'side' });
  assert.deepEqual([folded(), said['aria-expanded'], kept.get('automatu.planner.side.page')], [false, 'true', '']);
  page.classList = was;
});

/* The page loaded anew, last in this file as each load listens to the same stand-in browser. */
test('the fold is there after a reload from the first draw on, and with no design too, as the list\'s edge is always there to undo it', async () => {
  const on = new Set(), folds = [], page = $('.plpage');
  page.classList = { ...page.classList, toggle: (c, yes) => { yes ? on.add(c) : on.delete(c); if (c === 'tucked') folds.push(on.has(c)); } };
  kept.set('automatu.planner.side.page', 'folded');
  const S = agentsStore(), again = (await import('./plannerpage.js?again')).planner;
  again.attach({ redraw() {}, openBox: () => false });
  let there = false;   // no page yet, so the first render draws it, before the design is read
  document.querySelector = (s) => (s === '.plpage' && !there ? (there = true, null) : $(s));
  again.render();
  assert.deepEqual(folds, [true]);
  await again.load(); await settled();
  assert.ok(S.asked.length && folds.length > 1 && folds.every(Boolean), 'folded while the design is read, and after');
  const none = (await import('./plannerpage.js?none')).planner, fetchWas = globalThis.fetch;
  globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => ({ cards: [], designs: [], repos: [] }) });
  const side = $('[data-pl=side]'), said = {};
  side.setAttribute = (k, v) => { said[k] = String(v); };
  await none.load();
  assert.deepEqual([on.has('tucked'), said['aria-expanded'], side.title], [true, 'false', 'Open the list of repos and cards'], 'folded with no design, and its edge offers to open it');
  globalThis.fetch = fetchWas; document.querySelector = $;
});
