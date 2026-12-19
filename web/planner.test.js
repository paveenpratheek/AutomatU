/* The Build Planner's cards, designs and drawing, with no page (box 45). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { H, ROW, W, addProtocol, byJob, cardsHtml, copyOf, cut, dropCard, dropProtocol, findCards, fitTo, freeSpot, heightOf, join, libraryHtml, linePath,
  linesHtml, looksSecret, matches, pathOf, place, protocolSaid, refOf, requestText, setCard, setProtocol, sideHtml, windowHtml, swapCard, swaps, words } from './planner.js';

const HYBRID = { id: 1, project: 'Finder', job: 'Search', method: 'Hybrid', tools: 'BM25 + vectors', works_on: 'documents', takes: ['question'], gives: ['passages'], finds: ['semantic search'], boxes: ['h:Finder/tm-1/3. Search'] };
const RULES = { id: 2, project: 'Asker', job: 'search', method: 'By rules', works_on: 'database tables', takes: ['question'], gives: ['rows'], finds: ['structured data retrieval'], boxes: [] };
const CITED = { id: 3, project: 'Finder', job: 'Answer', method: 'Cited', takes: ['Passages'], gives: ['answer'] };
const LIB = [HYBRID, RULES, CITED];
const empty = () => ({ id: 9, name: 'My RAG', rev: 1, cards: [], lines: [] });
function two() {
  const a = place(empty(), HYBRID), b = place(a.d, CITED);
  return { d: join(b.d, a.id, b.id), a: a.id, b: b.id };
}

test('a card is named by its path, and found by what it is for', () => {
  assert.equal(pathOf(HYBRID), 'Finder > Search > Hybrid > BM25 + vectors');
  assert.equal(pathOf(CITED), 'Finder > Answer > Cited');
  assert.deepEqual(findCards(LIB, 'structured data').map((c) => c.id), [2]);
  assert.deepEqual(findCards(LIB, 'structured vectors'), []);
  assert.equal(findCards(LIB, '  ').length, 3);
  assert.deepEqual(byJob(LIB).map((g) => [g.job, g.cards.length]), [['Search', 2], ['Answer', 1]], 'one job however it is typed');
});

test('an imported card is a copy: changing it leaves the library alone', () => {
  const { d, id } = place(empty(), HYBRID);
  const next = setCard(d, id, { method: 'Vectors only', gives: ['hits'] });
  next.cards[0].takes.push('filter');
  assert.equal(next.cards[0].was, 'Finder > Search > Hybrid > BM25 + vectors');
  assert.deepEqual([HYBRID.method, HYBRID.gives, HYBRID.takes], ['Hybrid', ['passages'], ['question']]);
});

test('cards land where there is room, and a removed card takes its lines', () => {
  let d = empty();
  for (let i = 0; i < 7; i++) d = place(d, LIB[i % 3]).d;
  for (const a of d.cards) for (const b of d.cards) if (a !== b) assert.ok(Math.abs(a.x - b.x) >= W || Math.abs(a.y - b.y) >= H);
  assert.equal(new Set(d.cards.map((c) => c.id)).size, 7);
  assert.notDeepEqual(freeSpot([{ x: 10, y: 10 }]), { x: 0, y: 0 });
  const t = two();
  assert.deepEqual(dropCard(t.d, t.a).lines, []);
});

test('a line is drawn once, never to itself, and can be removed', () => {
  const { d, a, b } = two();
  assert.equal(join(d, a, b), d);
  assert.equal(join(d, a, a), d);
  assert.deepEqual(join(d, b, a).lines.length, 2, 'back again is another line');
  assert.deepEqual(cut(d, a, b).lines, []);
});

test('a line whose ends do not match is marked, and one that cannot be judged is not', () => {
  assert.equal(matches(HYBRID, CITED), true, 'case does not matter');
  assert.equal(matches(RULES, CITED), false);
  assert.equal(matches(RULES, { takes: [] }), null);
  const { d, a } = two();
  assert.doesNotMatch(linesHtml(d), /pl-line bad/);
  const swapped = swapCard(d, a, RULES);
  assert.match(linesHtml(swapped), /pl-line bad.*gives rows, takes Passages/);
});

test('a line goes side to side, or top to bottom when the next card is not to the right', () => {
  const ends = (d) => { const n = d.match(/-?[\d.]+/g).map(Number); return [n.slice(0, 2), n.slice(-2)]; };
  const a = { x: 0, y: 0 };
  assert.deepEqual(ends(linePath(a, { x: 400, y: 200 })), [[W, H / 2], [392, 200 + H / 2]]);
  assert.deepEqual(ends(linePath(a, { x: -300, y: 200 })), [[W / 2, H], [-300 + W / 2, 198]], 'under it: bottom to top');
  assert.deepEqual(ends(linePath(a, { x: 0, y: -200 })), [[W / 2, 0], [W / 2, -200 + H + 2]], 'over it: top to bottom');
});

test('a swap keeps the place and the lines, among cards of the same job', () => {
  const { d, a } = two();
  assert.deepEqual(swaps(LIB, d.cards[0]).map((c) => c.id), [2]);
  const s = swapCard(d, a, RULES), c = s.cards[0];
  assert.deepEqual([c.id, c.x, c.y, c.card, c.was], [a, d.cards[0].x, d.cards[0].y, 2, 'Asker > search > By rules']);
  assert.deepEqual(s.lines, d.lines);
});

test('a protocol is put on a card, and a line leaves by it', () => {
  const t = two(), r = addProtocol(t.d, t.a, 'MCP'), q = addProtocol(r.d, t.a, 'A2A');
  const card = q.d.cards[0];
  assert.deepEqual(card.protocols.map((p) => [p.id, p.kind, p.type]), [['p1', 'MCP', 'stdio'], ['p2', 'A2A', '']]);
  assert.equal(heightOf(card), H + 2 * ROW);
  let d = join(join(q.d, t.a, t.b, 'p1'), t.a, t.b, 'p1');
  assert.deepEqual(d.lines, [{ a: t.a, b: t.b }, { a: t.a, b: t.b, p: 'p1' }], 'beside the plain line, and once');
  assert.match(linePath(d.cards[0], d.cards[1], 'p1'), new RegExp(`^M${W} ${H + ROW / 2} `), 'it starts at the protocol');
  assert.deepEqual(cut(d, t.a, t.b).lines, [{ a: t.a, b: t.b, p: 'p1' }]);
  assert.deepEqual(dropProtocol(d, t.a, 'p1').lines, [{ a: t.a, b: t.b }], 'a removed protocol takes its lines');
  assert.equal(addProtocol(dropProtocol(d, t.a, 'p1'), t.a, 'MCP').p, 'p1');
  d = { ...d, cards: [{ ...d.cards[0], gives: ['rows'] }, d.cards[1]], lines: [{ a: t.a, b: t.b, p: 'p1' }] };
  assert.doesNotMatch(linesHtml(d), /pl-line bad/, 'joined over a protocol, nothing is compared');
  assert.match(linesHtml(d), /Hybrid to Cited through MCP/);
});

test('an MCP has its type, tools and token; over stdio it takes no token', () => {
  const t = two();
  let d = addProtocol(t.d, t.a, 'MCP').d;
  const open = () => windowHtml({ d, sel: t.a, ribbon: 'protocols', port: 'p1', cards: LIB });
  assert.match(open(), /runs on your PC, so it needs no bearer token/);
  assert.doesNotMatch(open(), /data-ptf="token"/);
  d = setProtocol(d, t.a, 'p1', { type: 'http', bearer: true, token: 'ASKER_TOKEN', tools: ['ask', 'read'] });
  assert.equal(protocolSaid(d.cards[0].protocols[0]), 'Streamable · 2 tools · token');
  assert.match(open(), /data-ptf="token" value="ASKER_TOKEN"/);
  assert.match(open(), /Connect through MCP to/);
  d = setProtocol(d, t.a, 'p1', { type: 'stdio' });
  assert.deepEqual([d.cards[0].protocols[0].bearer, d.cards[0].protocols[0].token], [false, '']);
  assert.match(windowHtml({ d, sel: t.a, port: null, cards: LIB }), /aria-selected="true"[^>]*>Protocols.*data-ptf/, 'it opens on its protocols, the first one shown');
  assert.match(windowHtml({ d, sel: t.b, ribbon: 'protocols', cards: LIB }), /no protocol yet/);
});

test('a token itself is told from the name of its place', () => {
  for (const t of ['ab12'.repeat(8), 'Bearer ' + 'ab12'.repeat(8), 'AU-' + '2345-6789']) assert.ok(looksSecret(t), t);
  for (const t of ['AUTOMATU_WORKDESKS_TOKEN_2', 'work-desks/secrets/tokens.json, automatu', 'AU-XXXX-XXXX', "the user's password manager", '']) assert.ok(!looksSecret(t), t);
});

test('a card that grows moves down the ones it would cover', () => {
  let d = { ...empty(), cards: [{ ...copyOf(HYBRID, 'a', { x: 0, y: 0 }) }, copyOf(CITED, 'b', { x: 20, y: H + 10 }), copyOf(CITED, 'c', { x: 20, y: 2 * H + 20 }), copyOf(CITED, 'z', { x: 500, y: 60 })] };
  d = addProtocol(d, 'a', 'MCP').d;
  const [a, b, c, z] = d.cards;
  assert.ok(b.y >= a.y + heightOf(a) && c.y >= b.y + H);
  assert.equal(z.y, 60, 'a card beside it stays');
});

test('a card for a whole project is named once and brings its protocols, which are a copy', () => {
  const desks = { id: 7, project: 'Desks', job: 'System', method: 'Desks', protocols: [{ id: 'p1', kind: 'MCP', type: 'http', tools: ['ask'], bearer: false, token: '' }] };
  assert.equal(pathOf(desks), 'System > Desks');
  assert.deepEqual(findCards([desks, ...LIB], 'mcp ask').map((c) => c.id), [7]);
  const { d, id } = place(empty(), desks);
  d.cards[0].protocols[0].tools.push('more');
  assert.deepEqual(desks.protocols[0].tools, ['ask']);
  const two = join(place(d, CITED).d, id, 'c2', 'p1');
  assert.deepEqual(swapCard(two, id, HYBRID).lines, [{ a: id, b: 'c2' }], 'swapped for one with no MCP, the line leaves the card itself');
  assert.deepEqual(swapCard(two, id, { ...desks, protocols: [{ ...desks.protocols[0], id: 'p9' }] }).lines, [{ a: id, b: 'c2', p: 'p9' }]);
});

test('what is typed in a card shows as text, never as page', () => {
  const evil = '<img src=x onerror=alert(1)>"\'';
  const d = { ...empty(), name: evil, cards: [{ ...copyOf(HYBRID, 'c1', { x: 0, y: 0 }), job: evil, method: evil, tools: evil, works_on: evil, gives: [evil], takes: [evil], was: evil, boxes: ['h:C/tm-1/' + evil],
    protocols: [{ id: evil, kind: 'MCP', type: 'http', tools: [evil], bearer: true, token: evil }] }] };
  const P = { d, sel: 'c1', port: evil, cards: [{ ...HYBRID, job: evil, method: evil, finds: [] }], designs: [{ id: 9, name: evil, cards: 1 }], q: '' };
  for (const html of [cardsHtml(P), windowHtml(P), windowHtml({ ...P, ribbon: 'info' }), libraryHtml(P), sideHtml(P), linesHtml({ ...d, cards: d.cards.concat({ ...d.cards[0], id: 'c2' }), lines: [{ a: 'c1', b: 'c2' }] })]) assert.doesNotMatch(html, /<img/);
});

test('Info holds all of a card but its protocols: names, connections, swaps and plan boxes', () => {
  const { d, a } = two(), html = windowHtml({ d, sel: a, ribbon: 'info', cards: LIB });
  assert.match(html, /data-plf="method" value="Hybrid"/);
  assert.doesNotMatch(html, /Add MCP/);
  assert.match(html, /From <span>Finder &gt; Search &gt; Hybrid/);
  assert.match(html, /<i>to<\/i><span>Cited/);
  assert.match(html, /data-pl="swap" data-id="2"/);
  assert.match(html, /data-ref="h:Finder\/tm-1\/3. Search"[^>]*>3. Search</);
  assert.doesNotMatch(html, /Connect to/, 'nothing left to connect to');
  assert.equal(windowHtml({ d, sel: null, cards: LIB }), '');
});

test('the view shows every card, and an empty library says why', () => {
  const v = fitTo([{ x: -500, y: 0 }, { x: 1500, y: 900 }], 800, 600);
  assert.ok(v.z < 1 && v.tx + -500 * v.z >= 0 && v.tx + (1500 + W) * v.z <= 800);
  assert.equal(fitTo([{ x: 0, y: 0 }], 800, 600).z, 1, 'never larger than life');
  assert.match(libraryHtml({ cards: [], q: '' }), /An agent adds the cards/);
  assert.match(libraryHtml({ cards: LIB, q: 'zzz' }), /No card holds/);
  assert.match(libraryHtml({ cards: LIB, q: '' }), /disabled/, 'with no design open there is nowhere to add to');
});

test('small readers', () => {
  assert.deepEqual(words(' question, , passages '), ['question', 'passages']);
  assert.deepEqual(refOf('h:Work Desks/tm-1/K1. The index / more'), { canvas: 'Work Desks', totem: 'tm-1', box: 'K1. The index / more' });
  assert.equal(refOf('nothing'), null);
  assert.match(requestText('My RAG'), /design tool \(name: "My RAG"\).*Change nothing/);
});
