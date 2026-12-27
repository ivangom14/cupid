// Motor del prototipo: estado por teléfono, navegación, gestos, animaciones y vistas del lienzo.
import { directions, directionOrder, RECOMMENDED, verbenaGrounds } from './directions.js';
import { flows, screens } from './notes.js';
import { forYou, icebreakers, pairs, people } from './data.js';
import { profileSheet, render } from './screens.js';
import { flechazo, icon, wordmark } from './icons.js';
import { renderMarkdown } from './markdown.js';

const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const TAB_ROOTS = ['cupido', 'parati', 'mensajes', 'tu'];
const $ = (s, el = document) => el.querySelector(s);

// ------------------------------------------------------------------ Estado
const params = new URLSearchParams(location.hash.slice(1));
const app = {
  dir: params.get('dir') ?? RECOMMENDED,
  screen: params.get('s') ?? 'inicio',
  view: params.get('v') ?? 'proto',
  bg: params.get('bg') ?? verbenaGrounds.find((g) => g.rec).id,
};
const ground = () => verbenaGrounds.find((g) => g.id === app.bg) ?? verbenaGrounds[0];
let uid = 0;
const newPhone = (screen) => ({
  uid: ++uid, screen, history: [], mode: 'ambas', cupidIdx: 0, fits: 0, paraIdx: 0, decided: [], pendingMatch: null,
  matchWith: null, revealStep: 0, chat: [], draft: '', justSent: false, unread: 3, chatUnread: false, readAll: false, sheet: null,
});
const phones = new Map(); // key → { st, el, dir }

function syncHash() {
  const h = new URLSearchParams({ dir: app.dir, s: app.screen, v: app.view, bg: app.bg });
  try { history.replaceState(null, '', '#' + h.toString()); } catch { /* marco sin historial */ }
}

// ------------------------------------------------------------------ Teléfono
function applyTokens(el, dir) {
  const d = directions[dir];
  if (!d) return;
  const toks = dir === 'b' ? { ...d.tokens, ...ground().tokens } : d.tokens;
  for (const [k, v] of Object.entries(toks)) el.style.setProperty('--' + k, v);
  el.style.setProperty('--font-display', d.fonts.display);
  el.style.setProperty('--font-body', d.fonts.body);
  for (const [k, v] of Object.entries(d.shape)) el.style.setProperty('--r-' + k, v);
  for (const [k, v] of Object.entries(d.shadow)) el.style.setProperty('--sh-' + k, v);
  el.style.setProperty('--onFitHeart', dir === 'b' ? '#FFFFFF' : d.tokens.onFit);
}

function statusBar() {
  return `<div class="status" aria-hidden="true"><b>9:41</b><span class="notch"></span><span class="st-i">${icon('wifi', 15)}<i class="batt"></i></span></div>`;
}

function phoneHTML(st, dir) {
  if (dir === 'current') return currentHTML(st.screen);
  const html = (render[st.screen] ?? render.inicio)(st, dir);
  return `${statusBar()}<div class="stage">${html}</div>${st.sheet ? `<div class="scrim" data-act="closesheet"></div>${profileSheet(st)}` : ''}<div class="toast-host"></div><span class="home-ind"></span>`;
}

function currentHTML(screen) {
  const meta = screens[screen];
  const imgs = meta?.current ?? [];
  if (!imgs.length)
    return `${statusBar()}<div class="stage"><div class="cur-none"><span>${icon('info', 30)}</span><b>${meta?.currentNote ? 'Sin captura de la app actual' : 'No existe en la app actual'}</b><p>${meta?.currentNote ?? `${meta?.title ?? ''}: es una experiencia nueva de esta propuesta.`}</p></div></div>`;
  return `<div class="cur-shot">${imgs.map((k) => `<img src="assets/current/${k}.webp" alt="Captura real de la app actual: ${meta.title}">`).join('')}</div>`;
}

function mountPhone(host, key, dir, screen) {
  let entry = phones.get(key);
  if (!entry) {
    entry = { st: newPhone(screen) };
    phones.set(key, entry);
  }
  entry.dir = dir;
  const el = document.createElement('div');
  el.className = 'phone';
  el.dataset.dir = dir;
  el.dataset.key = key;
  applyTokens(el, dir);
  host.appendChild(el);
  entry.el = el;
  paint(entry, 'none');
  el.addEventListener('click', (e) => onClick(e, entry));
  el.addEventListener('input', (e) => {
    if (e.target.dataset.input === 'draft') {
      entry.st.draft = e.target.value;
      const b = $('.send', el);
      if (b) b.toggleAttribute('aria-disabled', !entry.st.draft.trim());
    }
  });
  el.addEventListener('keydown', (e) => {
    if (e.target.dataset.input === 'draft' && e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      act('send', entry);
    }
  });
  el.addEventListener('pointerdown', (e) => onPointerDown(e, entry));
  return entry;
}

function paint(entry, anim = 'fade') {
  const { st, el, dir } = entry;
  el.dataset.screen = st.screen;
  el.innerHTML = phoneHTML(st, dir);
  const stage = $('.stage', el);
  if (stage && anim !== 'none' && !reduced) stage.firstElementChild?.classList.add('enter-' + anim);
  const auto = $('[data-autoscroll]', el);
  if (auto) auto.scrollTop = auto.scrollHeight;
  st.justSent = false;
}

function go(entry, screen, anim = 'push') {
  const { st } = entry;
  if (screen === st.screen) return;
  if (screen === 'match') st.revealStep = 0;
  if (screen === 'match' && st.pendingMatch) {
    st.matchWith = st.pendingMatch;
    st.pendingMatch = null;
    st.chatUnread = false;
  }
  st.history.push(st.screen);
  st.screen = screen;
  st.sheet = null;
  paint(entry, anim);
  afterNav(entry);
}

function afterNav(entry) {
  if (entry === primaryEntry()) {
    app.screen = entry.st.screen;
    syncHash();
    renderSide();
    renderNotes();
    // En la comparación, el teléfono «actual» sigue a la pantalla de la propuesta.
    const cur = phones.get('cmp-current');
    if (cur && app.view === 'compare') {
      cur.st.screen = app.screen;
      paint(cur, 'none');
    }
  }
}

function toast(entry, text, actionLabel, actionAct) {
  const host = $('.toast-host', entry.el);
  if (!host) return;
  host.innerHTML = `<div class="toast">${icon('check', 18)}<span>${text}</span>${actionLabel ? `<button data-act="${actionAct}">${actionLabel}</button>` : ''}</div>`;
  clearTimeout(entry.toastT);
  entry.toastT = setTimeout(() => (host.innerHTML = ''), actionLabel ? 4200 : 2200);
}

function bump(entry, sel) {
  const n = $(sel, entry.el);
  if (n && !reduced) n.animate([{ transform: 'scale(1)' }, { transform: 'scale(1.35)' }, { transform: 'scale(1)' }], { duration: 380, easing: 'cubic-bezier(.3,1.6,.5,1)' });
}

// ------------------------------------------------------------------ Acciones
function onClick(e, entry) {
  const t = e.target.closest('[data-act]');
  if (!t || !entry.el.contains(t)) return;
  if (entry.dragged) return;
  e.preventDefault();
  act(t.dataset.act, entry, t);
}

function act(a, entry, t) {
  const { st } = entry;
  const [cmd, arg] = [a.split(':')[0], a.slice(a.indexOf(':') + 1)];
  switch (cmd) {
    case 'go': return go(entry, arg, 'push');
    case 'tab': st.history = []; st.screen = '__'; return go(entry, arg, 'fade');
    case 'back': {
      const prev = st.history.pop() ?? 'inicio';
      st.screen = prev; st.sheet = null; paint(entry, 'pop'); return afterNav(entry);
    }
    case 'mode': st.mode = arg; return paint(entry, 'none');
    case 'vote': return vote(entry, arg);
    case 'decide': return decide(entry, arg);
    case 'undo': {
      const last = st.decided.pop();
      if (last) { st.paraIdx = Math.max(0, st.paraIdx - 1); if (st.pendingMatch === last.id) st.pendingMatch = null; }
      return paint(entry, 'none');
    }
    case 'photo': return flipPhoto(entry, Number(arg));
    case 'sheet': {
      st.sheetSwitch = Boolean(st.sheet);
      st.sheet = arg;
      paint(entry, 'none');
      st.sheetSwitch = false;
      const body = $('.sheet-body', entry.el);
      if (body && !reduced) body.animate([{ opacity: 0, transform: 'translateY(10px)' }, { opacity: 1, transform: 'none' }], { duration: 220, easing: 'ease-out' });
      return;
    }
    case 'closesheet': st.sheet = null; return paint(entry, 'none');
    case 'sheetvote': st.sheet = null; paint(entry, 'none'); return vote(entry, arg);
    case 'reveal': st.revealStep = 1; return paint(entry, 'none');
    case 'ice': {
      const id = st.matchWith ?? 'nuria';
      st.draft = icebreakers(id)[Number(arg)];
      if (st.screen !== 'chat') return go(entry, 'chat');
      paint(entry, 'none');
      return $('textarea', entry.el)?.focus();
    }
    case 'send': return send(entry);
    case 'toast': return toast(entry, arg);
    case 'readall': st.readAll = true; st.unread = 0; return paint(entry, 'none');
    case 'restart': st.cupidIdx = 0; st.fits = 0; st.history = []; st.screen = '__'; return go(entry, 'cupido', 'fade');
  }
}

function send(entry) {
  const { st } = entry;
  const text = st.draft.trim();
  if (!text) return;
  st.chat.push({ me: true, text, time: '18:02', status: 'Enviado' });
  st.draft = '';
  st.justSent = true;
  paint(entry, 'none');
  if (st.chat.filter((m) => m.me).length === 1) {
    setTimeout(() => {
      st.chat[st.chat.length - 1].status = 'Leído';
      st.chat.push({ me: false, text: 'Jaja, me has leído la mente. ¿La Pedriza o algo más tranquilo, tipo Cercedilla?', time: '18:04' });
      st.justSent = true;
      if (st.screen === 'chat') paint(entry, 'none');
    }, 1800);
  }
}

function flipPhoto(entry, delta) {
  const card = $('.person.top', entry.el);
  if (!card) return;
  const id = card.dataset.id;
  const n = people[id].photos.length;
  const i = (Number(card.dataset.photo) + delta + n) % n;
  card.dataset.photo = i;
  const p = people[id].photos[i];
  const img = $('.pp-ph img', card);
  img.src = p.src;
  img.style.objectPosition = `${p.x * 100}% ${Math.max(0, p.y * 100 - 8)}%`;
  card.querySelectorAll('.bars i').forEach((b, k) => b.classList.toggle('on', k === i));
  if (!reduced) img.animate([{ opacity: 0.4 }, { opacity: 1 }], { duration: 180 });
}

// Voto de Cupido: binario y definitivo (sin deshacer).
async function vote(entry, kind, fromDrag = false) {
  const { st, el } = entry;
  if (entry.busy || st.cupidIdx >= pairs.length) return;
  entry.busy = true;
  const card = $('.pair.top', el);
  if (kind === 'fit') {
    st.fits += 1;
    if (card && !reduced) await flechazoBurst(card, el);
  }
  if (card && !reduced) {
    const dx = kind === 'fit' ? 1 : -1;
    const from = fromDrag ? card.style.transform || 'none' : 'none';
    await card.animate(
      [{ transform: from }, { transform: `translate(${dx * 140}%, ${kind === 'fit' ? -6 : 4}%) rotate(${dx * 16}deg)`, opacity: kind === 'fit' ? 1 : 0.2 }],
      { duration: 320, easing: 'cubic-bezier(.5,0,.75,0)', fill: 'forwards' },
    ).finished;
  }
  st.cupidIdx += 1;
  paint(entry, 'none');
  const next = $('.pair.top', el);
  if (next && !reduced) next.animate([{ transform: 'scale(.94) translateY(14px)' }, { transform: 'none' }], { duration: 280, easing: 'cubic-bezier(.2,.9,.3,1.2)' });
  bump(entry, '[data-bump=fits]');
  entry.busy = false;
  if (st.cupidIdx >= pairs.length) setTimeout(() => st.screen === 'cupido' && go(entry, 'resumen', 'fade'), 900);
}

/** La flecha cruza la pareja, el corazón estalla en el conector y aparece el sello. */
async function flechazoBurst(card, el) {
  const photos = $('.pc-photos', card);
  const fx = document.createElement('div');
  fx.className = 'fx';
  fx.innerHTML = `<svg class="fx-arrow" viewBox="0 0 120 24"><path d="M4 12h100" stroke="var(--ink)" stroke-width="4" stroke-linecap="round"/><path d="M118 12l-16-9v18z" fill="var(--ink)"/><path d="M4 12l-2-8M10 12l-2-8M4 12l-2 8M10 12l-2 8" stroke="var(--fit)" stroke-width="3" stroke-linecap="round"/></svg><span class="fx-heart">${flechazo(92, { heart: 'var(--fit)', arrow: 'var(--ink)', spark: 'var(--accent)' })}</span>`;
  photos.appendChild(fx);
  const stamp = $('.stamp-fit', card);
  const arrow = $('.fx-arrow', fx);
  const heart = $('.fx-heart', fx);
  arrow.animate([{ transform: 'translateX(-130%)', opacity: 1 }, { transform: 'translateX(0)', opacity: 1, offset: 0.7 }, { transform: 'translateX(20%)', opacity: 0 }], { duration: 460, easing: 'cubic-bezier(.3,.7,.2,1)', fill: 'forwards' });
  heart.animate([{ transform: 'translate(-50%,-50%) scale(.2)', opacity: 0 }, { transform: 'translate(-50%,-50%) scale(1.15)', opacity: 1, offset: 0.6 }, { transform: 'translate(-50%,-50%) scale(1)', opacity: 1 }], { duration: 420, delay: 180, easing: 'cubic-bezier(.3,1.5,.5,1)', fill: 'forwards' });
  stamp.animate([{ opacity: 0, transform: 'rotate(-12deg) scale(1.6)' }, { opacity: 1, transform: 'rotate(-12deg) scale(1)' }], { duration: 240, delay: 260, easing: 'cubic-bezier(.3,1.4,.5,1)', fill: 'forwards' });
  card.animate([{ transform: 'none' }, { transform: 'scale(1.02)' }, { transform: 'none' }], { duration: 300, delay: 300 });
  await new Promise((r) => setTimeout(r, 640));
}

async function decide(entry, kind, fromDrag = false) {
  const { st, el } = entry;
  if (st.screen === 'porque') { st.history.pop(); st.screen = 'parati'; paint(entry, 'none'); afterNav(entry); }
  if (entry.busy || st.paraIdx >= forYou.length) return;
  entry.busy = true;
  const card = $('.person.top', $('.stage', entry.el));
  const r = forYou[st.paraIdx];
  if (card && !reduced) {
    const dx = kind === 'like' ? 1 : -1;
    if (!fromDrag) $(kind === 'like' ? '.stamp-fit' : '.stamp-no', card).style.opacity = 1;
    await card.animate([{ transform: fromDrag ? card.style.transform : 'none' }, { transform: `translate(${dx * 140}%, 2%) rotate(${dx * 14}deg)` }], { duration: 300, easing: 'cubic-bezier(.5,0,.75,0)', fill: 'forwards' }).finished;
  }
  st.decided.push({ id: r.id, kind });
  st.paraIdx += 1;
  if (kind === 'like' && r.id === 'nuria') st.pendingMatch = 'nuria';
  paint(entry, 'none');
  const next = $('.person.top', el);
  if (next && !reduced) next.animate([{ transform: 'scale(.95) translateY(12px)' }, { transform: 'none' }], { duration: 260, easing: 'cubic-bezier(.2,.9,.3,1.2)' });
  entry.busy = false;
  const name = people[r.id].name;
  toast(entry, kind === 'like' ? `Te interesa ${name}. Si también le interesas, os avisamos.` : `Has descartado a ${name}`, 'Deshacer', 'undo');
}

// ------------------------------------------------------------------ Gestos (swipe)
function onPointerDown(e, entry) {
  const card = e.target.closest('[data-swipe]');
  if (!card || entry.busy || e.button > 0) return;
  const kind = card.dataset.swipe;
  const start = { x: e.clientX, y: e.clientY };
  const w = card.getBoundingClientRect().width;
  const scale = card.getBoundingClientRect().width / card.offsetWidth || 1;
  const stampFit = $('.stamp-fit', card);
  const stampNo = $('.stamp-no', card);
  let dx = 0;
  let moved = false;
  let last = { x: e.clientX, t: performance.now() };
  let vx = 0;
  entry.dragged = false;
  const move = (ev) => {
    dx = (ev.clientX - start.x) / scale;
    const dy = (ev.clientY - start.y) / scale;
    if (!moved && Math.abs(dx) < 6) return;
    moved = true;
    entry.dragged = true;
    const now = performance.now();
    vx = ((ev.clientX - last.x) / Math.max(1, now - last.t)) * 1000;
    last = { x: ev.clientX, t: now };
    const rot = reduced ? 0 : Math.max(-10, Math.min(10, (dx / w) * 18));
    card.style.transition = 'none';
    card.style.transform = `translate(${dx}px, ${dy * 0.15}px) rotate(${rot}deg)`;
    const k = Math.min(1, Math.abs(dx) / (w * 0.28));
    stampFit.style.opacity = dx > 0 ? k : 0;
    stampNo.style.opacity = dx < 0 ? k : 0;
  };
  const up = () => {
    removeEventListener('pointermove', move);
    removeEventListener('pointerup', up);
    removeEventListener('pointercancel', up);
    setTimeout(() => (entry.dragged = false), 0);
    if (!moved) return;
    const decided = Math.abs(dx) > w * 0.28 || Math.abs(vx) > 900;
    if (decided) {
      const right = dx > 0;
      if (kind === 'pair') vote(entry, right ? 'fit' : 'no', true);
      else decide(entry, right ? 'like' : 'pass', true);
    } else {
      card.style.transition = 'transform .35s cubic-bezier(.2,1.4,.4,1)';
      card.style.transform = '';
      stampFit.style.opacity = 0;
      stampNo.style.opacity = 0;
    }
  };
  addEventListener('pointermove', move);
  addEventListener('pointerup', up);
  addEventListener('pointercancel', up);
}

// ------------------------------------------------------------------ Lienzo (shell)
function primaryEntry() {
  return phones.get(app.view === 'compare' ? 'cmp-proposal' : 'main');
}

function renderTop() {
  $('#dirs').innerHTML = directionOrder
    .map((id) => {
      const d = directions[id];
      const label = id === 'current' ? 'Actual' : `${d.letter} · ${d.name}`;
      return `<button class="dir-btn ${app.dir === id ? 'on' : ''}" data-dir="${id}" aria-pressed="${app.dir === id}">${id === 'current' ? '<i class="sw sw-cur"></i>' : `<i class="sw" style="background:linear-gradient(135deg, ${d.tokens.primary} 0 50%, ${d.tokens.bg} 50%)"></i>`}${label}${id === RECOMMENDED ? '<span class="rec">Recomendada</span>' : ''}</button>`;
    })
    .join('');
  document.querySelectorAll('#views button').forEach((b) => b.classList.toggle('on', b.dataset.view === app.view));
  document.querySelectorAll('#views button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.view === app.view));
}

function renderGrounds() {
  const box = $('#bgs');
  if (!box) return;
  const g = ground();
  box.innerHTML = `<p class="bgs-t">Fondo de Verbena</p><div class="bgs-row">${verbenaGrounds
    .map((x) => `<button class="bg-sw ${x.id === app.bg ? 'on' : ''}" data-bg="${x.id}" aria-pressed="${x.id === app.bg}" title="${x.name}" style="--c:${x.tokens.bg};--c2:${x.tokens.bg2}"><i></i><span>${x.name}${x.rec ? ' ★' : ''}</span></button>`)
    .join('')}</div><p class="bgs-n">${g.note}</p>`;
}

function renderSide() {
  renderGrounds();
  $('#flows').innerHTML = flows
    .map((f) => `<div class="flow"><p>${f.name}</p>${f.screens.map((s) => `<button class="${app.screen === s ? 'on' : ''}" data-screen="${s}">${screens[s].title}${screens[s].current.length || screens[s].currentNote?.startsWith('Existe') ? '' : '<span class="new">nueva</span>'}</button>`).join('')}</div>`)
    .join('');
}

const md = (s) => s.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
function renderNotes() {
  const n = screens[app.screen];
  const d = directions[app.dir];
  const dirBlock =
    app.dir === 'current'
      ? `<div class="dircard cur"><b>Versión actual</b><p>Capturas reales de la app (demo, web 390 px) tomadas el ${'27-12-2026'}. Las pantallas marcadas «nueva» no existen hoy.</p></div>`
      : `<div class="dircard"><span class="dl">${d.letter}</span><div><b>${d.name}${app.dir === RECOMMENDED ? ' <span class="rec">Recomendada</span>' : ''}</b><p>${d.tagline}. ${d.mood}</p></div></div>`;
  const list = (t, arr) => `<h4>${t}</h4><ul>${arr.map((x) => `<li>${md(x)}</li>`).join('')}</ul>`;
  $('#notes').innerHTML = `${dirBlock}<h3>${n.title}</h3>
    ${list('Problemas actuales', n.problems)}${list('Qué cambia', n.changes)}
    <h4>Por qué</h4><p>${n.why}</p><h4>Composición</h4><p>${n.composition}</p>
    <h4>Componentes</h4><div class="comp">${n.components.map((c) => `<code>${c}</code>`).join('')}</div>`;
}

function phoneSlot(key, dir, screen, label, sub) {
  const slot = document.createElement('div');
  slot.className = 'slot';
  slot.innerHTML = `<div class="slot-l"><b>${label}</b>${sub ? `<span>${sub}</span>` : ''}</div><div class="slot-p"></div>`;
  const host = $('.slot-p', slot);
  // Conserva la navegación del teléfono principal al cambiar de dirección.
  const entry = mountPhone(host, key, dir, screen);
  return { slot, entry };
}

function renderStage() {
  const stage = $('#stage');
  stage.innerHTML = '';
  stage.className = 'view-' + app.view;
  document.body.dataset.view = app.view;
  for (const k of [...phones.keys()]) if (k !== 'main') phones.delete(k);
  if (app.view === 'proto') {
    const main = phones.get('main');
    if (main && main.st.screen !== app.screen) { main.st.history.push(main.st.screen); main.st.screen = app.screen; }
    const d = directions[app.dir];
    const { slot } = phoneSlot('main', app.dir, app.screen, app.dir === 'current' ? 'Versión actual' : `${d.letter} · ${d.name}`, app.dir === 'current' ? 'Capturas reales · sin interacción' : 'Interactivo: toca, arrastra, navega');
    stage.appendChild(slot);
  } else if (app.view === 'compare') {
    const dir = app.dir === 'current' ? RECOMMENDED : app.dir;
    const d = directions[dir];
    const a = phoneSlot('cmp-current', 'current', app.screen, 'Actual', 'Captura real');
    const b = phoneSlot('cmp-proposal', dir, app.screen, `Propuesta ${d.letter} · ${d.name}`, 'Interactivo');
    const n = screens[app.screen];
    const diff = document.createElement('div');
    diff.className = 'diff';
    diff.innerHTML = `<h3>${n.title}: qué cambia</h3><dl><dt>Diferencias visuales</dt><dd>${n.visual}</dd><dt>Cambios de UX</dt><dd>${n.ux}</dd><dt>Motivo</dt><dd>${n.why}</dd></dl>`;
    stage.append(a.slot, b.slot, diff);
  } else if (app.view === 'three') {
    for (const id of ['a', 'b', 'c']) {
      const d = directions[id];
      stage.appendChild(phoneSlot('three-' + id, id, app.screen, `${d.letter} · ${d.name}${id === RECOMMENDED ? ' ★' : ''}`, d.tagline).slot);
    }
  } else if (app.view === 'system') {
    stage.appendChild(systemView(app.dir === 'current' ? RECOMMENDED : app.dir));
  } else if (app.view === 'doc') {
    const box = document.createElement('article');
    box.className = 'doc';
    box.innerHTML = '<p>Cargando la propuesta…</p>';
    stage.appendChild(box);
    fetch('PROPUESTA.md').then((r) => r.text()).then((t) => { box.innerHTML = renderMarkdown(t); });
  }
  fitPhones();
}

// ------------------------------------------------------------------ Sistema de diseño
function systemView(dir) {
  const d = directions[dir];
  const el = document.createElement('div');
  el.className = 'system';
  el.dataset.dir = dir;
  applyTokens(el, dir);
  const t = dir === 'b' ? { ...d.tokens, ...ground().tokens } : d.tokens;
  const sw = d.swatches.map(([n0, k, role]) => [dir === 'b' && k === 'bg' ? ground().name : n0, k, role]).map(([n, k, role]) => `<div class="sw-card"><i style="background:${t[k]}"></i><b>${n}</b><code>--${k} ${t[k]}</code><span>${role}</span></div>`).join('');
  const semantic = Object.entries(t).map(([k, v]) => `<span class="tok"><i style="background:${v}"></i><code>${k}</code><small>${v}</small></span>`).join('');
  el.innerHTML = `
  <header class="sys-h"><span class="dl">${d.letter}</span><div><h2>${d.name}${dir === RECOMMENDED ? ' <span class="rec">Recomendada</span>' : ''}</h2><p>${d.mood}</p><p class="muted"><b>Público:</b> ${d.audience}</p><p class="muted"><b>Qué la diferencia:</b> ${d.differs}</p></div></header>
  <section><h3>Paleta principal</h3><div class="sw-grid">${sw}</div><h4>Tokens semánticos</h4><div class="toks">${semantic}</div></section>
  <section><h3>Tipografía</h3><div class="type">
    <p style="font:800 44px/1.05 var(--font-display);letter-spacing:-.02em">Display 44 · El amor es cosa de todos</p>
    <p style="font:700 30px/1.1 var(--font-display)">H1 30 · ¿Cómo quieres usar cupii?</p>
    <p style="font:700 22px/1.2 var(--font-display)">H2 22 · ¡Habéis conectado!</p>
    <p style="font:700 17px/1.3 var(--font-body)">Título 17 · Chispas en común</p>
    <p style="font:400 15px/1.5 var(--font-body)">Cuerpo 15 · Tus amigos y la comunidad proponen parejas. Tú decides siempre.</p>
    <p style="font:600 13px/1.4 var(--font-body)">Pie 13 · Madrid · Fisioterapeuta</p>
    <p style="font:800 12px/1.3 var(--font-body);letter-spacing:.08em;text-transform:uppercase">Sobretítulo 12 · Ronda de hoy</p>
    <p class="muted">Display: <b>${d.fonts.displayName}</b> · Texto: <b>${d.fonts.bodyName}</b>. Mínimos: 15 cuerpo, 13 secundario, 16 en campos web.</p></div></section>
  <section><h3>Forma, espacio y profundidad</h3><div class="shapes">
    ${Object.entries(d.shape).map(([k, v]) => `<div class="shape" style="border-radius:${v}"><b>${k}</b><small>${v}</small></div>`).join('')}
    ${Object.entries(d.shadow).map(([k, v]) => `<div class="shadow" style="box-shadow:${v}"><b>sombra ${k}</b></div>`).join('')}
    <div class="space">${[4, 8, 12, 16, 20, 24, 32, 40].map((s) => `<span><i style="width:${s}px;height:${s}px"></i>${s}</span>`).join('')}</div></div></section>
  <section class="phone-like"><h3>Componentes</h3><div class="comps">
    <div class="c-row"><button class="btn primary">Me interesa</button><button class="btn secondary">Descartar</button><button class="btn ghost">Ya tengo cuenta</button><button class="btn danger sm">Finalizar</button></div>
    <div class="c-row"><button class="verdict no"><span class="v-ic">${icon('x', 26)}</span><span>No encajan</span></button><button class="verdict fit"><span class="v-ic">${flechazo(34, { heart: 'var(--onFitHeart)', arrow: 'var(--ink)', spark: 'var(--accent)' })}</span><span>¡Flechazo!</span></button></div>
    <div class="c-row"><span class="chip spark">${icon('mountain', 15)}Senderismo</span><span class="chip">${icon('coffee', 15)}Café</span><span class="chip sel">Seleccionado</span><span class="sticker s-fit">¡Flechazo!</span><span class="sticker s-lilac">9 Cupidos</span><span class="sticker s-accent">${icon('eye', 16)} Buen ojo</span><span class="tag">Privado</span></div>
    <div class="c-row"><label class="field"><span>Nombre de pila</span><input value="Alex"><small>Sin apellidos · 4/30</small></label><span class="mono">M</span><span class="mono">P</span><div class="ring" style="--p:.62"><span>2</span></div><div class="bar" style="width:160px"><i style="--w:62%"></i></div></div>
    <div class="c-row"><div class="toast static">${icon('check', 18)}<span>Te interesa Nuria</span><button>Deshacer</button></div></div>
    <div class="c-row wide">${tabbarDemo()}</div>
  </div></section>
  <section><h3>Iconografía</h3><div class="icons">${['spark', 'users', 'chat', 'user', 'bell', 'x', 'check', 'undo', 'send', 'share', 'link', 'eye', 'trophy', 'badge', 'shield', 'lock', 'sliders', 'settings', 'mountain', 'coffee', 'book', 'dice', 'film', 'leaf'].map((n) => `<span>${icon(n, 26)}<small>${n}</small></span>`).join('')}<span>${flechazo(32, { heart: 'var(--fit)', arrow: 'var(--ink)' })}<small>flechazo</small></span></div>
    <p class="muted">Trazo redondeado de 1,9 px en rejilla de 24, con relleno solo en estado activo. Un único símbolo propio: «¡Flechazo!» (corazón sólido + flecha). Ningún otro corazón.</p></section>
  <section><h3>Movimiento</h3><table class="motion"><tr><th>Token</th><th>Valor</th><th>Uso</th></tr>
    <tr><td>fast</td><td>150 ms</td><td>Pulsado, chips, interruptores</td></tr><tr><td>base</td><td>260 ms</td><td>Entrada de pantallas, siguiente tarjeta</td></tr>
    <tr><td>slow</td><td>420 ms</td><td>Hojas, revelación</td></tr><tr><td>spring</td><td>cubic-bezier(.3,1.5,.5,1)</td><td>Sellos, contadores, insignias</td></tr>
    <tr><td>swipe</td><td>28 % del ancho o 900 px/s · rotación ≤ 10°</td><td>Cupido y «Para ti»</td></tr>
    <tr><td>flechazo</td><td>≈ 640 ms: flecha 0–460, corazón 180–600, sello 260–500, salida 320</td><td>Voto positivo</td></tr>
    <tr><td>reducido</td><td>solo opacidad</td><td>prefers-reduced-motion</td></tr></table></section>
  <section><h3>Ventajas e inconvenientes</h3><div class="proscons"><div><h4>A favor</h4><ul>${d.pros.map((x) => `<li>${x}</li>`).join('')}</ul></div><div><h4>En contra</h4><ul>${d.cons.map((x) => `<li>${x}</li>`).join('')}</ul></div></div></section>`;
  return el;
}

function tabbarDemo() {
  return `<nav class="tabbar static"><button class="tab on"><span class="tab-i">${flechazo(22, { heart: 'currentColor', arrow: 'currentColor', spark: 'currentColor' })}</span><span class="tab-l">Cupido</span></button><button class="tab"><span class="tab-i">${icon('users')}</span><span class="tab-l">Para ti</span></button><button class="tab"><span class="tab-i">${icon('chat')}</span><span class="tab-l">Mensajes</span></button><button class="tab"><span class="tab-i">${icon('user')}</span><span class="tab-l">Tú</span></button></nav>`;
}

// ------------------------------------------------------------------ Escala de los teléfonos
function fitPhones() {
  const stage = $('#stage');
  const n = app.view === 'three' ? 3 : app.view === 'compare' ? 2 : 1;
  const availH = stage.clientHeight - 56;
  const extraW = app.view === 'compare' ? 300 : 0;
  const availW = (stage.clientWidth - extraW - 48 * n) / n;
  const s = Math.min(1, availH / 844, availW / 390);
  document.querySelectorAll('.slot-p').forEach((p) => {
    p.style.width = 390 * s + 'px';
    p.style.height = 844 * s + 'px';
    p.firstElementChild.style.transform = `scale(${s})`;
  });
}

// ------------------------------------------------------------------ Arranque
function setDir(id) {
  app.dir = id;
  if (app.view === 'three' && id !== 'current') app.view = 'proto';
  syncHash();
  renderTop();
  renderNotes();
  renderStage();
}

function init() {
  $('#brand').innerHTML = `${wordmark(26)}<span>Propuesta de rediseño</span>`;
  $('#dirs').addEventListener('click', (e) => { const b = e.target.closest('[data-dir]'); if (b) setDir(b.dataset.dir); });
  $('#views').addEventListener('click', (e) => {
    const b = e.target.closest('[data-view]');
    if (!b) return;
    app.view = b.dataset.view;
    syncHash(); renderTop(); renderStage();
  });
  $('#flows').addEventListener('click', (e) => {
    const b = e.target.closest('[data-screen]');
    if (!b) return;
    app.screen = b.dataset.screen;
    if (app.view === 'system' || app.view === 'doc') app.view = 'proto';
    for (const [, v] of phones) { v.st.history.push(v.st.screen); v.st.screen = app.screen; if (app.screen === 'match') v.st.revealStep = 0; }
    syncHash(); renderTop(); renderSide(); renderNotes(); renderStage();
  });
  $('#bgs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-bg]');
    if (!b) return;
    app.bg = b.dataset.bg;
    syncHash(); renderGrounds();
    for (const [, v] of phones) if (v.dir === 'b') applyTokens(v.el, 'b');
    if (app.view === 'system') renderStage();
  });
  $('#rec').addEventListener('click', () => { app.view = 'proto'; setDir(RECOMMENDED); });
  $('#toggle-notes').addEventListener('click', () => document.body.classList.toggle('notes-open'));
  addEventListener('resize', fitPhones);
  addEventListener('hashchange', () => {
    const q = new URLSearchParams(location.hash.slice(1));
    const next = { dir: q.get('dir') ?? app.dir, screen: q.get('s') ?? app.screen, view: q.get('v') ?? app.view, bg: q.get('bg') ?? app.bg };
    if (next.dir === app.dir && next.screen === app.screen && next.view === app.view && next.bg === app.bg) return;
    Object.assign(app, next);
    renderTop(); renderSide(); renderNotes(); renderStage();
  });
  addEventListener('keydown', (e) => {
    if (e.target.matches('textarea,input')) return;
    const entry = primaryEntry();
    if (!entry || app.view === 'doc') return;
    if (entry.st.screen === 'cupido' && e.key === 'ArrowRight') vote(entry, 'fit');
    if (entry.st.screen === 'cupido' && e.key === 'ArrowLeft') vote(entry, 'no');
    if (entry.st.screen === 'parati' && e.key === 'ArrowRight') decide(entry, 'like');
    if (entry.st.screen === 'parati' && e.key === 'ArrowLeft') decide(entry, 'pass');
    if (['1', '2', '3', '4'].includes(e.key) && !e.metaKey && !e.ctrlKey) setDir(directionOrder[Number(e.key) - 1]);
  });
  renderTop(); renderSide(); renderNotes(); renderStage();
}

init();
