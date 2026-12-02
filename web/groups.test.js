import { test } from 'node:test';
import assert from 'node:assert/strict';
import { groupAsk, groupsHtml, namesOf } from './groups.js';

const NOW = new Date('2026-12-02T12:00:00');
const G = {
  group: 'build', members: [{ name: 'agy-t', conversation_id: null, joined_at: null }, { name: 'claude-t', conversation_id: 'conv-1', joined_at: '2026-12-02T10:00:00' }],
  motives: [
    { motive: 'M-2', kind: 'Raise', opened_by: 'claude-t', to: ['agy-t'], first: 'Which port?', open: true, conclusion: '',
      lines: [{ author: 'claude-t', kind: 'Raise', to: ['agy-t'], text: 'Which port <now>?', line: 'M-2 #Raise @agy-t: Which port <now>?', at: '2026-12-02T11:00:00' }] },
    { motive: 'M-1', kind: 'Discuss', opened_by: 'User', to: ['claude-t'], first: 'Tags', open: false, conclusion: 'Three tags.',
      lines: [{ author: 'User', kind: 'Discuss', to: ['claude-t'], text: 'Tags', line: 'M-1 #Discuss @claude-t: Tags', at: '2026-12-01T09:00:00' }] },
  ],
};

test('a group shows its members, its motives open first, and its lines with their tags and names', () => {
  const h = groupsHtml({ up: true, groups: [G, { group: 'other', members: [], motives: [] }], sel: 'build' }, NOW);
  assert.match(h, /data-gr-pick="build">build<span class="badge">1<\/span>/, 'open motives counted on its chip');
  assert.match(h, /@claude-t<span class="mt">joined<\/span>/);
  assert.match(h, /title="not joined yet">@agy-t<span class="mt">not joined yet/);
  assert.ok(h.indexOf('<b>M-2</b>') < h.indexOf('<b>M-1</b>'), 'open first');
  assert.match(h, /<span class="gr-tag t-raise">#Raise<\/span><span class="gr-to">@agy-t<\/span> Which port &lt;now&gt;\?/);
  assert.match(h, /data-grform="close" data-group="build" data-motive="M-2">.*Close M-2/s);
  assert.match(h, /Closed: <\/span>Three tags\./);
  assert.match(h, /<b>You<\/b>/, 'the user is shown as You');
  assert.match(h, /<option value="M-2">M-2 #Raise - Which port\?<\/option>/, 'only open motives take a reply');
  assert.doesNotMatch(h, /<option value="M-1">/);
});

test('with no group the window offers to make one, and a down store says why', () => {
  assert.match(groupsHtml({ up: true, groups: [] }), /No group yet.*data-grform="make"/s);
  assert.match(groupsHtml({ up: false, note: 'Chat groups are kept by Work Desks: install it' }), /install it/);
  assert.match(groupsHtml(null), /Reading the groups/);
  assert.match(groupsHtml({ up: true, groups: [G], problem: 'you have M-2 open as #Raise' }), /class="said bad">you have M-2 open/);
});

test('each form sends what the server takes, names written as the user likes', () => {
  assert.deepEqual(namesOf('@claude-t, agy-t  @User'), ['claude-t', 'agy-t', 'User']);
  const fd = (o) => ({ get: (k) => o[k] ?? null });
  assert.deepEqual(groupAsk('make', fd({ name: ' build ', members: 'a, @b' }), {}), { path: '/api/groups/make', body: { name: 'build', members: ['a', 'b'] } });
  assert.deepEqual(groupAsk('post', fd({ motive: '', kind: 'Raise', to: '@a', text: ' hi ' }), { group: 'build' }),
    { path: '/api/groups/post', body: { group: 'build', text: 'hi', kind: 'Raise', to: ['a'], motive: null } });
  assert.deepEqual(groupAsk('post', fd({ motive: 'M-2', kind: 'Task', to: '', text: 'ok' }), { group: 'build' }).body,
    { group: 'build', text: 'ok', kind: null, to: [], motive: 'M-2' }, 'a reply keeps its motive\'s tag');
  assert.deepEqual(groupAsk('close', fd({ conclusion: ' Done. ' }), { group: 'build', motive: 'M-2' }),
    { path: '/api/groups/close', body: { group: 'build', motive: 'M-2', conclusion: 'Done.' } });
  assert.deepEqual(groupAsk('add', fd({ members: 'c' }), { group: 'build' }), { path: '/api/groups/add', body: { group: 'build', members: ['c'] } });
});
