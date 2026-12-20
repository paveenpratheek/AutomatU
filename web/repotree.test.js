/* Repos on the Build Planner's left side, with no page (t-4701caf95e). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { findTools, keyOf, protocolFrom, reposHtml } from './repotree.js';
import { addProtocol, libraryHtml, place, protocolSaid } from './planner.js';

const tool = (name, over = {}) => ({ name, does: name + ' does it', takes: [], gives: '', file: 'a/mcp.py', line: 7, maybe: false, offered: null, ...over });
const MCP = { kind: 'MCP', name: 'lib', file: 'a/mcp.py', types: ['stdio', 'http'], bearer: true, unread: [], works: null, said: '',
  tools: [tool('find', { takes: [{ name: 'query', type: 'str', needed: true }, { name: 'k', type: 'int', needed: false }], gives: 'Hits' }), tool('extra', { maybe: true })] };
const DESK = { kind: 'A2A', name: 'resume maker', file: 'a/desk.py', types: [], bearer: true, unread: [], tools: [tool('gather')] };
const LIB = { repo: 'C:/x/Lib', name: 'Lib' }, EMPTY = { repo: 'C:/x/Empty', name: 'Empty' };
const page = (...open) => ({ d: null, q: '', repos: [LIB, EMPTY], read: { [LIB.repo]: { servers: [MCP, DESK] }, [EMPTY.repo]: { servers: [] } }, open: new Set(open), cards: [] });

test('each level shows only once the one above is open', () => {
  const r = keyOf.repo(LIB), s = keyOf.server(LIB, MCP), t = keyOf.tool(LIB, MCP, MCP.tools[0]);
  assert.doesNotMatch(reposHtml(page()), /Lib/);
  assert.match(reposHtml(page('repos')), /<b>Lib<\/b><i>MCP · A2A<\/i>/);
  assert.doesNotMatch(reposHtml(page('repos')), /resume maker/);
  const two = reposHtml(page('repos', r, keyOf.repo(EMPTY)));
  assert.match(two, /<em>MCP<\/em><b>lib<\/b><i>2<\/i>/);
  assert.match(two, /<em>A2A<\/em><b>resume maker/);
  assert.match(two, /No MCP, A2A or ACP/);
  const three = reposHtml(page('repos', r, s));
  assert.match(three, /<code>find<\/code>/);
  assert.match(three, /<code>extra<\/code><i>only with a setting/);
  assert.match(three, /stdio, Streamable HTTP · bearer token/);
  assert.doesNotMatch(three, /Gives back/);
  const four = reposHtml(page('repos', r, s, t));
  assert.match(four, /<code>query<\/code> <span>str<\/span><\/li><li><code>k<\/code> <span>int<\/span> <i>optional/);
  assert.match(four, /<code>Hits<\/code>.*a\/mcp\.py:7/);
});

test('a search opens the way to the tools that hold its words', () => {
  const P = page();
  assert.deepEqual(findTools(P.repos, P.read, 'find does').map((x) => x.servers.map((s) => s.tools.map((t) => t.name))), [[['find']]]);
  assert.match(reposHtml({ ...P, q: 'find' }), /<i>1 of 2<\/i>.*<code>find/s);
  assert.equal(reposHtml({ ...P, q: 'zzz' }), '');
  assert.deepEqual(findTools(P.repos, P.read, 'empty').map((x) => x.r.name), ['Empty'], 'a repository is found by its name');
  assert.equal(libraryHtml({ ...P, q: 'find', found: true }), '', 'no word of a missing card when a tool was found');
  assert.match(libraryHtml({ ...P, q: 'find', found: false, cards: [{ id: 1, job: 'a', method: 'b' }] }), /No card, repository or tool/);
});

test('a checked server says which tools it offers, and only those come to a card', () => {
  const on = { ...MCP, works: true, said: 'It started and offers 2 tools.', tools: [tool('find', { offered: true }), tool('old', { offered: false }), tool('extra', { maybe: true, offered: true }), tool('new', { file: '', offered: true })] };
  const P = page('repos', keyOf.repo(LIB), keyOf.server(LIB, on));
  P.read[LIB.repo] = { servers: [on] };
  const html = reposHtml(P);
  assert.match(html, /pl-works ok" role="status">It started/);
  assert.match(html, /<code>old<\/code><i>not offered now/);
  assert.match(html, /<code>new<\/code><i>not in the code/);
  assert.deepEqual(protocolFrom(on).tools, ['find', 'extra', 'new']);
  assert.deepEqual(protocolFrom(MCP), { kind: 'MCP', role: 'server', name: 'lib', type: 'stdio', bearer: false, tools: ['find'] }, 'stdio carries no token, and a tool behind a setting waits for a check');
});

test('an MCP from a repository arrives on a card with its name, type and tools', () => {
  const a = place({ id: 1, name: 'D', cards: [], lines: [] }, null), r = addProtocol(a.d, a.id, 'MCP', protocolFrom(MCP));
  assert.equal(protocolSaid(r.d.cards[0].protocols[0]), 'lib · stdio · 1 tool');
  const q = addProtocol(r.d, a.id, 'A2A', protocolFrom(DESK)).d.cards[0].protocols[1];
  assert.deepEqual([q.id, q.type, q.bearer, q.token, q.tools], ['p2', '', true, '', ['gather']]);
});

test('names from a repository cannot put markup on the page', () => {
  const evil = '<img src=x onerror=alert(1)>', t = tool(evil, { does: evil, gives: evil, takes: [{ name: evil, type: evil }], file: evil });
  const s = { ...MCP, name: evil, file: evil, said: evil, unread: [evil], tools: [t] }, r = { repo: evil, name: evil };
  const P = { ...page('repos', keyOf.repo(r), keyOf.server(r, s), keyOf.tool(r, s, t)), repos: [r], read: { [evil]: { servers: [s] } } };
  assert.doesNotMatch(reposHtml(P), /<img/);
  assert.doesNotMatch(reposHtml({ ...P, read: { [evil]: { failed: evil } } }), /<img/);
});

test('an ACP shows its side, the agents it starts and what it answers, and arrives on a card as that', () => {
  const ACP = { kind: 'ACP', role: 'client', name: 'occupant', file: 'a/occupant.py', types: ['stdio'], bearer: false, unread: [], said: '', calls: ['new_session', 'prompt'], answers: ['request_permission'], tools: [tool('claude', { does: '' }), tool('agy', { does: '' })] };
  const SIDE = { ...ACP, role: 'agent', tools: [], calls: [], answers: ['prompt'] }, k = keyOf.server(LIB, ACP);
  assert.notEqual(k, keyOf.server(LIB, SIDE), 'both sides in one file are two rows');
  const P = { ...page('repos', keyOf.repo(LIB), k, keyOf.server(LIB, SIDE), keyOf.tool(LIB, ACP, ACP.tools[1])), read: { [LIB.repo]: { servers: [ACP, SIDE] } } }, html = reposHtml(P);
  assert.match(html, /<b>Lib<\/b><i>ACP<\/i>/);
  assert.match(html, /data-kind="ACP" data-role="client"[^>]*title="stdio · 2 agents · a\/occupant\.py"[^>]*>.*?<em>ACP client<\/em><b>occupant<\/b><i>2<\/i>/);
  assert.match(html, /Starts the agents below\..*Asks them for new session, prompt\..*Answers request permission\..*<code>claude<\/code>.*a\/mcp\.py:7/s);
  assert.match(html, /<em>ACP agent<\/em><b>occupant<\/b><\/button>/, 'an agent starts none, so it has no number');
  assert.doesNotMatch(html, /Check it works|Takes/);
  assert.deepEqual(protocolFrom(ACP), { kind: 'ACP', role: 'client', name: 'occupant', type: 'stdio', bearer: false, tools: ['claude', 'agy'] });
  const r = place({ id: 1, name: 'D', cards: [], lines: [] }, null), p = addProtocol(r.d, r.id, 'ACP', protocolFrom(ACP)).d.cards[0].protocols[0];
  assert.equal(protocolSaid(p), 'occupant · stdio · claude, agy');
  assert.deepEqual(findTools([LIB], P.read, 'acp agy').map((x) => x.servers.map((s) => s.tools.map((t) => t.name))), [[['agy']]]);
});
