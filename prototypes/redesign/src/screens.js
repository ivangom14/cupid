// Pantallas del prototipo. Cada función devuelve HTML a partir del estado del teléfono y de la
// dirección artística (d = 'a' | 'b' | 'c'). Las acciones se declaran con data-act.
import { common, cupidProfile, forYou, icebreakers, me, notifications, pairs, people } from './data.js';
import { flechazo, icon, interestIcon, wordmark } from './icons.js';

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

export function photo(id, i = 0, cls = '', extra = '') {
  const p = people[id].photos[i % people[id].photos.length];
  return `<div class="ph ${cls}" ${extra}><img src="${p.src}" alt="" draggable="false" style="object-position:${p.x * 100}% ${Math.max(0, p.y * 100 - 8)}%"></div>`;
}
const mono = (name, cls = '') => `<span class="mono ${cls}" aria-hidden="true">${name[0]}</span>`;
const chip = (t, cls = '') => `<span class="chip ${cls}">${icon(interestIcon(t), 15)}${esc(t)}</span>`;
const bell = (st) => `<button class="hbtn" data-act="go:notis" aria-label="Notificaciones">${icon('bell')}${st.unread ? `<span class="dot">${st.unread}</span>` : ''}</button>`;
const back = (to = 'back') => `<button class="hbtn" data-act="${to}" aria-label="Atrás">${icon('back')}</button>`;

function header(title, { left = '', right = '', sub = '', cls = '' } = {}) {
  return `<header class="hdr ${cls}">${left}<div class="hdr-t"><h1>${title}</h1>${sub ? `<p>${sub}</p>` : ''}</div><div class="hdr-r">${right}</div></header>`;
}

export function tabbar(active, st) {
  const tabs = [
    ['cupido', 'Cupido', 'spark'],
    ['parati', 'Para ti', 'users'],
    ['mensajes', 'Mensajes', 'chat'],
    ['tu', 'Tú', 'user'],
  ];
  const item = ([id, label, ic]) =>
    `<button class="tab ${active === id ? 'on' : ''}" data-act="tab:${id}" aria-label="${label}" ${active === id ? 'aria-current="page"' : ''}>
      <span class="tab-i">${id === 'cupido' ? flechazo(22, { heart: 'currentColor', arrow: 'currentColor', spark: 'currentColor' }) : icon(ic)}${id === 'mensajes' && st.chatUnread ? '<i class="tab-dot"></i>' : ''}</span><span class="tab-l">${label}</span></button>`;
  return `<nav class="tabbar" aria-label="Navegación principal">${tabs.map(item).join('')}</nav>`;
}

// ------------------------------------------------------------------ Acceso
function inicio(st, d) {
  const collage =
    d === 'a'
      ? `<div class="hero-a">${photo('lucia', 0, 'arch arch-1')}${photo('hugo', 0, 'arch arch-2')}<svg class="hero-a-line" viewBox="0 0 200 60"><path d="M20 40 C 70 0, 130 0, 180 40" fill="none" stroke="var(--fit)" stroke-width="2" stroke-dasharray="3 6" stroke-linecap="round"/></svg><span class="hero-a-mark">${flechazo(40, { heart: 'var(--fit)', arrow: 'var(--ink)' })}</span></div>`
      : d === 'c'
        ? `<div class="hero-c"><div class="orbit"></div>${photo('irene', 0, 'orb orb-1')}${photo('diego', 0, 'orb orb-2')}${photo('nuria', 0, 'orb orb-3')}<span class="hero-c-mark">${flechazo(46, { heart: 'var(--primary)', arrow: 'var(--ink)', spark: 'var(--aqua)' })}</span></div>`
        : `<div class="hero-b">${photo('irene', 0, 'stk stk-1')}${photo('hugo', 0, 'stk stk-2')}${photo('lucia', 0, 'stk stk-3')}<span class="sticker s-fit">¡Flechazo!</span><span class="sticker s-lilac">9 Cupidos</span></div>`;
  return `<div class="scr scr-inicio">
    <div class="body noscroll">${collage}
      <div class="inicio-copy">${wordmark(d === 'c' ? 34 : 40)}
        <h2 class="display">${d === 'a' ? 'Deja que <em>tus amigos</em> te presenten a alguien' : d === 'c' ? 'Conexiones que la comunidad ve venir' : 'El amor es cosa de todos'}</h2>
        <p class="lead">${d === 'b' ? 'Tus amigos y la comunidad proponen parejas. Tú decides siempre.' : 'La comunidad propone, tú decides. Sin algoritmos opacos ni prisas.'}</p>
      </div>
    </div>
    <footer class="foot"><button class="btn primary block" data-act="go:modo">Empezar</button>
      <button class="btn ghost block" data-act="go:modo">Ya tengo cuenta</button>
      <p class="fine">Solo para mayores de 18 años · <u>Condiciones y privacidad</u> · <u data-act="go:modo">Probar la demo</u></p></footer>
  </div>`;
}

function modo(st, d) {
  const opts = [
    ['cupido', 'Ser Cupido', 'Ayuda a tus amigos y a la comunidad a encontrar pareja. Ideal si ya tienes pareja.', 'spark'],
    ['pareja', 'Encontrar pareja', 'Deja que la comunidad te proponga a personas que encajan contigo.', 'users'],
    ['ambas', 'Las dos cosas', 'Haz de Cupido mientras te buscan a alguien.', 'link'],
  ];
  return `<div class="scr">
    ${header('', { left: back(), cls: 'bare' })}
    <div class="body pad"><p class="over">Paso 1 de 3</p><h2 class="h1">¿Cómo quieres usar cupii?</h2><p class="muted">Puedes cambiarlo cuando quieras.</p>
    <div class="choices" role="radiogroup">${opts
      .map(
        ([id, t, s, ic]) => `<button class="choice ${st.mode === id ? 'on' : ''}" role="radio" aria-checked="${st.mode === id}" data-act="mode:${id}">
        <span class="choice-ic">${id === 'cupido' ? flechazo(30, { heart: 'var(--fit)', arrow: 'var(--ink)' }) : icon(ic, 26)}</span>
        <span class="choice-t"><b>${t}</b><span>${s}</span></span><span class="radio"></span></button>`,
      )
      .join('')}</div></div>
    <footer class="foot"><button class="btn primary block" data-act="go:cupido">Continuar</button></footer>
  </div>`;
}

// ------------------------------------------------------------------ Cupido
function pairCard(idx, d, { inert = false } = {}) {
  const [a, b] = pairs[idx % pairs.length];
  const pa = people[a];
  const pb = people[b];
  const sparks = common(a, b).slice(0, 3);
  const person = (id, p, side) =>
    `<button class="pc-person pc-${side}" data-act="sheet:${id}" aria-label="Ver perfil de ${p.name}" ${inert ? 'tabindex="-1"' : ''}>${d === 'b' ? '<i class="tape" aria-hidden="true"></i>' : ''}${photo(id, 0, 'pc-ph')}<span class="pc-name"><b>${p.name}, ${p.age}</b><span>${p.city}</span></span>${d === 'b' ? `<span class="pc-more">${icon('eye', 14)}Ver perfil</span>` : ''}</button>`;
  const connector = `<span class="pc-conn" aria-hidden="true">${flechazo(30, { heart: 'var(--fit)', arrow: 'var(--ink)' })}</span>`;
  return `<div class="pair ${inert ? 'under' : 'top'}" ${inert ? 'aria-hidden="true"' : 'data-swipe="pair"'}>
    <div class="pc-photos">${person(a, pa, 'l')}${person(b, pb, 'r')}${connector}</div>
    <div class="pc-sparks"><span class="over">${d === 'a' ? 'Tienen en común' : 'Chispas en común'}</span><div class="chips">${sparks.map((s) => chip(s, 'spark')).join('')}</div></div>
    <span class="stamp stamp-fit">¡Flechazo!</span><span class="stamp stamp-no">No encajan</span>
  </div>`;
}

function cupido(st, d) {
  const seg = Array.from({ length: pairs.length }, (_, i) => `<i class="${i < st.cupidIdx ? 'done' : i === st.cupidIdx ? 'now' : ''}"></i>`).join('');
  const done = st.cupidIdx >= pairs.length;
  return `<div class="scr scr-cupido">
    ${header('Cupido', { right: `<span class="pill-count" data-bump="fits">${flechazo(16, { heart: 'var(--fit)', arrow: 'var(--ink)' })}<b>${st.fits}</b></span>${bell(st)}`, sub: done ? 'Ronda completada' : `Ronda de hoy · ${Math.min(st.cupidIdx + 1, pairs.length)} de ${pairs.length}` })}
    <div class="round" aria-hidden="true">${seg}</div>
    <div class="body deck-wrap">
      ${done ? `<div class="deck-done">${flechazo(64, { heart: 'var(--fit)', arrow: 'var(--ink)' })}<h3 class="h2">¡Ronda completada!</h3><button class="btn primary" data-act="go:resumen">Ver resumen</button></div>` : `<div class="deck">${st.cupidIdx + 1 < pairs.length ? pairCard(st.cupidIdx + 1, d, { inert: true }) : ''}${pairCard(st.cupidIdx, d)}</div>`}
    </div>
    <footer class="foot verdicts ${done ? 'hide' : ''}">
      <button class="verdict no" data-act="vote:no" aria-label="No encajan"><span class="v-ic">${icon('x', 26)}</span><span>No encajan</span></button>
      <button class="verdict fit" data-act="vote:fit" aria-label="¡Flechazo!"><span class="v-ic">${flechazo(34, { heart: 'var(--onFitHeart)', arrow: 'var(--ink)', spark: 'var(--accent)' })}</span><span>¡Flechazo!</span></button>
    </footer>
    ${tabbar('cupido', st)}
  </div>`;
}

function resumen(st, d) {
  return `<div class="scr scr-moment">
    <div class="body pad center moment-body">
      <div class="seal pop">${flechazo(72, { heart: 'var(--fit)', arrow: 'var(--onNight)', spark: 'var(--accent)' })}</div>
      <p class="over on-night">Ronda completada</p>
      <h2 class="display on-night">Buen ojo, ${me.name}</h2>
      <p class="lead on-night-2">Has valorado ${pairs.length} parejas. Tu nivel sube cuando tus Flechazos terminan en conexión, no por votar más.</p>
      <div class="trio"><div><b>${st.fits}</b><span>Flechazos hoy</span></div><div><b>${cupidProfile.connections}</b><span>Conexiones con tu ayuda</span></div><div><b>${cupidProfile.rounds}</b><span>Rondas</span></div></div>
      <div class="lvl-card"><div class="lvl-top"><span>Nivel ${cupidProfile.level} · <b>${cupidProfile.levelName}</b></span><span class="muted-n">Siguiente: ${cupidProfile.next}</span></div><div class="bar"><i style="--w:${cupidProfile.progress * 100}%"></i></div></div>
      <div class="badge-new"><span class="sticker s-accent big">${icon('eye', 18)} Buen ojo</span><span class="on-night-2">Insignia desbloqueada</span></div>
    </div>
    <footer class="foot"><button class="btn primary block" data-act="go:invitar">${icon('users', 20)} Invitar a mis amigos</button><button class="btn ghost block on-night" data-act="restart">Volver mañana</button></footer>
  </div>`;
}

function invitar(st, d) {
  return `<div class="scr">
    ${header('Invitar amigos', { left: back() })}
    <div class="body pad">
      <div class="share-card"><div class="share-top">${wordmark(26, 'var(--onNight)')}<span class="sticker s-accent">Invitación</span></div>
        <p class="share-q">«${me.name} quiere que seas su Cupido»</p>
        <div class="share-faces">${photo('marcos', 0, 'sf')}<span class="sf-plus">${flechazo(28, { heart: 'var(--fit)', arrow: 'var(--onNight)' })}</span><span class="sf-you">${icon('user', 26)}</span></div>
        <p class="share-s">Propón parejas a tus amigos. Aunque tengas pareja.</p></div>
      <div class="channels">
        <button class="channel" data-act="toast:Enlace copiado (demo)">${icon('copy')}<span>Copiar enlace</span></button>
        <button class="channel" data-act="toast:Abriríamos WhatsApp (demo)">${icon('whatsapp')}<span>WhatsApp</span></button>
        <button class="channel" data-act="toast:Hoja para compartir del sistema (demo)">${icon('share')}<span>Más</span></button>
      </div>
      <h3 class="sec">Tu equipo de Cupidos <span class="count">${cupidProfile.team.length}</span></h3>
      <div class="team">${cupidProfile.team.map((n) => `<div class="team-row">${mono(n)}<span><b>${n}</b><small>Se unió con tu enlace</small></span><span class="tag">Cupido</span></div>`).join('')}
        <div class="team-row pending">${mono('?', 'ghost')}<span><b>2 invitaciones pendientes</b><small>Caducan en 7 días</small></span></div></div>
      <div class="note">${icon('lock', 18)}<span>Tus amistades nunca ven tus preferencias privadas ni a quién te proponen.</span></div>
      <div class="soon"><span class="tag">Próximamente</span><b>Rondas en grupo</b><span>Valorad parejas juntos en una quedada y comparad vuestros Flechazos al final.</span></div>
    </div>
  </div>`;
}

// ------------------------------------------------------------------ Encontrar pareja
function personCard(idx, d, { inert = false } = {}) {
  const r = forYou[idx];
  const p = people[r.id];
  const bars = p.photos.map((_, i) => `<i class="${i === 0 ? 'on' : ''}"></i>`).join('');
  return `<div class="person ${inert ? 'under' : 'top'}" ${inert ? 'aria-hidden="true"' : 'data-swipe="person"'} data-photo="0" data-id="${r.id}">
    <div class="pp">${photo(r.id, 0, 'pp-ph')}<div class="bars">${bars}</div>
      <button class="tapzone l" data-act="photo:-1" aria-label="Foto anterior" ${inert ? 'tabindex="-1"' : ''}></button><button class="tapzone r" data-act="photo:1" aria-label="Foto siguiente" ${inert ? 'tabindex="-1"' : ''}></button>
      <span class="comm-stamp">${r.signed.slice(0, 2).map((n) => mono(n)).join('')}${mono('+', 'ghost')}<b>${r.cupids} Cupidos</b> dijeron ¡Flechazo!</span>
      <div class="pp-name"><b>${p.name}, ${p.age}</b><span>${icon('pin', 15)} ${p.city} · ${p.job}</span></div></div>
    <div class="pp-why"><div class="chips">${common('marcos', r.id).slice(0, 3).map((s) => chip(s, 'spark')).join('')}</div>
      <button class="link" data-act="go:porque" ${inert ? 'tabindex="-1"' : ''}>Por qué podríais encajar ${icon('chev', 16)}</button></div>
    <span class="stamp stamp-fit">Me interesa</span><span class="stamp stamp-no">Descartar</span>
  </div>`;
}

function parati(st, d) {
  const left = forYou.length - st.paraIdx;
  const body =
    st.paraIdx >= forYou.length
      ? `<div class="empty">${emptyArt()}<h3 class="h2">Has visto todas por hoy</h3><p class="muted">Cuando la comunidad respalde a alguien más para ti, aparecerá aquí. Cuantos más amigos tengas como Cupidos, mejor.</p><button class="btn secondary" data-act="go:invitar">${icon('users', 20)} Invitar amigos</button></div>`
      : `<div class="deck">${st.paraIdx + 1 < forYou.length ? personCard(st.paraIdx + 1, d, { inert: true }) : ''}${personCard(st.paraIdx, d)}</div>`;
  return `<div class="scr scr-parati">
    ${header('Para ti', { sub: left > 0 ? `${left} ${left === 1 ? 'nueva' : 'nuevas'} de la comunidad` : 'Al día', right: `<button class="hbtn" data-act="toast:Revisadas: ${st.decided.length} (demo)" aria-label="Revisadas">${icon('undo')}</button>${bell(st)}` })}
    <div class="body deck-wrap">${body}</div>
    ${st.pendingMatch ? `<button class="demo-sim" data-act="go:match">${icon('spark', 16)} Demo: simular que ${people[st.pendingMatch].name} también dice «Me interesa»</button>` : ''}
    <footer class="foot duo ${st.paraIdx >= forYou.length ? 'hide' : ''}"><button class="btn secondary" data-act="decide:pass">${icon('x', 20)} Descartar</button><button class="btn primary" data-act="decide:like">${icon('check', 20)} Me interesa</button></footer>
    ${tabbar('parati', st)}
  </div>`;
}

function porque(st, d) {
  const id = forYou[Math.min(st.paraIdx, forYou.length - 1)]?.id ?? 'nuria';
  const r = forYou.find((x) => x.id === id) ?? forYou[0];
  const p = people[id];
  const c = common('marcos', id);
  return `<div class="scr">
    ${header('Por qué podríais encajar', { left: back() })}
    <div class="body pad">
      <div class="duo-portrait">${photo('marcos', 0, 'dp dp-l')}<span class="dp-mark">${flechazo(34, { heart: 'var(--fit)', arrow: 'var(--ink)' })}</span>${photo(id, 0, 'dp dp-r')}</div>
      <p class="center muted">Tú y ${p.name}</p>
      <h3 class="sec">Lo que compartís</h3><div class="chips wrap">${c.map((s) => chip(s, 'spark')).join('')}</div>
      <h3 class="sec">Vuestras respuestas</h3>
      <div class="prompt-pair"><div class="pq"><small>${esc(me.prompts[0][0])}</small><p>${esc(me.prompts[0][1])}</p><span class="who">${mono('A')}Tú</span></div>
      <div class="pq them"><small>${esc(p.prompts[0][0])}</small><p>${esc(p.prompts[0][1])}</p><span class="who">${mono(p.name)}${p.name}</span></div></div>
      <h3 class="sec">La comunidad</h3>
      <div class="comm-block"><div class="monos">${r.signed.map((n) => mono(n)).join('')}${mono('+', 'ghost')}</div><p><b>${r.cupids} Cupidos</b> dijeron «¡Flechazo!» al veros juntos.${r.signed.length ? ` ${r.signed.join(' y ')} ${r.signed.length > 1 ? 'han firmado el suyo' : 'ha firmado el suyo'}.` : ''}</p></div>
      <p class="fine">Sin porcentajes: la comunidad opina, no calcula. Solo tú decides.</p>
    </div>
    <footer class="foot duo"><button class="btn secondary" data-act="back">Volver</button><button class="btn primary" data-act="decide:like">${icon('check', 20)} Me interesa</button></footer>
  </div>`;
}

function match(st, d) {
  const id = st.matchWith ?? 'nuria';
  const p = people[id];
  const r = forYou.find((x) => x.id === id) ?? forYou[0];
  const step = st.revealStep ?? 0;
  if (step === 0)
    return `<div class="scr scr-moment"><button class="body center reveal-tease" data-act="reveal">
      <span class="tease-ring">${flechazo(84, { heart: 'var(--fit)', arrow: 'var(--onNight)', spark: 'var(--accent)' })}</span>
      <p class="over on-night">Novedad en «Para ti»</p><h2 class="display on-night">Tenemos algo para ti</h2><p class="lead on-night-2">Toca para descubrirlo</p></button></div>`;
  return `<div class="scr scr-moment">
    <div class="body pad center moment-body">
      <div class="duo-portrait big revealing">${photo('marcos', 0, 'dp dp-l')}<span class="dp-mark">${flechazo(44, { heart: 'var(--fit)', arrow: 'var(--onNight)', spark: 'var(--accent)' })}</span>${photo(id, 0, 'dp dp-r')}</div>
      <h2 class="display on-night rise" style="--d:.5s">¡Habéis conectado!</h2>
      <p class="lead on-night-2 rise" style="--d:.65s">${p.name} y tú os habéis dicho «Me interesa».</p>
      <div class="origin rise" style="--d:1.1s"><p class="over on-night">Os unió la comunidad</p>
        <div class="origin-row"><div class="monos">${r.signed.map((n) => mono(n)).join('')}${mono('+', 'ghost')}</div><span><b>${r.cupids} Cupidos</b> dijeron «¡Flechazo!» al veros juntos${r.signed.length ? `. Firmado por ${r.signed.join(' y ')}` : ''}.</span></div></div>
    </div>
    <footer class="foot rise" style="--d:1.3s"><button class="btn primary block" data-act="go:conexion">Ver conexión</button><button class="btn ghost block on-night" data-act="tab:parati">Seguir descubriendo</button></footer>
  </div>`;
}

function conexion(st, d) {
  const id = st.matchWith ?? 'nuria';
  const p = people[id];
  return `<div class="scr scr-conexion">
    <div class="body">
      <div class="cx-cover">${photo(id, 1, 'cx-ph')}<div class="cx-top">${back()}<button class="hbtn" data-act="toast:Bloquear · Denunciar · Finalizar conexión" aria-label="Más opciones">${icon('dots')}</button></div>
        <div class="pp-name"><span class="sticker s-fit">Conectasteis hoy</span><b>${p.name}, ${p.age}</b><span>${p.city} · ${p.job}</span></div></div>
      <div class="pad">
        <h3 class="sec">Para romper el hielo</h3>
        <div class="ice">${icebreakers(id).map((t, i) => `<button class="ice-card" data-act="ice:${i}">${icon(i === 0 ? 'mountain' : i === 1 ? 'coffee' : 'dice', 20)}<span>${esc(t)}</span>${icon('chev', 16)}</button>`).join('')}</div>
        <h3 class="sec">${esc(p.prompts[0][0])}</h3><p class="quote">${esc(p.prompts[0][1])}</p>
        <div class="feedback"><span>¿Te pareció una buena recomendación?</span><div><button class="chip sel" data-act="toast:Gracias. Es privado.">Sí, tenía sentido</button><button class="chip" data-act="toast:Gracias. Es privado.">No mucho</button></div></div>
      </div>
    </div>
    <footer class="foot"><button class="btn primary block" data-act="go:chat">${icon('chat', 20)} Enviar mensaje</button></footer>
  </div>`;
}

function mensajes(st, d) {
  const hasNuria = st.matchWith != null;
  const last = st.chat[st.chat.length - 1];
  return `<div class="scr">
    ${header('Mensajes', { right: bell(st) })}
    <div class="body">
      <h3 class="sec pad-x">Nuevas conexiones</h3>
      <div class="rail">${hasNuria ? '' : `<button class="rail-i" data-act="go:conexion">${photo('nuria', 0, 'rail-ph ring')}<span>Nuria</span></button>`}<button class="rail-i" data-act="toast:Conexión de ejemplo">${photo('sara', 0, 'rail-ph ring')}<span>Sara</span></button><div class="rail-i ghost">${mono('+', 'ghost big')}<span>Tu próxima</span></div></div>
      <h3 class="sec pad-x">Conversaciones</h3>
      <div class="convs">
        ${hasNuria ? `<button class="conv" data-act="go:chat">${photo('nuria', 0, 'conv-ph')}<span class="conv-t"><b>Nuria, 29</b><span>${last ? (last.me ? 'Tú: ' : '') + esc(last.text) : 'Os conectó la comunidad · Empieza tú'}</span></span><span class="conv-m"><small>ahora</small>${last && !last.me ? '<i class="ubadge">1</i>' : ''}</span></button>` : ''}
        <button class="conv" data-act="toast:Conversación de ejemplo">${photo('irene', 0, 'conv-ph')}<span class="conv-t"><b>Irene, 28</b><span>¿Al final fuiste al concierto del sábado?</span></span><span class="conv-m"><small>ayer</small></span></button>
      </div>
    </div>
    ${tabbar('mensajes', st)}
  </div>`;
}

function chat(st, d) {
  const id = st.matchWith ?? 'nuria';
  const p = people[id];
  const c = common('marcos', id);
  const msgs = st.chat
    .map((m, i) => `<div class="msg ${m.me ? 'me' : 'them'} ${i === st.chat.length - 1 && st.justSent ? 'pop' : ''}"><p>${esc(m.text)}</p><small>${m.time}${m.me && i === st.chat.length - 1 ? ` · ${m.status}` : ''}</small></div>`)
    .join('');
  return `<div class="scr scr-chat">
    <header class="hdr chat-hdr">${back()}<button class="chat-who" data-act="go:conexion">${photo(id, 0, 'chat-ph')}<span><b>${p.name}</b><small>Conexión de la comunidad</small></span></button><button class="hbtn" data-act="toast:Denunciar · Bloquear" aria-label="Más opciones">${icon('dots')}</button></header>
    <div class="body chat-body" data-autoscroll>
      <div class="origin-banner">${flechazo(20, { heart: 'var(--fit)', arrow: 'var(--ink)' })}<span>Os conectó la comunidad · ${c.slice(0, 2).join(' y ')}</span></div>
      <p class="day">Hoy</p>${msgs}
    </div>
    ${st.chat.length === 0 ? `<div class="suggest">${icebreakers(id).map((t, i) => `<button class="chip" data-act="ice:${i}">${esc(t)}</button>`).join('')}</div>` : ''}
    <footer class="composer"><label class="sr" for="cmp-${st.uid}">Mensaje</label><textarea id="cmp-${st.uid}" rows="1" placeholder="Escribe un mensaje…" data-input="draft">${esc(st.draft)}</textarea><button class="send" data-act="send" aria-label="Enviar" ${st.draft.trim() ? '' : 'aria-disabled="true"'}>${icon('send', 20)}</button></footer>
  </div>`;
}

// ------------------------------------------------------------------ Tú
function tu(st, d) {
  const cp = cupidProfile;
  return `<div class="scr scr-tu">
    <div class="body">
      <div class="tu-cover">${photo('marcos', 0, 'tu-ph')}<div class="cx-top"><span></span><span class="row">${bell(st)}<button class="hbtn" data-act="toast:Ajustes (demo)" aria-label="Ajustes">${icon('settings')}</button></span></div>
        <div class="pp-name"><b>${me.name}, ${me.age}</b><span>${me.city} · ${me.job}</span></div></div>
      <div class="pad">
        <div class="duo-btns"><button class="btn secondary" data-act="toast:Vista previa de tu perfil (demo)">${icon('eye', 20)} Cómo me ven</button><button class="btn secondary" data-act="toast:Editor de perfil (demo)">${icon('edit', 20)} Editar</button></div>
        <div class="cupid-card">
          <div class="cc-top"><div class="ring" style="--p:${cp.progress}"><span>${cp.level}</span></div><div><p class="over">Tu Cupido · Nivel ${cp.level} de 6</p><b class="cc-lvl">${cp.levelName}</b><p class="muted-s">Te acercas a «${cp.next}»: tus Flechazos están acertando.</p></div></div>
          <div class="badges">${cp.badges.map((b, i) => `<span class="sticker ${['s-accent', 's-lilac', 's-fit'][i]}">${icon(b.icon, 16)} ${b.name}</span>`).join('')}</div>
          <div class="cc-stats"><div><b>${cp.connections}</b><span>conexiones con tu ayuda</span></div><div><b>${cp.team.length}</b><span>amigos en tu equipo</span></div></div>
          <div class="cc-links"><button class="link" data-act="toast:Clasificación voluntaria con alias «${cp.alias}» (demo)">${icon('trophy', 18)} Clasificación</button><button class="link" data-act="go:invitar">${icon('users', 18)} Invitar amigos</button></div>
        </div>
        <div class="suggestion">${icon('spark', 20)}<span><b>Te faltan 3 detalles</b><small>Una descripción, una pregunta y otra foto.</small></span><button class="link" data-act="toast:Asistente de perfil (demo)">Completar</button></div>
        <div class="settings">
          ${[['sliders', 'Preferencias', 'Privado'], ['bell', 'Notificaciones', ''], ['shield', 'Centro de seguridad', ''], ['lock', 'Cuenta y privacidad', '']].map(([ic, t, tag]) => `<button class="set-row" data-act="${t === 'Notificaciones' ? 'go:notis' : 'toast:' + t + ' (demo)'}">${icon(ic)}<span>${t}</span>${tag ? `<span class="tag">${icon('lock', 13)} ${tag}</span>` : ''}${icon('chev', 18)}</button>`).join('')}
        </div>
      </div>
    </div>
    ${tabbar('tu', st)}
  </div>`;
}

function notis(st, d) {
  const groups = [...new Set(notifications.map((n) => n.group))];
  return `<div class="scr">
    ${header('Notificaciones', { left: back(), right: `<button class="link sm" data-act="readall">Marcar leídas</button>` })}
    <div class="body">${groups
      .map(
        (g) => `<h3 class="sec pad-x">${g}</h3><div class="ntf-list">${notifications
          .filter((n) => n.group === g)
          .map((n) => `<button class="ntf ${n.unread && !st.readAll ? 'unread' : ''}" data-act="go:${n.go}"><span class="ntf-ic t-${n.icon}">${n.icon === 'spark' ? flechazo(22, { heart: 'currentColor', arrow: 'var(--ink)' }) : icon(n.icon, 20)}</span><span class="ntf-t"><b>${n.title}</b><span>${n.body}</span></span><small>${n.time}</small></button>`)
          .join('')}</div>`,
      )
      .join('')}
      <p class="fine pad-x">Nunca mostramos el texto de tus mensajes ni quién te ha descartado.</p></div>
  </div>`;
}

function emptyArt() {
  return `<div class="empty-art">${photo('lucia', 0, 'ea ea-1')}${photo('diego', 0, 'ea ea-2')}<span class="ea-mark">${icon('spark', 26)}</span></div>`;
}

function estados(st, d) {
  return `<div class="scr">
    ${header('Estados', { left: back(), sub: 'Carga · vacío · error · confirmación' })}
    <div class="body pad">
      <h3 class="sec">Cargando parejas</h3>
      <div class="skel-card"><div class="sk sk-ph"></div><div class="sk sk-ph"></div><div class="sk sk-line"></div><div class="sk sk-line short"></div></div>
      <h3 class="sec">Sin parejas por ahora</h3>
      <div class="state-box">${emptyArt()}<b>No hay parejas que valorar</b><p class="muted-s">Vuelve más tarde o invita a amigos: cuanta más comunidad, más propuestas.</p><button class="btn secondary sm" data-act="go:invitar">Invitar amigos</button></div>
      <h3 class="sec">Error de conexión</h3>
      <div class="state-box err"><span class="err-ic">${icon('wifi', 26)}</span><b>No hemos podido cargar esto</b><p class="muted-s">Revisa tu conexión. Tu voto anterior está guardado.</p><button class="btn secondary sm" data-act="toast:Reintentando… (demo)">${icon('refresh', 18)} Reintentar</button></div>
      <h3 class="sec">Confirmación</h3>
      <div class="state-box"><b>¿Finalizar la conexión con Irene?</b><p class="muted-s">Dejaréis de veros y el chat se cerrará para los dos. No se avisa del motivo.</p><div class="duo-btns"><button class="btn secondary sm" data-act="toast:Cancelado">Cancelar</button><button class="btn danger sm" data-act="toast:Conexión finalizada (demo)">Finalizar</button></div></div>
      <button class="btn ghost block" data-act="toast:Cambios guardados">Probar un aviso breve</button>
    </div>
  </div>`;
}

/**
 * Ficha de una persona. Desde Cupido se abre en el contexto de la pareja: pestañas para comparar a
 * las dos, lo que comparten resaltado y el veredicto (binario, sin deshacer) al pie.
 */
export function profileSheet(st) {
  const id = st.sheet;
  const p = people[id];
  const pair = st.screen === 'cupido' && st.cupidIdx < pairs.length ? pairs[st.cupidIdx] : null;
  const other = pair ? pair.find((x) => x !== id) : null;
  const o = other ? people[other] : null;
  const shared = other ? common(id, other) : [];
  const own = p.interests.filter((x) => !shared.includes(x));
  const [q1, q2] = p.prompts;
  const prompt = ([q, a], v) => `<div class="pf-prompt ${v}"><small>${esc(q)}</small><p>${esc(a)}</p></div>`;
  const tabs = pair
    ? `<div class="pf-tabs" role="tablist">${pair.map((x) => `<button role="tab" aria-selected="${x === id}" class="${x === id ? 'on' : ''}" data-act="sheet:${x}">${photo(x, 0, 'pf-tab-ph')}<span>${people[x].name}</span></button>`).join('')}</div>`
    : '';
  return `<div class="sheet pf ${st.sheetSwitch ? 'noanim' : ''}" role="dialog" aria-label="Perfil de ${p.name}">
    <div class="sheet-bar"><span class="grab"></span>${tabs}<button class="hbtn" data-act="closesheet" aria-label="Cerrar">${icon('x')}</button></div>
    <div class="sheet-body pf-body">
      <div class="pf-hero">${photo(id, 0, 'pf-ph')}<div class="pf-id"><h3 class="pf-name">${p.name}<span>${p.age}</span></h3>
        <div class="pf-facts"><span>${icon('pin', 15)}${p.city}</span><span>${icon('work', 15)}${p.job}</span></div></div></div>
      <div class="pf-tag"><span class="pf-q" aria-hidden="true">“</span><p>${esc(p.tagline)}</p></div>
      ${o ? `<section class="pf-shared"><div class="pf-duo">${photo(id, 0, 'pf-duo-ph')}<span class="pf-duo-m">${flechazo(24, { heart: 'var(--fit)', arrow: 'var(--ink)' })}</span>${photo(other, 0, 'pf-duo-ph')}</div>
        <b class="pf-sh-t">${shared.length ? `${shared.length} ${shared.length === 1 ? 'chispa' : 'chispas'} con ${o.name}` : `Nada en común con ${o.name} (aún)`}</b>
        <div class="chips wrap">${shared.map((x) => chip(x, 'spark')).join('')}</div></section>` : ''}
      ${p.photos.length > 1 ? `<figure class="pf-pola l">${photo(id, 1, 'pf-pola-ph')}</figure>` : ''}
      ${q1 ? prompt(q1, 'v1') : ''}
      ${p.photos.length > 2 ? `<figure class="pf-pola r">${photo(id, 2, 'pf-pola-ph')}</figure>` : ''}
      ${q2 ? prompt(q2, 'v2') : ''}
      <section class="pf-likes"><h4>${o ? 'Además le gusta' : 'Le gusta'}</h4><div class="chips wrap">${own.map((x) => chip(x)).join('')}</div></section>
      ${o ? `<button class="pf-next" data-act="sheet:${other}">${photo(other, 0, 'pf-next-ph')}<span>Ver a <b>${o.name}</b></span>${icon('chev', 20)}</button>` : ''}
    </div>
    ${pair ? `<footer class="pf-foot"><p>Valoras a la pareja, no a la persona</p><div class="pf-v">
      <button class="verdict no" data-act="sheetvote:no"><span class="v-ic">${icon('x', 22)}</span><span>No encajan</span></button>
      <button class="verdict fit" data-act="sheetvote:fit"><span class="v-ic">${flechazo(28, { heart: 'var(--onFitHeart)', arrow: 'var(--ink)', spark: 'var(--accent)' })}</span><span>¡Flechazo!</span></button></div></footer>` : ''}
  </div>`;
}

export const render = { inicio, modo, cupido, resumen, invitar, parati, porque, match, conexion, mensajes, chat, tu, notis, estados };
