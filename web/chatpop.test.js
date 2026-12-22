/* The chat in a small window on top (box 47), driven by its own events with a
   stand-in for the browser's window: what it shows and sends as messages come. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { EVERY, GIVE_UP, chatPop, listHtml, replyHtml, seenNow, topHtml, unseen } from './chatpop.js';
import { colorsOf } from './groups.js';

const line = (author, text, to = ['User']) => ({ author, kind: 'Discuss', to, text, at: '2026-12-22T10:00:00' });
const motive = (id, open, lines, conclusion = '') => ({ motive: id, kind: 'Discuss', opened_by: lines[0].author, to: lines[0].to, first: lines[0].text, open, conclusion, messages: lines.length, lines });
const chats = () => ({ up: true, note: '', groups: [
  { group: 'One', members: [{ name: 'Ann', added_at: '1' }, { name: 'Bob', added_at: '2' }],
    motives: [motive('M-2', true, [line('Ann', 'first <b>')]), motive('M-1', false, [line('Bob', 'old')], 'Settled so')] },
  { group: 'Two', members: [{ name: 'Bob', added_at: '2' }], motives: [motive('M-1', true, [line('Bob', 'hello two')])] },
  { group: 'Empty', members: [], motives: [] }] });

/* The small window as the browser would hand it over: its parts by id, its
   events, its timer. The message box is there only while the page draws one. */
function smallWindow() {
  const parts = new Map(), heard = {}, timers = [];
  const part = (id) => ({ id, innerHTML: '', textContent: '', value: '', hidden: false, dataset: {}, heard: {}, scrollTop: 0, scrollHeight: 1000, clientHeight: 300, selectionStart: 0, selectionEnd: 0,
    addEventListener(k, fn) { this.heard[k] = fn; }, focus() { doc.activeElement = this; }, setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; } });
  const get = (id) => { if (!parts.has(id)) parts.set(id, part(id)); return parts.get(id); };
  let drawnFor = null, box = null;
  const doc = { title: '', documentElement: {}, head: { links: [], append(l) { this.links.push(l); } }, body: {}, activeElement: null, createElement: () => ({}),
    addEventListener: (k, fn) => { heard[k] = fn; },
    getElementById(id) {
      if (id !== 'chattext') return get(id);
      const comp = get('cpcomp').innerHTML;                  // a new drawing is a new, empty box
      if (comp !== drawnFor) { if (doc.activeElement === box) doc.activeElement = null; drawnFor = comp; box = comp.includes('id="chattext"') ? part('chattext') : null; }
      return box;
    } };
  const w = { document: doc, AbortSignal: { timeout: (ms) => ({ ms }) }, closed: false, asked: [], addEventListener: (k, fn) => { heard['w:' + k] = fn; },
    setInterval: (fn, ms) => { timers.push({ fn, ms }); }, close() { w.closed = true; heard['w:pagehide'](); },
    fetch: async (url, opt) => { w.asked.push([url, opt]); return {}; } };
  const press = (dataset) => heard.click({ target: { closest: () => ({ dataset }) } });
  const type = (text) => { const b = doc.getElementById('chattext'); b.focus(); b.value = text; b.selectionStart = b.selectionEnd = text.length; heard.input({ target: b }); };
  const enter = (more = {}) => { let kept = true; heard.keydown({ key: 'Enter', target: doc.getElementById('chattext'), preventDefault() { kept = false; }, ...more }); return kept; };
  return { w, doc, get, heard, timers, press, type, enter };
}

/* The page's side: the groups it holds, what was sent, and the answer to give. */
async function opened(group = 'One', at = 'M-2') {
  const X = smallWindow(), page = { S: chats(), sent: [], reads: 0, changed: 0, answer: {} };
  const view = { location: { href: 'http://127.0.0.1:7790/?tab=chats' }, document: { querySelectorAll: () => [{ href: 'http://127.0.0.1:7790/app.css' }] },
    documentPictureInPicture: { requestWindow: async () => X.w } };
  const pop = chatPop({ view, groups: () => page.S, load: (get) => { page.reads++; page.get = get; return new Promise((r) => { page.answered = r; }); }, changed: () => { page.changed++; }, got: (g) => { page.S = g; },
    post: async (path, body, get) => { page.sent.push({ path, body, get }); if (page.fails) throw new Error('offline'); return page.answer; } });
  assert.equal(await pop.toggle(group, at), '');
  return { ...X, page, pop, comes: (g, m, l) => { page.S = structuredClone(page.S); page.S.groups.find((x) => x.group === g).motives.find((x) => x.motive === m).lines.push(l); pop.draw(); } };
}
const settled = () => new Promise((r) => setTimeout(r, 1));

test('it opens on the motive the page shows, dressed in the page\'s styles, at the last message', async () => {
  const { get, doc, pop, page } = await opened();
  assert.match(get('cptop').innerHTML, /<b>One<\/b><span class="mono">M-2<\/span>/);
  assert.match(get('cpmsgs').innerHTML, /first &lt;b&gt;/);
  assert.equal(get('cpmsgs').scrollTop, 1000);
  assert.deepEqual(doc.head.links.map((l) => [l.rel, l.href]), [['stylesheet', 'http://127.0.0.1:7790/app.css']]);
  assert.equal(pop.isOpen(), true);
  assert.equal(page.changed, 1, 'the page redraws its button');
  assert.match(pop.button(), /Close small window/);
});

test('it reads by its own timer and with its own fetch, so a slowed or frozen AutomatU tab does not hold it up', async () => {
  const { timers, page, w } = await opened();
  assert.equal(timers.length, 1);
  assert.equal(timers[0].ms, EVERY);
  timers[0].fn();
  assert.equal(page.reads, 1);
  await page.get('/api/groups');
  assert.deepEqual(w.asked[0], ['http://127.0.0.1:7790/api/groups', { signal: { ms: GIVE_UP } }]);
});

test('it never reads again before the last read is answered, so a slow server is not piled up on', async () => {
  const { timers, page } = await opened();
  timers[0].fn(); timers[0].fn(); timers[0].fn();
  assert.equal(page.reads, 1);
  page.answered();
  await settled();
  timers[0].fn();
  assert.equal(page.reads, 2);
});

test('a message that comes while the user types is shown, and what is typed stays where it was', async () => {
  const { get, doc, type, comes } = await opened();
  type('half a rep');
  const box = doc.getElementById('chattext');
  comes('One', 'M-2', line('Bob', 'just came'));
  assert.match(get('cpmsgs').innerHTML, /just came/);
  assert.equal(doc.getElementById('chattext'), box, 'the box was not drawn again');
  assert.equal(box.value, 'half a rep');
});

test('naming whom a reply is for redraws the box and keeps the words and the caret', async () => {
  const { doc, type, press } = await opened();
  type('for Bob');
  const before = doc.getElementById('chattext');
  press({ chatTo: 'Bob' });
  const box = doc.getElementById('chattext');
  assert.notEqual(box, before);
  assert.deepEqual([box.value, box.selectionStart, doc.activeElement === box], ['for Bob', 7, true]);
});

test('Enter sends the reply in the motive shown, through its own fetch, and empties the box; Shift+Enter does not send', async () => {
  const { doc, get, type, enter, press, page, w } = await opened();
  type('  yes, go on ');
  assert.equal(enter({ shiftKey: true }), true);
  assert.equal(page.sent.length, 0);
  press({ chatTo: 'Bob' });
  const after = chats(); after.groups[0].motives[0].lines.push(line('User', 'yes, go on', ['Bob']));
  page.answer = after;
  assert.equal(enter(), false);
  assert.match(get('cpcomp').innerHTML, /Sending…/);
  enter();
  await settled();
  assert.equal(page.sent.length, 1, 'a second Enter while sending sends nothing');
  assert.equal(page.sent[0].path, '/api/groups/post');
  assert.deepEqual(page.sent[0].body, { group: 'One', text: 'yes, go on', kind: null, to: ['Bob'], motive: 'M-2' });
  page.sent[0].get('/api/groups/post', { method: 'POST' });
  assert.deepEqual(w.asked[0], ['http://127.0.0.1:7790/api/groups/post', { method: 'POST' }]);
  assert.equal(doc.getElementById('chattext').value, '');
  assert.match(get('cpmsgs').innerHTML, /yes, go on/);
  assert.doesNotMatch(get('cpcomp').innerHTML, /ch-chip on/);
});

test('a reply that is refused or does not get through is kept, with the reason', async () => {
  const { doc, get, type, enter, page } = await opened();
  page.answer = { problem: 'Ann was removed.' };
  type('are you there'); enter(); await settled();
  assert.deepEqual([get('cpsaid').textContent, get('cpsaid').hidden, doc.getElementById('chattext').value], ['Ann was removed.', false, 'are you there']);
  page.fails = true;
  enter(); await settled();
  assert.equal(get('cpsaid').textContent, 'AutomatU could not send it: offline');
  assert.equal(doc.getElementById('chattext').value, 'are you there');
});

test('words typed while a reply is on its way are not lost with it', async () => {
  const { doc, type, enter, page } = await opened();
  page.answer = chats();
  type('one'); enter();
  type('two');
  await settled();
  assert.equal(doc.getElementById('chattext').value, 'two');
});

test('reading further up, a new message is announced and the place is kept; the marker goes to it', async () => {
  const { get, press, comes } = await opened();
  get('cpmsgs').scrollTop = 100;
  comes('One', 'M-2', line('Bob', 'below'));
  assert.deepEqual([get('cpnew').hidden, get('cpmsgs').scrollTop], [false, 100]);
  press({ chatJump: '1' });
  assert.deepEqual([get('cpnew').hidden, get('cpmsgs').scrollTop], [true, 1000]);
});

test('messages in other motives are counted in the top line and marked in the list until opened; the user\'s own are not', async () => {
  const { get, press, comes } = await opened();
  comes('Two', 'M-1', line('Bob', 'over here'));
  comes('Two', 'M-1', line('User', 'said on the page', ['Bob']));
  assert.match(get('cptop').innerHTML, /1 new elsewhere/);
  press({ cpList: '1' });
  assert.equal(get('cplist').hidden, false);
  assert.match(get('cplist').innerHTML, /data-cp-group="Two" data-cp-motive="M-1"[^]*?1 new/);
  press({ cpGroup: 'Two', cpMotive: 'M-1' });
  assert.equal(get('cplist').hidden, true);
  assert.match(get('cpmsgs').innerHTML, /over here/);
  assert.doesNotMatch(get('cptop').innerHTML, /new elsewhere/);
});

test('a motive opened after the window counts from its first message', () => {
  const S = chats(), seen = seenNow(S);
  S.groups[1].motives.unshift(motive('M-2', true, [line('Bob', 'a new one'), line('Bob', 'more')]));
  assert.equal(unseen(S, seen)['Two/M-2'], 2);
  assert.equal(unseen(S, seen)['One/M-2'], 0);
});

test('when the groups cannot be read it says so and keeps the messages it had', async () => {
  const { get, page, pop } = await opened();
  page.S = { up: false, note: 'Work Desks is not answering.', groups: [] };
  pop.draw();
  assert.equal(get('cpsaid').textContent, 'Work Desks is not answering.');
  assert.match(get('cpmsgs').innerHTML, /first/);
  page.S = chats(); pop.draw();
  assert.equal(get('cpsaid').hidden, true);
});

test('a closed motive and the read-only sample have no box to reply in, and Agent Chats is named for the rest', () => {
  const S = chats(), G = S.groups[0], c = colorsOf(S.groups);
  assert.match(replyHtml(S, G, G.motives[1], {}, c), /M-1 is closed\. Start a new motive on AutomatU's Agent Chats page/);
  assert.doesNotMatch(replyHtml({ ...S, mock: true }, G, G.motives[0], {}, c), /textarea/);
  const open = replyHtml(S, G, G.motives[0], { to: [] }, c);
  assert.match(open, /textarea/);
  assert.doesNotMatch(open, /New motive/);
  assert.equal(replyHtml(S, S.groups[2], null, {}, c), '');
});

test('names and words from the chat are never read as HTML', () => {
  const bad = '<img onerror=x>', G = { group: bad, members: [], motives: [motive(bad, true, [line('Ann', bad)])] };
  assert.doesNotMatch(topHtml(G, G.motives[0], 0, false) + listHtml({ groups: [G] }, '', {}), /<img/);
});

test('closing it, from its own bar or the page\'s button, gives the page its button back', async () => {
  const a = await opened();
  a.heard['w:pagehide']();
  assert.equal(a.pop.isOpen(), false);
  a.pop.draw();
  const b = await opened();
  await b.pop.toggle('One', 'M-2');
  assert.equal(b.w.closed, true);
  assert.match(b.pop.button(), /Pop out/);
  assert.equal(b.page.changed, 2);
});

test('a reply answered after the window was closed changes nothing', async () => {
  const { type, enter, page, w } = await opened();
  page.answer = chats();
  type('late'); enter(); w.close();
  await settled();
  assert.equal(page.sent.length, 1);
});

test('no button where the browser has no such window, and a refusal is said on the page', async () => {
  assert.equal(chatPop({ view: {} }).button(), '');
  const pop = chatPop({ view: { documentPictureInPicture: { requestWindow: async () => { throw new Error('needs a click'); } } } });
  assert.match(pop.button(), /Pop out/);
  assert.equal(await pop.toggle('One', 'M-2'), 'The browser did not open the small window: needs a click');
  assert.equal(pop.isOpen(), false);
});
