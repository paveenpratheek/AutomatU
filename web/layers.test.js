/* 3D Layers view: deterministic middle-out stack, single home per card,
   signed vertical risers, tunnel shafts, HTML/SVG drawing, cap at 12,
   empty states, and escaping (box 45.21, t-c1c1bdcfe0). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DEFAULT_LAYERS, MAX_LAYERS, clampLayers, fitStack, flatMatch, layersBarHtml, layersBtnHtml, layersHint, layersHtml, middleOut, pickGroup, placeForGroup, stackOf } from './layers.js';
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

test('middle-out order for 1, 2, 3, 4 and 5 layers places busiest in the middle and lists the bar top to bottom', () => {
  /* Build a design with 5 flows having 5, 4, 3, 2, 1 distinct cards, added in scrambled flow order. */
  const ids = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6'];
  const makeN = (specs) => {
    let d = {
      id: 10,
      name: 'Middle-out',
      cards: ids.map((id, i) => card(id, i * 300, 0)),
      regions: [],
      kinds: [],
      lines: [
        { a: 'c1', b: 'c2' },
        { a: 'c2', b: 'c3' },
        { a: 'c3', b: 'c4' },
        { a: 'c4', b: 'c5' },
        { a: 'c5', b: 'c6' },
      ],
      flows: [],
      groups: [],
      tunnels: [],
    };
    let r = addGroup(d, 'G'); d = r.d; const g = r.id;
    for (const [name, edges] of specs) {
      r = addFlow(d, name, g); d = r.d;
      for (const [a, b] of edges) d = step(d, r.id, is(a, b));
    }
    return { d, g };
  };
  const A = ['A5', [['c1', 'c2'], ['c2', 'c3'], ['c3', 'c4'], ['c4', 'c5'], ['c5', 'c6']]]; // 6 cards
  const B = ['B4', [['c1', 'c2'], ['c2', 'c3'], ['c3', 'c4'], ['c4', 'c5']]];              // 5 cards
  const C = ['C3', [['c1', 'c2'], ['c2', 'c3'], ['c3', 'c4']]];                            // 4 cards
  const D = ['D2', [['c1', 'c2'], ['c2', 'c3']]];                                          // 3 cards
  const E = ['E1', [['c1', 'c2']]];                                                        // 2 cards
  const place = new Set(ids);

  assert.deepEqual(stackOf(...Object.values(makeN([A])), place).layers.map((x) => [x.name, x.level]), [['A5', 1]]);
  assert.deepEqual(stackOf(...Object.values(makeN([B, A])), place).layers.map((x) => [x.name, x.level]), [['A5', 1], ['B4', 2]]);
  assert.deepEqual(stackOf(...Object.values(makeN([C, A, B])), place).layers.map((x) => [x.name, x.level]), [['C3', 1], ['A5', 2], ['B4', 3]]);
  assert.deepEqual(stackOf(...Object.values(makeN([D, B, A, C])), place).layers.map((x) => [x.name, x.level]), [['C3', 1], ['A5', 2], ['B4', 3], ['D2', 4]]);

  const five = makeN([E, C, A, D, B]);
  const s5 = stackOf(five.d, five.g, place);
  assert.equal(s5.midLevel, 3);
  assert.deepEqual(s5.layers.map((x) => [x.name, x.level]), [
    ['E1', 1],
    ['C3', 2],
    ['A5', 3],
    ['B4', 4],
    ['D2', 5],
  ]);
  /* Right Layers bar lists top to bottom in the same order: D2, B4, A5, C3, E1. */
  const bar = layersBarHtml({ d: five.d, gopen: new Map(), layers: { ...DEFAULT_LAYERS, on: true, mode: '3d', group: five.g } }, s5);
  const pos = ['D2', 'B4', 'A5', 'C3', 'E1'].map((n) => bar.indexOf(`>${n}<`));
  assert.ok(pos.every((p) => p > 0) && pos.every((p, i) => i === 0 || pos[i - 1] < p), 'bar matches stack top to bottom');

  /* Ties break by original group flow order. */
  assert.deepEqual(
    middleOut([{ name: 'first', cardCount: 3 }, { name: 'second', cardCount: 3 }, { name: 'third', cardCount: 3 }]).map((x) => x.name),
    ['third', 'first', 'second'],
  );
});

test('every card appears once in the HTML, base holds only untouched cards, and each card homes nearest the middle', () => {
  /* 3 layers: C (2 cards, lvl 1), A (4 cards, lvl 2 middle), B (3 cards, lvl 3).
     - cMid: touched by A and B -> homes on A (dist 0 < dist 1)
     - cTie: touched by C (lvl 1, dist 1, 2 cards) and B (lvl 3, dist 1, 3 cards) -> homes on B (tie: more cards)
     - cLow: touched only by C -> homes on C (lvl 1)
     - cIdle: touched by no layer -> stays on base (lvl 0) */
  let d = {
    id: 11,
    name: 'Homes',
    cards: [card('c1', 0), card('c2', 300), card('cMid', 600), card('cTie', 900), card('cLow', 1200), card('cHigh', 1500), card('cIdle', 0, 260)],
    regions: [],
    kinds: [{ id: 'k1', name: 'Vectors', color: 'blue', dash: 'dot' }],
    lines: [
      { a: 'c1', b: 'c2' },
      { a: 'c2', b: 'cMid' },
      { a: 'cMid', b: 'cHigh', k: 'k1' },
      { a: 'cHigh', b: 'cTie', k: 'k1' },
      { a: 'cLow', b: 'cTie' },
    ],
    flows: [],
    groups: [],
    tunnels: [],
  };
  let r = addGroup(d, 'G'); d = r.d; const g = r.id;
  r = addFlow(d, 'Low', g); d = r.d; const fLow = r.id;      // cLow, cTie (2 cards) -> lvl 1
  r = addFlow(d, 'Mid', g); d = r.d; const fMid = r.id;      // c1, c2, cMid, cHigh (4 cards) -> lvl 2
  r = addFlow(d, 'High', g); d = r.d; const fHigh = r.id;    // cMid, cHigh, cTie (3 cards) -> lvl 3
  d = step(d, fLow, is('cLow', 'cTie'));
  d = step(step(step(d, fMid, is('c1', 'c2')), fMid, is('c2', 'cMid')), fMid, is('cMid', 'cHigh'));
  d = step(step(d, fHigh, is('cMid', 'cHigh')), fHigh, is('cHigh', 'cTie'));

  const allIds = d.cards.map((c) => c.id);
  const s = stackOf(d, g, new Set(allIds));
  assert.deepEqual(s.layers.map((x) => [x.id, x.level]), [[fLow, 1], [fMid, 2], [fHigh, 3]]);
  assert.equal(s.midLevel, 2);
  assert.equal(s.homeOf.get('cMid'), 2, 'nearest middle wins');
  assert.equal(s.homeOf.get('cHigh'), 2, 'nearest middle wins');
  assert.equal(s.homeOf.get('cTie'), 3, 'equidistant tie breaks toward the layer with more cards (High 3 > Low 2)');
  assert.equal(s.homeOf.get('cLow'), 1);
  assert.equal(s.homeOf.get('cIdle'), 0, 'untouched card stays on base');
  assert.deepEqual(s.baseCards.map((c) => c.id), ['cIdle']);

  const html = layersHtml({ d, layers: { ...DEFAULT_LAYERS, on: true, mode: '3d', group: g } }, s, routesOf(d));
  for (const cid of allIds) {
    const hits = html.match(new RegExp(`class="pl-chip[^"]*"[^>]*data-cid="${cid}"`, 'g')) || [];
    assert.equal(hits.length, 1, `card ${cid} must appear exactly once in the HTML`);
  }
  const baseSection = html.split('<div class="pl-plane flow')[0];
  assert.match(baseSection, /data-cid="cIdle"/);
  for (const cid of allIds.filter((x) => x !== 'cIdle')) {
    assert.doesNotMatch(baseSection, new RegExp(`data-cid="${cid}"`), `touched card ${cid} must not duplicate on base`);
  }
});

test('a riser runs from the trace layer to the card home level with the right sign, kind colour/dash, and arrowhead at the card', () => {
  /* 3 layers: Low (lvl 1: cLow -> cTie[home 3]), Mid (lvl 2: c1 -> c2 -> cMid -> cHigh), High (lvl 3: cMid[home 2] -> cHigh[home 2] -> cTie[home 3]).
     - Low has cLow -> cTie: end b (cTie, home 3) produces UP riser (from 1 to 3, delta +2) with arrowhead.
     - High has cMid -> cHigh (kind k1 blue/dot): end a (cMid, home 2) produces DOWN riser (from 3 to 2, delta -1, no arrow),
       end b (cHigh, home 2) produces DOWN riser (from 3 to 2, delta -1, WITH arrow, blue/dot),
       and cHigh -> cTie produces DOWN riser at end a (cHigh, home 2, delta -1). */
  let d = {
    id: 12,
    name: 'Risers',
    cards: [card('c1', 0), card('c2', 300), card('cMid', 600), card('cHigh', 900), card('cTie', 1200), card('cLow', 1500)],
    regions: [],
    kinds: [{ id: 'k1', name: 'Vectors', color: 'blue', dash: 'dot' }],
    lines: [
      { a: 'c1', b: 'c2' },
      { a: 'c2', b: 'cMid' },
      { a: 'cMid', b: 'cHigh', k: 'k1' },
      { a: 'cHigh', b: 'cTie', k: 'k1' },
      { a: 'cLow', b: 'cTie' },
    ],
    flows: [],
    groups: [],
    tunnels: [],
  };
  let r = addGroup(d, 'G'); d = r.d; const g = r.id;
  r = addFlow(d, 'Low', g); d = r.d; const fLow = r.id;
  r = addFlow(d, 'Mid', g); d = r.d; const fMid = r.id;
  r = addFlow(d, 'High', g); d = r.d; const fHigh = r.id;
  d = step(d, fLow, is('cLow', 'cTie'));
  d = step(step(step(d, fMid, is('c1', 'c2')), fMid, is('c2', 'cMid')), fMid, is('cMid', 'cHigh'));
  d = step(step(d, fHigh, is('cMid', 'cHigh')), fHigh, is('cHigh', 'cTie'));

  const s = stackOf(d, g, new Set(d.cards.map((c) => c.id)));
  const upRiser = s.risers.find((x) => x.layer === fLow && x.card === 'cTie' && x.end === 'b');
  assert.ok(upRiser, 'Low->cTie gets an upward riser');
  assert.deepEqual([upRiser.from, upRiser.to, upRiser.delta], [1, 3, 2]);

  const downA = s.risers.find((x) => x.layer === fHigh && x.card === 'cMid' && x.end === 'a');
  const downB = s.risers.find((x) => x.layer === fHigh && x.card === 'cHigh' && x.end === 'b');
  assert.ok(downA && downB);
  assert.deepEqual([downA.from, downA.to, downA.delta], [3, 2, -1]);
  assert.deepEqual([downB.from, downB.to, downB.delta, downB.kind && downB.kind.color, downB.kind && downB.kind.dash], [3, 2, -1, 'blue', 'dot']);

  const html = layersHtml({ d, layers: { ...DEFAULT_LAYERS, on: true, mode: '3d', group: g } }, s, routesOf(d));
  assert.doesNotMatch(html, /class="pl-pin|class="pl-via/, 'pins and vias are replaced by risers');
  assert.match(html, new RegExp(`class="pl-riser up to-card" data-layer="${fLow}" data-cid="cTie" data-end="b" data-from="1" data-to="3" data-delta="2"[^>]*><svg[^>]*><line x1="50%" y1="0%" x2="50%" y2="100%" marker-end="url\\(#pl3-arr\\)"`));
  assert.match(html, new RegExp(`class="pl-riser down kind to-card" data-layer="${fHigh}" data-cid="cHigh" data-end="b" data-from="3" data-to="2" data-delta="-1"[^>]*--c:#2E6FB7;--d:[^>]*><svg[^>]*><line x1="50%" y1="100%" x2="50%" y2="0%" marker-end="url\\(#pl3-arr-blue\\)"`));
  assert.match(html, new RegExp(`class="pl-riser down kind from-card" data-layer="${fHigh}" data-cid="cMid" data-end="a" data-from="3" data-to="2" data-delta="-1"`));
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
  assert.equal(s.midLevel, 6);
  assert.equal(s.layers[s.midLevel - 1].name, 'Flow 1', 'busiest / first tied flow sits in the middle');
  assert.equal(s.layers[11].name, 'Flow 12', '12th tied flow lands at the top');
  assert.equal(s.layers[0].name, 'Flow 11', '11th tied flow lands at the bottom');
  const bar = layersBarHtml({ d, layers: { ...DEFAULT_LAYERS, on: true, mode: '3d', group: g } }, s);
  assert.match(bar, /3 more layers left out.*Split this group/i);
  assert.ok(bar.indexOf('>Flow 12<') < bar.indexOf('>Flow 1<') && bar.indexOf('>Flow 1<') < bar.indexOf('>Flow 11<'), 'right bar lists layers top to bottom in middle-out order');
});

test('a flow with no lines is an empty layer with its name, and a group with no flows says so in plain words', () => {
  let d = { id: 4, name: 'Empty', cards: [card('a', 0), card('b', 400)], lines: [{ a: 'a', b: 'b' }], flows: [], groups: [], regions: [], tunnels: [], kinds: [] };
  let r = addGroup(d, 'G1'); d = r.d; const g1 = r.id;
  r = addGroup(d, 'EmptyGroup'); d = r.d; const g2 = r.id;
  r = addFlow(d, 'No lines yet', g1); d = r.d;
  const s1 = stackOf(d, g1, new Set(['a', 'b']));
  assert.equal(s1.layers.length, 1);
  assert.deepEqual([s1.layers[0].name, s1.layers[0].lines.length, s1.risers.length, s1.baseCards.length], ['No lines yet', 0, 0, 2]);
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
  assert.deepEqual(clampLayers({ rx: 99, rz: -220, spread: 10 }), { ...DEFAULT_LAYERS, mode: '2d', rx: 85, rz: -180, spread: 40 });
  assert.equal(clampLayers({ rx: -15 }).rx, 0, 'rx goes all the way down to 0 deg for a direct top-down view');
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
  /* flatMatch aligns the collapsed 3D stack center over the exact 2D board screen pixels. */
  const flat = flatMatch({ bounds: { x: 100, y: 200, w: 600, h: 400 } }, { tx: 300, ty: 200, z: 0.5 }, 1000, 800);
  assert.deepEqual(flat, { z: 0.5, tx: 0, ty: 0 });
  assert.equal(flatMatch(s, null, 1000, 800), null);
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
  assert.match(html, /class="pl-chip on-layer" data-pl="chip" data-cid="a" data-layer="f1" tabindex="0" role="button"[^>]*title="Knowledge Desk — Answer questions\. Double-click to read\."/);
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

test('isolating a layer keeps its own cards, the cards it reaches on other levels, and its risers visible while everything else fades', () => {
  const { d, g1, f1, f2 } = multiFlowDesign();
  const all = ['a', 'b', 'c', 'd', 'idle'];
  const stack = stackOf(d, g1, new Set(all));
  /* f1 is level 1 (middle of 2): owns a, b, c. f2 is level 2: owns d and reaches a, b via risers down to level 1. idle stays on base. */
  const html = layersHtml({ d, layers: { ...DEFAULT_LAYERS, on: true, mode: '3d', group: g1, only: f2 } }, stack, routesOf(d));
  for (const cid of all) {
    const hits = html.match(new RegExp(`class="pl-chip[^"]*"[^>]*data-cid="${cid}"`, 'g')) || [];
    assert.equal(hits.length, 1, `card ${cid} appears once`);
  }
  const chipCls = (cid) => (html.match(new RegExp(`class="(pl-chip[^"]*)"[^>]*data-cid="${cid}"`)) || [])[1] || '';
  assert.ok(!chipCls('d').includes('dim') && !chipCls('d').includes('reached'), 'own card d stays visible on the isolated layer');
  assert.ok(chipCls('a').includes('reached') && !chipCls('a').includes('dim'), 'reached card a on layer 1 stays visible');
  assert.ok(chipCls('b').includes('reached') && !chipCls('b').includes('dim'), 'reached card b on layer 1 stays visible');
  assert.ok(chipCls('c').includes('dim'), 'unreached card c on layer 1 fades');
  assert.ok(chipCls('idle').includes('dim'), 'untouched base card idle fades');

  /* f2 risers stay visible (not dim). */
  const f2Risers = html.match(new RegExp(`class="pl-riser[^"]*" data-layer="${f2}"`, 'g')) || [];
  assert.ok(f2Risers.length >= 2);
  assert.ok(f2Risers.every((x) => !x.includes(' dim')), 'isolated layer risers stay visible');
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
