/*
 * Repos, at the top of the Build Planner's left side (t-4701caf95e): folding
 * levels from Repos to a repository, to the protocols its code has, to every
 * tool of an MCP, skill of an A2A or agent an ACP client starts, to what that
 * one does and takes. What it
 * shows was read from the code (t-44d9a62fb5); whether the running server offers
 * a tool is known only once the user has checked it (t-672a7d5a84).
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const TYPES = { stdio: 'stdio', http: 'Streamable HTTP', sse: 'SSE' };
const LONG = 320;

const CHEV = '<svg class="pl-chev" width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2.5 8 6l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';

/* One folding row: its arrow, its name, and a few words at its end. */
export function foldRow(k, open, name, more = '', cls = '', attrs = '') {
  return `<button type="button" class="pl-fold ${cls}" data-pl="fold" data-k="${esc(k)}" aria-expanded="${open}"${attrs}>${CHEV}${name}${more ? `<i>${more}</i>` : ''}</button>`;
}
export const keyOf = { repo: (r) => 'r ' + r.repo, server: (r, s) => `s ${r.repo} ${kindOf(s)} ${s.file}`, tool: (r, s, t) => `t ${r.repo} ${kindOf(s)} ${s.file} ${t.name}` };
const kindOf = (s) => [s.kind, s.role].filter(Boolean).join(' ');   // a file can hold both sides of an ACP
const WHAT = { MCP: 'tool', A2A: 'skill', ACP: 'agent' };

const count = (n, what) => `${n} ${what}${n === 1 ? '' : 's'}`;
const wordsOf = (q) => String(q || '').toLowerCase().match(/[\p{L}\p{N}_]+/gu) || [];
const holds = (words, ...texts) => { const t = texts.join(' ').toLowerCase(); return words.every((w) => t.includes(w)); };

/* What a search leaves: a repository or a server named by it whole, or only the tools that hold its words. */
export function findTools(repos, read, q) {
  const words = wordsOf(q);
  if (!words.length) return (repos || []).map((r) => ({ r, servers: serversOf(read, r) }));
  return (repos || []).flatMap((r) => {
    const servers = (serversOf(read, r) || []).flatMap((s) => {
      if (holds(words, kindOf(s), s.name)) return [s];
      const tools = s.tools.filter((t) => holds(words, r.name, kindOf(s), s.name, t.name, t.does));
      return tools.length ? [{ ...s, tools, found: s.tools.length }] : [];
    });
    return servers.length ? [{ r, servers }] : holds(words, r.name) ? [{ r, servers: serversOf(read, r) }] : [];
  });
}
const serversOf = (read, r) => { const x = (read || {})[r.repo]; return x && x.servers; };

/* What an MCP or A2A found in a repository brings to a card: an MCP is a server
   there, as that is what its code was seen to be (t-2edd60a447), with its type and the
   tools it offers; an ACP is the side its code was seen to be (t-d7f1873651), with the agents it starts. One its code adds only under a setting comes along once the server was seen to offer it. */
export function protocolFrom(s) {
  const type = s.kind === 'A2A' ? '' : s.types[0] || 'stdio';
  return { kind: s.kind, role: s.kind === 'MCP' ? 'server' : s.role || '', name: s.name, type, bearer: !!s.bearer && type !== 'stdio', tools: s.tools.filter((t) => t.offered === true || (t.offered !== false && !t.maybe)).map((t) => t.name) };
}

export function reposHtml(P) {
  const q = !!wordsOf(P.q).length, rows = findTools(P.repos, P.read, P.q);
  if (q && !rows.length) return '';
  const open = q || P.open.has('repos');
  const inner = !open ? '' : !P.repos ? `<p class="pl-none">${P.reposFailed ? esc(P.reposFailed) : 'Reading the repositories…'}</p>`
    : rows.length ? rows.map((x) => repoHtml(P, x, q)).join('') : '<p class="pl-none">No repository is linked to a canvas yet. Link one on the Canvas tab, and those beside it show here.</p>';
  return `<section class="pl-sec">${foldRow('repos', open, '<b>Repos</b>', P.repos && !q ? String(P.repos.length) : '', 'top')}${inner && `<div class="pl-tree">${inner}</div>`}</section>`;
}

function repoHtml(P, { r, servers }, q) {
  const k = keyOf.repo(r), open = (q && !!(servers || []).length) || P.open.has(k), x = (P.read || {})[r.repo];
  const kinds = [...new Set((servers || []).map((s) => s.kind))].join(' · ');
  const inner = !open ? '' : x && x.failed ? `<p class="pl-none bad">It could not be read: ${esc(x.failed)}</p>` : !servers ? '<p class="pl-none">Reading its code…</p>'
    : servers.length ? servers.map((s) => serverHtml(P, r, s)).join('') : '<p class="pl-none">No MCP, A2A or ACP in its Python or JavaScript code.</p>';
  return foldRow(k, open, `<b>${esc(r.name)}</b>`, kinds, `repo${servers && !servers.length ? ' none' : ''}`) + (inner && `<div class="pl-in">${inner}</div>`);
}

const listed = (names) => names.map((x) => x.replace(/_/g, ' ')).join(', ');
function serverHtml(P, r, s) {
  const k = keyOf.server(r, s), open = !!s.found || P.open.has(k), what = WHAT[s.kind], none = s.kind === 'ACP' && !s.tools.length;
  const ready = !!P.d, here = `data-repo="${esc(r.repo)}" data-file="${esc(s.file)}" data-kind="${s.kind}"${s.role ? ` data-role="${s.role}"` : ''}`;
  const row = foldRow(k, open, `<em>${kindOf(s)}</em><b>${esc(s.name)}</b>`, s.found ? `${s.tools.length} of ${s.found}` : none ? '' : String(s.tools.length), 'server',
    ` draggable="${ready}" ${here} title="${esc([s.types.map((t) => TYPES[t]).join(', '), none ? '' : count(s.found || s.tools.length, what), s.file].filter(Boolean).join(' · '))}${ready ? '. Drag onto a card.' : ''}"`);
  if (!open) return row;
  const busy = P.checking === k;
  const says = [s.types.map((t) => TYPES[t]).join(', '), s.bearer ? 'bearer token' : ''].filter(Boolean).join(' · ');
  const acts = `<div class="pl-acts"><button type="button" class="kbtn quiet" data-pl="bring" ${here}${ready ? '' : ' disabled'} title="${ready ? `Adds it to the picked card${none ? '' : `, with its ${what}s`}` : 'Open a design first'}">Add to card</button>` +
    (s.kind === 'MCP' ? `<button type="button" class="kbtn quiet" data-pl="check" data-k="${esc(k)}" ${here}${busy ? ' disabled' : ''} title="Starts the server, asks which tools it offers, and closes it. No tool is run.">${busy ? 'Checking…' : 'Check it works'}</button>` : '') + '</div>';
  const said = s.said ? `<p class="pl-works${s.works === true ? ' ok' : s.works === false ? ' bad' : ''}" role="status">${esc(s.said)}</p>` : '';
  const acp = s.kind !== 'ACP' ? '' : [s.tools.length && 'Starts the agents below', (s.calls || []).length && `Asks them for ${listed(s.calls)}`, (s.answers || []).length && `Answers ${listed(s.answers)}`]
    .filter(Boolean).map((x) => `<p class="pl-none">${esc(x)}.</p>`).join('');
  const unread = (s.unread || []).length ? `<p class="pl-none">More tools are added in a way that cannot be read here: ${esc(s.unread.join(', '))}. ${s.kind === 'MCP' ? 'Check it to see them.' : ''}</p>` : '';
  return row + `<div class="pl-in">${says ? `<p class="pl-none">${esc(says)}</p>` : ''}${acts}${said}${acp}${s.tools.map((t) => toolHtml(P, r, s, t)).join('')}${unread}</div>`;
}

/* What is known of a tool, beside its name. Offered, not working: no tool is ever called (t-7de5ddd2c3). */
const mark = (s, t) => (t.offered === false ? 'not offered now' : t.offered && !t.file ? 'not in the code' : t.offered ? '<span class="ok">offered</span>' : t.maybe ? 'only with a setting' : '');

function toolHtml(P, r, s, t) {
  const k = keyOf.tool(r, s, t), open = P.open.has(k);
  const row = foldRow(k, open, `<code>${esc(t.name)}</code>`, mark(s, t), `tool${t.offered === false ? ' off' : ''}`);
  if (!open) return row;
  const does = t.does.length > LONG ? t.does.slice(0, t.does.lastIndexOf(' ', LONG)).replace(/[\s.,;:-]+$/, '') + '…' : t.does;
  const takes = t.takes.length ? `<ul>${t.takes.map((x) => `<li><code>${esc(x.name)}</code>${x.type ? ` <span>${esc(x.type)}</span>` : ''}${x.needed ? '' : ' <i>optional</i>'}</li>`).join('')}</ul>` : '<p>nothing</p>';
  return row + `<div class="pl-tool">${does ? `<p${does !== t.does ? ` title="${esc(t.does)}"` : ''}>${esc(does)}</p>` : ''}` +
    (s.kind === 'MCP' ? `<h4>Takes</h4>${takes}<h4>Gives back</h4><p>${t.gives ? `<code>${esc(t.gives)}</code>` : 'The code does not say.'}</p>` : '') +
    (t.file ? `<h4>In the code</h4><p><code>${esc(t.file)}:${t.line}</code></p>` : '') + '</div>';
}
