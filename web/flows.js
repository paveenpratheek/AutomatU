/*
 * Flows in a design (t-acf6c49c3e): layers, each a named path of data through
 * it. Choosing one at the right shows only its lines, numbered in order, with
 * the other cards faded, and nothing moves (t-4a34038181). With the Flow tool a
 * click puts a line into the chosen flow or takes it out (t-7decc70244). A line
 * keeps its step in each of its flows itself (t-9e689d8498): { f1: 3 }.
 * Flows are kept in groups, such as one system drawn through a tunnel
 * (t-97e9ccf5c9): a design lists its groups, and a flow names its own in g, so
 * a group can be made before any flow is in it (t-244b4087f4).
 * No DOM here, so it is tested in Node; plannerpage.js puts it on the page.
 */
import { pencil } from './kinds.js';
import { tunnelsOf } from './tunnels.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const MOST = 24;

export const flowsOf = (d) => (d && d.flows) || [];
const stepOf = (l, id) => (l.f && l.f[id]) || 0;
/* A flow's lines in order. */
export const linesIn = (d, id) => (id ? d.lines.filter((l) => stepOf(l, id)).sort((a, b) => stepOf(a, id) - stepOf(b, id)) : []);

export function addFlow(d, name, g = '') {
  let n = 1;
  while (flowsOf(d).some((f) => f.id === 'f' + n)) n++;
  return { d: { ...d, flows: flowsOf(d).concat({ id: 'f' + n, name: name.trim(), ...(g && { g }) }) }, id: 'f' + n };
}

/* ------------------------------------------------------------ groups */

export const groupsOf = (d) => (d && d.groups) || [];
export function addGroup(d, name) {
  let n = 1;
  while (groupsOf(d).some((g) => g.id === 'g' + n)) n++;
  return { d: { ...d, groups: groupsOf(d).concat({ id: 'g' + n, name: name.trim() }) }, id: 'g' + n };
}
export const setGroup = (d, id, over) => ({ ...d, groups: groupsOf(d).map((g) => (g.id === id ? { ...g, ...over } : g)) });
/* A flow put in a group, or with none, out of any. */
export const putIn = (d, id, g) => ({ ...d, flows: flowsOf(d).map((f) => { if (f.id !== id) return f; const { g: was, ...rest } = f; return g ? { ...rest, g } : rest; }) });
/* Its flows stay, out of any group. */
export const dropGroup = (d, id) => ({ ...flowsOf(d).filter((f) => f.g === id).reduce((x, f) => putIn(x, f.id, ''), d), groups: groupsOf(d).filter((g) => g.id !== id) });
/* The group most of the flows touching these cards are in: the group of a place. Empty when none is. */
export function groupAt(d, cards) {
  const held = new Set(groupsOf(d).map((g) => g.id)), n = new Map();
  for (const f of flowsOf(d)) if (held.has(f.g) && linesIn(d, f.id).some((l) => cards.has(l.a) || cards.has(l.b))) n.set(f.g, (n.get(f.g) || 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1])[0]?.[0] || '';
}
/* Open: as the user left it; otherwise in 3D the active stack's group, or in 2D when it holds the chosen flow, or is the group of the place in view (P.here; '*' opens every one). */
export const isOpen = (P, g, active) => (P.gopen && P.gopen.has(g.id) ? P.gopen.get(g.id) : active !== undefined ? g.id === active : P.here === '*' || g.id === P.here || flowsOf(P.d).some((f) => f.g === g.id && f.id === P.flow));
export const setFlow = (d, id, over) => ({ ...d, flows: flowsOf(d).map((f) => (f.id === id ? { ...f, ...over } : f)) });
function without(l, id) {
  const { [id]: gone, ...f } = l.f || {}, { f: was, ...rest } = l;
  return Object.keys(f).length ? { ...rest, f } : rest;
}
/* Its lines stay, as they are in the other flows. */
export const dropFlow = (d, id) => ({ ...d, flows: flowsOf(d).filter((f) => f.id !== id), lines: d.lines.map((l) => (stepOf(l, id) ? without(l, id) : l)) });
/* One line put at the end of a flow, or with `out`, taken out of it when it is there. `is` tells the line. */
export function step(d, id, is, out = false) {
  const last = Math.max(0, ...d.lines.map((l) => stepOf(l, id)));
  return { ...d, lines: d.lines.map((l) => (!is(l) ? l : !stepOf(l, id) ? { ...l, f: { ...l.f, [id]: last + 1 } } : out ? without(l, id) : l)) };
}
/* A step moved up by one, changing places with the one before it. */
export function raise(d, id, n) {
  const lines = linesIn(d, id), a = lines[n - 1], b = lines[n - 2];
  if (!a || !b) return d;
  const at = new Map([[a, stepOf(b, id)], [b, stepOf(a, id)]]);
  return { ...d, lines: d.lines.map((l) => (at.has(l) ? { ...l, f: { ...l.f, [id]: at.get(l) } } : l)) };
}
/* What a chosen flow shows: each of its lines with its number, and its cards. Nothing when none is chosen or it has no line yet. */
export function shownBy(d, id) {
  const lines = linesIn(d, id);
  return lines.length ? { no: new Map(lines.map((l, i) => [l, i + 1])), cards: new Set(lines.flatMap((l) => [l.a, l.b])), tunnels: new Set(lines.map((l) => l.t)) } : null;
}

function formHtml(P, asLayers = false) {
  const E = P.flowEdit, lines = linesIn(P.d, E.id), n = lines.length, name = (id, l) => esc(id ? P.d.cards.find((c) => c.id === id).method : `the tunnel ${tunnelsOf(P.d).find((t) => t.id === l.t).name}`);
  const steps = !n ? '' : `<ol class="pl-steps">${lines.map((l, i) => `<li><b>${i + 1}</b><span>${name(l.a)} to ${name(l.b, l)}</span>${i ? `<button type="button" data-pl="flowup" data-n="${i + 1}" aria-label="Move step ${i + 1} up" title="Move it up">↑</button>` : ''}</li>`).join('')}</ol>`;
  const gs = groupsOf(P.d), pick = !gs.length ? '' : `<label>Group<select data-plfgroup><option value="">None</option>${gs.map((g) => `<option value="${esc(g.id)}"${(E.g || '') === g.id ? ' selected' : ''}>${esc(g.name)}</option>`).join('')}</select></label>`;
  const noun = asLayers ? 'layer' : 'flow';
  return `<div class="pl-kform"><label>${asLayers ? 'Layer name' : 'What flows'}<input data-plflow value="${esc(E.name)}" maxlength="60" autocomplete="off" placeholder="You ask Knowledge Desk"></label>${pick}${steps}` +
    (E.sure ? `<p>The ${noun} goes. Its ${n} line${n === 1 ? ' stays' : 's stay'} in the design.</p>` : '') +
    `<div class="pl-kacts">${E.id ? `<button type="button" class="kbtn" data-pl="flowclose">Done</button><button type="button" class="kbtn quiet${E.sure ? ' hot' : ''}" data-pl="unflow">${E.sure ? 'Remove anyway' : 'Remove'}</button>`
      : `<button type="button" class="kbtn" data-pl="flowadd">Add ${noun}</button><button type="button" class="kbtn quiet" data-pl="flowclose">Cancel</button>`}</div></div>`;
}

function groupFormHtml(P, asLayers = false) {
  const G = P.groupEdit, n = G.id ? flowsOf(P.d).filter((f) => f.g === G.id).length : 0, noun = asLayers ? 'layer' : 'flow';
  return `<div class="pl-kform"><label>Group of ${noun}s<input data-plgroup value="${esc(G.name)}" maxlength="60" autocomplete="off" placeholder="GitX"></label>` +
    (G.sure ? `<p>The group goes. Its ${n} ${noun}${n === 1 ? ' stays' : 's stay'}, in no group.</p>` : '') +
    `<div class="pl-kacts">${G.id ? `<button type="button" class="kbtn" data-pl="groupclose">Done</button><button type="button" class="kbtn quiet${G.sure ? ' hot' : ''}" data-pl="ungroup">${G.sure ? 'Remove anyway' : 'Remove'}</button>`
      : '<button type="button" class="kbtn" data-pl="groupadd">Add group</button><button type="button" class="kbtn quiet" data-pl="groupclose">Cancel</button>'}</div></div>`;
}
const fold = '<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M4 2.5 7.5 6 4 9.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';

/* Above the lines at the right: with Flow taken (or in the Layers bar, t-05eaee7e54) it makes and changes them; otherwise they are there to choose, once there is one. */
export const flowsShown = (P) => !!P.d && (P.tool === 'flow' || flowsOf(P.d).length > 0);
export function flowsHtml(P, opts = {}) {
  const asLayers = !!opts.layers, three = asLayers && opts.mode === '3d';
  if (!asLayers && !flowsShown(P)) return '';
  if (!P.d) return '';
  const on = asLayers || P.tool === 'flow', E = on ? P.flowEdit : null, G = on ? P.groupEdit : null;
  const now = three ? ((P.layers && P.layers.only) || '') : (P.flow || '');
  const stack = three ? opts.stack : null;
  const activeGroup = stack ? stack.group.id : undefined;
  const levelBy = new Map((stack ? stack.layers : []).map((x) => [x.id, x.level]));
  const row = (f) => {
    const n = f ? linesIn(P.d, f.id).length : 0;
    const lvl = f && three ? levelBy.get(f.id) : 0;
    const pl = three ? 'layer' : 'flow';
    const isOn = f ? now === f.id : !now;
    const cls = `pl-kind pl-flow${three ? ' pl-lrow' : ''}${three && isOn ? ' on' : ''}`;
    const tip = !f ? 'Show every line' : three ? (lvl ? `${f.name} (layer ${lvl}): click to ${isOn ? 'show all layers' : 'isolate'}` : `${f.name}: switch 3D stack to this layer`) : `Show only this ${asLayers ? 'layer' : 'flow'}: ${f.name}`;
    return `<li><button type="button" class="${cls}" data-pl="${pl}" data-f="${f ? esc(f.id) : ''}" aria-pressed="${isOn}" title="${esc(tip)}">` +
      (lvl ? `<b class="pl-lnum">${lvl}</b>` : '') +
      `<span>${f ? esc(f.name) : 'Everything'}</span>${f ? `<i>${n}</i>` : ''}</button>` +
      (f && on ? `<button type="button" class="pl-kchange" data-pl="flowedit" data-f="${esc(f.id)}" aria-label="Change ${esc(f.name)}" title="Change it">${pencil}</button>` : '') + '</li>' +
      (f && E && E.id === f.id ? `<li>${formHtml(P, asLayers)}</li>` : '');
  };
  const order = (fs) => {
    if (!three) return fs;
    const inStack = fs.filter((f) => levelBy.has(f.id)).sort((a, b) => levelBy.get(b.id) - levelBy.get(a.id));
    const rest = fs.filter((f) => !levelBy.has(f.id));
    return inStack.concat(rest);
  };
  const gs = groupsOf(P.d), held = new Set(gs.map((g) => g.id)), loose = flowsOf(P.d).filter((f) => !held.has(f.g));
  const cap = stack && stack.omitted > 0 && opts.capNote ? opts.capNote : '';
  const group = (g) => {
    const fs = flowsOf(P.d).filter((f) => f.g === g.id), open = isOpen(P, g, activeGroup), isAct = three && g.id === activeGroup;
    const tip = three && !isAct ? `Switch 3D Layers to ${g.name}` : `${open ? 'Fold' : 'Open'} ${g.name}`;
    const body = !open ? ''
      : fs.length ? `<li class="pl-gflows"><ul>${order(fs).map(row).join('')}</ul>${isAct ? cap : ''}</li>`
      : isAct ? `<li class="pl-gflows"><p class="pl-none">${esc(g.name)} has no layers yet. Click + New layer below.</p></li>` : '';
    return `<li class="pl-ghead"><button type="button" class="pl-group${isAct ? ' active' : ''}" data-pl="fgroup" data-g="${esc(g.id)}" aria-expanded="${open}" title="${esc(tip)}">${fold}<span>${esc(g.name)}</span><i>${fs.length}</i></button>` +
      (on ? `<button type="button" class="pl-kchange" data-pl="groupedit" data-g="${esc(g.id)}" aria-label="Change the group ${esc(g.name)}" title="Rename or remove it">${pencil}</button>` : '') + '</li>' +
      (G && G.id === g.id ? `<li>${groupFormHtml(P, asLayers)}</li>` : '') + body;
  };
  const looseBlock = three && gs.length && loose.length
    ? (() => {
        const open = P.gopen && P.gopen.has('') ? P.gopen.get('') : activeGroup === '';
        const isAct = activeGroup === '';
        return `<li class="pl-ghead"><button type="button" class="pl-group${isAct ? ' active' : ''}" data-pl="fgroup" data-g="" aria-expanded="${open}" title="${isAct ? (open ? 'Fold' : 'Open') + ' ungrouped' : 'Switch 3D Layers to ungrouped'}">${fold}<span>Ungrouped</span><i>${loose.length}</i></button></li>` +
          (open ? `<li class="pl-gflows"><ul>${order(loose).map(row).join('')}</ul>${isAct ? cap : ''}</li>` : '');
      })()
    : order(loose).map(row).join('') + (three && !gs.length && cap ? `<li>${cap}</li>` : '');
  const emptyAll = asLayers && !flowsOf(P.d).length && !gs.length ? '<p class="pl-none">No layers yet. Click + New layer below.</p>' : '';
  const noun = asLayers ? 'layer' : 'flow';
  return `${opts.head ?? '<h2>Flows</h2>'}<ul>${!three && flowsOf(P.d).length ? row(null) : ''}${looseBlock}${gs.map(group).join('')}</ul>${emptyAll}` +
    (!on ? '' : (E && !E.id ? formHtml(P, asLayers) : flowsOf(P.d).length >= MOST ? '' : `<button type="button" class="pl-knew" data-pl="flownew">+ New ${noun}</button>`) +
      (G && !G.id ? groupFormHtml(P, asLayers) : gs.length >= MOST ? '' : '<button type="button" class="pl-knew" data-pl="groupnew">+ New group</button>'));
}
/* What to do next, while the Flow tool is taken. */
export function flowTip(P) {
  const f = flowsOf(P.d).find((x) => x.id === P.flow);
  if (P.tool === 'flow') return !f ? (flowsOf(P.d).length ? 'Choose a flow at the right, or make a new one.' : 'Name the flow at the right, then click its lines in order.') : linesIn(P.d, f.id).length ? 'Click a line to add it as the next step, or one of the flow to take it out. Press V when done.' : 'Click the lines of this flow, in order.';
  return f && !linesIn(P.d, f.id).length ? 'This flow has no lines yet. Press F and click its lines.' : '';
}
