/* 3D Layers view: stack data (flows as planes, pins, vias, tunnel shafts),
   HTML/SVG drawing, cap at 12, empty states, and escaping (box 45.21). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DEFAULT_LAYERS, MAX_LAYERS, clampLayers, fitStack, layersBarHtml, layersBtnHtml, layersHint, layersHtml, pickGroup, placeForGroup, stackOf } from './layers.js';
import { addFlow, addGroup, step } from './flows.js';
import { H, W, linePath, routesOf, same, windowHtml } from './planner.js';
import { ribbonHtml } from './regions.js';
import { addTunnel, enter, joinFar, unitOf } from './tunnels.js';

const card = (id, x, y = 0, over = {}) => ({ id, x, y, job: 'Job', method: id, tools: '', takes: [], gives: [], boxes: [], protocols: [], ...over });
const is = (a, b, u = '') => (l) => same(l, a, b, '', '', u);

function multiFlowDesign() {
  let d = {
    id: 1,
    name: 'Stack test',
    cards: [card('a', 0, 0), card('b', 400, 0), card('c', 800, 0), card('d', 400, 260), card('idle', 0, 260)],
    regions: [{ id: 'r1', name: 'Core', x: -20, y: -20, w: 1080, h: 400 }],
    kinds: [{ id: 'k1', name: 'Vectors', color: 'blue', dash: 'dot' }],
    lines: [
      { a: 'a', b: 'b', k: 'k1' },
      { a: 'b', b: 'c' },
      { a: 'b', b: 'd' },
      { a: 'a', b: 'idle' },   // in no flow
    ],
    flows: [],
    groups: [],
    tunnels: [],
  };
  let r = addGroup(d, 'AutomatU'); d = r.d; const g1 = r.id;
  r = addGroup(d, 'GitX'); d = r.d; const g2 = r.id;
  r = addFlow(d, 'First flow', g1); d = r.d; const f1 = r.id;
  r = addFlow(d, 'Second flow', g1); d = r.d; const f2 = r.id;
  r = addFlow(d, 'Other group flow', g2); d = r.d; const f3 = r.id;
  d = step(step(d, f1, is('a', 'b')), f1, is('b', 'c'));
  d = step(step(d, f2, is('a', 'b')), f2, is('b', 'd'));
  d = step(d, f3, is('b', 'c'));
  return { d, g1, g2, f1, f2, f3 };
}

test('one layer per flow of the group in order; other groups and unassigned lines stay out', () => {
  const { d, g1, f1, f2 } = multiFlowDesign();
  const s = stackOf(d, g1, new Set(d.cards.map((c) => c.id)));
  assert.deepEqual(s.group, { id: g1, name: 'AutomatU' });
  assert.equal(s.omitted, 0);
  assert.deepEqual(s.layers.map((x) => [x.id, x.name, x.level]), [
    [f1, 'First flow', 1],
    [f2, 'Second flow', 2],
  ]);
  assert.deepEqual(s.layers[0].lines.map((x) => [x.line.a + x.line.b, x.step]), [['ab', 1], ['bc', 2]]);
  assert.deepEqual(s.layers[1].lines.map((x) => [x.line.a + x.line.b, x.step]), [['ab', 1], ['bd', 2]]);
  assert.ok(!s.layers.flatMap((x) => x.lines).some((x) => x.line.b === 'idle'), 'line in no flow is left out');
});

test('a line in two flows of the group sits on both layers and gives each card a via between them', () => {
  const { d, g1 } = multiFlowDesign();
  const s = stackOf(d, g1, new Set(d.cards.map((c) => c.id)));
  assert.equal(s.vias.length, 2, 'a->b is shared between layer 1 and layer 2, so both a and b get a via');
  assert.deepEqual(
    s.vias.map((v) => ({ card: v.card, end: v.end, from: v.from, to: v.to, color: v.kind && v.kind.color })),
    [
      { card: 'a', end: 'a', from: 1, to: 2, color: 'blue' },
      { card: 'b', end: 'b', from: 1, to: 2, color: 'blue' },
    ],
  );
  const html = layersHtml({ d, layers: DEFAULT_LAYERS }, s, routesOf(d));
  assert.equal(html.split('class="pl-via').length - 1, 2);
  assert.match(html, /class="pl-via[^"]*" data-cid="a" data-from="1" data-to="2"/);
  assert.match(html, /class="pl-via[^"]*" data-cid="b" data-from="1" data-to="2"/);
});

test('a card pin reaches the highest layer its lines touch, and untouched cards have no pin', () => {
  const { d, g1 } = multiFlowDesign();
  const s = stackOf(d, g1, new Set(d.cards.map((c) => c.id)));
  const pinBy = new Map(s.pins.map((p) => [p.card, p]));
  assert.equal(pinBy.get('a').top, 2);
  assert.equal(pinBy.get('b').top, 2);
  assert.equal(pinBy.get('c').top, 1, 'c is only on layer 1');
  assert.equal(pinBy.get('d').top, 2, 'd is on layer 2');
  assert.equal(pinBy.has('idle'), false, 'a card with no line in the group gets no pin');
  assert.deepEqual([pinBy.get('a').x, pinBy.get('a').y], [W / 2, H / 2]);
  const html = layersHtml({ d, layers: DEFAULT_LAYERS }, s, routesOf(d));
  assert.equal(html.split('class="pl-pin').length - 1, 4);
  assert.doesNotMatch(html, /class="pl-pin[^"]*" data-cid="idle"/);
});

test('cards outside the place in view and their direct lines are left out, while tunnel lines end at the shaft', () => {
  let d = {
    id: 2,
    name: 'Tunnels',
    cards: [card('a', 0, 0), card('b', 400, 0), card('far1', 5400, 0), card('far2', 5800, 0)],
    regions: [],
    kinds: [],
    lines: [{ a: 'a', b: 'b' }, { a: 'b', b: 'far1' }, { a: 'far1', b: 'far2' }],
    flows: [],
    groups: [],
    tunnels: [],
  };
  d = addTunnel(d, { x: 800, y: 40 }, { x: 5000, y: 40 }).d;
  const entered = enter(d, 'b', '', 't1', 0);
  d = joinFar(entered.d, (l) => same(l, entered.l.a, entered.l.b, '', '', unitOf(entered.l)), 'far1');
  let r = addGroup(d, 'Near'); d = r.d; const gNear = r.id;
  r = addGroup(d, 'Far'); d = r.d; const gFar = r.id;
  r = addFlow(d, 'Across', gNear); d = r.d; const fNear = r.id;
  r = addFlow(d, 'Inside', gFar); d = r.d; const fFar = r.id;
  d = step(step(step(d, fNear, is('a', 'b')), fNear, is('b', 'far1')), fNear, is('b', 'far1', 't1'));
  d = step(step(d, fFar, is('b', 'far1', 't1')), fFar, is('far1', 'far2'));

  const nearStack = stackOf(d, gNear, new Set(['a', 'b']));
  assert.deepEqual(nearStack.cards.map((c) => c.id), ['a', 'b']);
  assert.deepEqual(nearStack.layers[0].lines.map((x) => [x.line.a + x.line.b, x.leg]), [['ab', 'both'], ['bfar1', 'near']]);
  assert.equal(nearStack.shafts.length, 1);
  assert.deepEqual([nearStack.shafts[0].id, nearStack.shafts[0].end, nearStack.shafts[0].other], ['t1', 0, 1]);

  const farStack = stackOf(d, gFar, new Set(['far1', 'far2']));
  assert.deepEqual(farStack.cards.map((c) => c.id), ['far1', 'far2']);
  assert.deepEqual(farStack.layers[0].lines.map((x) => [x.line.a + x.line.b, x.leg]), [['bfar1', 'far'], ['far1far2', 'both']]);
  assert.deepEqual([farStack.shafts[0].id, farStack.shafts[0].end, farStack.shafts[0].other], ['t1', 1, 0]);

  /* Tunnel linePath for 'near' ends at the near shaft middle, never reaching far1. */
  const ways = routesOf(d);
  const tunnelLine = d.lines.find((l) => l.t === 't1');
  const nearPath = linePath(d, tunnelLine, ways[d.lines.indexOf(tunnelLine)], 'near');
  const farPath = linePath(d, tunnelLine, ways[d.lines.indexOf(tunnelLine)], 'far');
  assert.ok(!nearPath.includes('5000'), 'near leg stops at the near shaft');
  assert.ok(farPath.startsWith('M5000 '), 'far leg starts in the middle of the far shaft');

  /* Drawn near stack contains the shaft button pointing to end 1 and never draws far1. */
  const html = layersHtml({ d, layers: DEFAULT_LAYERS }, nearStack, ways);
  assert.match(html, /data-pl="shaft" data-id="t1" data-end="1"/);
  assert.doesNotMatch(html, /data-cid="far1"/);

  /* placeForGroup jumps to the far place when switching to gFar. */
  const pt = placeForGroup(d, gFar);
  assert.ok(pt && pt.x > 5000);
});

test('more than 12 flows keeps the first 12 and counts those left out in the bar', () => {
  let d = { id: 3, name: 'Many', cards: [card('a', 0), card('b', 400)], lines: [{ a: 'a', b: 'b' }], flows: [], groups: [], regions: [], tunnels: [], kinds: [] };
  let r = addGroup(d, 'Big'); d = r.d; const g = r.id;
  for (let i = 1; i <= 15; i++) {
    r = addFlow(d, `Flow ${i}`, g); d = r.d;
    d = step(d, r.id, is('a', 'b'));
  }
  const s = stackOf(d, g, new Set(['a', 'b']));
  assert.equal(s.layers.length, MAX_LAYERS);
  assert.equal(s.omitted, 3);
  assert.equal(s.layers[0].name, 'Flow 1');
  assert.equal(s.layers[11].name, 'Flow 12');
  const bar = layersBarHtml({ d, layers: { ...DEFAULT_LAYERS, on: true, mode: '3d', group: g } }, s);
  assert.match(bar, /3 more layers left out.*Split this group/i);
  assert.ok(bar.indexOf('>Flow 12<') < bar.indexOf('>Flow 1<'), 'right bar lists layers top to bottom');
});

test('a flow with no lines is an empty layer with its name, and a group with no flows says so in plain words', () => {
  let d = { id: 4, name: 'Empty', cards: [card('a', 0), card('b', 400)], lines: [{ a: 'a', b: 'b' }], flows: [], groups: [], regions: [], tunnels: [], kinds: [] };
  let r = addGroup(d, 'G1'); d = r.d; const g1 = r.id;
  r = addGroup(d, 'EmptyGroup'); d = r.d; const g2 = r.id;
  r = addFlow(d, 'No lines yet', g1); d = r.d;
  const s1 = stackOf(d, g1, new Set(['a', 'b']));
  assert.equal(s1.layers.length, 1);
  assert.deepEqual([s1.layers[0].name, s1.layers[0].lines.length, s1.pins.length], ['No lines yet', 0, 0]);
  const html1 = layersHtml({ d, layers: { ...DEFAULT_LAYERS, on: true, mode: '3d' } }, s1, routesOf(d));
  assert.match(html1, /No lines yet/);
  assert.match(html1, /class="pl-plane flow/);

  const s2 = stackOf(d, g2, new Set(['a', 'b']));
  assert.equal(s2.layers.length, 0);
  const L3 = { ...DEFAULT_LAYERS, on: true, mode: '3d', group: g2 };
  const bar2 = layersBarHtml({ d, layers: L3 }, s2);
  assert.match(bar2, /EmptyGroup has no layers yet/);
  assert.match(layersHtml({ d, layers: L3 }, s2, routesOf(d)), /EmptyGroup has no layers yet/);
  assert.match(layersHint({ d, layers: L3 }, s2), /EmptyGroup has no layers yet/);
  assert.equal(pickGroup(d, '', new Set(['a', 'b'])), g1);
  assert.deepEqual(clampLayers({ rx: 99, rz: -99, spread: 10 }), { ...DEFAULT_LAYERS, mode: '2d', rx: 70, rz: -75, spread: 40 });
  assert.equal(clampLayers({ mode: '3d' }).mode, '3d');
  assert.equal(clampLayers({ mode: 'other' }).mode, '2d');
});

test('names with < and & are escaped, isolation rings one layer, and ribbon tools disable while viewing', () => {
  const evil = 'A <img src=x onerror=1> & "B"';
  let d = {
    id: 5,
    name: 'Escape',
    cards: [card('a', 0, 0, { method: evil }), card('b', 400, 0, { method: 'Clean & safe' })],
    regions: [{ id: 'r1', name: evil, x: -20, y: -20, w: 680, h: 160 }],
    kinds: [],
    lines: [{ a: 'a', b: 'b' }],
    flows: [],
    groups: [],
    tunnels: [],
  };
  d = addTunnel(d, { x: 800, y: 40 }, { x: 5000, y: 40 }).d;
  d.tunnels[0].name = evil;
  let r = addGroup(d, evil); d = r.d; const g1 = r.id;
  r = addFlow(d, evil, g1); d = r.d; const f1 = r.id;
  r = addFlow(d, 'Second <tag>', g1); d = r.d; const f2 = r.id;
  d = step(d, f1, is('a', 'b'));
  d = step(d, f2, is('a', 'b'));
  const s = stackOf(d, g1, new Set(['a', 'b']));
  const P = { d, layers: { ...DEFAULT_LAYERS, on: true, mode: '3d', group: g1, only: f1 } };
  const html = layersHtml(P, s, routesOf(d));
  const bar = layersBarHtml(P, s);
  const hint = layersHint(P, s);
  for (const out of [html, bar, hint]) {
    assert.doesNotMatch(out, /<img\b|<tag\b/);
    assert.match(out, /&lt;img|&amp;/);
  }
  assert.match(html, /class="pl-stack isolated"/);
  assert.match(html, new RegExp(`class="pl-plane flow on"[^>]*data-f="${f1}"`));
  assert.match(html, new RegExp(`class="pl-plane flow dim"[^>]*data-f="${f2}"`));
  assert.match(layersBtnHtml(true), /data-pl="layers" aria-pressed="true"/);
  assert.match(ribbonHtml('select', false, true), /disabled[^>]*title="The stack is for viewing/);
  const fitted = fitStack(s, 1280, 800, P.layers, true);
  assert.ok(fitted.z > 0 && fitted.z <= 1 && fitted.zScale >= 1);
});

test('Layers bar opens in 2D first, reuses folding groups and + New layer / + New group in both 2D and 3D', () => {
  const { d, g1, g2, f1, f2 } = multiFlowDesign();
  assert.equal(DEFAULT_LAYERS.mode, '2d');
  const bar2d = layersBarHtml({ d, here: g1, flow: '', gopen: new Map(), layers: { ...DEFAULT_LAYERS, on: true, mode: '2d' } }, null);
  assert.match(bar2d, /data-pl="lmode" data-mode="2d" aria-pressed="true"/);
  assert.match(bar2d, /data-pl="lmode" data-mode="3d" aria-pressed="false"/);
  assert.doesNotMatch(bar2d, /data-plspread/, '2D mode does not show the 3D Spread slider');
  assert.match(bar2d, /data-pl="flow" data-f=""[^>]*><span>Everything/);
  assert.match(bar2d, new RegExp(`data-pl="fgroup" data-g="${g1}" aria-expanded="true"`));
  assert.match(bar2d, new RegExp(`data-pl="fgroup" data-g="${g2}" aria-expanded="false"`));
  assert.match(bar2d, /data-pl="flownew">\+ New layer/);
  assert.match(bar2d, /data-pl="groupnew">\+ New group/);

  const s = stackOf(d, g1, new Set(d.cards.map((c) => c.id)));
  const bar3d = layersBarHtml({ d, gopen: new Map(), layers: { ...DEFAULT_LAYERS, on: true, mode: '3d', group: g1, only: f1 } }, s);
  assert.match(bar3d, /data-pl="lmode" data-mode="2d" aria-pressed="false"/);
  assert.match(bar3d, /data-pl="lmode" data-mode="3d" aria-pressed="true"/);
  assert.match(bar3d, /data-plspread/, '3D mode shows the Spread slider');
  assert.doesNotMatch(bar3d, />Everything</, '3D mode omits the flat Everything row');
  assert.match(bar3d, new RegExp(`data-pl="fgroup" data-g="${g1}" aria-expanded="true"`));
  assert.match(bar3d, new RegExp(`data-pl="fgroup" data-g="${g2}" aria-expanded="false"`));
  assert.ok(bar3d.indexOf(`data-f="${f2}"`) < bar3d.indexOf(`data-f="${f1}"`), '3D active group lists top layer first');
  assert.match(bar3d, /data-pl="flownew">\+ New layer/);
  assert.match(bar3d, /data-pl="groupnew">\+ New group/);
  assert.match(layersHint({ d, layers: { ...DEFAULT_LAYERS, on: true, mode: '3d', added: 'Review pass' } }, s), /Added &quot;Review pass&quot;\. Switch to 2D and press F to click its lines\./);
});

test('3D base card chips carry name and job for hover, trace hit paths stay clickable, and 3D card window is read-only', () => {
  const { d, g1 } = multiFlowDesign();
  d.cards[0] = {
    ...d.cards[0],
    method: 'Knowledge Desk',
    job: 'Answer questions',
    was: 'AutomatU > Answer questions > Knowledge Desk',
    boxes: ['h:AutomatU/1/45.21 Build Planner'],
    cited: { 'h:AutomatU/1/45.21 Build Planner': 'claude' },
    protocols: [{ id: 'p1', kind: 'MCP', role: 'server', name: 'kdesk', tools: ['ask'], type: 'stdio', bearer: false, token: '' }],
  };
  const s = stackOf(d, g1, new Set(d.cards.map((c) => c.id)));
  const L3 = { ...DEFAULT_LAYERS, on: true, mode: '3d', group: g1 };
  const html = layersHtml({ d, layers: L3 }, s, routesOf(d));
  assert.match(html, /class="pl-chip" data-cid="a" tabindex="0" role="button"[^>]*title="Knowledge Desk — Answer questions\. Double-click to read\."/);
  assert.match(html, /<button type="button" class="pl-lname" data-pl="layer"/);
  assert.match(html, /<path class="hit" d="/);

  const P = { d, cards: [], sel: 'a', port: 'p1', layers: L3 };
  const protoWin = windowHtml({ ...P, ribbon: 'protocols' });
  assert.match(protoWin, /Viewing only in 3D\. Switch to 2D to edit\./);
  assert.doesNotMatch(protoWin, /data-pl="protocol"|data-pl="unprotocol"|data-ptf="connect"/);
  assert.match(protoWin, /<select data-ptf="role"[^>]*disabled/);
  assert.match(protoWin, /<textarea data-ptf="tools"[^>]*readonly/);

  const boxWin = windowHtml({ ...P, ribbon: 'boxes' });
  assert.match(boxWin, /data-pl="box"[^>]*>Open</, 'cited boxes can still be opened in read-only mode');
  assert.doesNotMatch(boxWin, /data-pl="uncite"|data-plbox/, 'cannot cite or remove boxes in 3D');

  const infoWin = windowHtml({ ...P, ribbon: 'info' });
  assert.match(infoWin, /<input data-plf="method"[^>]*readonly/);
  assert.doesNotMatch(infoWin, /data-pl="cut"|data-pl="swap"|data-pl="drop"|data-plf="connect"/);
});

test('each layer carries the cards its own lines join, so an isolated layer reads as a whole diagram', () => {
  const { d, g1, f1, f2 } = multiFlowDesign();
  const stack = stackOf(d, g1, new Set(['a', 'b', 'c', 'd', 'idle']));
  const html = layersHtml({ d, layers: { ...DEFAULT_LAYERS, only: f2 } }, stack, routesOf(d));
  const plane = (f) => html.split('<div class="pl-plane flow').find((x) => x.includes(`data-f="${f}" data-lvl`)) || '';
  const onLayer = (f) => [...plane(f).matchAll(/pl-chip on-layer[^"]*" data-cid="([^"]+)"/g)].map((m) => m[1]).sort();
  assert.deepEqual(onLayer(f1), ['a', 'b', 'c'], 'First flow joins a, b and c');
  assert.deepEqual(onLayer(f2), ['a', 'b', 'd'], 'Second flow joins a, b and d');
  assert.ok(!/on-layer[^"]*" data-cid="idle"/.test(html), 'a card no flow of the group touches stays on the base only');
  assert.equal((html.match(/pl-chip(?! on-layer)[^"]*" data-cid="idle"/g) || []).length, 1, 'the base still holds every card of the place');
});

test('a group whose flow reaches this place through a tunnel still moves the stack to where most of its cards are', () => {
  let d = {
    id: 3, name: 'Jump', regions: [], kinds: [], flows: [], groups: [], tunnels: [],
    cards: [card('gitx', 0, 0), card('main', 400, 0), card('in1', 5400, 0), card('in2', 5800, 0), card('in3', 6200, 0)],
    lines: [{ a: 'main', b: 'gitx' }, { a: 'in1', b: 'in2' }, { a: 'in2', b: 'in3' }],
  };
  d = addTunnel(d, { x: 800, y: 40 }, { x: 5000, y: 40 }).d;
  const entered = enter(d, 'gitx', '', 't1', 0);
  d = joinFar(entered.d, (l) => same(l, entered.l.a, entered.l.b, '', '', unitOf(entered.l)), 'in1');
  const r = addGroup(d, 'GitX'); d = r.d;
  const f = addFlow(d, 'Asks why', r.id); d = f.d;
  d = step(step(step(d, f.id, is('gitx', 'in1', 't1')), f.id, is('in1', 'in2')), f.id, is('in2', 'in3'));
  assert.ok(stackOf(d, r.id, new Set(['gitx', 'main'])).layers[0].lines.length, 'the group has a line in the main place, through the tunnel');
  const pt = placeForGroup(d, r.id);
  assert.ok(pt && pt.x > 5000, 'yet its place is the far one');
});
