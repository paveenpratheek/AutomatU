/*
 * The Groups section of the Knowledge Desk tab (box 41; t-44e5ed07b1 in
 * Project WorkDesk): the builders' chat groups, kept by Work Desks, seen and
 * steered by the user. Every group with its members - who has joined, with
 * the ConversationID handed over - and its motives, open first, each with its
 * messages as the hub wrote them: "M-7 #Raise @name: text". The user makes a
 * group, names its members, posts as User and closes a motive with what was
 * concluded; AutomatU passes it on and keeps none of it. No DOM here, so it is
 * tested in Node.
 */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const KINDS = ['Discuss', 'Raise', 'Task'];

const when = (iso, now) => {
  if (!iso) return '';
  const d = new Date(iso), n = now || new Date();
  const hm = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  return d.toDateString() === n.toDateString() ? hm : d.toLocaleDateString([], { day: 'numeric', month: 'short' }) + ' ' + hm;
};

/* Names typed as "a, b @c" -> ['a', 'b', 'c']. */
export const namesOf = (s) => String(s || '').split(/[\s,;]+/).map((x) => x.replace(/^@/, '').trim()).filter(Boolean);

function lineHtml(l, now) {
  const me = l.author === 'User';
  return `<div class="gr-l${me ? ' me' : ''}"><div class="gr-by"><b>${esc(me ? 'You' : l.author)}</b><span class="mt">${esc(when(l.at, now))}</span></div>` +
    `<div class="gr-tx"><span class="gr-tag t-${esc(String(l.kind).toLowerCase())}">#${esc(l.kind)}</span>` +
    (l.to || []).map((t) => `<span class="gr-to">@${esc(t)}</span>`).join('') + ` ${esc(l.text)}</div></div>`;
}

function motiveHtml(g, m, now) {
  const head = `<div class="gr-mh"><b>${esc(m.motive)}</b><span class="gr-tag t-${esc(String(m.kind).toLowerCase())}">#${esc(m.kind)}</span>` +
    `<span class="mt">opened by ${esc(m.opened_by === 'User' ? 'you' : m.opened_by)}</span>` +
    `<span class="gr-st ${m.open ? 'open' : 'closed'}">${m.open ? 'Open' : 'Closed'}</span></div>`;
  const lines = (m.lines || []).map((l) => lineHtml(l, now)).join('');
  const end = m.open
    ? `<form class="gr-close" data-grform="close" data-group="${esc(g)}" data-motive="${esc(m.motive)}">` +
      `<input name="conclusion" placeholder="What was concluded" autocomplete="off"><button type="submit" class="kbtn quiet">Close ${esc(m.motive)}</button></form>`
    : `<div class="gr-end"><span class="mt">Closed: </span>${esc(m.conclusion)}</div>`;
  return `<section class="gr-m${m.open ? '' : ' done'}">${head}${lines}${end}</section>`;
}

function postHtml(G, f) {
  const open = (G.motives || []).filter((m) => m.open);
  const names = (G.members || []).map((m) => m.name);
  return `<form class="kdform gr-post" data-grform="post" data-group="${esc(G.group)}">` +
    `<div class="kdrow"><label>In<select name="motive"><option value="">A new motive</option>` +
    open.map((m) => `<option value="${esc(m.motive)}"${f.motive === m.motive ? ' selected' : ''}>${esc(m.motive)} #${esc(m.kind)} - ${esc(String(m.first).slice(0, 40))}</option>`).join('') + `</select></label>` +
    `<label>Tag<select name="kind">` + KINDS.map((k) => `<option value="${k}"${f.kind === k ? ' selected' : ''}>#${k}</option>`).join('') + `</select></label></div>` +
    `<label>For<input name="to" value="${esc(f.to || '')}" placeholder="${esc(names.map((n) => '@' + n).join(' '))}" autocomplete="off" spellcheck="false"></label>` +
    `<label>Message<textarea name="text" rows="2" placeholder="Say it as you, User">${esc(f.text || '')}</textarea></label>` +
    `<div class="kdrow"><button type="submit" class="kbtn"${f.busy ? ' disabled' : ''}>Send as User</button>` +
    `<span class="mt">A new motive takes its tag and the names it is for; a reply keeps its motive's tag.</span></div></form>`;
}

function membersHtml(G) {
  return `<div class="gr-mem">` + (G.members || []).map((m) => `<span class="gr-who${m.joined_at ? ' in' : ''}" title="${esc(m.conversation_id ? 'ConversationID ' + m.conversation_id : 'not joined yet')}">` +
    `@${esc(m.name)}<span class="mt">${m.joined_at ? 'joined' : 'not joined yet'}</span></span>`).join('') +
    `<span class="gr-who in">@User<span class="mt">you</span></span>` +
    `<form class="gr-add" data-grform="add" data-group="${esc(G.group)}"><input name="members" placeholder="Add builders by name" autocomplete="off" spellcheck="false">` +
    `<button type="submit" class="kbtn quiet">Add</button></form></div>`;
}

/* S: { up, note, groups: [view], sel, said, problem, form: { post: {...}, make: {...} } } */
export function groupsHtml(S, now = new Date()) {
  if (!S) return `<section class="kd"><h2>Groups</h2><div class="status">Reading the groups…</div></section>`;
  const f = S.form || {}, make = f.make || {};
  const said = S.problem ? `<p class="said bad">${esc(S.problem)}</p>` : (S.said ? `<p class="said">${esc(S.said)}</p>` : '');
  const makeForm = `<form class="kdform gr-make" data-grform="make"><h3>Make a group</h3>` +
    `<label>Name<input name="name" value="${esc(make.name || '')}" placeholder="e.g. automatu-and-workdesks" autocomplete="off" spellcheck="false"></label>` +
    `<label>Builders in it, by the names you give them<input name="members" value="${esc(make.members || '')}" placeholder="claude-automatu-builder agy-workdesks-builder" autocomplete="off" spellcheck="false"></label>` +
    `<div class="kdrow"><button type="submit" class="kbtn">Make the group</button><span class="mt">Then tell each builder, in its own app, to join it under that name.</span></div></form>`;
  if (!S.up) return `<section class="kd"><h2>Groups</h2><p class="muted">${esc(S.note || 'The groups could not be read.')}</p></section>`;
  const groups = S.groups || [];
  if (!groups.length) return `<section class="kd"><h2>Groups</h2>${said}<p class="muted">No group yet. Make one, and the builders you name in it can talk to each other and to you.</p>${makeForm}</section>`;
  const G = groups.find((g) => g.group === S.sel) || groups[0];
  const chips = `<div class="kfdesks">` + groups.map((g) => {
    const open = (g.motives || []).filter((m) => m.open).length;
    return `<button type="button" class="kchip${g.group === G.group ? ' on' : ''}" data-gr-pick="${esc(g.group)}">${esc(g.group)}` +
      (open ? `<span class="badge">${open}</span>` : '') + `</button>`;
  }).join('') + `</div>`;
  const motives = (G.motives || []).length ? (G.motives || []).map((m) => motiveHtml(G.group, m, now)).join('')
    : `<p class="muted">Nothing said yet. A builder's first #Discuss, #Raise or #Task opens a motive, M-1.</p>`;
  return `<div class="kx"><section class="kxmain"><h2>${esc(G.group)}</h2>${said}${chips}${membersHtml(G)}${motives}${postHtml(G, f.post || {})}</section>` +
    `<aside class="kxside">${makeForm}</aside></div>`;
}

/* What a Groups form sends, and where. */
export function groupAsk(kind, fd, ds) {
  if (kind === 'make') return { path: '/api/groups/make', body: { name: String(fd.get('name') || '').trim(), members: namesOf(fd.get('members')) } };
  if (kind === 'add') return { path: '/api/groups/add', body: { group: ds.group, members: namesOf(fd.get('members')) } };
  if (kind === 'close') return { path: '/api/groups/close', body: { group: ds.group, motive: ds.motive, conclusion: String(fd.get('conclusion') || '').trim() } };
  const motive = String(fd.get('motive') || '');
  return { path: '/api/groups/post', body: { group: ds.group, text: String(fd.get('text') || '').trim(),
    kind: motive ? null : String(fd.get('kind') || ''), to: namesOf(fd.get('to')), motive: motive || null } };
}
