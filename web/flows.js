/*
 * Flows in a design (t-acf6c49c3e): layers, each a named path of data through
 * it. Choosing one at the right shows only its lines, numbered in order, with
 * the other cards faded, and nothing moves (t-4a34038181). With the Flow tool a
 * click puts a line into the chosen flow or takes it out (t-7decc70244). A line
 * keeps its step in each of its flows itself (t-9e689d8498): { f1: 3 }.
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

export function addFlow(d, name) {
  let n = 1;
  while (flowsOf(d).some((f) => f.id === 'f' + n)) n++;
  return { d: { ...d, flows: flowsOf(d).concat({ id: 'f' + n, name: name.trim() }) }, id: 'f' + n };
}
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

function formHtml(P) {
  const E = P.flowEdit, lines = linesIn(P.d, E.id), n = lines.length, name = (id, l) => esc(id ? P.d.cards.find((c) => c.id === id).method : `the tunnel ${tunnelsOf(P.d).find((t) => t.id === l.t).name}`);
  const steps = !n ? '' : `<ol class="pl-steps">${lines.map((l, i) => `<li><b>${i + 1}</b><span>${name(l.a)} to ${name(l.b, l)}</span>${i ? `<button type="button" data-pl="flowup" data-n="${i + 1}" aria-label="Move step ${i + 1} up" title="Move it up">↑</button>` : ''}</li>`).join('')}</ol>`;
  return `<div class="pl-kform"><label>What flows<input data-plflow value="${esc(E.name)}" maxlength="60" autocomplete="off" placeholder="You ask Knowledge Desk"></label>${steps}` +
    (E.sure ? `<p>The flow goes. Its ${n} line${n === 1 ? ' stays' : 's stay'} in the design.</p>` : '') +
    `<div class="pl-kacts">${E.id ? `<button type="button" class="kbtn" data-pl="flowclose">Done</button><button type="button" class="kbtn quiet${E.sure ? ' hot' : ''}" data-pl="unflow">${E.sure ? 'Remove anyway' : 'Remove'}</button>`
      : '<button type="button" class="kbtn" data-pl="flowadd">Add flow</button><button type="button" class="kbtn quiet" data-pl="flowclose">Cancel</button>'}</div></div>`;
}

/* Above the lines at the right: with Flow taken it makes and changes them; otherwise they are there to choose, once there is one. */
export const flowsShown = (P) => !!P.d && (P.tool === 'flow' || flowsOf(P.d).length > 0);
export function flowsHtml(P) {
  if (!flowsShown(P)) return '';
  const on = P.tool === 'flow', E = on ? P.flowEdit : null, now = P.flow || '';
  const row = (f) => { const n = f ? linesIn(P.d, f.id).length : 0; return `<li><button type="button" class="pl-kind pl-flow" data-pl="flow" data-f="${f ? esc(f.id) : ''}" aria-pressed="${f ? now === f.id : !now}" title="${f ? `Show only this flow: ${esc(f.name)}` : 'Show every line'}">` +
    `<span>${f ? esc(f.name) : 'Everything'}</span>${f ? `<i>${n}</i>` : ''}</button>` +
    (f && on ? `<button type="button" class="pl-kchange" data-pl="flowedit" data-f="${esc(f.id)}" aria-label="Change ${esc(f.name)}" title="Change it">${pencil}</button>` : '') + '</li>' +
    (f && E && E.id === f.id ? `<li>${formHtml(P)}</li>` : ''); };
  return `<h2>Flows</h2><ul>${flowsOf(P.d).length ? row(null) : ''}${flowsOf(P.d).map(row).join('')}</ul>` +
    (!on ? '' : E && !E.id ? formHtml(P) : flowsOf(P.d).length >= MOST ? '' : '<button type="button" class="pl-knew" data-pl="flownew">+ New flow</button>');
}
/* What to do next, while the Flow tool is taken. */
export function flowTip(P) {
  const f = flowsOf(P.d).find((x) => x.id === P.flow);
  if (P.tool === 'flow') return !f ? (flowsOf(P.d).length ? 'Choose a flow at the right, or make a new one.' : 'Name the flow at the right, then click its lines in order.') : linesIn(P.d, f.id).length ? 'Click a line to add it as the next step, or one of the flow to take it out. Press V when done.' : 'Click the lines of this flow, in order.';
  return f && !linesIn(P.d, f.id).length ? 'This flow has no lines yet. Press F and click its lines.' : '';
}
