/*
 * The Build Planner on the page (box 45): what planner.js draws, put on the
 * stage, with placing, moving, joining, the zoom, and saving. A design saves
 * itself shortly after each change; a save made on an older copy than the
 * store's is refused and said, so two windows never write over each other.
 */
import { H, LEAST_ZOOM, W, addProtocol, cardsHtml, copyName, cut, dropCard, dropProtocol, duplicate, endsAt, fitTo, heightOf, join, libraryHtml, linesHtml, looksSecret, menuHtml, moreHtml, numbersHtml, paint, place, refOf,
  requestText, roomFor, routesOf, same, setCard, setProtocol, sideHtml, spaceHint, swapCard, windowHtml, words } from './planner.js';
import { foundHtml } from './cites.js';
import { merge, newsOf, sameDesign } from './drawn.js';
import { addFlow, addGroup, dropFlow, dropGroup, flowsHtml, flowsOf, flowsShown, groupAt, groupsOf, isOpen, linesIn, putIn, raise, setFlow, setGroup, shownBy, step } from './flows.js';
import { go, history, keyOf, rebase, recite, remember } from './history.js';
import { addKind, draftKind, dropKind, kindsOf, legendHtml, legendShown, setKind, usedBy } from './kinds.js';
import { DEFAULT_LAYERS, LAYERS_KEY, LIMITS, clamp, clampLayers, fitStack, flatMatch, layersBarHtml, layersBtnHtml, layersHint, layersHtml, pickGroup, placeForGroup, stackOf } from './layers.js';
import { addRegion, boxOf, dropRegion, heldBy, LEAST, LOCK, moveRegion, outlines, regionsHtml, regionsOf, ribbonHtml, setRegion, toolFor, TOOLS } from './regions.js';
import { protocolFrom, reposHtml } from './repotree.js';
import { setShape } from './shapes.js';
import { addTunnel, dropTunnel, END, endAt, endRect, endsOf, enter, joinFar, loosen, looseAt, moveEnd, placeAt, places, sendThrough, setTunnel, takeOut, tunnelsHtml, tunnelsOf, unitOf } from './tunnels.js';

const $ = (s) => document.querySelector(s);
/* The left side folds in the normal view and in the full screen, and each remembers its own fold (t-5979b1d849). */
const TKEYS = { page: 'automatu.planner.side.page', full: 'automatu.planner.side' }, viewOf = () => (P.full ? 'full' : 'page');
const tucked = (v) => { try { return localStorage.getItem(TKEYS[v]) === 'folded'; } catch (_) { return false; } };
/* Which levels on the left are open is kept; at first only Repos and the cards are. */
const FKEY = 'automatu.planner.open';
function folds() {
  try { const was = JSON.parse(localStorage.getItem(FKEY)); if (Array.isArray(was)) return new Set(was); } catch (_) { /* none kept */ }
  return new Set(['repos', 'blank', 'cards']);
}
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const P = { cards: null, designs: null, d: null, sel: null, port: null, ribbon: 'protocols', hit: null, q: '', view: null, drag: null, moved: false, failed: '', said: '', bad: false, dialog: '', stale: false,
  tool: 'select', region: null, naming: null, menu: null, open: folds(), repos: null, reposFailed: '', read: {}, checking: '', full: false, tucked: { page: tucked('page'), full: tucked('full') }, room: null, boxes: null, bq: '', kind: '', kindEdit: null, flow: '', flowEdit: null, groupEdit: null, gopen: new Map(), here: '*', locked: false, tunnel: null, end: 0, dig: null, place: null, steps: null, back: new Set(),
  layers: { ...DEFAULT_LAYERS, hover: '', added: '', view: null, stack: null } };
let host = { redraw() {}, openBox() { return false; } }, timer = null, saving = false, again = false, morphTimer = null, morphFade = null, morphRaf = 0;

const reducedMotion = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
function stopMorph() {
  clearTimeout(morphTimer); morphTimer = null;
  clearTimeout(morphFade); morphFade = null;
  cancelAnimationFrame(morphRaf); morphRaf = 0;
  const layers = $('#pllayers'), world = $('#plworld'), el = $('.pl-stack');
  if (layers) { layers.classList.remove('leaving'); layers.style.opacity = ''; }
  if (world) world.style.opacity = '';
  if (el) el.classList.remove('entering', 'morphing', 'leaving');
}
function setFlatPose(el, pose) {
  const strokeS = Math.max(1, 0.85 / Math.max(0.15, pose.z));
  el.style.setProperty('--rx', '0deg');
  el.style.setProperty('--rz', '0deg');
  el.style.setProperty('--spread', '0px');
  el.style.setProperty('--z', pose.z);
  el.style.setProperty('--s', strokeS);
  el.style.transform = `translate(${pose.tx}px,${pose.ty}px) scale3d(${pose.z},${pose.z},${pose.z}) rotateX(0deg) rotateZ(0deg) translateZ(0px)`;
}
function animateTo3d(fromView) {
  if (reducedMotion()) return;
  const space = $('#plspace'), el = $('.pl-stack'), stack = P.layers.stack, V = P.layers.view;
  if (!space || !el || !stack || !V) return;
  const r = space.getBoundingClientRect();
  const start = flatMatch(stack, fromView, r.width, r.height) || { z: V.z, tx: V.tx, ty: V.ty };
  el.classList.add('entering');
  setFlatPose(el, start);
  void el.offsetWidth;
  morphRaf = requestAnimationFrame(() => {
    morphRaf = 0;
    const cur = $('.pl-stack');
    if (!cur) return;
    cur.classList.add('morphing');
    cur.classList.remove('entering');
    applyStackView(false);
    morphTimer = setTimeout(() => {
      const done = $('.pl-stack');
      if (done) done.classList.remove('morphing');
      morphTimer = null;
    }, 660);
  });
}
function animateTo2d(oldStack, oldView) {
  const space = $('#plspace'), layerBox = $('#pllayers'), world = $('#plworld'), el = $('.pl-stack');
  if (reducedMotion() || !space || !layerBox || !el || !oldStack) return false;
  const r = space.getBoundingClientRect();
  const end = flatMatch(oldStack, P.view, r.width, r.height) || (oldView ? { z: oldView.z, tx: oldView.tx, ty: oldView.ty } : null);
  if (!end) return false;
  layerBox.hidden = false;
  layerBox.classList.add('leaving');
  layerBox.style.opacity = '1';
  if (world) world.style.opacity = '0';
  el.classList.remove('entering', 'morphing', 'smooth');
  el.classList.add('leaving');
  void el.offsetWidth;
  morphRaf = requestAnimationFrame(() => {
    morphRaf = 0;
    const cur = $('.pl-stack');
    if (!cur) return;
    setFlatPose(cur, end);
    morphFade = setTimeout(() => {
      const box = $('#pllayers'), w = $('#plworld');
      if (box) box.style.opacity = '0';
      if (w) w.style.opacity = '1';
      morphFade = null;
    }, 260);
    morphTimer = setTimeout(() => {
      const box = $('#pllayers'), w = $('#plworld');
      if (box && !is3d()) { box.hidden = true; box.innerHTML = ''; box.classList.remove('leaving'); box.style.opacity = ''; }
      if (w) w.style.opacity = '';
      morphTimer = null;
    }, 480);
  });
  return true;
}

const DKEY = 'automatu.design';
/* Locked designs are remembered here and not in the store: a lock guards the hand, not the design (t-149d59b8ab). */
const LKEY = 'automatu.planner.locked';
const locks = () => { try { const was = JSON.parse(localStorage.getItem(LKEY)); return Array.isArray(was) ? was : []; } catch (_) { return []; } };
/* The Layers bar and its 2D | 3D choice are remembered per design in this browser beside the lock (box 45.21, t-05eaee7e54). */
const YKEY = 'automatu.planner.layers';
const layerPrefs = () => { try { const was = JSON.parse(localStorage.getItem(YKEY)); return was && typeof was === 'object' ? was : {}; } catch (_) { return {}; } };
const is3d = () => !!(P.d && P.layers.on && P.layers.mode === '3d');
function keepLayers() {
  if (!P.d) return;
  const all = layerPrefs(), L = P.layers;
  all[P.d.id] = { on: !!L.on, mode: L.mode === '3d' ? '3d' : '2d', group: L.group || '', rx: L.rx, rz: L.rz, spread: L.spread };
  try { localStorage.setItem(YKEY, JSON.stringify(all)); } catch (_) { /* a private window keeps none */ }
}
function toggleLayers(next) {
  if (!P.d) return;
  const on = next === undefined ? !P.layers.on : !!next;
  if (P.layers.on === on) return;
  const was3d = is3d();
  const fromView = !was3d && P.view ? { ...P.view } : null;
  const oldStack = was3d ? P.layers.stack : null, oldView = was3d && P.layers.view ? { ...P.layers.view } : null;
  stopMorph();
  P.layers.on = on; P.layers.only = ''; P.layers.hover = ''; P.layers.added = ''; P.layers.view = null;
  if (on && P.layers.mode === '3d') { lookHere(); P.menu = null; P.naming = null; P.dig = null; P.kindEdit = P.flowEdit = P.groupEdit = null; P.gopen = new Map(); }
  if (!on && P.tool !== 'flow') { P.flowEdit = P.groupEdit = null; }
  keepLayers();
  if (was3d && !is3d()) {
    drawSpace(true);
    if (P.view && P.view.fit) P.view = null;
    applyView();
    if (!animateTo2d(oldStack, oldView)) drawSpace(false);
    return;
  }
  drawSpace();
  if (is3d()) animateTo3d(fromView);
  else if (P.view && P.view.fit) { P.view = null; applyView(); }
}
function setLayerMode(mode) {
  if (!P.d || !P.layers.on) return;
  const next = mode === '3d' ? '3d' : '2d';
  if (P.layers.mode === next) return;
  const fromView = next === '3d' && P.view ? { ...P.view } : null;
  const oldStack = next === '2d' ? P.layers.stack : null, oldView = next === '2d' && P.layers.view ? { ...P.layers.view } : null;
  stopMorph();
  P.layers.mode = next; P.layers.only = ''; P.layers.hover = ''; P.layers.added = ''; P.layers.view = null;
  P.flowEdit = P.groupEdit = null; P.gopen = new Map();
  if (next === '3d') { lookHere(); P.menu = null; P.naming = null; P.dig = null; P.kindEdit = null; }
  keepLayers();
  if (next === '2d') {
    drawSpace(true);
    if (P.view && P.view.fit) P.view = null;
    applyView();
    if (!animateTo2d(oldStack, oldView)) drawSpace(false);
    return;
  }
  drawSpace();
  animateTo3d(fromView);
}
function lock() {
  P.locked = !P.locked;
  try { localStorage.setItem(LKEY, JSON.stringify(locks().filter((id) => id !== P.d.id).concat(P.locked ? P.d.id : []))); } catch (_) { /* a private window keeps none */ }
  drawSpace();
}
const lastOpen = () => { try { return +localStorage.getItem(DKEY) || 0; } catch (_) { return 0; } };
const keepOpen = (id) => { try { localStorage.setItem(DKEY, id || ''); } catch (_) { /* a private window keeps none */ } };

async function ask(path, body, keepalive = false, within = 0) {
  const r = await fetch('/api/planner' + path, body
    ? { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body), keepalive } : within ? { signal: AbortSignal.timeout(within) } : undefined);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'the server answered ' + r.status);
  return j;
}
function say(text, bad = false) {
  P.said = text; P.bad = bad;
  for (const el of document.querySelectorAll('.pl-said')) { el.textContent = text; el.classList.toggle('bad', bad); }
}
function showDialog(kind) {
  P.dialog = kind; draw();
  const i = $('.pl-dlg input');
  if (i) { i.focus(); i.select(); }
}

export const planner = {
  side: () => sideHtml(P),
  title: () => (P.d ? P.d.name : 'Build Planner'),
  more: () => moreHtml(P, false),
  attach(h) { host = h; },

  async load() {
    try {
      const j = await ask('');
      P.cards = j.cards; P.designs = j.designs; P.failed = '';
      if (!P.d && P.designs.length) { loadRepos(); return await open((P.designs.find((d) => d.id === lastOpen()) || P.designs[0]).id); }
    } catch (e) { P.failed = 'The Build Planner could not be read: ' + e.message; }
    host.redraw(); draw();
    loadRepos();
  },

  /* The page redraws every few seconds; the planner draws only its own changes. */
  render() { if (!$('.plpage')) draw(); },

  click(el) {
    const d = el.dataset;
    if (el.disabled) return;
    const was = P.menu;
    P.menu = null;
    if (d.pl === 'more') {
      if (!was || was.kind !== 'design') P.menu = { kind: 'design' };
      drawMenu();
      return (P.menu ? $('.pl-menu button') : dots()).focus({ preventScroll: true });
    }
    if (d.pl === 'new' || d.pl === 'rename' || d.pl === 'copy' || d.pl === 'delete') return showDialog(d.pl);
    if (d.pl === 'nodialog') return closeDialog();
    if (d.pl === 'ribbon') { P.ribbon = d.ribbon; if (d.ribbon === 'boxes' && !is3d()) loadBoxes(); draw(); return $(`#plr-${d.ribbon}`).focus(); }
    if (d.pl === 'open') return flush().then(() => open(+d.id));
    if (d.pl === 'fold') {
      if (!P.open.delete(d.k)) P.open.add(d.k);
      try { localStorage.setItem(FKEY, JSON.stringify([...P.open])); } catch (_) { /* a private window keeps none */ }
      return drawLeft();
    }
    if (d.pl === 'check') return check(d);
    if (d.pl === 'full') return fullScreen(!P.full);
    if (d.pl === 'side') {
      const v = viewOf(), fold = P.tucked[v] = !P.tucked[v];
      try { localStorage.setItem(TKEYS[v], fold ? 'folded' : ''); } catch (_) { /* a private window keeps none */ }
      return drawFrame();
    }
    if (!P.d) return;
    if (d.pl === 'undo' || d.pl === 'redo') return stepBack(d.pl === 'redo');
    if (d.pl === 'tool') return take(d.tool);
    if (d.pl === 'lock') return lock();
    if (d.pl === 'layers') return toggleLayers();
    if (d.pl === 'lmode') return setLayerMode(d.mode);
    if (d.pl === 'layer') return pickLayer(d.f);
    if (d.pl === 'chip') return;   // double-click or Enter opens the card read-only without toggling layer isolation
    if (d.pl === 'lgroup') return switchLayerGroup(d.g);
    if (d.pl === 'shaft') return;   // double-click or Enter crosses the tunnel shaft
    if (d.pl === 'region') return pickRegion(d.id);
    if (d.pl === 'kind') { P.kind = d.k; P.kindEdit = null; return P.tool === 'connect' ? drawLegend() : take('connect'); }
    if (d.pl.startsWith('kind') || d.pl === 'unkind') return editKind(d);
    if (d.pl === 'flow') { P.flow = d.f; P.flowEdit = null; return draw(); }
    if (d.pl.startsWith('flow') || d.pl === 'unflow') return editFlow(d);
    if (d.pl === 'fgroup') {
      if (is3d()) {
        if ((P.layers.group || '') !== d.g) return switchLayerGroup(d.g);
        const open = P.gopen.has(d.g) ? P.gopen.get(d.g) : true;
        P.gopen.set(d.g, !open);
        return drawLegend();
      }
      const g = groupsOf(P.d).find((x) => x.id === d.g);
      P.gopen.set(d.g, !isOpen(P, g));
      return drawLegend();
    }
    if (d.pl.startsWith('group') || d.pl === 'ungroup') return editGroup(d);
    if (d.pl === 'paint' && was) return change(paint(P.d, was.a, was.b, was.p, was.q, d.k, was.u));
    const itself = was && ((l) => same(l, was.a, was.b, was.p, was.q, was.u));
    if (d.pl === 'through' && was) return change(sendThrough(P.d, itself, d.id));
    if (d.pl === 'loosen' && was) { change(loosen(P.d, itself)); return travel(was.u.split(':')[0], 1 - itsEnd(was)); }
    if (d.pl === 'outof' && was) return change(takeOut(P.d, itself));
    if (d.pl === 'tunnel') return pickTunnel(d.id, +d.end);
    if (d.pl === 'travel') return travel(d.id, +d.end);
    if (d.pl === 'nametunnel') return nameTunnel(P.tunnel, P.end);
    if (d.pl === 'untunnel') { const id = P.tunnel; P.tunnel = null; return change(dropTunnel(P.d, id)); }
    if (d.pl === 'unregion') { P.region = null; return change(dropRegion(P.d, d.id)); }
    if (d.pl === 'bring') return is3d() ? say('Switch to 2D to edit the design.', true) : P.sel ? carry(P.sel, d.kind, found(d)) : say('Pick a card first, or drag it onto one.', true);
    const library = () => P.cards.find((c) => c.id === +d.id);
    if (d.pl === 'protocol') return is3d() ? say('Switch to 2D to edit the design.', true) : P.sel ? carry(P.sel, d.kind, { role: d.role || '' }) : say('Pick a card first, or drag the protocol onto one.', true);
    if (d.pl === 'port') {
      if (P.dialog === 'card') { P.port = d.p; return draw(); }
      return pick(d.id, d.p);
    }
    if (d.pl === 'unprotocol') { if (is3d()) return; P.port = null; return change(dropProtocol(P.d, P.sel, d.p)); }
    if (d.pl === 'reload') return open(P.d.id);
    if (d.pl === 'add') { if (is3d()) return say('Switch to 2D to edit the design.', true); const r = place(P.d, library()); change(r.d); return show(r.id); }   // not picked: several are added in a row
    if (d.pl === 'pick') return pick(d.id);
    if (d.pl === 'peek') return peek(el);
    if (d.pl === 'cites') return openCard(d.id, 'boxes');
    if (d.pl === 'addcite') { if (is3d()) return; P.bq = ''; return cite({ add: d.ref }).then(() => { const i = $('[data-plbox]'); if (i) i.focus(); }); }
    if (d.pl === 'uncite') { if (is3d()) return; return cite({ remove: d.ref }); }
    if (d.pl === 'cut') { if (is3d()) return; return change(cut(P.d, d.a, d.b, d.p, d.q, d.u)); }
    if (d.pl === 'swap') { if (is3d()) return; P.port = null; return change(swapCard(P.d, P.sel, library())); }
    if (d.pl === 'drop') { if (is3d()) return; P.dialog = ''; return change(dropCard(P.d, P.sel), null); }
    if (d.pl === 'shape') return change(setShape(P.d, P.sel, d.shape));
    if (d.pl === 'twin') { const r = duplicate(P.d, P.sel); change(r.d, r.id); return show(r.id); }
    if (d.pl === 'zoom') {
      if (is3d()) return zoomStack(d.by === '1' ? 1.2 : 0.84);
      const r = $('#plspace').getBoundingClientRect(); return zoomAt(r.width / 2, r.height / 2, P.view.z * (d.by === '1' ? 1.25 : 0.8));
    }
    if (d.pl === 'fit') {   // the place one is in, once that is shown the whole design, and then back to the same place
      if (is3d()) return fitStackNow(true);
      if (P.view.fit && P.view.place) { P.from = P.place || placeMiddle(); P.place = 'all'; } else P.place = P.view.fit && P.place === 'all' ? P.from : here();
      P.view = null; return applyView();
    }
    if (d.pl === 'box') {
      const r = refOf(d.ref);
      closeDialog();
      if (r && host.openBox(r)) return fullScreen(false);   // the map is under the full screen
      if (r) say(`${r.box} is not on the map: add the ${r.canvas} canvas in Main.`, true);
      return;
    }
    if (d.pl === 'ask') {
      return flush().then(() => navigator.clipboard.writeText(requestText(P.d.name)))
        .then(() => say('Copied. Paste it to Claude or Gemini.'))
        .catch(() => { P.dialog = 'ask'; draw(); $('.pl-dlg textarea').select(); });   // the browser refused: copied by hand
    }
  },

  escape() {
    if (P.menu) closeMenu(true); else if (P.dialog) closeDialog(); else if (P.kindEdit || P.flowEdit || P.groupEdit) { P.kindEdit = P.flowEdit = P.groupEdit = null; is3d() ? drawSpace() : drawLegend(); } else if (P.naming) { P.naming = null; draw(); } else if (P.dig) { P.dig = null; draw(); } else if (is3d() && P.layers.only) { P.layers.only = ''; P.layers.hover = ''; drawSpace(); } else if (is3d()) setLayerMode('2d'); else if (P.tool !== 'select') take('select'); else if (P.sel || P.region || P.tunnel) { P.sel = P.region = P.tunnel = null; draw(); } else if (P.flow) { P.flow = ''; draw(); } else if (P.layers.on) toggleLayers(false); else if (P.full) fullScreen(false); else return false;
    return true;
  },
};

async function open(id) {
  stopMorph();
  try {
    P.d = await ask('/design?id=' + id);
    P.base = structuredClone(P.d); P.behind = false; P.fresh = null;
    const saved = clampLayers(layerPrefs()[id] || {});
    const jump = saved.on && saved.mode === '3d' && saved.group ? placeForGroup(P.d, saved.group) : null;
    Object.assign(P, { sel: null, port: null, region: null, naming: null, menu: null, tool: 'select', kind: '', kindEdit: null, flow: '', flowEdit: null, groupEdit: null, gopen: new Map(), tunnel: null, dig: null, place: jump, view: null, stale: false, dialog: '', said: '', bad: false, failed: '', locked: locks().includes(id), steps: history(P.d), back: new Set(),
      layers: { ...saved, only: '', hover: '', added: '', view: null, stack: null } });
    keepOpen(id);
  } catch (e) { P.failed = 'That design could not be opened: ' + e.message; }
  host.redraw(); draw();
}

/* One click picks a card, for a protocol from the left to be added to; a second
   soon after opens it. Told by time, as the first click draws the cards again. */
function pick(id, port) {
  if (P.moved) { P.moved = false; return; }   // the click that ends a move picks nothing
  const now = performance.now(), twice = P.hit && P.hit.id === id && now - P.hit.at < 450;
  P.hit = twice ? null : { id, at: now };
  if (twice) return openCard(id, port && 'protocols', port);
  P.sel = id; P.port = port || null; P.region = P.tunnel = null;
  draw();
}
/* A region is picked by its name, and renamed there by a second click soon after. */
function pickRegion(id) {
  if (P.moved) { P.moved = false; return; }
  const now = performance.now(), twice = P.hit && P.hit.id === 'region ' + id && now - P.hit.at < 450;
  P.hit = twice ? null : { id: 'region ' + id, at: now };
  P.sel = P.port = P.tunnel = null; P.region = id;
  if (twice) return name(id);
  draw();
}
function name(id) {
  P.region = P.naming = id; draw();
  const i = $('[data-plr]');
  i.focus({ preventScroll: true }); i.select();
}
function named(text) {
  const id = P.naming;
  if (!id) return;
  P.naming = null;
  change(tunnelsOf(P.d).some((t) => t.id === id) ? setTunnel(P.d, id, { name: text.trim() || 'Tunnel' }) : setRegion(P.d, id, { name: text.trim() || 'Region' }));
}
/* ------------------------------------------------------------ tunnels */

/* An end is picked by a click. A second soon after goes to the other side, or on its name renames it. */
function pickTunnel(id, end, byName = true) {
  if (P.moved) { P.moved = false; return; }
  const now = performance.now(), twice = P.hit && P.hit.id === 'tunnel ' + id && now - P.hit.at < 450;
  P.hit = twice ? null : { id: 'tunnel ' + id, at: now };
  P.sel = P.port = P.region = null; P.tunnel = id; P.end = end;
  if (twice) return byName ? nameTunnel(id, end) : travel(id, 1 - end);
  draw();
}
/* The end a line goes in by, told from its menu. */
const itsEnd = (m) => P.d.lines.find((l) => l.t === m.u.split(':')[0] && l.a === m.a).e;
function nameTunnel(id, end) {
  P.tunnel = P.naming = id; P.end = end; draw();
  const i = $('[data-plr]');
  i.focus({ preventScroll: true }); i.select();
}
/* The first click is where it starts, the second where it comes out. */
function dig(at) {
  if (!P.dig) { P.dig = at; return draw(); }
  const r = addTunnel(P.d, P.dig, at);
  P.tool = 'select'; P.dig = null;
  change(r.d);
  nameTunnel(r.id, 1);
}
/* To the place at the other end, that end in view. */
function travel(id, end) {
  const t = tunnelsOf(P.d).find((x) => x.id === id), r = endRect(P.d, t, end);
  P.place = { x: r.x + r.w / 2, y: r.y + r.h / 2 }; P.view = null; P.tunnel = id; P.end = end;
  draw();
}
/* The place shown when a design is opened, told by one of its cards. */
function placeMiddle() { const c = (placeAt(places(P.d, heightOf, outlines(P.d)), null).find((x) => x.card) || {}).card; return c ? { x: c.x, y: c.y } : here(); }
/* The middle of what is on the screen, in the space's own units. */
function here() { const r = $('#plspace').getBoundingClientRect(), V = P.view; return { x: (r.width / 2 - V.tx) / V.z, y: (r.height / 2 - V.ty) / V.z }; }
function take(tool) {
  P.tool = tool; P.sel = P.port = P.region = P.tunnel = P.dig = null;
  P.kindEdit = tool === 'connect' && !kindsOf(P.d).length ? draftKind(P.d) : null;   // with none yet, the bar opens ready to make one
  P.flowEdit = tool === 'flow' && !flowsOf(P.d).length ? { id: '', name: '' } : null;
  draw();
}

/* ------------------------------------------------------------ kinds of line */

/* What a line drawn now is: the kind chosen at the right, or plain when Connect is taken and none is. */
const inHand = () => P.kind || (P.tool === 'connect' ? '' : undefined);
function editKind(d) {
  const E = P.kindEdit;
  if (d.pl === 'kindnew' || d.pl === 'kindedit') {
    P.kindEdit = d.pl === 'kindnew' ? draftKind(P.d) : { ...kindsOf(P.d).find((k) => k.id === d.k) };
    if (d.k) P.kind = d.k;
    drawLegend();
    $('[data-plk]').focus({ preventScroll: true });
    return $('[data-plk]').select();
  }
  if (!E) return;
  if (d.pl === 'kindclose') { P.kindEdit = null; return drawLegend(); }
  if (d.pl === 'kindset') {
    const over = d.color ? { color: d.color } : { dash: d.dash };
    Object.assign(E, over, { sure: false });
    return E.id ? change(setKind(P.d, E.id, over)) : drawLegend();
  }
  if (d.pl === 'kindadd') {
    if (!E.name.trim()) { say('Write what the line means first.', true); return $('[data-plk]').focus({ preventScroll: true }); }
    const r = addKind(P.d, E);
    P.kind = r.id; P.kindEdit = null;
    change(r.d);
    return $('.pl-kind[aria-pressed=true]').focus({ preventScroll: true });
  }
  if (d.pl === 'unkind') {
    if (usedBy(P.d, E.id) && !E.sure) { E.sure = true; return drawLegend(); }
    P.kind = ''; P.kindEdit = null;
    change(dropKind(P.d, E.id));
    return $('.pl-legend button').focus({ preventScroll: true });
  }
}
/* ------------------------------------------------------------ flows */

function editFlow(d) {
  const E = P.flowEdit, field = () => { const i = $('[data-plflow]'); if (i) { i.focus({ preventScroll: true }); i.scrollIntoView({ block: 'nearest' }); } return i; };
  if (d.pl === 'flownew' || d.pl === 'flowedit') {
    P.flowEdit = d.pl === 'flownew' ? { id: '', name: '', g: is3d() ? (P.layers.group || '') : (P.here === '*' ? '' : P.here) } : { ...flowsOf(P.d).find((f) => f.id === d.f) };
    P.groupEdit = null;
    if (d.f && !is3d()) P.flow = d.f;
    draw();
    const i = field();
    if (i) i.select();
    return;
  }
  if (!E) return;
  if (d.pl === 'flowup') { change(raise(P.d, E.id, +d.n)); const b = $(`[data-pl=flowup][data-n="${+d.n - 1}"]`); return b && b.focus({ preventScroll: true }); }
  if (d.pl === 'flowclose') { P.flowEdit = null; return is3d() ? drawSpace() : drawLegend(); }
  if (d.pl === 'flowadd') {
    if (!E.name.trim()) { say(P.layers.on ? 'Name the layer first.' : 'Name the flow first.', true); return field(); }
    const name = E.name.trim(), r = addFlow(P.d, name, E.g);
    P.flow = r.id; P.flowEdit = null;
    if (is3d()) {
      P.layers.only = ''; P.layers.added = name;
      if ((E.g || '') !== P.layers.group) chooseGroup(E.g || ''); else if (P.layers.view && P.layers.view.fit) P.layers.view = null;
      if (E.g) P.gopen.set(E.g, true);
      keepLayers();
    } else if (E.g) P.gopen.set(E.g, true);
    change(r.d);
    const b = $(`.pl-flow[data-f="${r.id}"]`) || $('.pl-flow[aria-pressed=true]');
    return b && b.focus({ preventScroll: true });
  }
  if (d.pl === 'unflow') {
    if (linesIn(P.d, E.id).length && !E.sure) { E.sure = true; return drawLegend(); }
    if (P.flow === E.id) P.flow = '';
    if (P.layers.only === E.id) P.layers.only = '';
    P.flowEdit = null;
    if (is3d() && P.layers.view && P.layers.view.fit) P.layers.view = null;
    change(dropFlow(P.d, E.id));
    const b = $('.pl-legend button');
    return b && b.focus({ preventScroll: true });
  }
}
/* Groups of flows (t-97e9ccf5c9): made, renamed and removed from the bar, as flows are. */
function editGroup(d) {
  const G = P.groupEdit, field = () => { const i = $('[data-plgroup]'); if (i) { i.focus({ preventScroll: true }); i.scrollIntoView({ block: 'nearest' }); } return i; };
  if (d.pl === 'groupnew' || d.pl === 'groupedit') {
    P.groupEdit = d.pl === 'groupnew' ? { id: '', name: '' } : { ...groupsOf(P.d).find((g) => g.id === d.g) };
    P.flowEdit = null;
    drawLegend();
    const i = field();
    if (i) i.select();
    return;
  }
  if (!G) return;
  if (d.pl === 'groupclose') { P.groupEdit = null; return is3d() ? drawSpace() : drawLegend(); }
  if (d.pl === 'groupadd') {
    if (!G.name.trim()) { say('Name the group first.', true); return field(); }
    const r = addGroup(P.d, G.name);
    P.gopen.set(r.id, true); P.groupEdit = null;
    change(r.d);
    const b = $(`.pl-group[data-g="${r.id}"]`);
    return b && b.focus({ preventScroll: true });
  }
  if (d.pl === 'ungroup') {
    if (flowsOf(P.d).some((f) => f.g === G.id) && !G.sure) { G.sure = true; return drawLegend(); }
    if (P.layers.group === G.id) P.layers.group = '';
    P.groupEdit = null;
    change(dropGroup(P.d, G.id));
    const b = $('.pl-legend button');
    return b && b.focus({ preventScroll: true });
  }
}
function typeGroup(text) {
  const G = P.groupEdit;
  G.name = text;
  if (G.id && text.trim()) {
    P.d = setGroup(P.d, G.id, { name: text.trim() });
    const s = $(`.pl-group[data-g="${G.id}"] span`);
    if (s) s.textContent = text.trim();
    later('group ' + G.id);
  }
  $('.pl-legend').dataset.html = '';
}
/* The group of the place in view: its flows open in the bar, the others folded until the user opens them (t-0ea5091e00). */
function hereGroup() {
  if (!tunnelsOf(P.d).length || P.place === 'all' || !groupsOf(P.d).length) return '*';
  const at = placeAt(places(P.d, heightOf, outlines(P.d)), P.place && P.place !== 'all' ? P.place : null);
  return groupAt(P.d, new Set(at.filter((x) => x.card).map((x) => x.card.id)));
}
/* A line joined while a flow is chosen is its next step too. */
const joined = (d, a, b, p, q, u) => (P.flow ? step(d, P.flow, (l) => same(l, a, b, p, q, u)) : d);
/* With the Flow tool, a click on a line puts it into the chosen flow, or takes it out. */
function pickLine(e) {
  if (!P.flow) return say(flowsOf(P.d).length ? 'Choose a flow at the right first.' : 'Name a flow at the right first.', true);
  const { a, b, p, q, u } = nearest(e).dataset;
  change(step(P.d, P.flow, (l) => same(l, a, b, p, q, u), true));
}
/* Drawn again only when it changed, keeping the button the keyboard is on. */
function drawLegend() {
  P.here = P.d ? hereGroup() : '*';
  const el = $('.pl-legend');
  const html = P.d && P.layers.on
    ? (is3d() ? (P.layers.stack ? layersBarHtml(P, P.layers.stack) : '') : layersBarHtml(P, null) + legendHtml(P))
    : flowsHtml(P) + legendHtml(P);
  if (!el || el.dataset.html === html) return;
  const on = el.contains(document.activeElement) ? { ...document.activeElement.dataset } : null;
  const came = el.hidden !== !html;
  el.innerHTML = html; el.dataset.html = html; el.hidden = !html;
  if (came && !is3d() && P.view && P.view.fit) { P.view = null; applyView(); }   // a design shown whole makes room for the bar
  const back = on && on.pl && [...el.querySelectorAll('button')].find((b) => ['pl', 'k', 'f', 'g', 'color', 'dash', 'mode'].every((k) => b.dataset[k] === on[k]));
  if (back) back.focus({ preventScroll: true });
}
function typeFlow(text) {
  const E = P.flowEdit;
  E.name = text;
  if (E.id && text.trim()) {
    P.d = setFlow(P.d, E.id, { name: text.trim() });
    const s = $(`.pl-flow[data-f="${E.id}"] span`);
    if (s) s.textContent = text.trim();
    later('flow ' + E.id);
  }
  $('.pl-legend').dataset.html = '';
}
function typeKind(text) {
  const E = P.kindEdit;
  E.name = text;
  if (E.id && text.trim()) {
    P.d = setKind(P.d, E.id, { name: text.trim() });
    $(`.pl-kind[data-k="${E.id}"] span`).textContent = text.trim();
    later('kind ' + E.id);
  }
  $('.pl-legend').dataset.html = '';   // the field is left alone; the bar is drawn anew at the next change
}
/* A card of the user's own, put where they clicked, opens for its name. */
function ownCard(at) {
  const r = place(P.d, null, at);
  P.tool = 'select';
  change(r.d, r.id); show(r.id);
  openCard(r.id, 'info');
  $('.pl-win [data-plf=method]').select();
}
/* The window grows out of its card. It opens on the ribbon last used, or on the protocol clicked. */
function openCard(id, ribbon, port) {
  P.sel = id; P.port = port || null; P.dialog = 'card'; P.menu = null; P.bq = '';
  if (ribbon) P.ribbon = ribbon;
  if (P.ribbon === 'boxes' && !is3d()) loadBoxes();
  draw();
  const win = $('.pl-win'), cardEl = document.querySelector(`.pl-card[data-cid="${id}"], .pl-chip[data-cid="${id}"]`);
  if (win && cardEl) {
    const w = win.getBoundingClientRect(), c = cardEl.getBoundingClientRect();
    win.style.transformOrigin = `${c.left + c.width / 2 - w.left}px ${c.top + c.height / 2 - w.top}px`;
    win.classList.add('opening');
  }
  if (win) win.focus();
}
function closeDialog() {
  const card = P.dialog === 'card' && P.sel;
  P.dialog = ''; draw();
  const face = card && document.querySelector(`.pl-card[data-cid="${card}"] .pl-face, .pl-chip[data-cid="${card}"]`);
  if (face) face.focus({ preventScroll: true });
}

/* ------------------------------------------------------------ citing plan boxes */

/* A click on a number says which box it is; opening it is a second one (t-b2ab6c7c94). */
function peek(el) {
  if (P.moved) { P.moved = false; return; }
  const r = $('#plspace').getBoundingClientRect(), b = el.getBoundingClientRect();
  P.sel = el.dataset.id; P.port = P.region = P.hit = null;
  P.menu = { kind: 'cite', ref: el.dataset.ref, x: b.left - r.left, y: b.bottom - r.top + 4 };
  draw();
  $('.pl-menu button').focus({ preventScroll: true });
}
/* Read again each time the ribbon opens, as the canvases change; what was read shows meanwhile. */
async function loadBoxes() {
  try { const j = await ask('/boxes'); P.boxes = { list: j.boxes, problem: j.problem }; } catch (e) { P.boxes = { list: [], problem: 'The plan boxes could not be read: ' + e.message }; }
  drawFound();
}
function drawFound() {
  const el = $('.pl-hits'), c = P.d && P.d.cards.find((x) => x.id === P.sel);
  if (el && c) el.innerHTML = foundHtml(P, c);
}
/* Kept apart from the design's own save (t-c43d2d694d), but after it, so that the store knows the card. */
async function cite(what) {
  const id = P.d.id, card = P.sel;
  draw();
  try {
    await flush();
    const j = await ask('/cite', { id, card, ...what });
    if (j.problem) return say('Not cited: ' + j.problem, true);
    takeCites(id, new Map(j.design.cards.map((c) => [c.id, c])));
    say('Saved');
  } catch (e) { say('Not cited: ' + e.message, true); }
}
/* What the store says each card cites, drawn when it is news and nothing is being held or typed. */
function takeCites(id, at) {
  if (!P.d || P.d.id !== id) return;
  const told = (c) => JSON.stringify([c.boxes || [], Object.entries(c.cited || {}).sort()]);
  const news = P.d.cards.filter((c) => at.has(c.id) && told(c) !== told(at.get(c.id)));
  if (!news.length || P.drag || P.menu) return;
  for (const c of news) Object.assign(c, { boxes: at.get(c.id).boxes, cited: at.get(c.id).cited });
  recite(P.steps, P.d);
  if (!$('#plspace')) return;
  if (P.dialog === 'card' && !typing()) draw(); else if (!P.naming) drawSpace();
}
/* In a field of the card's window, which drawing the window again would take the cursor out of. */
const typing = () => { const at = document.activeElement; return !!(at && at.matches && at.matches('.pl-win input, .pl-win textarea, .pl-win select')); };
/* ------------------------------------------------------------ what agents draw */

/* Something is in the user's hand, which drawing the design again would take out of it. */
const busy = () => !!(P.drag || P.menu || P.naming) || (document.activeElement && document.activeElement.tagName === 'INPUT' && $('.pl-legend') && $('.pl-legend').contains(document.activeElement));
/* An agent's drawing and what the user changed since, put together in the open page (t-f3dcd470af). */
function takeDrawing(theirs) {
  const base = P.base, was = P.d, r = merge(base, was, theirs), news = newsOf(was, r.d);
  Object.assign(P, { d: r.d, base: structuredClone(theirs), behind: false, fresh: news.fresh.size ? news.fresh : null });
  for (const id of r.kept) P.back.add(id);
  rebase(P.steps, P.d, (then) => merge(base, then, theirs).d);
  const shut = letGo();
  setTimeout(() => { P.fresh = null; }, 1600);
  if (P.view && P.view.fit) P.view = null;   // a design shown whole stays whole as it grows
  if (P.layers.view && P.layers.view.fit) P.layers.view = null;
  if (shut || (P.dialog === 'card' && !typing())) draw(); else { drawSpace(); applyView(); drawSteps(); }
  if (news.said) say(news.said);
  if (!sameDesign(P.d, theirs)) saveSoon();
  host.redraw();
}
/* The open design as an agent left it. While something is held it waits for the next look. */
async function catchUp() {
  const id = P.d.id, theirs = await ask('/design?id=' + id, undefined, false, 30_000);
  if (P.d && P.d.id === id && theirs.rev > P.d.rev && !busy()) takeDrawing(theirs);
}
function takeDesigns(list) {
  const told = (all) => JSON.stringify((all || []).map((d) => [d.id, d.name, d.cards, !!d.agents]));
  if (!list || told(list) === told(P.designs)) return;
  P.designs = list;
  host.redraw();
}
/* An agent may be citing or drawing now: what it did shows within seconds (t-8f50f980c2). One look is over before the next. */
let looking = false;
async function look() {
  if (looking || document.hidden || !$('.plpage') || saving || timer) return;
  looking = true;
  const id = P.d ? P.d.id : 0;
  try {
    const j = await ask('/cites' + (id ? '?id=' + id : ''), undefined, false, 30_000);
    takeDesigns(j.designs);
    if (P.d && P.d.id === id && !saving && !timer) {
      if (P.d.agents && j.rev > P.d.rev) await catchUp(); else takeCites(id, new Map(Object.entries(j.cards)));
    }
  } catch (_) { /* asked again in a moment */ }
  looking = false;
}
setInterval(look, 4000);

/* ------------------------------------------------------------ full screen */

/* The planner over the whole page, and the page over the whole screen where the
   browser allows it. Esc closes what is open before it leaves; a browser that
   does not hand Esc over leaves at once. */
function fullScreen(on) {
  if (P.full === on) return;
  if (P.menu) closeMenu();
  P.full = on;
  drawFrame();
  if (on) {
    document.documentElement.requestFullscreen().then(() => navigator.keyboard && navigator.keyboard.lock && navigator.keyboard.lock(['Escape'])).catch(() => { /* it still fills the window */ });
  } else if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
}
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement) fullScreen(false); });
function drawFrame() {
  const page = $('.plpage'), side = $('[data-pl=side]'), full = $('[data-pl=full]'), fold = P.tucked[viewOf()];
  if (!page) return;
  page.classList.toggle('full', P.full);
  /* The list's edge is there with a design or without, so the fold is kept either way (t-da60df8ee0). */
  page.classList.toggle('tucked', fold);
  side.title = fold ? 'Open the list of repos and cards' : 'Fold the list of repos and cards';
  side.setAttribute('aria-label', side.title);
  side.setAttribute('aria-expanded', !fold);
  if (!full || !P.d) return;
  $('.pl-name').textContent = P.d.name;
  full.title = P.full ? 'Leave the full screen (Esc)' : 'The design over the whole screen';
  full.querySelector('span').textContent = P.full ? 'Exit full screen' : 'Full screen';
}
const sized = new ResizeObserver(([e]) => {
  const now = { w: e.contentRect.width, h: e.contentRect.height };
  if (!now.w || !P.d || e.target !== $('#plspace')) return;
  if (is3d() && P.layers.stack && (!P.layers.view || P.layers.view.fit)) {
    P.layers.view = fitStack(P.layers.stack, now.w, now.h, P.layers, true);
    applyStackView(false);
  } else if (P.room && P.view && (P.room.w !== now.w || P.room.h !== now.h)) { P.view = roomFor(P.view, P.room, now); applyView(); }
  P.room = now;
});

/* ------------------------------------------------------------ saving */

function change(d, sel = P.sel) { if (sel !== P.sel) P.port = null; P.d = d; P.sel = sel; draw(); later(); }
/* A repository is read on its own, one after another, so the list shows at once and fills in. */
async function loadRepos() {
  if (P.reading) return;
  P.reading = true;
  try {
    P.repos = (await ask('/repos')).repos; P.reposFailed = '';
    drawLeft();
    for (const r of P.repos) {
      try { P.read[r.repo] = { servers: (await ask('/repo?repo=' + encodeURIComponent(r.repo))).servers.map((s) => seen(r.repo, s)) }; } catch (e) { P.read[r.repo] = { failed: e.message }; }
      drawLeft();
    }
  } catch (e) { P.reposFailed = 'The repositories could not be read: ' + e.message; drawLeft(); }
  P.reading = false;
}
const at = (repo, s) => ((P.read[repo] || {}).servers || []).find((x) => x.file === s.file && x.kind === s.kind && (x.role || '') === (s.role || ''));
/* Read again, a server already checked keeps what the check found, as long as its code names the same tools. */
function seen(repo, s) {
  const was = at(repo, s), names = (x) => x.tools.filter((t) => t.file).map((t) => t.name).join();
  return was && was.said && names(was) === names(s) ? was : s;
}
const found = (d) => protocolFrom(at(d.repo, d));
async function check(d) {
  if (P.checking) return;
  P.checking = d.k; drawLeft();
  try {
    const now = (await ask('/repo/check', { repo: d.repo, file: d.file })).servers.find((s) => s.file === d.file && s.kind === d.kind);
    Object.assign(at(d.repo, d), now);
  } catch (e) { Object.assign(at(d.repo, d), { works: null, said: 'It could not be checked: ' + e.message }); }
  P.checking = ''; drawLeft();
}

/* Put on from the left or dropped, a protocol waits for the card to be opened; in the window its options show at once. */
function carry(id, kind, over) {
  const r = addProtocol(P.d, id, kind, over);
  P.sel = id; P.port = r.p;
  change(r.d);
}
/* tag: what was typed in, so that a word typed is one step of undo and not one for each letter. */
function later(tag) {
  remember(P.steps, P.d, tag, performance.now());
  drawSteps();
  saveSoon();
}
/* What was picked or chosen and is gone from the design is let go of; whether a card's window closed with it. */
function letGo() {
  const shut = P.dialog === 'card' && !P.d.cards.some((c) => c.id === P.sel);
  if (!P.d.cards.some((c) => c.id === P.sel)) P.sel = P.port = null;
  if (shut) P.dialog = '';
  if (!regionsOf(P.d).some((x) => x.id === P.region)) P.region = null;
  if (!tunnelsOf(P.d).some((x) => x.id === P.tunnel)) P.tunnel = null;
  if (!flowsOf(P.d).some((x) => x.id === P.flow)) P.flow = '';
  if (!kindsOf(P.d).some((x) => x.id === P.kind)) P.kind = '';
  return shut;
}
/* One step of undo, or with `again` of redo. What is picked stays picked while it is still there. */
function stepBack(again) {
  if (P.drag || !P.d) return;
  const r = go(P.steps, P.d, again);
  if (!r) return;
  P.d = r.d;
  for (const id of r.gone) P.back.add(id);
  letGo();
  Object.assign(P, { naming: null, menu: null, kindEdit: null, flowEdit: null, groupEdit: null });
  draw(); drawSteps(); saveSoon();
  host.redraw();   // the name may have changed
}
function drawSteps() {
  for (const [pl, n] of [['undo', P.steps.past.length], ['redo', P.steps.next.length]]) { const b = $(`.pl-bar [data-pl=${pl}]`); if (b) b.disabled = !n; }
}
function saveSoon() {
  if (P.stale) return;
  say('Saving…');
  clearTimeout(timer);
  timer = setTimeout(save, 500);
}
const asSaved = () => ({ id: P.d.id, rev: P.d.rev, name: P.d.name, cards: P.d.cards, lines: P.d.lines, regions: regionsOf(P.d), kinds: kindsOf(P.d), flows: flowsOf(P.d), groups: groupsOf(P.d), tunnels: tunnelsOf(P.d), back: [...P.back] });

async function save() {
  clearTimeout(timer); timer = null;
  if (!P.d || P.stale) return;
  if (saving) { again = true; return; }
  saving = true;
  const id = P.d.id;
  try {
    const sent = asSaved(), j = await ask('/save', sent);
    if (j.design) for (const c of sent.back) P.back.delete(c);
    if (P.d && P.d.id === id) {
      if (j.stale && P.d.agents) { P.behind = true; await catchUp(); } else settle(j);   // an agent drew meanwhile: both are kept, and it is saved again
    }
  } catch (e) { say('Not saved: ' + e.message, true); }
  saving = false;
  if (again) { again = false; await save(); }
}
/* What the store made of it: the new revision, and where each card came from,
   which is the store's to say. */
function settle(j) {
  if (!j.design) { P.stale = j.stale; say('Not saved: ' + j.problem, true); if (j.stale) draw(); return; }
  P.d.rev = j.design.rev;
  const at = new Map(j.design.cards.map((c) => [c.id, c]));
  for (const c of P.d.cards) { const s = at.get(c.id); if (s && s.card === c.card) Object.assign(c, { project: s.project, was: s.was, boxes: s.boxes, cited: s.cited, by: s.by, edited: s.edited, held: s.held }); }
  P.base = j.design;
  recite(P.steps, P.d);
  const row = (P.designs || []).find((x) => x.id === j.design.id);
  if (row) { row.name = j.design.name; row.cards = j.design.cards.length; }
  if (!again && !timer) say('Saved');
  host.redraw();
}
/* Everything changed is in the store before another design is opened. */
async function flush() {
  for (let n = 0; n < 4; n++) {   // once more for each drawing of an agent's that came in between
    while (saving) await new Promise((r) => setTimeout(r, 30));
    if (!timer && !P.behind) return;
    await save();
  }
}
addEventListener('pagehide', () => { if (timer && P.d && !P.stale) ask('/save', asSaved(), true).catch(() => {}); });

/* ------------------------------------------------------------ drawing */

function dialogHtml() {
  if (!P.dialog) return '';
  if (P.dialog === 'ask') {
    return `<div class="ch-dlg pl-dlg" role="dialog" aria-modal="true" aria-label="Ask an agent"><div class="ch-box"><div class="ch-dh"><h2>Ask an agent</h2>` +
      `<button type="button" class="ch-x" data-pl="nodialog" aria-label="Close">×</button></div>` +
      `<label>Copy this and paste it to Claude or Gemini<textarea rows="7" readonly>${esc(requestText(P.d.name))}</textarea></label></div></div>`;
  }
  const name = (v, hint) => `<label>Name<input name="name" maxlength="120" autocomplete="off" required value="${esc(v)}" placeholder="${hint}"></label>`;
  const [title, inner, ok] = {
    new: () => ['New design', name('', 'My new RAG'), 'Create'],
    rename: () => ['Rename the design', name(P.d.name, ''), 'Rename'],
    copy: () => ['Duplicate the design', name(copyName(P.d.name, P.designs.map((d) => d.name)), ''), 'Duplicate'],
    delete: () => ['Delete this design?', `<p>${esc(P.d.name)} leaves the list, with its cards and lines. The cards on the left stay.</p>`, 'Delete'],
  }[P.dialog]();
  return `<div class="ch-dlg pl-dlg" role="dialog" aria-modal="true" aria-label="${title}"><form class="ch-box" data-plform="${P.dialog}">` +
    `<div class="ch-dh"><h2>${title}</h2><button type="button" class="ch-x" data-pl="nodialog" aria-label="Close">×</button></div>${inner}` +
    `<p class="said bad" role="alert" hidden></p><div class="ch-df"><button type="button" class="kbtn quiet" data-pl="nodialog">Cancel</button>` +
    `<button type="submit" class="kbtn">${ok}</button></div></form></div>`;
}

function draw() {
  const stage = $('#stage');
  if ($('.app').dataset.tab !== 'plan') return;
  if (!$('.plpage')) {
    stage.innerHTML = '<div class="plpage"><aside id="plleft" class="pl-left" aria-label="Repos, protocols and cards"><label class="pl-find"><span class="vh">Find a card or a tool</span>' +
      `<input id="plq" type="search" autocomplete="off" placeholder="Find a card or a tool" value="${esc(P.q)}"></label><div class="pl-cards"></div></aside>` +
      `<button type="button" class="grip pl-grip" data-pl="side" aria-controls="plleft"><span class="gtab" aria-hidden="true">${CHEVRON}</span></button>` +
      '<div class="pl-mid"></div><div class="pl-over"></div></div>';
  }
  drawLeft();
  drawMid();
  if (P.dialog === 'card') return drawWindow();
  $('.pl-over').innerHTML = dialogHtml();
}
/* Drawn again as repositories are read, the left side keeps its place and the row the keyboard is on. */
function drawLeft() {
  const left = $('.pl-cards');
  if (!left) return;
  const on = left.contains(document.activeElement) ? { ...document.activeElement.dataset } : null, top = left.scrollTop;
  const repos = reposHtml(P);
  P.found = !!P.q && !!repos;
  left.innerHTML = repos + libraryHtml(P);
  left.scrollTop = top;
  const back = on && [...left.querySelectorAll('button')].find((b) => ['pl', 'k', 'id', 'kind', 'file'].every((k) => b.dataset[k] === on[k]));
  if (back) back.focus({ preventScroll: true });
}
/* Drawn again after each change, the window stays open where it was scrolled to. */
function drawWindow() {
  const card = P.d && P.d.cards.find((c) => c.id === P.sel), all = (card && card.protocols) || [];
  if (!all.some((p) => p.id === P.port)) P.port = all.length ? all[0].id : null;   // the one shown is the one changed
  const inner = windowHtml(P);
  if (!inner) { P.dialog = ''; $('.pl-over').innerHTML = ''; return; }
  if (!$('.pl-win')) $('.pl-over').innerHTML = '<div class="ch-dlg pl-back"><div class="pl-win" role="dialog" aria-modal="true" tabindex="-1"></div></div>';
  const win = $('.pl-win'), was = win.querySelector('.pl-wb'), kind = was && was.className, top = was ? was.scrollTop : 0;
  win.innerHTML = inner;
  win.setAttribute('aria-label', card.method);
  const body = win.querySelector('.pl-wb');
  if (body.className === kind) body.scrollTop = top;
  say(P.said, P.bad);
  if (document.activeElement === document.body) win.focus({ preventScroll: true });
}
/* The list folds by a click on its edge, and folded, this arrow on the edge brings it back (t-3d880d736f). */
const CHEVRON = '<svg width="10" height="10" viewBox="0 0 10 10"><path d="M3.75 2 6.75 5l-3 3" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const TURN = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M5.5 3 2.5 6l3 3M2.5 6H10a3.5 3.5 0 0 1 0 7H6.5"/></svg>';
const CORNERS = '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10"/></svg>';
function drawMid() {
  const mid = $('.pl-mid');
  if (!P.d) {
    mid.innerHTML = `<div class="pl-start"><h2>${P.failed ? 'Not available' : 'Design with what you have built'}</h2>` +
      `<p>${esc(P.failed || 'Make a design, bring in cards from your projects, and connect them.')}</p>` +
      (P.failed ? '' : '<button type="button" class="kbtn" data-pl="new">New design</button>') + '</div>';
    return drawFrame();
  }
  if (!$('#plspace')) {
    const b = (pl, label, more = '') => `<button type="button" class="kbtn quiet" data-pl="${pl}"${more}>${label}</button>`;
    mid.innerHTML = `<div class="pl-bar"><b class="pl-name"></b><span class="pl-more"></span><button type="button" class="sidebtn pl-step" data-pl="undo" title="Undo (Ctrl+Z)" aria-label="Undo">${TURN}</button><button type="button" class="sidebtn pl-step again" data-pl="redo" title="Redo (Ctrl+Y)" aria-label="Redo">${TURN}</button>${b('ask', 'Ask an agent', ' title="Copies a request to paste to Claude or Gemini"')}` +
      `<span class="pl-said" role="status"></span>${b('reload', 'Open the newest', ' hidden')}${b('full', `${CORNERS}<span></span>`)}</div>` +
      '<div id="plspace" class="pl-space"><div id="plworld" class="pl-world"><div class="pl-regions"></div><svg class="pl-lines" width="1" height="1"></svg><div class="pl-set"></div><svg class="pl-nums" width="1" height="1" aria-hidden="true"></svg></div><div id="pllayers" class="pl-layers" hidden></div>' +
      '<div class="pl-kit" role="toolbar" aria-label="Tools"></div><div class="pl-hint"></div><aside class="pl-legend" aria-label="Flows, and lines with what they mean" hidden></aside><div class="pl-at"></div><div class="pl-zoom"><button type="button" data-pl="zoom" data-by="-1" aria-label="Zoom out" title="Zoom out">−</button>' +
      '<button type="button" data-pl="fit" title="Fit to view">Fit</button><button type="button" data-pl="zoom" data-by="1" aria-label="Zoom in" title="Zoom in">+</button></div></div>';
  }
  if (P.space !== $('#plspace')) { sized.disconnect(); P.space = $('#plspace'); P.room = null; sized.observe(P.space); }
  drawFrame();
  drawSteps();
  $('[data-pl=reload]').hidden = !P.stale;
  say(P.said, P.bad);
  drawSpace();
  applyView();
}
/* ------------------------------------------------------------ 3D layers */

function placeCards() {
  const far = tunnelsOf(P.d).length > 0 && P.place !== 'all';
  const near = far ? placeAt(places(P.d, heightOf, outlines(P.d)), P.place) : null;
  return new Set((near ? near.filter((x) => x.card).map((x) => x.card) : P.d.cards).map((c) => c.id));
}
/* Keys move and turn the stack smoothly while they are held, easing in and out, instead of a jump at each
   key repeat: arrows and WASD move it, Shift+arrows turn and tilt it. A tap is a short glide (t-7568eede54). */
const GLIDE_KEYS = { arrowleft: [1, 0], arrowright: [-1, 0], arrowup: [0, 1], arrowdown: [0, -1], a: [1, 0], d: [-1, 0], w: [0, 1], s: [0, -1] };
const PAN_SPEED = 900, TURN_SPEED = 80, TILT_SPEED = 50, TAP = 90;   // px a second, degrees a second; a tap counts as held this many ms
const glide = { keys: new Map(), vx: 0, vy: 0, vr: 0, vt: 0, raf: 0, at: 0, turned: false };
function startGlide() {
  if (!glide.raf) { glide.at = 0; glide.raf = requestAnimationFrame(glideTick); }
}
function stopGlide() {
  if (glide.raf) cancelAnimationFrame(glide.raf);
  Object.assign(glide, { raf: 0, at: 0, vx: 0, vy: 0, vr: 0, vt: 0 });
  glide.keys.clear();
  if (glide.turned) { glide.turned = false; keepLayers(); }
}
function glideTick(now) {
  const L = P.layers, V = L && L.view;
  if (!is3d() || !V || P.drag) return stopGlide();
  const dt = glide.at ? Math.min(0.05, (now - glide.at) / 1000) : 1 / 60;
  glide.at = now;
  let mx = 0, my = 0, tr = 0, tt = 0;
  for (const [k, h] of glide.keys) if (h.up && now >= h.until) glide.keys.delete(k);   // let go: a tap still glides for TAP ms
  for (const [k, { turn }] of glide.keys) {
    const [x, y] = GLIDE_KEYS[k];
    if (turn) { tr += x; tt += y; } else { mx += x; my += y; }
  }
  const ease = reducedMotion() ? 1 : 1 - Math.exp(-dt * 9);   // about a ninth of a second to reach full speed, and to stop
  glide.vx += (mx * PAN_SPEED - glide.vx) * ease;
  glide.vy += (my * PAN_SPEED - glide.vy) * ease;
  glide.vr += (tr * TURN_SPEED - glide.vr) * ease;
  glide.vt += (tt * TILT_SPEED - glide.vt) * ease;
  V.tx += glide.vx * dt;
  V.ty += glide.vy * dt;
  if (glide.vr || glide.vt) {
    L.rz = clamp(L.rz + glide.vr * dt, LIMITS.rz[0], LIMITS.rz[1]);
    L.rx = clamp(L.rx + glide.vt * dt, LIMITS.rx[0], LIMITS.rx[1]);
    glide.turned = true;
  }
  V.fit = false;
  applyStackView(false);
  const still = !glide.keys.size && Math.abs(glide.vx) < 4 && Math.abs(glide.vy) < 4 && Math.abs(glide.vr) < 0.5 && Math.abs(glide.vt) < 0.5;
  if (still) return stopGlide();
  glide.raf = requestAnimationFrame(glideTick);
}
document.addEventListener('keyup', (e) => { const h = glide.keys.get(String(e.key).toLowerCase()); if (h) h.up = true; });
window.addEventListener('blur', () => glide.keys.clear());   // a key let go in another window still stops the glide
function applyStackView(animate = false) {
  const el = $('.pl-stack'), L = P.layers, V = L.view;
  if (!el || !V) return;
  const strokeS = Math.max(1, 0.85 / Math.max(0.15, V.z));
  const spreadPx = Math.round(L.spread * (V.zScale || 1));
  const halfZ = Math.round((((L.stack && L.stack.layers.length) || 0) * spreadPx) / 2);
  el.classList.toggle('smooth', !!animate);
  el.style.setProperty('--rx', `${L.rx}deg`);
  el.style.setProperty('--rz', `${L.rz}deg`);
  el.style.setProperty('--spread', `${spreadPx}px`);
  el.style.setProperty('--z', V.z);
  el.style.setProperty('--s', strokeS);
  el.style.transform = `translate(${V.tx}px,${V.ty}px) scale3d(${V.z},${V.z},${V.z}) rotateX(${L.rx}deg) rotateZ(${L.rz}deg) translateZ(${-halfZ}px)`;
}
function fitStackNow(animate = false) {
  const space = $('#plspace');
  if (!space || !P.layers.stack) return;
  const r = space.getBoundingClientRect();
  P.layers.rx = DEFAULT_LAYERS.rx; P.layers.rz = DEFAULT_LAYERS.rz;
  P.layers.view = fitStack(P.layers.stack, r.width, r.height, P.layers, true);
  keepLayers();
  applyStackView(animate);
}
function zoomStack(factor) {
  const V = P.layers.view;
  if (!V) return;
  V.z = clamp(V.z * factor, LIMITS.z[0], LIMITS.z[1]);
  V.fit = false;
  applyStackView(false);
}
function pickLayer(fid) {
  if (P.moved) { P.moved = false; return; }
  if (!is3d()) return;
  P.layers.added = '';
  const f = flowsOf(P.d).find((x) => x.id === fid);
  const held = new Set(groupsOf(P.d).map((g) => g.id));
  const fg = f && f.g && held.has(f.g) ? f.g : '';
  if (f && fg !== (P.layers.group || '')) return switchLayerGroup(fg, fid);
  P.layers.only = P.layers.only === fid ? '' : fid;
  P.layers.hover = '';
  drawSpace();
}
function hoverLayer(fid) {
  if (!is3d() || P.layers.only || P.drag) return;
  if (P.layers.hover === fid) return;
  P.layers.hover = fid;
  const stack = $('.pl-stack');
  if (stack) stack.classList.toggle('hovering', !!fid);
  const hovered = fid && P.layers.stack ? P.layers.stack.layers.find((x) => x.id === fid) : null;
  const active = hovered ? hovered.touched : null;
  for (const el of document.querySelectorAll('.pl-plane.flow')) {
    const on = !!fid && el.dataset.f === fid;
    el.classList.toggle('hover', on);
    el.classList.toggle('dim', !!fid && !on);
  }
  for (const el of document.querySelectorAll('.pl-chip')) {
    const hit = !active || active.has(el.dataset.cid);
    el.classList.toggle('dim', !!active && !hit);
    el.classList.toggle('reached', !!active && hit && el.dataset.layer !== fid);
  }
  for (const el of document.querySelectorAll('.pl-riser')) {
    el.classList.toggle('dim', !!fid && el.dataset.layer !== fid);
  }
  for (const el of document.querySelectorAll('.pl-lrow')) el.classList.toggle('hover', !!fid && el.dataset.f === fid);
}
/* A group chosen, and with it the place its layers are in, even when a line of it reaches this place through a tunnel
   (t-3353033810): the stack drawn is always the place in view's own (pickGroup, t-605c2549b2). */
function chooseGroup(gid) {
  P.layers.group = gid; P.layers.view = null;
  const at = placeForGroup(P.d, gid);
  if (at) { P.place = at; P.view = null; }
}
/* Into 3D from a flat view moved by hand: the place in the middle of the screen, as Fit takes it. */
function lookHere() { if (P.view && !P.view.fit) P.place = here(); }
function switchLayerGroup(gid, only = '') {
  if (!P.d || !is3d()) return;
  stopMorph();
  const prev = P.layers.group;
  if (prev !== gid) {
    if (prev !== undefined) P.gopen.set(prev, false);
    P.gopen.set(gid, true);
  }
  P.layers.only = only; P.layers.hover = ''; P.layers.added = '';
  chooseGroup(gid);
  keepLayers();
  drawSpace();
}
function crossShaft(id, end) {
  stopMorph();
  const t = tunnelsOf(P.d).find((x) => x.id === id);
  if (!t) return;
  const r = endRect(P.d, t, end);
  P.place = { x: r.x + r.w / 2, y: r.y + r.h / 2 };
  P.layers.group = ''; P.layers.only = ''; P.layers.hover = ''; P.layers.added = ''; P.layers.view = null; P.gopen = new Map();
  P.view = null;
  keepLayers();
  drawSpace();
}

function drawRegions() { const flow = shownBy(P.d, P.flow); $('.pl-regions').innerHTML = regionsHtml(P) + tunnelsHtml(P, flow && ((l) => flow.no.has(l))); }
function drawSpace(keepLeaving = false) {
  const space = $('#plspace'), world = $('#plworld'), layerBox = $('#pllayers'), three = is3d();
  space.dataset.tool = three ? 'layers' : P.tool;
  space.classList.toggle('locked', P.locked && !three);
  space.classList.toggle('layers', three);
  const kit = $('.pl-kit'), on = kit.contains(document.activeElement), activePl = on && document.activeElement.dataset.pl;
  kit.innerHTML = ribbonHtml(P.tool, P.locked, three) + layersBtnHtml(P.layers.on);
  if (on) {
    const sel = activePl === 'layers' ? '.pl-layers-btn' : activePl === 'lock' ? '.pl-lock' : `[data-tool=${P.tool}]`;
    const btn = kit.querySelector(sel);
    if (btn && !btn.disabled) btn.focus({ preventScroll: true });
  }
  if (three) {
    world.hidden = true; layerBox.hidden = false;
    const cardIds = placeCards();
    const gid = pickGroup(P.d, P.layers.group, cardIds);
    P.layers.group = gid;
    const stack = stackOf(P.d, gid, cardIds);
    if (P.layers.only && !stack.layers.some((x) => x.id === P.layers.only)) P.layers.only = '';
    P.layers.stack = stack;
    const r = space.getBoundingClientRect();
    if (!P.layers.view) P.layers.view = fitStack(stack, r.width || 960, r.height || 640, P.layers, true);
    layerBox.innerHTML = layersHtml(P, stack, routesOf(P.d));
    $('.pl-hint').innerHTML = layersHint(P, stack);
    drawLegend(); drawMenu();
    return;
  }
  world.hidden = false;
  if (!keepLeaving) { stopMorph(); layerBox.hidden = true; layerBox.innerHTML = ''; }
  drawRegions();
  $('.pl-set').innerHTML = cardsHtml(P); $('.pl-hint').innerHTML = spaceHint(P); drawLines(); drawLegend(); drawMenu(); }
function drawLines() {
  const D = P.drag, held = !D || !P.moved ? [] : D.kind === 'card' ? [D.c.id] : D.kind === 'end' ? [`${D.id}:${D.i}`] : D.kind === 'tag' ? D.held.cards.concat(D.held.ends) : [];
  $('.pl-lines').innerHTML = linesHtml(P.d, { drag: D && D.kind === 'line' ? D : null, menu: P.menu, held, kind: P.kind, flow: P.flow, picking: P.tool === 'flow' });
  $('.pl-nums').innerHTML = numbersHtml(P.d, P.flow, held);
}
const dots = () => $(P.full ? '.pl-bar [data-pl=more]' : '#titlemore [data-pl=more]');
/* Only when they change, as this runs with every step of a drag. */
function drawMore() {
  const bar = $('.pl-bar .pl-more'), html = moreHtml(P, true);
  if (bar && bar.dataset.html !== html) { bar.innerHTML = html; bar.dataset.html = html; }
  if ($('#titlemore').dataset.html !== moreHtml(P, false)) host.redraw();
}
/* Where the right click was, kept inside the space. */
function drawMenu() {
  const here = P.menu && P.menu.kind !== 'design';
  drawMore();
  $('.pl-at').innerHTML = here ? menuHtml(P) : '';
  const m = here && $('.pl-menu');
  if (!m) return;
  const r = $('#plspace').getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(P.menu.x, r.width - m.offsetWidth - 8)) + 'px';
  m.style.top = Math.max(8, Math.min(P.menu.y, r.height - m.offsetHeight - 8)) + 'px';
}

const LEGEND = 314;   // what the bar at the right covers, left free when a design is shown whole and there is room
function applyView() {
  if (is3d()) return applyStackView(false);
  const space = $('#plspace'), r = space.getBoundingClientRect();
  if (!P.view) {
    const flow = shownBy(P.d, P.flow), far = tunnelsOf(P.d).length > 0 && P.place !== 'all';   // Fit shows the chosen flow's cards, and with tunnels one place at a time
    const near = far ? placeAt(places(P.d, heightOf, outlines(P.d)), P.place) : null, all = near ? near.filter((x) => x.card).map((x) => x.card) : P.d.cards, seen = flow ? all.filter((c) => flow.cards.has(c.id)) : all;
    const cards = seen.length || !flow ? seen : all, rest = flow && seen.length ? [] : near ? near.filter((x) => !x.card) : outlines(P.d).concat(endsOf(P.d));
    P.view = { place: far, ...fitTo(cards, r.width - ((legendShown(P) || flowsShown(P) || P.layers.on) && r.width > 640 ? LEGEND : 0), r.height, rest), fit: true };
  }
  const V = P.view, dot = 24 * V.z;
  $('#plworld').style.setProperty('--s', Math.max(1, 0.8 / V.z));   // and the dashes of its lines
  $('#plworld').style.setProperty('--z', V.z);   // a region's name and corner keep their size at any zoom
  $('#plworld').style.transform = `translate(${V.tx}px, ${V.ty}px) scale(${V.z})`;
  space.style.backgroundSize = `${dot}px ${dot}px`;
  space.style.backgroundPosition = `${V.tx}px ${V.ty}px`;
}
/* A card added out of sight brings the whole design into view. */
function show(id) {
  const c = P.d.cards.find((x) => x.id === id), V = P.view, r = $('#plspace').getBoundingClientRect();
  const l = c.x * V.z + V.tx, t = c.y * V.z + V.ty;
  if (l < 0 || t < 0 || l + W * V.z > r.width || t + heightOf(c) * V.z > r.height) { P.view = null; applyView(); }
}
function zoomAt(x, y, z2) {
  const V = P.view, z = Math.max(LEAST_ZOOM, Math.min(2, z2));
  V.tx = x - (x - V.tx) * (z / V.z); V.ty = y - (y - V.ty) * (z / V.z); V.z = z; V.fit = false;
  applyView();
}
/* A point on the screen, in the space's own units. */
function inSpace(e) {
  const r = $('#plspace').getBoundingClientRect(), V = P.view;
  return { x: (e.clientX - r.left - V.tx) / V.z, y: (e.clientY - r.top - V.ty) / V.z };
}

/* ------------------------------------------------------------ moving and joining */

const within = (e, sel) => (e.target.closest ? e.target.closest(sel) : null);

/* A right click on a line or a card opens its menu, whichever tool is taken; anywhere else the browser keeps its own. */
document.addEventListener('contextmenu', (e) => {
  const space = P.d && within(e, '#plspace');
  if (!space || within(e, 'input, .pl-legend')) return;
  if (is3d()) return e.preventDefault();   // right-drag pans the 3D view without popping a context menu
  if (P.drag) return;
  if (within(e, '.pl-menu')) return e.preventDefault();
  let el = e.target;
  if (!within(e, '.pl-card, .hit')) { space.dataset.tool = 'select'; el = document.elementFromPoint(e.clientX, e.clientY) || el; space.dataset.tool = P.tool; }   // a tool that draws looks past them
  const card = el.closest('.pl-card'), line = card ? null : el.closest('.hit') && nearest(e), gate = card || line ? null : endAt(P.d, inSpace(e), 0) || (el.closest('.pl-end') && { id: el.closest('.pl-end').dataset.tunnel, end: +el.closest('.pl-end').dataset.end });
  if (!line && !card && !gate) return;
  e.preventDefault();
  const r = space.getBoundingClientRect(), { a, b, p, q, u } = line ? line.dataset : {};
  P.menu = { x: e.clientX - r.left, y: e.clientY - r.top, ...(line ? { kind: 'line', a, b, p, q, u } : gate ? { kind: 'tunnel', id: gate.id, end: gate.end } : { kind: 'card' }) };
  P.tunnel = gate ? gate.id : null; P.end = gate ? gate.end : 0;
  P.sel = card ? card.dataset.cid : null; P.port = P.region = P.hit = null;
  draw();
  $('.pl-menu button').focus({ preventScroll: true });
});
/* Of the lines under the pointer, the one it is closest to: zoomed out, several lie within reach. */
function nearest(e) {
  const far = (h) => {
    const m = h.getScreenCTM(), all = h.getTotalLength();
    return Math.min(...Array.from({ length: 101 }, (_, i) => { const p = h.getPointAtLength(all * i / 100).matrixTransform(m); return Math.hypot(p.x - e.clientX, p.y - e.clientY); }));
  };
  const under = document.elementsFromPoint(e.clientX, e.clientY).filter((x) => x.classList.contains('hit'));
  return (under.length ? under : [...document.querySelectorAll('.pl-lines .hit')]).map((h) => ({ h, far: far(h) })).sort((a, b) => a.far - b.far)[0].h;
}
/* With the Flow tool, the line a click here would take is drawn dark, so that of two side by side it is seen which (t-305d2e20f7). */
function showNear(e) {
  const near = P.d && P.tool === 'flow' && P.flow && within(e, '.hit') ? nearest(e).closest('.pl-line') : null, was = $('.pl-line.near');
  if (was === near) return;
  if (was) was.classList.remove('near');
  if (near) near.classList.add('near');
}
/* The cards are left as drawn, so a press that closes it still takes hold of the one under it. */
function closeMenu(back) {
  const face = back && P.menu.kind === 'card' && P.sel, name = back && P.menu.kind === 'design';
  P.menu = null; drawMenu(); drawLines();
  if (face) document.querySelector(`.pl-card[data-cid="${face}"] .pl-face`).focus({ preventScroll: true });
  if (name) dots().focus({ preventScroll: true });
}

document.addEventListener('pointerdown', (e) => {
  if (e.target.classList && e.target.classList.contains('pl-back')) { e.preventDefault(); return closeDialog(); }   // a press beside the window
  if (within(e, '.pl-menu') || P.menu && P.menu.kind === 'design' && within(e, '[data-pl=more]')) return;
  if (P.menu) closeMenu();
  if (!P.d || !within(e, '#plspace')) return;
  if (within(e, '.pl-kit, .pl-zoom, .pl-legend, [data-plr]')) return;
  if (is3d()) {
    if (e.button !== 0 && e.button !== 1 && e.button !== 2) return;
    stopMorph();
    if (document.activeElement && document.activeElement.matches && document.activeElement.matches('input, textarea, select')) document.activeElement.blur();
    const pan = e.shiftKey || e.button === 1 || e.button === 2;
    const keepFocus = !pan && within(e, '.pl-shaft-cap, .pl-chip, .pl-lname');
    if (pan || !keepFocus) e.preventDefault();   // stop drag from selecting text while keeping chips, tabs and shafts focusable
    const st = $('.pl-stage3d');
    if (st && !keepFocus) st.focus({ preventScroll: true });
    P.moved = false;
    const V = P.layers.view || { tx: 0, ty: 0, z: 1 };
    P.drag = { kind: pan ? 'pan3d' : 'turn3d', x: e.clientX, y: e.clientY, rx: P.layers.rx, rz: P.layers.rz, tx: V.tx, ty: V.ty, over: true };
    return;
  }
  if (e.button !== 0) return;
  const out = within(e, '[data-out]'), card = within(e, '.pl-card'), p = inSpace(e), corner = within(e, '[data-corner]'), tag = within(e, '[data-rid]');
  P.moved = false;
  if (P.tool === 'pan') { P.drag = { kind: 'space', x: e.clientX, y: e.clientY, tx: P.view.tx, ty: P.view.ty }; P.moved = true; return; }
  if (P.tool === 'region') { P.drag = { kind: 'region', x: p.x, y: p.y, box: null }; return e.preventDefault(); }
  if (P.tool === 'card') { P.drag = { kind: 'new' }; return; }
  if (P.tool === 'tunnel') { P.drag = { kind: 'space', x: e.clientX, y: e.clientY, tx: P.view.tx, ty: P.view.ty, over: true, dig: true }; return; }
  const loose = within(e, '[data-loose]'), gate = card || within(e, '.pl-tname, .pl-region') ? null : endAt(P.d, p, 0);
  if (loose && P.tool !== 'flow') {   // a line that came out of a tunnel, taken to a card
    const { a, p: by, u } = loose.dataset, l = P.d.lines.find((x) => same(x, a, '', by, '', u)), at = looseAt(P.d, l);
    P.drag = { kind: 'line', loose: { a, b: '', p: by, q: '', u }, a: P.d.cards.find((c) => c.id === a), p: '', x: p.x, y: p.y, at, from: { x: at.from, y: at.y, right: true } };
    P.moved = true;
    return e.preventDefault();
  }
  if (gate && !(P.tool === 'flow' && within(e, '.hit'))) {
    P.drag = P.locked || P.tool === 'connect' ? { kind: 'space', x: e.clientX, y: e.clientY, tx: P.view.tx, ty: P.view.ty, over: true, gate } : { kind: 'end', id: gate.id, i: gate.end, gate, dx: p.x - gate.x, dy: p.y - gate.y, sx: e.clientX, sy: e.clientY };
    return;
  }
  if (P.tool === 'connect') {
    if (!card) return;
    const a = P.d.cards.find((c) => c.id === card.dataset.cid), row = within(e, '.pl-row'), from = out || (row && row.querySelector('[data-out]'));
    P.drag = { kind: 'line', a, p: (from && from.dataset.p) || '', x: p.x, y: p.y };
    P.moved = true;
    return e.preventDefault();
  }
  if (P.locked && !out && (card || tag)) {   // it stays, and the view moves instead; let go where it was pressed, it is a click
    P.drag = { kind: 'space', x: e.clientX, y: e.clientY, tx: P.view.tx, ty: P.view.ty, over: true };
    return;
  }
  if (corner || tag) {
    const id = corner ? corner.dataset.corner : tag.dataset.rid, r = regionsOf(P.d).find((x) => x.id === id);
    P.drag = corner ? { kind: 'size', id, dx: r.x + r.w - p.x, dy: r.y + r.h - p.y } : { kind: 'tag', id, was: P.d, held: heldBy(P.d, id), x: p.x, y: p.y, sx: e.clientX, sy: e.clientY };
    if (corner) { P.region = id; P.sel = null; }
    return;
  }
  if (out) {
    P.drag = { kind: 'line', a: P.d.cards.find((c) => c.id === out.dataset.out), p: out.dataset.p || '', x: p.x, y: p.y };
    e.preventDefault();
  } else if (card) {
    const c = P.d.cards.find((x) => x.id === card.dataset.cid);
    P.drag = { kind: 'card', c, el: card, dx: p.x - c.x, dy: p.y - c.y, sx: e.clientX, sy: e.clientY };
  } else if (!within(e, 'button')) P.drag = { kind: 'space', x: e.clientX, y: e.clientY, tx: P.view.tx, ty: P.view.ty, hit: !!within(e, '.hit') };
});
document.addEventListener('pointermove', (e) => {
  const D = P.drag;
  if (!D) return showNear(e);
  if (!$('#plspace')) return;
  if (D.over && !P.moved) { if (Math.hypot(e.clientX - D.x, e.clientY - D.y) < 4) return; P.moved = true; }
  if (D.kind === 'turn3d') {
    const rawZ = D.rz - (e.clientX - D.x) * 0.35;
    P.layers.rx = Math.round(clamp(D.rx - (e.clientY - D.y) * 0.25, LIMITS.rx[0], LIMITS.rx[1]) * 10) / 10;
    P.layers.rz = Math.round(((((rawZ + 180) % 360) + 360) % 360 - 180) * 10) / 10;
    if (P.layers.view) P.layers.view.fit = false;
    return applyStackView(false);
  }
  if (D.kind === 'pan3d') {
    if (P.layers.view) { P.layers.view.tx = D.tx + e.clientX - D.x; P.layers.view.ty = D.ty + e.clientY - D.y; P.layers.view.fit = false; }
    return applyStackView(false);
  }
  if (D.kind === 'space') { P.view.tx = D.tx + e.clientX - D.x; P.view.ty = D.ty + e.clientY - D.y; P.view.fit = false; return applyView(); }
  const p = inSpace(e);
  if (D.kind === 'line') { D.x = p.x; D.y = p.y; if (D.loose) D.from.right = p.x >= D.at.from; return drawLines(); }
  if (D.kind === 'new') return;
  if (D.kind === 'region') { D.box = boxOf(D.x, D.y, p.x, p.y); return drawRegions(); }
  if (D.kind === 'size') {
    const r = regionsOf(P.d).find((x) => x.id === D.id);
    P.d = setRegion(P.d, D.id, { w: Math.max(LEAST.w, Math.round(p.x + D.dx - r.x)), h: Math.max(LEAST.h, Math.round(p.y + D.dy - r.y)) });
    D.did = true;
    return drawRegions();
  }
  if (D.kind === 'end') {
    if (!P.moved && Math.hypot(e.clientX - D.sx, e.clientY - D.sy) < 4) return;
    P.moved = true;
    P.d = moveEnd(P.d, D.id, D.i, p.x - D.dx, p.y - D.dy);
    drawRegions();
    return drawLines();
  }
  if (D.kind === 'tag') {
    if (!P.moved && Math.hypot(e.clientX - D.sx, e.clientY - D.sy) < 4) return;
    if (!P.moved) { P.moved = true; P.region = D.id; P.sel = null; }
    P.d = moveRegion(D.was, D.id, D.held, p.x - D.x, p.y - D.y);
    return drawSpace();
  }
  if (!P.moved && Math.hypot(e.clientX - D.sx, e.clientY - D.sy) < 4) return;   // a click that shook is not a move
  P.moved = true;
  D.c.x = Math.round(p.x - D.dx); D.c.y = Math.round(p.y - D.dy);
  D.el.style.left = D.c.x + 'px'; D.el.style.top = D.c.y + 'px';
  drawLines();
});
document.addEventListener('pointerup', (e) => {
  const D = P.drag;
  P.drag = null;
  if (!D || !$('#plspace')) return;
  if (D.kind === 'turn3d' || D.kind === 'pan3d') { if (P.moved) { keepLayers(); setTimeout(() => { P.moved = false; }); } return; }
  if (D.kind === 'new') { const p = inSpace(e); return ownCard({ x: Math.round(p.x - W / 2), y: Math.round(p.y - H / 2) }); }
  if (D.kind === 'region') {
    if (!D.box || Math.hypot(inSpace(e).x - D.x, inSpace(e).y - D.y) < 12) return drawRegions();   // a click draws nothing
    const r = addRegion(P.d, D.box);
    P.tool = 'select'; P.sel = null;
    change(r.d);
    return name(r.id);
  }
  if (D.kind === 'space' && D.dig) { if (!P.moved) dig(inSpace(e)); return; }
  if (D.kind === 'end') { if (P.moved) { later(); drawLines(); } else pickTunnel(D.gate.id, D.gate.end, false); return; }
  if (D.gate && !P.moved) return pickTunnel(D.gate.id, D.gate.end, false);
  if (D.kind === 'size') { if (D.did) later(); return draw(); }
  if (D.kind === 'tag') { if (P.moved) { later(); draw(); setTimeout(() => { P.moved = false; }); } return; }
  if (D.kind === 'space' && D.hit && P.tool === 'flow' && Math.hypot(e.clientX - D.x, e.clientY - D.y) < 4) return pickLine(e);
  if (D.kind === 'space' && !D.over && (P.sel || P.region || P.tunnel) && P.tool === 'select' && Math.hypot(e.clientX - D.x, e.clientY - D.y) < 4) { P.sel = P.port = P.region = P.tunnel = null; return draw(); }
  if (D.kind === 'card' && P.moved) { drawLines(); return later(); }   // now every line goes round it
  if (D.kind !== 'line') return;
  const { id, q, gate } = endOf(e);
  if (D.loose) {
    const L = D.loose;
    if (!id || id === L.a) return drawLines();
    return change(joinFar(P.d, (l) => same(l, L.a, L.b, L.p, L.q, L.u), id, q));
  }
  if (gate) {   // into a tunnel: it comes out loose at the other side
    const r = enter(P.d, D.a.id, D.p, gate.id, gate.end, inHand() ? { k: inHand() } : {});
    change(joined(r.d, r.l.a, '', D.p, '', unitOf(r.l)));
    return say(`It is loose at the other side of ${tunnelsOf(P.d).find((x) => x.id === gate.id).name}. Double-click the tunnel to go there, and drag the arrow to a card.`);
  }
  if (id && id !== D.a.id) return change(joined(join(P.d, D.a.id, id, D.p, q, inHand()), D.a.id, id, D.p, q));
  drawLines();
});
/* Where a line is let go: the point on a left side it is nearest, else the protocol's row or the card under it. */
function endOf(e) {
  const near = [...document.querySelectorAll('#plspace .pl-dot.in')].map((el) => { const r = el.getBoundingClientRect(); return { el, far: Math.hypot(e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2) }; })
    .filter((x) => x.far < 14).sort((a, b) => a.far - b.far)[0];
  if (near) return { id: near.el.dataset.in, q: near.el.dataset.p || '' };
  const into = endAt(P.d, inSpace(e)), over = document.elementFromPoint(e.clientX, e.clientY);
  if (into && !(over && over.closest('.pl-card'))) return { gate: into };
  const card = over && over.closest('.pl-card'), row = over && over.closest('.pl-row');
  if (!card) return {};
  return { id: card.dataset.cid, q: row ? endsAt(P.d.cards.find((c) => c.id === card.dataset.cid), row.querySelector('button').dataset.p) : '' };
}
document.addEventListener('pointercancel', () => { if (P.drag) { P.drag = null; if ($('#plspace')) drawSpace(); } });
document.addEventListener('wheel', (e) => {
  const sp = within(e, '#plspace');
  if (!sp || within(e, '.pl-legend')) return;
  if (is3d()) {
    if (!P.layers.view) return;
    e.preventDefault();
    return zoomStack(Math.exp(-e.deltaY * 0.0014));
  }
  if (!P.view) return;
  e.preventDefault();
  if (P.menu) closeMenu();
  const r = sp.getBoundingClientRect();
  zoomAt(e.clientX - r.left, e.clientY - r.top, P.view.z * Math.exp(-e.deltaY * 0.0015));
}, { passive: false });

document.addEventListener('pointerover', (e) => {
  if (!is3d()) return;
  const hit = within(e, '.pl-plane.flow, .pl-lrow');
  if (hit && hit.dataset.f) hoverLayer(hit.dataset.f);
});
document.addEventListener('pointerout', (e) => {
  if (!is3d() || !P.layers.hover) return;
  const hit = within(e, '.pl-plane.flow, .pl-lrow');
  const next = e.relatedTarget && e.relatedTarget.closest ? e.relatedTarget.closest('.pl-plane.flow, .pl-lrow') : null;
  if (hit && (!next || next.dataset.f !== hit.dataset.f)) hoverLayer(next && next.dataset.f ? next.dataset.f : '');
});
document.addEventListener('dblclick', (e) => {
  if (!is3d()) return;
  const chip = within(e, '.pl-chip');
  if (chip && chip.dataset.cid) {
    e.preventDefault();
    return openCard(chip.dataset.cid);
  }
  const sh = within(e, '.pl-shaft');
  if (!sh) return;
  e.preventDefault();
  crossShaft(sh.dataset.shaft, +sh.dataset.other);
});

/* A library card dragged onto the space lands where it is let go; a protocol, on the card it is let go over. */
const CARD = 'text/x-plan-card', KIND = 'text/x-plan-protocol';
document.addEventListener('dragstart', (e) => {
  const l = within(e, '.pl-cards .pl-lib'), s = within(e, '.pl-fold.server');
  if (l && l.dataset.kind) e.dataTransfer.setData(KIND, JSON.stringify({ kind: l.dataset.kind, role: l.dataset.role }));
  else if (l) e.dataTransfer.setData(CARD, l.dataset.id);
  else if (s) e.dataTransfer.setData(KIND, JSON.stringify({ repo: s.dataset.repo, file: s.dataset.file, kind: s.dataset.kind, role: s.dataset.role }));
});
document.addEventListener('dragover', (e) => {
  if (is3d()) return;
  const types = e.dataTransfer.types;
  if (within(e, '#plspace') && types.includes(CARD) || within(e, '.pl-card') && types.includes(KIND)) e.preventDefault();
});
document.addEventListener('drop', (e) => {
  if (is3d()) return;
  const kind = P.d && e.dataTransfer.getData(KIND), onto = kind && within(e, '.pl-card');
  if (onto) {
    e.preventDefault();
    const from = JSON.parse(kind);
    return carry(onto.dataset.cid, from.kind, from.repo ? found(from) : { role: from.role });
  }
  const card = P.d && within(e, '#plspace') && P.cards.find((c) => c.id === +e.dataTransfer.getData(CARD));
  if (!card) return;
  e.preventDefault();
  const p = inSpace(e);
  change(place(P.d, card, { x: Math.round(p.x - W / 2), y: Math.round(p.y - H / 2) }).d);
});

/* One letter takes a tool, as in CanvasX, unless something is being typed. Enter on Card puts one in without the mouse. */
document.addEventListener('keydown', (e) => {
  if (P.menu) {
    const all = [...document.querySelectorAll('.pl-menu button')], step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (step) { e.preventDefault(); all[(all.indexOf(document.activeElement) + step + all.length) % all.length].focus(); } else if (e.key === 'Tab') closeMenu(true);
    return;
  }
  const way = keyOf(e);
  if (way && P.d && !P.dialog && !is3d() && $('#plspace') && !(e.target.matches && e.target.matches('input, textarea, [contenteditable]'))) { e.preventDefault(); return stepBack(way === 'redo'); }   // in a field the browser undoes the typing
  if (!P.d || P.dialog || !$('#plspace') || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.target.matches && e.target.matches('[data-plr]')) { if (e.key === 'Enter') { e.preventDefault(); named(e.target.value); } return; }
  if (e.key === 'Enter' && P.flowEdit && within(e, '[data-plflow]')) { e.preventDefault(); return editFlow({ pl: P.flowEdit.id ? 'flowclose' : 'flowadd' }); }
  if (e.key === 'Enter' && P.groupEdit && within(e, '[data-plgroup]')) { e.preventDefault(); return editGroup({ pl: P.groupEdit.id ? 'groupclose' : 'groupadd' }); }
  if (e.key === 'Enter' && P.kindEdit && within(e, '[data-plk]')) { e.preventDefault(); return editKind({ pl: P.kindEdit.id ? 'kindclose' : 'kindadd' }); }
  if (e.target.matches && e.target.matches('input, textarea, select, [contenteditable]')) return;
  if (!e.shiftKey && e.key === LAYERS_KEY) { e.preventDefault(); return toggleLayers(); }
  if (is3d()) {
    const chip = within(e, '.pl-chip');
    if (chip && e.key === 'Enter') { e.preventDefault(); return openCard(chip.dataset.cid); }
    const cap = within(e, '.pl-shaft-cap');
    if (cap && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); return crossShaft(cap.dataset.id, +cap.dataset.end); }
    const k = e.key.toLowerCase();
    if (GLIDE_KEYS[k]) {
      e.preventDefault();
      if (!glide.keys.has(k)) glide.keys.set(k, { turn: e.shiftKey && k.startsWith('arrow'), until: performance.now() + TAP, up: false });   // key repeat changes nothing: the glide runs while it is held
      startGlide();
    }
    return;
  }
  if (e.shiftKey) return;
  if (e.key === 'Enter' && within(e, '[data-tool=card]')) { e.preventDefault(); return ownCard(); }
  if (e.key.toLowerCase() === LOCK) { e.preventDefault(); return lock(); }
  const tool = toolFor(e.key);
  if (tool) { e.preventDefault(); take(tool); }
});
document.addEventListener('focusout', (e) => { if (e.target.matches && e.target.matches('[data-plr]')) named(e.target.value); });

/* From the keyboard, Enter opens a card and Space picks it. */
document.addEventListener('keydown', (e) => {
  const b = e.key === 'Enter' && within(e, '.pl-card button:not(.pl-cite)');
  if (!b) return;
  e.preventDefault();
  openCard(b.dataset.id, b.dataset.p && 'protocols', b.dataset.p);
});

/* ------------------------------------------------------------ typing */

const HINT = 'Write its name or place, never the token. Agents can read this.';

document.addEventListener('input', (e) => {
  if (e.target.matches && e.target.matches('[data-plspread]')) {
    P.layers.spread = clamp(+e.target.value, LIMITS.spread[0], LIMITS.spread[1]);
    const out = $('.pl-spread i');
    if (out) out.textContent = `${P.layers.spread} px`;
    if (P.layers.view && P.layers.view.fit && P.layers.stack) {
      const r = $('#plspace').getBoundingClientRect();
      P.layers.view = fitStack(P.layers.stack, r.width, r.height, P.layers, true);
    }
    return applyStackView(false);
  }
  if (e.target.id === 'plq') { P.q = e.target.value; return drawLeft(); }
  if (e.target.matches && e.target.matches('[data-plbox]')) { P.bq = e.target.value; return drawFound(); }
  if (P.flowEdit && e.target.matches && e.target.matches('[data-plflow]')) return typeFlow(e.target.value);
  if (P.kindEdit && e.target.matches && e.target.matches('[data-plk]')) return typeKind(e.target.value);
  if (P.groupEdit && e.target.matches && e.target.matches('[data-plgroup]')) return typeGroup(e.target.value);
  const o = e.target.dataset && e.target.dataset.ptf;
  if (o && P.sel && P.port && (o === 'tools' || o === 'token')) {
    if (is3d()) return;
    const secret = o === 'token' && looksSecret(e.target.value), hint = $('#pltoken');
    if (secret) e.target.value = '';   // a token itself goes no further than this field
    if (hint) { hint.classList.toggle('bad', secret); hint.textContent = secret ? 'That looked like the token itself, so it was cleared and not saved. Write where it is kept.' : HINT; }
    P.d = setProtocol(P.d, P.sel, P.port, { [o]: o === 'tools' ? words(e.target.value) : e.target.value });
    drawSpace();
    return later(`${P.sel} ${P.port} ${o}`);
  }
  const k = e.target.dataset && e.target.dataset.plf;
  if (!k || k === 'connect' || !P.sel || is3d()) return;
  P.d = setCard(P.d, P.sel, { [k]: k === 'takes' || k === 'gives' ? words(e.target.value) : e.target.value });
  if (k === 'method') $('.pl-wh h2').textContent = e.target.value;
  drawSpace();   // the window is left alone, so the cursor stays in it
  later(`${P.sel} ${k}`);
});
document.addEventListener('change', (e) => {
  if (e.target.matches && e.target.matches('[data-plspread]')) {
    P.layers.spread = clamp(+e.target.value, LIMITS.spread[0], LIMITS.spread[1]);
    keepLayers();
    return applyStackView(false);
  }
  if (P.flowEdit && e.target.matches && e.target.matches('[data-plfgroup]')) {   // a flow's group
    const E = P.flowEdit; E.g = e.target.value;
    if (E.id) {
      P.gopen.set(E.g, true); P.d = putIn(P.d, E.id, E.g); P.flowEdit = { ...E };
      if (is3d()) { chooseGroup(E.g || ''); drawSpace(); } else drawLegend();
      later('flowgroup ' + E.id);
      const sel = $('[data-plfgroup]'); if (sel) sel.focus({ preventScroll: true });
    }
    return;
  }
  if (is3d()) return;
  const k = e.target.dataset && e.target.dataset.plf;
  const [to, q] = k === 'connect' || (e.target.dataset && e.target.dataset.ptf === 'connect') ? e.target.value.split('|') : [];
  if (k === 'connect' && to) change(joined(join(P.d, P.sel, to, '', q, P.kind || undefined), P.sel, to, '', q));
  const o = e.target.dataset && e.target.dataset.ptf;
  if (!o || !P.sel || !P.port) return;
  if (o === 'connect' && to) change(joined(join(P.d, P.sel, to, P.port, q, P.kind || undefined), P.sel, to, P.port, q));
  if (o === 'role') change(setProtocol(P.d, P.sel, P.port, { role: e.target.value }));
  if (o === 'type') change(setProtocol(P.d, P.sel, P.port, { type: e.target.value }));
  if (o === 'bearer') change(setProtocol(P.d, P.sel, P.port, { bearer: e.target.checked }));
  const f = $(`.pl-proto [data-ptf=${o}]`);
  if (f && (o === 'role' || o === 'type' || o === 'bearer')) f.focus();   // the panel was drawn again
});

document.addEventListener('submit', async (e) => {
  const f = within(e, '[data-plform]');
  if (!f) return;
  e.preventDefault();
  const kind = f.dataset.plform, name = String(new FormData(f).get('name') || '').trim();
  const refused = (why) => { const p = f.querySelector('.said'); p.textContent = why; p.hidden = false; };
  try {
    if (kind === 'rename') {
      if (P.designs.some((d) => d.id !== P.d.id && d.name.toLowerCase() === name.toLowerCase())) return refused(`There is a design called ${name} already.`);
      P.dialog = '';
      change({ ...P.d, name });
      return host.redraw();
    }
    await flush();
    const j = kind === 'new' ? await ask('/make', { name }) : kind === 'copy' ? await ask('/copy', { id: P.d.id, name }) : await ask('/remove', { id: P.d.id });
    if (j.problem) return refused(j.problem);
    P.dialog = '';
    P.designs = (await ask('')).designs;
    if (kind === 'new' || kind === 'copy') return await open(j.design.id);
    P.d = null; P.sel = null; keepOpen(0);
    if (P.designs.length) return await open(P.designs[0].id);
    fullScreen(false); host.redraw(); draw();
  } catch (err) { refused('That did not work: ' + err.message); }
});
