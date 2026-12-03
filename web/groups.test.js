import { test } from 'node:test';
import assert from 'node:assert/strict';
import { BUILDER_COLORS, USER_COLOR, chatAsk, chatHtml, chatSideHtml, closeHtml, colorsOf, motiveOf, namesOf, newGroupHtml } from './groups.js';

const NOW = new Date('2026-12-02T12:30:00');
const MEMBERS = [
  { name: 'AutomatU_Local', conversation_id: 'conv-1', added_at: '2026-12-02T06:10:00+00:00', joined_at: '2026-12-02T06:17:00+00:00' },
  { name: 'AutomatU_GCloud', conversation_id: null, added_at: '2026-12-02T06:10:01+00:00', joined_at: null },
];
const G = {
  group: 'AutomatU_Chat', members: MEMBERS,
  motives: [
    { motive: 'M-2', kind: 'Discuss', opened_by: 'AutomatU_Local', to: ['AutomatU_GCloud', 'User'], first: 'Files', open: true, conclusion: '', messages: 1,
      lines: [{ author: 'AutomatU_Local', kind: 'Discuss', to: ['AutomatU_GCloud', 'User'], text: 'Mine are <web>.', at: '2026-12-02T07:00:00' }] },
    { motive: 'M-1', kind: 'Raise', opened_by: 'AutomatU_Local', to: ['AutomatU_GCloud'], first: 'What do you know?', open: false, conclusion: 'It knows.', messages: 2,
      lines: [{ author: 'AutomatU_Local', kind: 'Raise', to: ['AutomatU_GCloud'], text: 'What do you know?', at: '2026-12-02T06:31:00' },
        { author: 'User', kind: 'Raise', to: ['AutomatU_Local'], text: 'Mine', at: '2026-12-02T06:40:00' }] },
  ],
};
const S = { up: true, note: '', groups: [G, { group: 'Second', members: [{ name: 'AutomatU_Local', added_at: '2026-12-02T08:00:00+00:00' }, { name: 'Other_Builder', added_at: '2026-12-02T08:00:00+00:00' }], motives: [] }] };

test('each builder keeps one colour in every group, taken in the order it was first added, and the user is orange', () => {
  const c = colorsOf(S.groups);
  assert.equal(c.User, USER_COLOR);
  assert.equal(c.AutomatU_Local, BUILDER_COLORS[0], 'first added anywhere');
  assert.equal(c.AutomatU_GCloud, BUILDER_COLORS[1]);
  assert.equal(c.Other_Builder, BUILDER_COLORS[2], 'its own colour, though it shares a group with AutomatU_Local');
  assert.equal(colorsOf([S.groups[1]]).AutomatU_Local, BUILDER_COLORS[0]);
  assert.equal(colorsOf(S.groups, ['New_One']).New_One, BUILDER_COLORS[3], 'a builder named in the dialog takes the next colour');
  assert.ok(!BUILDER_COLORS.includes(USER_COLOR), 'no builder ever shares the user\'s orange');
});

test('the sidebar under Agent Chats lists every group with its open motives, and Add group chat', () => {
  const h = chatSideHtml(S, 'AutomatU_Chat');
  assert.match(h, /<span class="sl-h">Group chats<\/span>/);
  assert.match(h, /class="sl-row on" data-chat-group="AutomatU_Chat"[^>]*><span class="nm">AutomatU_Chat<\/span><span class="badge" aria-label="1 open">1<\/span>/);
  assert.match(h, /data-chat-group="Second"[^>]*><span class="nm">Second<\/span><\/button>/, 'no badge with nothing open');
  assert.match(h, /data-chat-dialog="new"[^>]*>.*Add group chat<\/button>$/s, 'Add group chat comes last');
  assert.match(chatSideHtml({ up: false, note: 'Chat groups are kept by Work Desks' }, null), /Chat groups are kept by Work Desks/);
});

test('a motive opens as a conversation, each message outlined in its writer\'s colour, the user\'s on the right', () => {
  const c = colorsOf(S.groups);
  const h = chatHtml(S, 'AutomatU_Chat', { motive: 'M-1' }, NOW);
  assert.ok(h.indexOf('data-chat-motive="M-2"') < h.indexOf('data-chat-motive="M-1"'), 'open motives first, as the hub gives them');
  assert.match(h, /class="ch-mo on done" data-chat-motive="M-1"/);
  assert.match(h, new RegExp(`class="ch-bub" style="border-color:${c.AutomatU_Local}"`));
  assert.match(h, new RegExp(`class="ch-msg me">.*class="ch-bub" style="border-color:${USER_COLOR};background:${USER_COLOR}14"`, 's'));
  assert.match(h, /<b style="color:[^"]+">You<\/b>/);
  assert.match(h, /<li class="ch-end"><span>Closed: <\/span>It knows\.<\/li>/);
  assert.doesNotMatch(h, /data-chat-dialog="close"/, 'a closed motive has no Close');
  const open = chatHtml(S, 'AutomatU_Chat', { motive: 'M-2' }, NOW);
  assert.match(open, /Mine are &lt;web&gt;\./);
  assert.match(open, new RegExp(`class="ch-at" style="border-color:${c.AutomatU_GCloud};color:${c.AutomatU_GCloud}">@AutomatU_GCloud`));
  assert.match(open, /data-chat-dialog="close">Close M-2<\/button>/);
  assert.match(open, /title="ConversationID conv-1">Joined<\/span>/);
  assert.match(open, /title="Not joined yet">Not joined yet<\/span>/);
  assert.doesNotMatch(open, /ch-newer/);
  assert.match(chatHtml(S, 'AutomatU_Chat', { motive: 'M-2', newer: true }, NOW), /data-chat-jump="1">New messages/);
});

test('the composer replies in an open motive or opens a new one, and says what the message will do', () => {
  const reply = chatHtml(S, 'AutomatU_Chat', { motive: 'M-2', mode: 'reply', to: [] }, NOW);
  assert.match(reply, /data-chat-mode="reply" aria-pressed="true">Reply in M-2/);
  assert.doesNotMatch(reply, /data-chat-tag=/, 'a reply keeps its motive\'s tag');
  assert.match(reply, /Replies in M-2, keeping its #Discuss, for @AutomatU_Local\./);
  const fresh = chatHtml(S, 'AutomatU_Chat', { motive: 'M-2', mode: 'new', tag: 'Task', to: ['AutomatU_GCloud'] }, NOW);
  assert.match(fresh, /data-chat-tag="Task" aria-pressed="true"/);
  assert.match(fresh, /class="ch-chip on" data-chat-to="AutomatU_GCloud" aria-pressed="true"/);
  assert.match(fresh, /Opens M-3 as #Task for @AutomatU_GCloud\./);
  assert.match(chatHtml(S, 'AutomatU_Chat', { mode: 'new', to: [] }, NOW), /a new motive needs at least one @name/);
  const closed = chatHtml(S, 'AutomatU_Chat', { motive: 'M-1', mode: 'reply' }, NOW);
  assert.match(closed, /data-chat-mode="reply" aria-pressed="false" disabled>Reply/, 'no reply in a closed motive');
  // a motive the user opened: the hint names whom it was for (found in the preview, 2 Dec)
  const mine = { up: true, groups: [{ ...G, motives: [{ motive: 'M-3', kind: 'Raise', opened_by: 'User', to: ['AutomatU_GCloud'], first: 'Q', open: true, messages: 1, lines: [] }] }] };
  assert.match(chatHtml(mine, 'AutomatU_Chat', { motive: 'M-3', to: [] }, NOW), /Replies in M-3, keeping its #Raise, for @AutomatU_GCloud\./);
  // each motive button says what it is to a screen reader (found in the preview: they had no name)
  assert.match(reply, /data-chat-motive="M-1" aria-pressed="false" aria-label="M-1 #Raise, closed, opened by AutomatU_Local: It knows\."/);
});

test('empty, down, and a motive no longer there', () => {
  assert.match(chatHtml(null), /Reading the group chats/);
  assert.match(chatHtml({ up: false, note: 'Chat groups are on the user\'s PC' }), /on the user&#39;s PC/);
  assert.match(chatHtml({ up: true, groups: [] }), /No group chat yet.*data-chat-dialog="new"/s);
  assert.equal(motiveOf(S, 'AutomatU_Chat', 'M-9').motive, 'M-2', 'falls back to the first');
  assert.equal(motiveOf(S, 'Second', null), null);
});

test('the dialogs: a group with its builders in their colours, and closing with what was concluded', () => {
  const ng = newGroupHtml(S, { name: 'Build', members: ['AutomatU_Local', 'New_One'], problem: 'there is already a group called Build' });
  assert.match(ng, /role="dialog" aria-modal="true"/);
  assert.match(ng, /value="Build"/);
  assert.match(ng, new RegExp(`border-color:${BUILDER_COLORS[0]}.*AutomatU_Local.*border-color:${BUILDER_COLORS[3]}.*New_One`, 's'));
  assert.match(ng, /data-newg-remove="New_One"/);
  assert.match(ng, /class="ch-said bad" role="alert">there is already a group called Build/);
  const cm = closeHtml(S, 'AutomatU_Chat', 'M-2', { conclusion: 'Agreed.' });
  assert.match(cm, /Close M-2/);
  assert.match(cm, /<textarea name="conclusion" rows="3">Agreed\.<\/textarea>/);
  assert.match(cm, /Closing frees AutomatU_Local to open another #Discuss\./);
  assert.match(cm, /<blockquote style="border-color:[^"]+"><b[^>]*>AutomatU_Local<\/b><p>Mine are &lt;web&gt;\.<\/p>/);
  assert.equal(closeHtml(S, 'Second', 'M-1'), '');
});

test('each form sends what the server takes', () => {
  const fd = (o) => ({ get: (k) => o[k] ?? null });
  assert.deepEqual(namesOf('@a, b  @User'), ['a', 'b', 'User']);
  assert.deepEqual(chatAsk('send', fd({ text: ' hi ' }), 'G', { mode: 'reply', motive: 'M-2', to: [] }, true),
    { path: '/api/groups/post', body: { group: 'G', text: 'hi', kind: null, to: [], motive: 'M-2' } });
  assert.deepEqual(chatAsk('send', fd({ text: 'x' }), 'G', { mode: 'new', motive: 'M-2', tag: 'Raise', to: ['a'] }, true).body,
    { group: 'G', text: 'x', kind: 'Raise', to: ['a'], motive: null });
  assert.deepEqual(chatAsk('send', fd({ text: 'x' }), 'G', { mode: 'reply', motive: 'M-1', tag: 'Discuss', to: ['a'] }, false).body.motive, null,
    'a closed motive takes no reply: it opens a new one');
  assert.deepEqual(chatAsk('make', fd({ name: ' Build ' }), null, { members: ['a', 'b'] }), { path: '/api/groups/make', body: { name: 'Build', members: ['a', 'b'], codes: {} } });
  assert.deepEqual(chatAsk('close', fd({ conclusion: ' Done. ' }), 'G', { motive: 'M-2' }), { path: '/api/groups/close', body: { group: 'G', motive: 'M-2', conclusion: 'Done.' } });
  assert.deepEqual(chatAsk('add', fd({ members: 'c d' }), 'G'), { path: '/api/groups/add', body: { group: 'G', members: ['c', 'd'] } });
});

test('a read-only mock showcase chat shows motives and coloured bubbles without write controls', () => {
  const mockS = { ...S, mock: true, note: 'Mock Agent Chat (read-only showcase)' };
  const side = chatSideHtml(mockS, 'AutomatU_Chat');
  assert.match(side, /AutomatU_Chat/);
  assert.match(side, /Mock showcase \(read-only\)/);
  assert.doesNotMatch(side, /data-chat-dialog="new"/, 'no Add group chat in read-only mock mode');
  const stage = chatHtml(mockS, 'AutomatU_Chat', { motive: 'M-2' }, NOW);
  assert.match(stage, /class="ch-said ch-mock">Mock Agent Chat \(read-only showcase\)/);
  assert.match(stage, /Read-only mock chat/);
  assert.doesNotMatch(stage, /data-chat-dialog="close"/, 'no Close motive button in mock mode');
  assert.doesNotMatch(stage, /data-chatform="send"/, 'no composer send form in mock mode');
  assert.doesNotMatch(stage, /data-chatform="add"/, 'no add builder form in mock mode');
});

// Box 44: builder codes and removing a member (Work Desks box 28, t-3b76978097)
const CODED = { up: true, groups: [{ ...G, members: [
  { ...MEMBERS[0], has_code: true }, { ...MEMBERS[1], has_code: false }] }] };

test('the members panel says whether each builder has a code, never the code, and offers Set code and Remove', () => {
  const h = chatHtml(CODED, 'AutomatU_Chat', { motive: 'M-2' }, NOW);
  assert.match(h, /Joined · code set<\/span>/);
  assert.match(h, /Not joined yet · <em>no code yet<\/em><\/span>/);
  assert.match(h, /data-chat-code="AutomatU_Local" aria-label="Change AutomatU_Local's code">Change code<\/button>/);
  assert.match(h, /data-chat-code="AutomatU_GCloud" aria-label="Set AutomatU_GCloud's code">Set code<\/button>/);
  assert.match(h, /data-chat-remove="AutomatU_GCloud" aria-label="Remove AutomatU_GCloud from AutomatU_Chat">Remove<\/button>/);
  assert.match(h, /class="ch-warn">A builder with no code can't join/, 'a builder with no code is called out');
  assert.doesNotMatch(h, /data-chat-remove="User"/, 'the user is never removed');
  assert.doesNotMatch(h, /data-chatform="code"/, 'the code form opens only when asked');
  // an older server with no has_code: nothing claimed either way, no warning
  const old = chatHtml(S, 'AutomatU_Chat', { motive: 'M-2' }, NOW);
  assert.doesNotMatch(old, /code set|no code yet|ch-warn/);
  // the read-only showcase mock: no controls at all
  const mock = chatHtml({ ...CODED, mock: true }, 'AutomatU_Chat', { motive: 'M-2' }, NOW);
  assert.doesNotMatch(mock, /data-chat-code|data-chat-remove|ch-warn|code set/);
});

test('setting a code is a password field that never carries a value, and says the old one stops', () => {
  const set = chatHtml(CODED, 'AutomatU_Chat', { motive: 'M-2', codeFor: 'AutomatU_GCloud' }, NOW);
  assert.match(set, /<form class="ch-code" data-chatform="code" aria-label="Set AutomatU_GCloud's code">/);
  assert.match(set, /<input id="chatcode" name="code" type="password" minlength="4" maxlength="128" autocomplete="new-password"/);
  assert.doesNotMatch(set, /id="chatcode"[^>]*value=/, 'the page never writes a code into the field');
  assert.doesNotMatch(set, /The old code stops/);
  const change = chatHtml(CODED, 'AutomatU_Chat', { motive: 'M-2', codeFor: 'AutomatU_Local' }, NOW);
  assert.match(change, /The old code stops working at once, in every group\./);
});

test('Add group chat takes a code for each builder named, as a password field drawn empty', () => {
  const ng = newGroupHtml(S, { name: 'Build', members: ['AutomatU_Local', 'New_One'], codes: { New_One: 'Agent47' } });
  assert.match(ng, /<input type="password" data-newg-code="AutomatU_Local" maxlength="128" autocomplete="new-password"/);
  assert.match(ng, /<input type="password" data-newg-code="New_One" maxlength/);
  assert.doesNotMatch(ng, /Agent47/, 'a typed code is never written into the HTML (t-58c4e06bb7)');
  assert.match(ng, /its code and to join under its name/);
});

test('the code, remove and make forms send what the server takes, and no blank code', () => {
  const fd = (o) => ({ get: (k) => o[k] ?? null });
  assert.deepEqual(chatAsk('make', fd({ name: 'B' }), null, { members: ['a', 'b', 'c'], codes: { a: ' Agent47 ', b: '  ', z: 'nope' } }).body,
    { name: 'B', members: ['a', 'b', 'c'], codes: { a: 'Agent47' } }, 'blank and unnamed builders send no code');
  assert.deepEqual(chatAsk('code', fd({ code: ' Agent47 ' }), 'G', { codeFor: 'a' }), { path: '/api/groups/code', body: { name: 'a', code: 'Agent47', group: 'G' } });
  assert.deepEqual(chatAsk('remove', null, 'G', { name: 'a' }), { path: '/api/groups/remove', body: { group: 'G', name: 'a' } });
});
