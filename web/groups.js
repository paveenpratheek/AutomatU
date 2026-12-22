/*
 * Agent Chats (box 42; box 41 before it; t-44e5ed07b1 in Project WorkDesk):
 * the builders' chat groups, kept by Work Desks, as a chat. Agent Chats sits
 * in the sidebar below Knowledge Desk, with every group by name and Add group
 * chat. A group opens in the stage: its motives, open first; the chosen
 * motive's conversation, each message in a bubble outlined in its writer's
 * colour, the user's own on the right; the members. The composer replies in
 * the motive or starts a new one with its tag and @names. The user makes a
 * group, adds builders, posts as User and closes a motive with what was
 * concluded; AutomatU passes it on through /api/groups and keeps none of it.
 * Box 44: the user sets each builder's secret code and removes a member from
 * here; the page knows only whether a code is set, never the code.
 * No DOM here, so it is tested in Node.
 */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const KINDS = ['Discuss', 'Raise', 'Task'];
export const USER = 'User';
export const USER_COLOR = '#C2571A';
// The code map's palette (codelayout.js) without the user's orange, in the order builders take it.
export const BUILDER_COLORS = ['#2F5BD3', '#0E7490', '#6B4FBB', '#B0447A', '#8A6D00', '#1F7A6E', '#9F1239'];
const TAG = { Discuss: ['#F2F2F2', '#3D3D3A'], Raise: ['#FBEFE9', '#8E3F22'], Task: ['#E9F2EC', '#2F6B49'] };

/* Names typed as "a, b @c" -> ['a', 'b', 'c']. */
export const namesOf = (s) => String(s || '').split(/[\s,;]+/).map((x) => x.replace(/^@/, '').trim()).filter(Boolean);

/* One colour per builder, the same in every group: builders take the palette
   in the order they were first added to any group (name breaks a tie), and
   the user is always orange. Past seven builders the palette comes round. */
export function colorsOf(groups, extra = []) {
  const first = new Map();
  for (const g of groups || []) {
    for (const m of g.members || []) {
      const at = String(m.added_at || '');
      if (!first.has(m.name) || at < first.get(m.name)) first.set(m.name, at);
    }
  }
  for (const n of extra) if (!first.has(n)) first.set(n, '￿');
  const order = [...first.entries()].sort((a, b) => (a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0)).map(([n]) => n);
  const out = { [USER]: USER_COLOR };
  order.filter((n) => n !== USER).forEach((n, i) => { out[n] = BUILDER_COLORS[i % BUILDER_COLORS.length]; });
  return out;
}

const initials = (n) => n === USER ? 'You' : (String(n).split(/[_\-.\s]+/).filter(Boolean).map((p) => p[0]).join('').slice(0, 2).toUpperCase() || '?');
const avatar = (n, c, size = 30) => `<span class="ch-av" aria-hidden="true" style="width:${size}px;height:${size}px;background:${c}">${esc(initials(n))}</span>`;
export const tagHtml = (k) => `<span class="ch-tag" style="background:${(TAG[k] || TAG.Discuss)[0]};color:${(TAG[k] || TAG.Discuss)[1]}">#${esc(k)}</span>`;
const nameOf = (n) => n === USER ? 'You' : n;
const when = (iso, now) => {
  if (!iso) return '';
  const d = new Date(iso), n = now || new Date();
  const hm = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  return d.toDateString() === n.toDateString() ? hm : d.toLocaleDateString([], { day: 'numeric', month: 'short' }) + ' ' + hm;
};

/* The sidebar under Agent Chats: every group by name with its open motives, and Add group chat. */
export function chatSideHtml(S, sel) {
  const groups = (S && S.groups) || [];
  const mock = !!(S && S.mock);
  const rows = groups.map((g) => {
    const open = (g.motives || []).filter((m) => m.open).length;
    return `<button type="button" class="sl-row${g.group === sel ? ' on' : ''}" data-chat-group="${esc(g.group)}" title="${esc(g.group)}">` +
      `<span class="nm">${esc(g.group)}</span>${open ? `<span class="badge" aria-label="${open} open">${open}</span>` : ''}</button>`;
  }).join('');
  const none = !S ? 'Reading the group chats…' : !S.up ? (S.note || 'The groups could not be read.') : 'No group chat yet.';
  const foot = mock
    ? `<span class="sl-empty">Mock showcase (read-only)</span>`
    : `<button type="button" class="sl-add" data-chat-dialog="new" title="Make a group chat and name its builders">` +
      `<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M7 2.5v9M2.5 7h9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>Add group chat</button>`;
  return `<span class="sl-h">Group chats</span>` + (rows || `<span class="sl-empty">${esc(none)}</span>`) + foot;
}

function motivesHtml(G, cur) {
  const list = (G.motives || []).map((m) => {
    const by = m.opened_by === USER ? 'you' : m.opened_by;
    const label = `${m.motive} #${m.kind}, ${m.open ? 'open' : 'closed'}, opened by ${by}: ${m.open ? m.first : (m.conclusion || m.first)}`;
    return `<button type="button" class="ch-mo${m.motive === cur ? ' on' : ''}${m.open ? '' : ' done'}" data-chat-motive="${esc(m.motive)}" aria-pressed="${m.motive === cur}" aria-label="${esc(label.slice(0, 160))}">` +
      `<span class="ch-mh"><b>${esc(m.motive)}</b>${tagHtml(m.kind)}<span class="ch-st ${m.open ? 'open' : 'closed'}">${m.open ? 'Open' : 'Closed'}</span></span>` +
      `<span class="ch-first">${esc(m.open ? m.first : (m.conclusion || m.first))}</span>` +
      `<span class="ch-meta">${esc(by)} · ${m.messages} message${m.messages === 1 ? '' : 's'}</span></button>`;
  }).join('');
  return `<section class="ch-motives" aria-label="Motives"><div class="ch-lab"><span>Motives</span><span>open first</span></div>` +
    (list || `<p class="ch-none">Nothing said yet. The first #Discuss, #Raise or #Task opens M-1.</p>`) + `</section>`;
}

export function messageHtml(l, colors, now) {
  const mine = l.author === USER, c = colors[l.author] || '#73726C';
  const to = (l.to || []).map((t) => `<span class="ch-at" style="border-color:${colors[t] || '#73726C'};color:${colors[t] || '#73726C'}">@${esc(t)}</span>`).join('');
  return `<li class="ch-msg${mine ? ' me' : ''}">${avatar(l.author, c)}` +
    `<div class="ch-bub" style="border-color:${c}${mine ? ';background:' + c + '14' : ''}">` +
    `<div class="ch-by"><b style="color:${c}">${esc(nameOf(l.author))}</b><span>${esc(when(l.at, now))}</span></div>` +
    `<div class="ch-tags">${tagHtml(l.kind)}${to}</div><p class="ch-tx">${esc(l.text)}</p></div></li>`;
}

/* ui.small: the small window on top (chatpop.js), which only replies. */
export function composerHtml(G, M, ui, colors) {
  const canReply = !!(M && M.open);
  const isNew = ui.mode === 'new' || !canReply;
  const seg = (on, attr, label, dis) => `<button type="button" class="ch-seg${on ? ' on' : ''}" ${attr} aria-pressed="${on}"${dis ? ' disabled' : ''}>${label}</button>`;
  const tag = ui.tag || 'Discuss';
  const tags = isNew ? `<span class="ch-sep" aria-hidden="true"></span>` + KINDS.map((k) =>
    `<button type="button" class="ch-tagbtn${tag === k ? ' on' : ''}" data-chat-tag="${k}" aria-pressed="${tag === k}" style="background:${TAG[k][0]};color:${TAG[k][1]};border-color:${tag === k ? TAG[k][1] : 'transparent'}">#${k}</button>`).join('') : '';
  const to = ui.to || [];
  const chips = (G.members || []).map((m) => {
    const on = to.includes(m.name), c = colors[m.name];
    return `<button type="button" class="ch-chip${on ? ' on' : ''}" data-chat-to="${esc(m.name)}" aria-pressed="${on}" style="border-color:${c};${on ? 'background:' + c + ';color:#FFFFFF' : 'color:' + c}">@${esc(m.name)}</button>`;
  }).join('');
  const names = to.map((n) => '@' + n).join(' ');
  const next = 'M-' + ((G.motives || []).reduce((a, m) => Math.max(a, +String(m.motive).slice(2) || 0), 0) + 1);
  const hint = isNew
    ? (names ? `Opens ${next} as #${tag} for ${names}.` : 'Name whom it is for: a new motive needs at least one @name.')
    : `Replies in ${M.motive}, keeping its #${M.kind}, for ${names || (M.opened_by === USER ? (M.to || []).map((t) => '@' + t).join(' ') : '@' + M.opened_by)}.`;
  return `<form class="ch-comp" data-chatform="send" aria-label="Send as User">` +
    (ui.small ? '' : `<div class="ch-row" role="group" aria-label="Where it goes">${seg(!isNew, 'data-chat-mode="reply"', canReply ? 'Reply in ' + esc(M.motive) : 'Reply', !canReply)}${seg(isNew, 'data-chat-mode="new"', 'New motive')}${tags}</div>`) +
    `<div class="ch-row" role="group" aria-label="For"><span class="ch-lab2">For</span>${chips}</div>` +
    `<div class="ch-in"><label for="chattext" class="vh">Message</label>` +
    `<textarea id="chattext" name="text" rows="2" placeholder="${ui.small ? 'Reply as you, User' : 'Say it as you, User. Enter sends, Shift+Enter breaks the line'}">${esc(ui.draft || '')}</textarea>` +
    `<button type="submit" class="ch-send"${ui.busy ? ' disabled' : ''}>${ui.busy ? 'Sending…' : 'Send'}</button></div>` +
    `<span class="ch-hint">${esc(hint)}</span></form>`;
}

/* A builder proves who is speaking with the secret code the user gives it
   (box 44; Work Desks box 28, t-3b76978097): the page only ever knows whether
   a code is set (has_code), never the code. Setting one and removing a member
   are the user's own acts, from here. */
function codeFormHtml(m) {
  return `<form class="ch-code" data-chatform="code" aria-label="${m.has_code ? 'Change' : 'Set'} ${esc(m.name)}'s code">` +
    `<label for="chatcode" class="vh">New code for ${esc(m.name)}</label>` +
    `<input id="chatcode" name="code" type="password" minlength="4" maxlength="128" autocomplete="new-password" spellcheck="false" placeholder="${m.has_code ? 'New code' : 'Code'}">` +
    `<button type="submit" class="kbtn">Save</button><button type="button" class="kbtn quiet" data-chat-code-cancel="1">Cancel</button>` +
    `<small>${m.has_code ? 'The old code stops working at once, in every group. ' : ''}Tell ${esc(m.name)} the code in its own app; only you and it know it.</small></form>`;
}

function membersHtml(G, colors, mock = false, ui = {}) {
  const rows = (G.members || []).map((m) => {
    const c = colors[m.name], n = esc(m.name);
    const code = mock || m.has_code == null ? '' : m.has_code ? ' · code set' : ' · <em>no code yet</em>';
    const acts = mock ? '' : `<span class="ch-macts">` +
      `<button type="button" class="ch-mbtn" data-chat-code="${n}" aria-label="${m.has_code ? 'Change' : 'Set'} ${n}'s code">${m.has_code ? 'Change code' : 'Set code'}</button>` +
      `<button type="button" class="ch-mbtn bad" data-chat-remove="${n}" aria-label="Remove ${n} from ${esc(G.group)}">Remove</button></span>`;
    return `<li class="ch-mem"><div class="ch-mrow">${avatar(m.name, c, 32)}<span class="ch-mm"><b style="color:${c}">${n}</b>` +
      `<span title="${esc(m.conversation_id ? 'ConversationID ' + m.conversation_id : 'Not joined yet')}">${m.joined_at ? 'Joined' : 'Not joined yet'}${code}</span></span></div>` +
      acts + (!mock && ui.codeFor === m.name ? codeFormHtml(m) : '') + `</li>`;
  }).join('');
  const noCode = !mock && (G.members || []).some((m) => m.has_code === false);
  const addForm = mock ? '' :
    `<form class="ch-addb" data-chatform="add"><label for="chatadd" class="vh">Builder's name</label><input id="chatadd" name="members" placeholder="Add a builder by name" autocomplete="off" spellcheck="false">` +
    `<button type="submit" class="kbtn quiet">Add</button></form>`;
  return `<aside class="ch-members" aria-label="Members"><h2>Members</h2><ul>${rows}` +
    `<li class="ch-mem"><div class="ch-mrow">${avatar(USER, USER_COLOR, 32)}<span class="ch-mm"><b style="color:${USER_COLOR}">You (User)</b><span>In every group</span></span></div></li></ul>` +
    (noCode ? `<p class="ch-warn">A builder with no code can't join, read or post. Set one, then tell the builder its code in its own app.</p>` : '') +
    addForm +
    `<p>Each member keeps one colour everywhere: its avatar, its name, and the edge of every message it writes. Its code, which only you and it know, is how Work Desks knows it is speaking.</p></aside>`;
}

/* The motive shown: the one picked if it is still there, else the first. */
export function motiveOf(S, sel, motive) {
  const G = ((S && S.groups) || []).find((g) => g.group === sel) || ((S && S.groups) || [])[0];
  if (!G) return null;
  return (G.motives || []).find((m) => m.motive === motive) || (G.motives || [])[0] || null;
}

/* The group in the stage. ui: { motive, mode, tag, to, draft, busy, newer, said, problem } */
export function chatHtml(S, sel, ui = {}, now = new Date()) {
  if (!S) return `<div class="ch-empty">Reading the group chats…</div>`;
  if (!S.up) return `<div class="ch-empty">${esc(S.note || 'The group chats could not be read.')}</div>`;
  const mock = !!S.mock;
  const groups = S.groups || [];
  if (!groups.length) return `<div class="ch-empty"><b>No group chat yet.</b><span>Add one, name the builders in it, then tell each builder, in its own app, to join under that name.</span>` +
    (mock ? '' : `<button type="button" class="kbtn" data-chat-dialog="new">Add group chat</button>`) + `</div>`;
  const G = groups.find((g) => g.group === sel) || groups[0];
  const colors = colorsOf(groups);
  const M = motiveOf(S, G.group, ui.motive);
  const banner = mock && S.note ? `<p class="ch-said ch-mock">${esc(S.note)}</p>` : '';
  const said = ui.problem ? `<p class="ch-said bad" role="alert">${esc(ui.problem)}</p>` : (ui.said ? `<p class="ch-said">${esc(ui.said)}</p>` : '');
  const head = M ? `<div class="ch-head"><b class="mono">${esc(M.motive)}</b>${tagHtml(M.kind)}` +
    `<span class="ch-who">opened by ${esc(M.opened_by === USER ? 'you' : M.opened_by)}${(M.to || []).length ? ', for ' + M.to.map((t) => '@' + esc(t)).join(' ') : ''}</span>` +
    `<span class="ch-st ${M.open ? 'open' : 'closed'}">${M.open ? 'Open' : 'Closed'}</span>` +
    (!mock && M.open ? `<button type="button" class="kbtn quiet ch-close" data-chat-dialog="close">Close ${esc(M.motive)}</button>` : '') + `</div>` : '';
  const lines = M ? (M.lines || []).map((l) => messageHtml(l, colors, now)).join('') +
    (M.open ? '' : `<li class="ch-end"><span>Closed: </span>${esc(M.conclusion)}</li>`) : '';
  const comp = mock
    ? `<div class="ch-comp ch-readonly"><span class="ch-hint">Read-only mock chat — live builder group chats run privately on the author's workspace.</span></div>`
    : composerHtml(G, M, ui, colors);
  const conv = `<section class="ch-conv" aria-label="Conversation">${head}${banner}${said}` +
    `<ol class="ch-msgs" id="chatmsgs" aria-label="${M ? 'Messages in ' + esc(M.motive) : 'Messages'}">${lines}` +
    `<li class="ch-rule">Only you close a motive. A message from an agent is never your yes.</li></ol>` +
    (ui.newer ? `<button type="button" class="ch-newer" data-chat-jump="1">New messages ↓</button>` : '') +
    comp + `</section>`;
  return `<div class="ch">${motivesHtml(G, M && M.motive)}${conv}${membersHtml(G, colors, mock, ui)}</div>`;
}

/* The Add group chat dialog. f: { name, members: [], problem }. Each builder's
   code field is drawn empty: what the user types is put back into the field by
   the page itself, never written into the HTML (t-58c4e06bb7). */
export function newGroupHtml(S, f = {}) {
  const names = f.members || [];
  const colors = colorsOf((S && S.groups) || [], names);
  const rows = names.map((n) => `<li style="border-color:${colors[n]}">${avatar(n, colors[n], 28)}<b style="color:${colors[n]}">${esc(n)}</b>` +
    `<label class="ch-ngcode"><span class="vh">Code for ${esc(n)}</span><input type="password" data-newg-code="${esc(n)}" maxlength="128" autocomplete="new-password" spellcheck="false" placeholder="Its code"></label>` +
    `<button type="button" class="ch-x" data-newg-remove="${esc(n)}" aria-label="Remove ${esc(n)}">×</button></li>`).join('');
  return `<div class="ch-dlg" role="dialog" aria-modal="true" aria-labelledby="ng-t"><form class="ch-box" data-chatform="make">` +
    `<div class="ch-dh"><div><h2 id="ng-t">Add group chat</h2><span>Builders you name here can talk to each other, and to you as @User.</span></div>` +
    `<button type="button" class="ch-x" data-chat-dialog="" aria-label="Close">×</button></div>` +
    (f.problem ? `<p class="ch-said bad" role="alert">${esc(f.problem)}</p>` : '') +
    `<label>Group name<input name="name" value="${esc(f.name || '')}" autocomplete="off" spellcheck="false" placeholder="e.g. AutomatU_Chat"></label>` +
    `<div class="ch-ng"><span>Builders</span><ul>${rows || '<li class="ch-none">No builder yet.</li>'}</ul>` +
    `<div class="ch-ngadd"><label for="ngadd" class="vh">Builder's name</label><input id="ngadd" name="add" autocomplete="off" spellcheck="false" placeholder="Add a builder by the name you give it">` +
    `<button type="button" class="kbtn quiet" data-newg-add="1">Add</button></div>` +
    `<small>Each builder gets its own colour, kept for it in every group. You are in every group as @User.</small>` +
    `<small>Its code proves it is the one speaking: one code per builder, the same in every group, seen by no other agent. A builder that already has a code keeps it if you leave this blank; one with none can't join until you set it.</small></div>` +
    `<div class="ch-df"><small>Then tell each builder, in its own app, its code and to join under its name.</small>` +
    `<button type="button" class="kbtn quiet" data-chat-dialog="">Cancel</button><button type="submit" class="kbtn">Make the group</button></div></form></div>`;
}

/* The Close a motive dialog. */
export function closeHtml(S, sel, motive, f = {}) {
  const M = motiveOf(S, sel, motive);
  if (!M) return '';
  const colors = colorsOf(S.groups);
  const last = (M.lines || [])[(M.lines || []).length - 1];
  const quote = last ? `<blockquote style="border-color:${colors[last.author]}"><b style="color:${colors[last.author]}">${esc(nameOf(last.author))}</b><p>${esc(last.text)}</p></blockquote>` : '';
  return `<div class="ch-dlg" role="dialog" aria-modal="true" aria-labelledby="cm-t"><form class="ch-box" data-chatform="close">` +
    `<div class="ch-dh"><div><h2 id="cm-t">Close ${esc(M.motive)}</h2><span>${tagHtml(M.kind)} opened by ${esc(M.opened_by === USER ? 'you' : M.opened_by)} · ${M.messages} message${M.messages === 1 ? '' : 's'}</span></div>` +
    `<button type="button" class="ch-x" data-chat-dialog="" aria-label="Close">×</button></div>${quote}` +
    (f.problem ? `<p class="ch-said bad" role="alert">${esc(f.problem)}</p>` : '') +
    `<label>What was concluded<textarea name="conclusion" rows="3">${esc(f.conclusion || '')}</textarea>` +
    `<small>Kept with the motive. ${M.opened_by === USER ? 'You may hold as many open motives as you like.' : 'Closing frees ' + esc(M.opened_by) + ' to open another #' + esc(M.kind) + '.'}</small></label>` +
    `<div class="ch-df"><small>Only you close a motive.</small><button type="button" class="kbtn quiet" data-chat-dialog="">Cancel</button>` +
    `<button type="submit" class="kbtn">Close ${esc(M.motive)}</button></div></form></div>`;
}

/* What a chat form sends, and where. ui carries the composer's choices; open: whether the motive shown is open. */
export function chatAsk(kind, fd, sel, ui = {}, open = false) {
  if (kind === 'make') {
    const members = ui.members || [], given = ui.codes || {};
    const codes = Object.fromEntries(members.map((n) => [n, String(given[n] || '').trim()]).filter(([, c]) => c));
    return { path: '/api/groups/make', body: { name: String(fd.get('name') || '').trim(), members, codes } };
  }
  if (kind === 'code') return { path: '/api/groups/code', body: { name: ui.codeFor, code: String(fd.get('code') || '').trim(), group: sel } };
  if (kind === 'remove') return { path: '/api/groups/remove', body: { group: sel, name: ui.name } };
  if (kind === 'add') return { path: '/api/groups/add', body: { group: sel, members: namesOf(fd.get('members')) } };
  if (kind === 'close') return { path: '/api/groups/close', body: { group: sel, motive: ui.motive, conclusion: String(fd.get('conclusion') || '').trim() } };
  const reply = ui.mode !== 'new' && !!ui.motive && open;
  return { path: '/api/groups/post', body: { group: sel, text: String(fd.get('text') || '').trim(),
    kind: reply ? null : (ui.tag || 'Discuss'), to: ui.to || [], motive: reply ? ui.motive : null } };
}
