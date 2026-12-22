/*
 * Agent Chats in a small window on top (box 47, t-e53f117167): the browser's
 * Document Picture-in-Picture window, which stays above other apps and is
 * moved about like any window, so a chat is followed without AutomatU in front.
 * It reads, switches between groups and motives, and replies as the user;
 * everything else stays on the page (t-9852e9efa7).
 * While it is open it reads the groups by its own timer and its own fetch:
 * AutomatU's tab is then in the background, where the browser slows its timers
 * and may freeze it (t-624a5a2ebc). Each part is drawn by itself, so messages
 * come in while the user types and what is typed stays (t-6e73851627).
 */
import { USER, chatAsk, colorsOf, composerHtml, messageHtml, motiveOf, tagHtml } from './groups.js';

export const EVERY = 4000, GIVE_UP = 30000;
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const keyOf = (group, motive) => group + '/' + motive;
const eachMotive = (S) => ((S && S.groups) || []).flatMap((G) => (G.motives || []).map((M) => ({ G, M, key: keyOf(G.group, M.motive) })));

/* Every motive's count of messages, as the user finds them when the window opens. */
export const seenNow = (S) => Object.fromEntries(eachMotive(S).map(({ M, key }) => [key, (M.lines || []).length]));

/* How many messages by others came in each motive since the user last saw it: key -> count, none left out. */
export function unseen(S, seen) {
  return Object.fromEntries(eachMotive(S).map(({ M, key }) =>
    [key, (M.lines || []).slice(seen[key] || 0).filter((l) => l.author !== USER).length]));
}

/* The top line: what is shown, and how many messages wait in the other motives. */
export function topHtml(G, M, waiting, open) {
  return `<button type="button" class="cp-pick" data-cp-list="1" aria-expanded="${open}" aria-controls="cplist" title="Pick another group or motive">` +
    `<b>${esc(G.group)}</b>${M ? `<span class="mono">${esc(M.motive)}</span>${tagHtml(M.kind)}<span class="ch-st ${M.open ? 'open' : 'closed'}">${M.open ? 'Open' : 'Closed'}</span>` : ''}` +
    `${waiting ? `<span class="cp-new">${waiting} new elsewhere</span>` : ''}` +
    `<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="${open ? 'M2.5 7.5 6 4l3.5 3.5' : 'M2.5 4.5 6 8l3.5-3.5'}" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg></button>`;
}

/* The list the top line opens: every group with its motives, those with new messages marked. */
export function listHtml(S, shown, fresh) {
  return (S.groups || []).map((G) => `<section><h2>${esc(G.group)}</h2>` + ((G.motives || []).map((M) => {
    const key = keyOf(G.group, M.motive), n = key === shown ? 0 : fresh[key] || 0;
    return `<button type="button" class="cp-row${key === shown ? ' on' : ''}" data-cp-group="${esc(G.group)}" data-cp-motive="${esc(M.motive)}"${key === shown ? ' aria-current="true"' : ''}>` +
      `<span class="ch-mh"><b>${esc(M.motive)}</b>${tagHtml(M.kind)}${n ? `<span class="cp-new">${n} new</span>` : ''}<span class="ch-st ${M.open ? 'open' : 'closed'}">${M.open ? 'Open' : 'Closed'}</span></span>` +
      `<span class="ch-first">${esc(M.open ? M.first : (M.conclusion || M.first))}</span></button>`;
  }).join('') || `<p class="ch-none">Nothing said yet.</p>`) + `</section>`).join('');
}

export function linesHtml(G, M, colors, now) {
  if (!M) return `<li class="ch-rule">Nothing said yet in ${esc(G.group)}. Start a motive on AutomatU's Agent Chats page.</li>`;
  return (M.lines || []).map((l) => messageHtml(l, colors, now)).join('') +
    (M.open ? '' : `<li class="ch-end"><span>Closed: </span>${esc(M.conclusion)}</li>`);
}

/* The box to reply in, or why there is none. */
export function replyHtml(S, G, M, ui, colors) {
  const none = S.mock ? 'A read-only sample chat.' : !M ? '' : M.open ? null : `${esc(M.motive)} is closed. Start a new motive on AutomatU's Agent Chats page.`;
  return none == null ? composerHtml(G, M, { ...ui, mode: 'reply', small: true }, colors)
    : none && `<div class="ch-comp ch-readonly"><span class="ch-hint">${none}</span></div>`;
}

const PAGE = `<header id="cptop"></header><p id="cpsaid" class="ch-said bad" role="alert" hidden></p>` +
  `<div class="cp-mid"><ol id="cpmsgs" class="ch-msgs" aria-label="Messages"></ol>` +
  `<button type="button" id="cpnew" class="ch-newer" data-chat-jump="1" hidden>New messages ↓</button>` +
  `<nav id="cplist" class="cp-list" aria-label="Groups and motives" hidden></nav></div><div id="cpcomp"></div>`;

/* The window itself. groups(): the groups as last read; load(get): reads them
   again with the fetch given; post(path, body, get): sends; got(groups): the
   answer to what was sent; changed(): the window opened or closed. */
export function chatPop({ groups, load, post, got, changed, view = globalThis }) {
  let W = null, P = null;
  const el = (id) => W.document.getElementById(id);
  const can = () => 'documentPictureInPicture' in view;
  const reader = (w) => (url, opt) => w.fetch(new URL(url, view.location.href).href, opt);
  const atEnd = (b) => b.scrollHeight - b.scrollTop - b.clientHeight < 40;
  const toEnd = () => { const b = el('cpmsgs'); b.scrollTop = b.scrollHeight; };
  const put = (id, html) => { if (P.drawn[id] === html) return false; P.drawn[id] = html; el(id).innerHTML = html; return true; };

  async function open(group, motive) {
    let w;
    try { w = await view.documentPictureInPicture.requestWindow({ width: 400, height: 600 }); }
    catch (e) { return 'The browser did not open the small window: ' + e.message; }
    W = w;
    P = { group, motive, to: [], draft: '', busy: false, problem: '', list: false, seen: null, last: null, key: null, end: true, drawn: {} };
    const d = w.document;
    d.title = 'Agent Chats';
    d.documentElement.lang = 'en';
    for (const from of view.document.querySelectorAll('link[rel="stylesheet"]')) {
      const link = d.createElement('link');
      link.rel = 'stylesheet';
      link.href = from.href;
      link.onload = () => { if (W === w && P.end) toEnd(); };   // the messages take their height from it
      d.head.append(link);
    }
    d.body.className = 'cp';
    d.body.innerHTML = PAGE;
    d.addEventListener('click', click);
    d.addEventListener('input', (e) => { if (e.target.id === 'chattext') P.draft = e.target.value; });
    d.addEventListener('keydown', key);
    d.addEventListener('submit', (e) => { e.preventDefault(); say(); });
    el('cpmsgs').addEventListener('scroll', () => { P.end = atEnd(el('cpmsgs')); if (P.end && !el('cpnew').hidden) draw(); });
    w.addEventListener('resize', () => { if (P.end) toEnd(); });
    w.addEventListener('pagehide', () => { if (W === w) { W = P = null; changed(); } });
    // One read at a time: on a busy PC an answer can take longer than the wait for the next.
    let reading = false;
    const get = (url) => reader(w)(url, { signal: w.AbortSignal.timeout(GIVE_UP) });
    w.setInterval(() => {
      if (reading) return;
      reading = true;
      load(get).finally(() => { reading = false; });
    }, EVERY);
    draw();
    changed();
    return '';
  }

  function draw() {
    if (!W) return;
    const now = groups();
    if (now && now.up) P.last = now;
    const S = P.last, off = now && !now.up ? now.note || 'The group chats could not be read.' : '';
    const said = P.problem || off;
    el('cpsaid').hidden = !said;
    el('cpsaid').textContent = said;
    if (!S || !(S.groups || []).length) { put('cpmsgs', `<li class="ch-rule">${S ? 'No group chat yet.' : 'Reading the group chats…'}</li>`); return; }
    const G = S.groups.find((g) => g.group === P.group) || S.groups[0], M = motiveOf(S, G.group, P.motive);
    P.group = G.group; P.motive = M && M.motive;
    P.seen ||= seenNow(S);
    const colors = colorsOf(S.groups), at = keyOf(G.group, P.motive), moved = at !== P.key;
    P.key = at;
    const end = moved || atEnd(el('cpmsgs'));
    put('cpmsgs', linesHtml(G, M, colors));
    if (end) { toEnd(); if (M) P.seen[at] = (M.lines || []).length; }
    P.end = end;
    const fresh = unseen(S, P.seen), here = fresh[at] || 0;
    el('cpnew').hidden = !here;
    put('cptop', topHtml(G, M, Object.values(fresh).reduce((a, n) => a + n, 0) - here, P.list));
    el('cplist').hidden = !P.list;
    if (P.list) put('cplist', listHtml(S, at, fresh));
    const box = el('chattext'), typing = !!box && W.document.activeElement === box;
    const caret = typing ? [box.selectionStart, box.selectionEnd] : null;
    if (put('cpcomp', replyHtml(S, G, M, { to: P.to, busy: P.busy }, colors))) {
      const next = el('chattext');
      if (next) { next.value = P.draft; if (typing) { next.focus(); next.setSelectionRange(...caret); } }
      if (end) toEnd();   // the box took or gave up height
    }
  }

  function click(e) {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    const d = b.dataset;
    if (d.cpList != null) P.list = !P.list;
    else if (d.cpMotive != null) { P.group = d.cpGroup; P.motive = d.cpMotive; P.to = []; P.problem = ''; P.list = false; }
    else if (d.chatTo != null) P.to = P.to.includes(d.chatTo) ? P.to.filter((n) => n !== d.chatTo) : P.to.concat(d.chatTo);
    else if (d.chatJump != null) toEnd();
    else return;
    draw();
    if ((d.cpMotive != null || d.chatTo != null) && el('chattext')) el('chattext').focus();
  }

  function key(e) {
    if (e.key === 'Escape' && P.list) { P.list = false; draw(); }
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.target.id === 'chattext') { e.preventDefault(); say(); }
  }

  async function say() {
    const mine = P, w = W, text = P.draft.trim();
    const M = P.last && P.last.groups.some((g) => g.group === P.group) ? motiveOf(P.last, P.group, P.motive) : null;
    if (P.busy || !text || !M || !M.open) return;
    const { path, body } = chatAsk('send', { get: () => text }, P.group, { mode: 'reply', motive: M.motive, to: P.to }, true);
    P.busy = true; P.problem = '';
    draw();
    let problem = '';
    try {
      const j = await post(path, body, reader(w));
      problem = j.problem || (typeof j.detail === 'string' ? j.detail : '');
      if (j.groups) got({ up: j.up, note: j.note, groups: j.groups });
    } catch (err) { problem = 'AutomatU could not send it: ' + err.message; }
    if (P !== mine) return;   // closed meanwhile, or opened again
    P.busy = false; P.problem = problem;
    if (!problem) {
      P.to = [];
      if (P.draft.trim() === text) { P.draft = ''; if (el('chattext')) el('chattext').value = ''; }
      toEnd();
    }
    draw();
  }

  return {
    draw,
    isOpen: () => !!W,
    /* The button for the page's top right: none where the browser has no such window. */
    button: () => (can() ? `<button type="button" class="kbtn quiet cp-btn" data-cp-toggle="1" title="${W ? 'Close the small chat window' : 'Open the chat in a small window that stays on top of other apps'}">` +
      `<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true"><rect x="1.75" y="2.75" width="12.5" height="10.5" rx="2"/><rect x="7.75" y="7.25" width="4.5" height="4" rx="0.75" fill="currentColor"/></svg>${W ? 'Close small window' : 'Pop out'}</button>` : ''),
    /* The user's click: opens it on the motive the page shows, or closes it; answers with what went wrong, if anything. */
    toggle: async (group, motive) => { if (W) { W.close(); return ''; } return open(group, motive); },
  };
}
