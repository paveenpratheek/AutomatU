/* The Build Planner's cards, designs and drawing, with no page (box 45). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { H, ROW, W, addProtocol, against, copyName, endsAt, spaceHint, byJob, cardsHtml, copyOf, cut, dropCard, dropProtocol, duplicate, findCards, fitTo, freeSpot, heightOf, join, libraryHtml,
  linesHtml, looksSecret, matches, menuHtml, moreHtml, pathOf, place, protocolSaid, refOf, requestText, roomFor, routesOf, setCard, setProtocol, sideHtml, windowHtml, swapCard, swaps, words } from './planner.js';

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

test('a line is worked out from where its cards are, and only a held card moves its own', () => {
  const card = (id, x, y) => ({ id, x, y, method: id, job: 'j', protocols: [] });
  const d = { cards: [card('a', 0, 0), card('b', 400, 0), card('c', 0, 300), card('e', 400, 300)], lines: [{ a: 'a', b: 'b' }, { a: 'c', b: 'e' }] };
  const was = routesOf(d);
  assert.deepEqual(was[0].points, [[W, H / 2], [400, H / 2]], 'side to side, straight');
  assert.equal(routesOf({ ...d, name: 'renamed' }), was, 'nothing moved, so nothing is worked out again');
  const moved = { ...d, cards: d.cards.map((c) => (c.id === 'b' ? { ...c, y: 150 } : c)) }, held = routesOf(moved, ['b']);
  assert.equal(held[1], was[1], 'the other line is left as it was');
  assert.notDeepEqual(held[0], was[0]);
  assert.notEqual(routesOf(moved), held, 'let go, every line is worked out');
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
  assert.deepEqual(routesOf(d)[1].points[0], [W, d.cards[0].y + H + ROW / 2], 'it starts at the protocol');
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
  for (const html of [cardsHtml(P), windowHtml(P), windowHtml({ ...P, ribbon: 'info' }), windowHtml({ ...P, ribbon: 'boxes' }), menuHtml({ ...P, menu: { kind: 'cite', ref: 'h:C/tm-1/' + evil } }), libraryHtml(P), sideHtml(P), linesHtml({ ...d, cards: d.cards.concat({ ...d.cards[0], id: 'c2' }), lines: [{ a: 'c1', b: 'c2' }] })]) assert.doesNotMatch(html, /<img/);
});

test('Info holds all of a card but its protocols: names, connections and swaps', () => {
  const { d, a } = two(), html = windowHtml({ d, sel: a, ribbon: 'info', cards: LIB });
  assert.match(html, /data-plf="method" value="Hybrid"/);
  assert.doesNotMatch(html, /Add MCP/);
  assert.match(html, /From <span>Finder &gt; Search &gt; Hybrid/);
  assert.match(html, /<i>to<\/i><span>Cited/);
  assert.match(html, /data-pl="swap" data-id="2"/);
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

/* An agent that calls, AutomatU as host in the middle, and Knowledge Desk that answers. */
function chain() {
  let d = empty(), id = [];
  for (const role of ['client', 'host', 'server']) { const r = place(d, null); d = addProtocol(setCard(r.d, r.id, { method: role }), r.id, 'MCP', { role }).d; id.push(r.id); }
  d = { ...d, cards: d.cards.map((c, i) => ({ ...c, x: i * 400, y: 0 })) };
  return { d: join(join(d, id[0], id[1], 'p1', 'p1'), id[1], id[2], 'p1', 'p1'), id };
}

test('a client has one point, a server one on the other side, a host both', () => {
  const { d } = chain(), rows = cardsHtml({ d, sel: null }).split('class="pl-row"').slice(1);
  assert.deepEqual(rows.map((r) => [/pl-dot in"[^>]*data-p="p1"/.test(r), /pl-dot out"[^>]*data-p="p1"/.test(r)]), [[false, true], [true, true], [true, false]]);
  assert.match(rows[1], /<b>MCP host<\/b>/);
  const old = addProtocol(two().d, 'c1', 'MCP').d, row = cardsHtml({ d: old, sel: null }).split('class="pl-row"')[1];
  assert.ok(/pl-dot in"/.test(row) && /pl-dot out"/.test(row) && /<b>MCP<\/b>/.test(row), 'one with no role keeps both');
});

test('a line ends at a protocol, and goes with it', () => {
  const { d, id } = chain(), [a, b, c] = d.cards;
  assert.deepEqual(d.lines[0], { a: id[0], b: id[1], p: 'p1', q: 'p1' });
  const ends = (x) => [x.points[0], x.points.at(-1)];
  assert.deepEqual(ends(routesOf(d)[0]), [[a.x + W, a.y + H + ROW / 2], [b.x, b.y + H + ROW / 2]]);
  const back = { ...d, cards: [{ ...a, protocols: c.protocols }, b, c], lines: [{ a: b.id, b: a.id, p: 'p1', q: 'p1' }] };
  assert.deepEqual(ends(routesOf(back)[0])[1], [a.x, a.y + H + ROW / 2], 'the left side, though the card is behind');
  assert.equal(join(d, id[0], id[1], 'p1').lines.length, 3, 'one to the card itself is another line');
  assert.equal(cut(d, id[0], id[1], 'p1').lines.length, 2);
  assert.equal(cut(d, id[0], id[1], 'p1', 'p1').lines.length, 1);
  assert.deepEqual(dropProtocol(d, id[1], 'p1').lines, [], 'it takes the lines on both sides');
  const lib = { ...HYBRID, protocols: [{ id: 'p9', kind: 'MCP', role: 'host', tools: [] }] };
  assert.deepEqual(swapCard(d, id[1], lib).lines, [{ a: id[0], b: id[1], p: 'p1', q: 'p9' }, { a: id[1], b: id[2], p: 'p9', q: 'p1' }]);
  assert.deepEqual(swapCard(d, id[1], HYBRID).lines, [{ a: id[0], b: id[1], p: 'p1' }, { a: id[1], b: id[2], q: 'p1' }]);
  assert.deepEqual([endsAt(b, 'p1'), endsAt(a, 'p1'), endsAt(b, 'p7')], ['p1', '', ''], 'nothing ends at a client');
});

test('a line against a role stays and is marked with why', () => {
  const { d, id } = chain(), [a, b, c] = d.cards;
  assert.doesNotMatch(linesHtml(d), /pl-line bad/);
  assert.match(against(c, b, { p: 'p1', q: 'p1' }), /server and only answers/);
  assert.match(against(b, a, { p: 'p1', q: 'p1' }), /client and only calls/);
  assert.match(against(a, { ...b, protocols: [{ id: 'p1', kind: 'A2A', tools: [] }] }, { p: 'p1', q: 'p1' }), /do not speak/);
  const flipped = setProtocol(d, id[1], 'p1', { role: 'server' });
  assert.equal(flipped.lines.length, 2, 'changing a role removes no line');
  assert.match(linesHtml(flipped), /pl-line bad.*Make it a host/s);
  assert.match(windowHtml({ d: flipped, sel: id[1], ribbon: 'info', cards: [] }), /<i>through MCP server into its MCP server<\/i><em>host&#39;s MCP is a server/);
  assert.match(spaceHint({ d: flipped, sel: id[1], port: 'p1' }), /make it a host/);
});

test('the window gives an MCP its role first, and offers only ends that answer', () => {
  const { d, id } = chain(), open = (d, i) => windowHtml({ d, sel: id[i], port: 'p1', cards: [] });
  assert.match(open(d, 1), /Role<select data-ptf="role"[^>]*><option value="client">Client<\/option><option value="host" selected>Host/);
  const free = open({ ...d, lines: [] }, 1);
  assert.match(free, /value="c3\|p1">server, its MCP server</);
  assert.doesNotMatch(free, /value="c1\|p1"/, 'the agent is only a client');
  assert.match(free, /value="c1\|"/, 'its card can still be joined');
  assert.doesNotMatch(open({ ...d, lines: [] }, 2), /Connect through/, 'a server connects to nothing');
  assert.match(open(setProtocol(d, id[0], 'p1', { role: '' }), 0), /Not chosen/);
  assert.match(open(d, 0), /Tools it calls/);
  assert.match(libraryHtml({ d, cards: LIB, q: '' }), /data-kind="MCP" data-role="host"[^>]*><b>MCP host/);
});

test('a click on a line does nothing; its menu erases that line and marks it', () => {
  const { d, id } = chain(), menu = { kind: 'line', a: id[0], b: id[1], p: 'p1', q: 'p1' };
  const plain = linesHtml(d), open = linesHtml(d, { menu });
  assert.doesNotMatch(plain, /data-pl=|pl-line on/, 'nothing for a click to reach');
  assert.equal(open.split('pl-line on').length, 2, 'one line is marked');
  assert.match(open, /pl-line on.*?<title>client to host/);
  assert.match(menuHtml({ d, menu }), new RegExp(`data-pl="cut" data-a="${id[0]}" data-b="${id[1]}" data-p="p1" data-q="p1" data-u="">Erase<`));
  assert.equal(menuHtml({ d, menu: null }), '');
  assert.match(menuHtml({ d, menu: { kind: 'card' } }), /data-pl="twin">Duplicate<.*data-pl="drop"[^>]*>Remove</);
  assert.doesNotMatch(menuHtml({ d, menu: { ...menu, p: '"><img>' } }), /<img/);
});

test('a duplicate is a card of its own, beside the first in its region, with none of its lines', () => {
  const { d, id } = chain(), r = duplicate(d, id[1]), twin = r.d.cards.find((c) => c.id === r.id), was = d.cards[1];
  assert.equal(r.d.cards.length, 4);
  assert.deepEqual([twin.method, twin.protocols, r.d.lines], [was.method, was.protocols, d.lines]);
  assert.deepEqual([twin.x, twin.y], [was.x, was.y + heightOf(was) + 36], 'under it');
  twin.protocols[0].tools.push('ask');
  assert.deepEqual(was.protocols[0].tools, [], 'changing one leaves the other');
  const beside = duplicate({ ...d, regions: [{ id: 'r1', name: 'AutomatU', x: 380, y: -20, w: 600, h: 160 }], cards: [was] }, id[1]);
  assert.deepEqual([beside.d.cards[1].x, beside.d.cards[1].y], [was.x + W + 72, was.y], 'under it is outside the region');
  let tight = { ...d, lines: [], regions: [{ id: 'r1', name: 'AutomatU', x: 380, y: -20, w: 264, h: 160 }], cards: [was] };
  for (let i = 0; i < 2; i++) tight = duplicate(tight, id[1]).d;
  assert.deepEqual(tight.cards.map((c) => c.x - was.x), [0, 24, 48], 'no room: over its corner, and never exactly over another');
});

test('a space of another size fits a whole view again, and keeps the middle of one set by hand', () => {
  const was = { w: 800, h: 600 }, now = { w: 1200, h: 700 };
  assert.equal(roomFor({ z: 0.5, tx: 10, ty: 20, fit: true }, was, now), null, 'fitted: fit it again');
  const V = roomFor({ z: 0.5, tx: 10, ty: 20, fit: false }, was, now), mid = (v, r) => [(r.w / 2 - v.tx) / v.z, (r.h / 2 - v.ty) / v.z];
  assert.deepEqual(mid(V, now), mid({ z: 0.5, tx: 10, ty: 20 }, was));
  assert.equal(V.z, 0.5);
});

test("the dots beside the design's name hold Rename and Delete, on the page or in the full screen's bar", () => {
  const { d } = two(), menu = { kind: 'design' }, shut = moreHtml({ d }, false);
  assert.match(shut, /data-pl="more"[^>]*aria-expanded="false"[^>]*aria-label="More for My RAG"/);
  assert.doesNotMatch(shut, /Rename<|role="menu"/);
  assert.match(moreHtml({ d, menu }, false), /data-pl="rename">Rename<.*data-pl="delete"[^>]*>Delete</);
  assert.doesNotMatch(moreHtml({ d, menu }, true), /role="menu"/, 'one menu, where the name is seen');
  assert.match(moreHtml({ d, menu, full: true }, true), /role="menu"/);
  assert.equal(moreHtml({ d: null }, false), '');
  assert.doesNotMatch(moreHtml({ d, menu: { kind: 'card' } }, false), /role="menu"/);
  assert.doesNotMatch(moreHtml({ d: { ...d, name: '"><img>' } }, false), /<img/);
});

test('an ACP client starts an agent: one point each, and a line the other way is marked', () => {
  const card = (id, x, role, kind = 'ACP') => ({ id, x, y: 0, job: 'j', method: id, takes: [], gives: [], boxes: [], protocols: [{ id: 'p1', kind, role, name: '', type: 'stdio', tools: role === 'client' ? ['claude', 'agy'] : [], bearer: false, token: '' }] });
  const d = { cards: [card('app', 0, 'client'), card('claude', 400, 'agent'), card('gitx', 800, 'server', 'MCP')], lines: [{ a: 'app', b: 'claude', p: 'p1', q: 'p1' }] }, [app, claude, gitx] = d.cards, over = { p: 'p1', q: 'p1' };
  const row = (c) => cardsHtml({ d: { ...d, cards: [c] } }).split('pl-row')[1];
  assert.ok(/pl-dot out/.test(row(app)) && !/pl-dot in/.test(row(app)) && /<b>ACP client<\/b><span>stdio · claude, agy</.test(row(app)));
  assert.ok(/pl-dot in/.test(row(claude)) && !/pl-dot out/.test(row(claude)));
  assert.doesNotMatch(linesHtml(d), /pl-line bad/);
  assert.match(against(claude, app, over), /is an agent, which a client starts/);
  assert.match(against({ ...app, protocols: [{ ...app.protocols[0], role: '' }] }, app, over), /is a client, which starts the agent/);
  assert.equal(against(app, gitx, over), 'ACP and MCP do not speak to each other.');
  assert.deepEqual([endsAt(claude, 'p1'), endsAt(app, 'p1')], ['p1', '']);
  const open = (id) => windowHtml({ d, sel: id, port: 'p1', cards: [] });
  assert.match(open('app'), /value="client" selected>Client.*value="agent">Agent.*value="http">Streamable HTTP \(draft\).*Agents it starts/s);
  assert.doesNotMatch(open('app'), /value="host"|value="sse"/);
  assert.match(open('claude'), /Program it runs as/);
  assert.equal(addProtocol(d, 'gitx', 'ACP').d.cards[2].protocols[1].type, 'stdio');
  const blank = libraryHtml({ d, cards: [], q: '' });
  assert.match(blank, /data-kind="ACP" data-role="client"[^>]*><b>ACP client.*data-kind="ACP" data-role="agent"[^>]*><b>ACP agent/);
});

test('a duplicate gets the first name no design has', () => {
  assert.equal(copyName('My RAG', ['My RAG']), 'My RAG (copy)');
  assert.equal(copyName('My RAG', ['My RAG', 'my rag (COPY)']), 'My RAG (copy 2)');
  assert.equal(copyName('My RAG (copy)', ['My RAG', 'My RAG (copy)', 'My RAG (copy 2)']), 'My RAG (copy 3)');
  assert.ok(copyName('x'.repeat(120), []).length <= 120);
});
