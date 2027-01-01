// @ts-check
// Panel de moderación de cupii: SPA estática, sin dependencias, rutas por hash.
// CSP estricta: sin scripts ni estilos en línea, y todo texto de la API entra por textContent.

import { ApiError, get, hasToken, login, logout, refresh, post, setAuthLostHandler, setForbiddenHandler, setMfaRequiredHandler } from './api.js';
import { h, mount, notice, releaseBlobs } from './dom.js';
import { label } from './labels.js';
import { field } from './ui.js';
import { accountView } from './views/account.js';
import { appealView, appealsView } from './views/appeals.js';
import { auditView } from './views/audit.js';
import { caseView } from './views/case.js';
import { casesView } from './views/cases.js';
import { overviewView } from './views/overview.js';
import { photosView } from './views/photos.js';
import { statsView } from './views/stats.js';
import { errorNode } from './ui.js';

const app = /** @type {HTMLElement} */ (document.getElementById('app'));

/** @type {import('./ui.js').Ctx | null} */
let ctx = null;
/** @type {HTMLElement | null} */
let contentRoot = null;
/** @type {HTMLElement | null} */
let navRoot = null;
let routeToken = 0;

/** Secciones: ruta, texto, permiso necesario. */
const SECTIONS = [
  ['resumen', 'Resumen', 'case.read'],
  ['casos', 'Casos', 'case.read'],
  ['apelaciones', 'Apelaciones', 'appeal.review'],
  ['fotos', 'Fotos', 'photo.review'],
  ['cuenta', 'Cuenta', 'account.view'],
  ['auditoria', 'Auditoría', 'audit.read'],
  ['estadisticas', 'Estadísticas', 'stats.read'],
];

// ---------------------------------------------------------------- inicio de sesión
/** @param {string} [message] @param {'info'|'warn'|'danger'} [tone] */
function showLogin(message, tone = 'info') {
  ctx = null;
  releaseBlobs();
  const email = h('input', { type: 'email', autocomplete: 'username', required: true, spellcheck: 'false' });
  const password = h('input', { type: 'password', autocomplete: 'current-password', required: true });
  const slot = h('div', { 'aria-live': 'polite' }, message ? notice(message, tone) : null);
  const submit = h('button', { type: 'submit', class: 'btn btn-primary', text: 'Iniciar sesión' });
  const form = h(
    'form',
    { class: 'login', 'aria-labelledby': 'login-title' },
    h('h1', { id: 'login-title', text: 'cupii · administración' }),
    h('p', { class: 'lead', text: 'Acceso restringido a personal autorizado. Cada acción queda auditada.' }),
    slot,
    field('login-email', 'Correo electrónico', email),
    field('login-password', 'Contraseña', password),
    submit
  );
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    submit.disabled = true;
    slot.replaceChildren();
    try {
      await login(email.value.trim(), password.value);
      password.value = '';
      await start();
    } catch (e) {
      slot.replaceChildren(errorNode(/** @type {any} */ ({ relogin() {}, reload() {} }), e instanceof ApiError ? e : new ApiError(0, null, 'error')));
    } finally {
      submit.disabled = false;
    }
  });
  mount(app, h('main', { id: 'contenido', class: 'login-wrap' }, form));
  email.focus();
}

/** Pantalla final cuando la cuenta no (o ya no) tiene acceso administrativo. */
/** @param {string} text */
async function showDenied(text) {
  ctx = null;
  releaseBlobs();
  await logout();
  const back = h('button', { type: 'button', class: 'btn btn-primary', text: 'Volver al inicio de sesión', onClick: () => showLogin() });
  mount(app, h('main', { id: 'contenido', class: 'login-wrap' }, h('div', { class: 'login' }, h('h1', { text: 'Sin acceso' }), notice(text, 'danger'), back)));
  back.focus();
}

// ---------------------------------------------------------------- verificación en dos pasos
/** @param {string} [message] */
function showMfa(message) {
  ctx = null;
  releaseBlobs();
  const code = h('input', { type: 'text', inputmode: 'numeric', autocomplete: 'one-time-code', required: true, maxlength: '64', spellcheck: 'false' });
  const recovery = h('input', { type: 'checkbox', id: 'mfa-recovery' });
  const slot = h('div', { 'aria-live': 'polite' }, message ? notice(message, 'warn') : null);
  const submit = h('button', { type: 'submit', class: 'btn btn-primary', text: 'Verificar' });
  recovery.addEventListener('change', () => code.setAttribute('inputmode', recovery.checked ? 'text' : 'numeric'));
  const form = h(
    'form',
    { class: 'login', 'aria-labelledby': 'mfa-title' },
    h('h1', { id: 'mfa-title', text: 'Verificación en dos pasos' }),
    h('p', { class: 'lead', text: 'Escribe el código de 6 dígitos de tu aplicación de autenticación o, si no la tienes, un código de recuperación.' }),
    slot,
    field('mfa-code', 'Código', code),
    h('div', { class: 'field field-inline' }, recovery, h('label', { for: 'mfa-recovery', text: 'Es un código de recuperación' })),
    submit,
    h('button', { type: 'button', class: 'btn btn-quiet', text: 'Cerrar sesión', onClick: async () => { await logout(); showLogin('Has cerrado la sesión.'); } })
  );
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    submit.disabled = true;
    slot.replaceChildren();
    try {
      await post(recovery.checked ? '/admin/mfa/recovery' : '/admin/mfa/verify', { code: code.value.trim() });
      code.value = '';
      await start();
    } catch (e) {
      slot.replaceChildren(errorNode(/** @type {any} */ ({ relogin() {}, reload() {} }), e));
    } finally {
      submit.disabled = false;
    }
  });
  mount(app, h('main', { id: 'contenido', class: 'login-wrap' }, form));
  code.focus();
}

// ---------------------------------------------------------------- arranque
async function start() {
  /** @type {any} */
  let me;
  try {
    me = await get('/admin/me');
  } catch (e) {
    const code = e instanceof ApiError ? e.code : null;
    if (code === 'admin_forbidden') return showDenied('Esta cuenta no tiene acceso al panel de administración.');
    if (code === 'admin_mfa_required') return showMfa();
    if (code === 'admin_mfa_not_enrolled') return showDenied(/** @type {ApiError} */ (e).friendly);
    return showLogin(e instanceof ApiError ? e.friendly : 'No se pudo iniciar el panel.', 'danger');
  }
  const perms = new Set(/** @type {string[]} */ (me.permissions));
  ctx = {
    me,
    can: (p) => perms.has(p),
    relogin: async () => {
      await logout();
      showLogin('Para continuar con esta acción vuelve a iniciar sesión.', 'warn');
    },
    reload: () => void route(),
  };
  buildShell(ctx);
  if (!window.location.hash || window.location.hash === '#/') {
    const first = SECTIONS.find(([, , p]) => perms.has(p));
    window.location.hash = `#/${first ? first[0] : 'resumen'}`;
  } else {
    await route();
  }
}

/** @param {import('./ui.js').Ctx} c */
function buildShell(c) {
  const logoutBtn = h('button', {
    type: 'button',
    class: 'btn btn-quiet',
    text: 'Cerrar sesión',
    onClick: async () => {
      await logout();
      showLogin('Has cerrado la sesión.');
    },
  });
  navRoot = h(
    'nav',
    { 'aria-label': 'Secciones' },
    h('ul', null, SECTIONS.filter(([, , p]) => c.can(p)).map(([key, text]) => h('li', null, h('a', { href: `#/${key}`, 'data-section': key, text }))))
  );
  contentRoot = h('main', { id: 'contenido', tabindex: '-1' });
  mount(
    app,
    h(
      'header',
      { class: 'topbar' },
      h('span', { class: 'brand', text: 'cupii · administración' }),
      h('span', { class: 'who', 'data-testid': 'roles', text: c.me.roles.map((r) => label.role(r)).join(', ') }),
      logoutBtn
    ),
    navRoot,
    contentRoot
  );
}

// ---------------------------------------------------------------- rutas
async function route() {
  if (!ctx || !contentRoot) return;
  const current = ++routeToken;
  releaseBlobs();
  const raw = window.location.hash.replace(/^#\/?/, '');
  const [path, query = ''] = raw.split('?');
  const parts = path.split('/').filter(Boolean);
  const params = new URLSearchParams(query);
  const section = parts[0] || 'resumen';
  for (const a of navRoot?.querySelectorAll('a') || []) {
    if (a.dataset.section === section) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
  const c = ctx;
  const root = contentRoot;
  mount(root, h('p', { class: 'loading', role: 'status', text: 'Cargando…' }));
  const need = SECTIONS.find(([k]) => k === section);
  try {
    if (!need) {
      mount(root, h('h1', { text: 'No encontrado' }), notice('Esa sección no existe.', 'warn'));
      return;
    }
    if (!c.can(need[2])) {
      mount(root, h('h1', { text: 'Sin permiso' }), notice('Tu rol no incluye esta sección.', 'warn'));
      return;
    }
    // Cada vista pinta en un nodo propio; si la ruta cambió mientras cargaba, se descarta.
    const stage = h('div');
    switch (section) {
      case 'resumen':
        await overviewView(c, stage);
        break;
      case 'casos':
        if (parts[1]) await caseView(c, stage, parts[1]);
        else await casesView(c, stage, params);
        break;
      case 'apelaciones':
        if (parts[1]) await appealView(c, stage, parts[1]);
        else await appealsView(c, stage, params);
        break;
      case 'fotos':
        await photosView(c, stage);
        break;
      case 'cuenta':
        await accountView(c, stage, parts[1] || null);
        break;
      case 'auditoria':
        await auditView(c, stage, params);
        break;
      case 'estadisticas':
        await statsView(c, stage, params);
        break;
    }
    if (current !== routeToken) return;
    mount(root, ...stage.childNodes);
    root.focus();
  } catch (e) {
    if (current !== routeToken) return;
    if (e instanceof ApiError && e.code === 'admin_mfa_required') return; // ya se pide el código
    if (!hasToken() && !(await refresh())) return; // la sesión caducó: ya se muestra el login
    if (e instanceof ApiError && e.code === 'admin_forbidden') {
      try {
        await get('/admin/me');
      } catch (again) {
        if (again instanceof ApiError && again.code === 'admin_forbidden') {
          await showDenied('Tu acceso al panel ha sido retirado.');
          return;
        }
      }
    }
    mount(root, h('h1', { text: 'No se pudo cargar' }), errorNode(c, e));
  }
}

setForbiddenHandler(async () => {
  if (!ctx) return;
  try {
    await get('/admin/me');
  } catch (e) {
    if (e instanceof ApiError && e.code === 'admin_forbidden') await showDenied('Tu acceso al panel ha sido retirado.');
  }
});
setMfaRequiredHandler(() => {
  if (ctx) showMfa('La verificación ha caducado. Vuelve a introducir un código.');
});
window.addEventListener('hashchange', () => void route());
setAuthLostHandler(() => showLogin('La sesión ha caducado. Vuelve a iniciar sesión.', 'warn'));

(async () => {
  if (await refresh()) await start();
  else showLogin();
})();
