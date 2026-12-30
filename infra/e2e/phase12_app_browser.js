// Fase 12 — prueba EMULADA (Chromium) del export web contra la API real: centro de notificaciones,
// campana, preferencias, dispositivos y privacidad. El push real NO se prueba aquí (proveedor
// `disabled`; los envíos se prueban en pytest con el proveedor simulado y httpx.MockTransport).
// Preparación (BD propia `cupid_e2e12`, ver docs/phases/12-notifications.md §Cómo validar):
//   alembic upgrade head; connections-scenario PRE_ACCEPT=Lucía con SYNTHETIC_PASSWORD (exportada
//   también aquí); API en 127.0.0.1:8000 sobre cupid_e2e12 con NOTIFICATIONS_INTERVAL_SECONDS=0;
//   export web en localhost:8081 (EXPO_PUBLIC_API_URL=http://localhost:8000).
// Fase 13 (C-05): un bundle compilado exige EXPO_PUBLIC_APP_ENV y EXPO_PUBLIC_API_URL (si no,
// falla al arrancar). Exporta así:
//   `EXPO_PUBLIC_APP_ENV=test EXPO_PUBLIC_API_URL=http://localhost:8000 make mobile-export-web`
// Uso: node infra/e2e/phase12_app_browser.js  (capturas en docs/phases/screenshots/12/)
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const { execSync } = require('child_process');
const { chromium, devices } = require('playwright');

const API = 'http://127.0.0.1:8000/api/v1';
const WEB = 'http://localhost:8081';
const ROOT = path.resolve(__dirname, '../..');
const SHOTS = path.join(ROOT, 'docs/phases/screenshots/12');
const PASS = process.env.SYNTHETIC_PASSWORD;
const DB =
  process.env.E2E_DATABASE_URL ||
  'postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_e2e12';
if (!PASS) {
  console.error('Exporta SYNTHETIC_PASSWORD (la del escenario).');
  process.exit(2);
}
fs.mkdirSync(SHOTS, { recursive: true });
const HUGO = 'mm-escenario-12@example.com';
const LUCIA = 'mm-escenario-6@example.com';
const CUPIDO1 = 'mm-escenario-100@example.com';
const R = [];
const ok = (name, cond, extra = '') => {
  R.push([!!cond, name]);
  console.log(cond ? 'OK  ' : 'FAIL', name, extra);
};
const T = (id) => `[data-testid="${id}"]`;
// Fase 13 (B-03): las CLI exigen APP_ENV y un secreto; se respetan los del entorno (p. ej. los de la
// API en marcha) y, si faltan, se usa un secreto aleatorio por ejecución.
const CLI_ENV = {
  APP_ENV: 'development',
  AUTH_TOKEN_SECRET: require('crypto').randomBytes(48).toString('base64url'),
  ...process.env,
};
const TOKEN_A = 'ExponentPushToken[e2eFase12AAAAAAAAAAAA]';

function cli(args) {
  return execSync(`uv run python -m cupid_api.modules.notifications.cli ${args}`, {
    cwd: path.join(ROOT, 'apps/api'),
    env: { ...CLI_ENV, DATABASE_URL: DB },
    encoding: 'utf8',
  });
}

async function api(method, url, token, body, retried = false) {
  // La CLI (execSync) bloquea el bucle de Node más que el keep-alive de uvicorn: un socket
  // reutilizado puede estar cerrado. Se reintenta una vez (no es un fallo de la API).
  let res;
  try {
    res = await fetch(API + url, {
    method,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
    });
  } catch (error) {
    if (retried) throw error;
    return api(method, url, token, body, true);
  }
  const text = await res.text();
  let json = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = null;
  }
  return { status: res.status, text, json };
}
const token = async (email) =>
  (await api('POST', '/auth/login', null, { email, password: PASS })).json.tokens.accessToken;
const list = async (tok) => (await api('GET', '/me/notifications?limit=50', tok)).json;

async function login(b, email, device) {
  const c = await b.newContext(device);
  const p = await c.newPage();
  p.on('pageerror', (e) => console.log('  pageerror', e.message));
  await p.goto(`${WEB}/`, { waitUntil: 'networkidle' });
  await p.getByText('Ya tengo cuenta').click();
  await p.getByLabel('Correo electrónico').fill(email);
  await p.getByLabel('Contraseña', { exact: true }).fill(PASS);
  await p.getByRole('button', { name: 'Iniciar sesión' }).click();
  await p.waitForTimeout(3500);
  const skip = p.getByText('Omitir', { exact: true });
  if (await skip.count()) {
    await skip.first().click().catch(() => {});
    await p.waitForTimeout(1500);
  }
  return { c, p };
}

async function inViewport(p, selector) {
  const box = await p.locator(selector).first().boundingBox();
  const vp = p.viewportSize();
  return !!box && box.y >= 0 && box.y + box.height <= vp.height + 1;
}

/** Cierra la celebración «¡Habéis conectado!» si está a la vista (se muestra una vez). */
async function dismissMoment(p) {
  const later = p.getByText('Seguir descubriendo');
  if (await later.count()) {
    await later.first().click();
    await p.waitForTimeout(800);
  }
}

async function go(p, url) {
  await p.goto(`${WEB}${url}`, { waitUntil: 'networkidle' });
  await p.waitForTimeout(2000);
}

(async () => {
  // ---------- Fase A: API ----------
  const hugo0 = await token(HUGO);
  const hugo = await token(HUGO); // segundo inicio de sesión con una sesión previa ⇒ aviso
  const lucia = await token(LUCIA);
  const hugoId = (await api('GET', '/account', hugo)).json.id;
  const luciaId = (await api('GET', '/account', lucia)).json.id;
  cli('process');
  let mine = await list(hugo);
  const kinds = (page) => page.items.map((i) => i.kind);
  ok('Recomendación nueva capturada del outbox (Para ti, sin nombre)', kinds(mine).includes('recommendation.new'), kinds(mine).join(','));
  ok('Nuevo inicio de sesión con sesión previa ⇒ aviso de seguridad', kinds(mine).includes('account.new_login'));
  const rec = mine.items.find((i) => i.kind === 'recommendation.new');
  ok('La recomendación apunta a «Para ti», nunca a una persona', rec && rec.target.kind === 'for_you' && rec.target.ref === null);

  // Hugo acepta a Lucía (que ya aceptó): nace el match.
  const feed = await api('GET', '/recommendations', hugo);
  const luciaRec = (feed.json.items || []).find((r) => r.person && r.person.firstName === 'Lucía') || feed.json.items[0];
  const dec = await api('POST', `/recommendations/${luciaRec.id}/decision`, hugo, {
    decision: 'interested',
    operationId: crypto.randomUUID(),
  });
  const matchId = dec.json?.matchId || dec.json?.match?.id;
  ok('Decisión «Me interesa» ⇒ match', dec.status === 201 && !!matchId, String(dec.status));
  cli('process');
  cli('process'); // repetir no duplica nada
  mine = await list(hugo);
  const matchNotes = mine.items.filter((i) => i.kind === 'match.new');
  ok('Una sola notificación de conexión por match (aunque se procese dos veces)', matchNotes.length === 1, String(matchNotes.length));
  ok('La conexión apunta al match y está disponible', matchNotes[0]?.target.kind === 'connection' && matchNotes[0]?.target.ref === matchId && matchNotes[0]?.targetAvailable === true);
  const herNotes = (await list(lucia)).items.filter((i) => i.kind === 'match.new');
  ok('Lucía también recibe una (y solo una) notificación de conexión', herNotes.length === 1);
  const c1 = await token(CUPIDO1);
  const impact = (await list(c1)).items.filter((i) => i.kind === 'cupid.impact');
  ok('«Mi impacto» no llega al momento (resumen diario: no fecha el match)', impact.length === 0, String(impact.length));
  const pendingImpact = execSync(
    `su postgres -c "psql -d cupid_e2e12 -tAc \\"SELECT count(*) FROM notification_events WHERE kind = 'cupid.impact' AND status = 'pending' AND extract(hour from next_attempt_at AT TIME ZONE 'UTC') = 18 AND next_attempt_at >= now() + interval '6 hours' AND refs = '{}'::jsonb AND params = '{}'::jsonb\\""`,
    { encoding: 'utf8' },
  ).trim();
  ok('El aviso del Cupido queda programado para el resumen de las 18:00 UTC, sin el id del match', Number(pendingImpact) >= 1, pendingImpact);

  // Privacidad de las respuestas.
  const raw = (await api('GET', '/me/notifications?limit=50', hugo)).text;
  ok('Sin ids de cuenta, correos ni nombres de terceros en el centro', !raw.includes(hugoId) && !raw.includes(luciaId) && !/@example\.com|Lucía/.test(raw));

  // Chat: un mensaje de Lucía no crea entrada en el centro (canal in-app = pestaña Mensajes).
  await api('POST', `/conversations/${matchId}/messages`, lucia, { clientMessageId: crypto.randomUUID(), body: 'Hola Hugo, texto privado E2E' });
  cli('process');
  const afterChat = (await api('GET', '/me/notifications?limit=50', hugo)).text;
  ok('Un mensaje no crea entrada en el centro ni guarda su texto', !afterChat.includes('chat.message') && !afterChat.includes('texto privado'));

  // IDOR.
  const hugoNote = matchNotes[0];
  const g = await api('GET', `/me/notifications/${hugoNote.id}`, lucia);
  const r = await api('PUT', `/me/notifications/${hugoNote.id}/read`, lucia);
  ok('Notificación ajena ⇒ 404 notification_not_found (leer y marcar)', g.status === 404 && r.status === 404 && g.json.code === 'notification_not_found');
  const stillUnread = (await api('GET', `/me/notifications/${hugoNote.id}`, hugo)).json.readAt === null;
  ok('Marcar una ajena no la marca para su dueño', stillUnread);
  const forged = [
    await api('POST', '/me/notifications', hugo, { kind: 'match.new' }),
    await api('PUT', '/me/notifications', hugo, { kind: 'match.new' }),
  ];
  ok('Ninguna ruta permite crear notificaciones (405)', forged.every((f) => f.status === 405), forged.map((f) => f.status).join(','));
  const bad = await api('GET', '/me/notifications?cursor=xyz', hugo);
  ok('Cursor inválido ⇒ 422 invalid_cursor', bad.status === 422 && bad.json.code === 'invalid_cursor');
  const p1 = await api('GET', '/me/notifications?limit=1', hugo);
  const p2 = p1.json.nextCursor ? await api('GET', `/me/notifications?limit=1&cursor=${encodeURIComponent(p1.json.nextCursor)}`, hugo) : null;
  ok('Paginación por cursor sin repeticiones', p2 && p2.json.items.length === 1 && p2.json.items[0].id !== p1.json.items[0].id);
  const count = (await api('GET', '/me/notifications/unread-count', hugo)).json;
  ok('Contador de no leídas coherente con el centro', count.unreadCount === mine.items.filter((i) => !i.readAt).length && count.unreadCapped === false, JSON.stringify(count));

  // Preferencias.
  const prefs = (await api('GET', '/me/notification-preferences', hugo)).json;
  ok('Preferencias por defecto: contenido genérico, sin silencio', prefs.pushMode === 'generic' && prefs.quietHours.enabled === false && prefs.securityEmailsAlways === true);
  const accountPref = prefs.categories.find((c) => c.category === 'account');
  const msgPref = prefs.categories.find((c) => c.category === 'messages');
  ok('Seguridad: centro obligatorio; Mensajes sin entrada en el centro', accountPref.inApp && !accountPref.inAppConfigurable && !msgPref.inApp && !msgPref.inAppConfigurable);
  const up = await api('PUT', '/me/notification-preferences', hugo, {
    expectedVersion: prefs.version,
    categories: [{ category: 'achievements', push: false }, { category: 'account', inApp: false }],
    quietHours: { enabled: true, start: '23:00', end: '08:00', timeZone: 'Europe/Madrid' },
  });
  const ach = up.json.categories.find((c) => c.category === 'achievements');
  ok('Guardar preferencias (versión +1; forzadas ganan)', up.status === 200 && up.json.version === prefs.version + 1 && ach.push === false && up.json.categories.find((c) => c.category === 'account').inApp === true);
  const stale = await api('PUT', '/me/notification-preferences', hugo, { expectedVersion: prefs.version, pushMode: 'off' });
  ok('Versión antigua ⇒ 409 version_conflict', stale.status === 409 && stale.json.code === 'version_conflict');
  const tz = await api('PUT', '/me/notification-preferences', hugo, { expectedVersion: up.json.version, quietHours: { enabled: true, start: '23:00', end: '08:00', timeZone: 'Marte/Base' } });
  ok('Zona horaria desconocida ⇒ 422 invalid_time_zone', tz.status === 422 && tz.json.code === 'invalid_time_zone');
  const pause = await api('PUT', '/me/notification-preferences/pause', hugo, { hours: 8 });
  const resume = await api('PUT', '/me/notification-preferences/pause', hugo, { hours: 0 });
  ok('Pausa de 8 h y reanudar', pause.json.pausedUntil && resume.json.pausedUntil === null);
  const otherPrefs = (await api('GET', '/me/notification-preferences', lucia)).json;
  ok('Las preferencias de otra cuenta no cambian', otherPrefs.version === 1 && otherPrefs.quietHours.enabled === false);

  // Dispositivos.
  const reg = await api('PUT', '/me/devices', hugo, { token: TOKEN_A, platform: 'ios', permission: 'granted', label: 'iPhone' });
  ok('Registrar dispositivo (sin devolver el token)', reg.status === 200 && reg.json.current === true && !reg.text.includes('e2eFase12'));
  const listed = await api('GET', '/me/devices', hugo);
  ok('Lista de dispositivos sin tokens; push no disponible sin proveedor', listed.json.items.length === 1 && !listed.text.includes('e2eFase12') && listed.json.pushAvailable === false);
  const badTok = await api('PUT', '/me/devices', hugo, { token: 'no-es-un-token-valido', platform: 'ios', permission: 'granted' });
  ok('Token inválido ⇒ 422 invalid_token', badTok.status === 422 && badTok.json.code === 'invalid_token');
  const foreignPatch = await api('PATCH', `/me/devices/${reg.json.id}`, lucia, { pushEnabled: false });
  const foreignDel = await api('DELETE', `/me/devices/${reg.json.id}`, lucia);
  ok('Dispositivo ajeno ⇒ 404 device_not_found (modificar y borrar)', foreignPatch.status === 404 && foreignDel.status === 404);
  const switched = await api('PUT', '/me/devices', lucia, { token: TOKEN_A, platform: 'ios', permission: 'granted' });
  const hugoAfter = (await api('GET', '/me/devices', hugo)).json.items.filter((d) => d.status === 'active');
  ok('Mismo token en otra cuenta (cambio de cuenta en el teléfono) ⇒ pasa a ella', switched.status === 200 && hugoAfter.length === 0);
  const del = await api('DELETE', `/me/devices/${switched.json.id}`, lucia);
  ok('Borrar mi dispositivo ⇒ 204', del.status === 204);
  const unauth = await api('GET', '/me/notifications');
  ok('Sin token ⇒ 401', unauth.status === 401);
  const admin = await api('GET', '/admin/notifications/stats', hugo);
  ok('Estadísticas administrativas sin rol ⇒ 403', admin.status === 403, String(admin.status));
  void hugo0;

  // ---------- Fase B: app (Chromium, emulado) ----------
  const browser = await chromium.launch();
  const iphone = devices['iPhone 13'];
  const H = await login(browser, HUGO, iphone);
  await go(H.p, '/recommendations');
  await H.p.waitForTimeout(1500);
  await dismissMoment(H.p);
  ok('Campana visible en la cabecera de las pestañas', (await H.p.locator(T('notification-bell')).count()) > 0);
  const badge = await H.p.locator(T('notification-bell-badge')).first().textContent().catch(() => null);
  ok('Insignia con las no leídas', !!badge && Number(badge) >= 1, String(badge));
  await H.p.screenshot({ path: path.join(SHOTS, '01-campana.png') });
  // Expo Router mantiene montada la pestaña anterior debajo: se toca la campana de la pantalla de arriba.
  await H.p.locator(T('notification-bell')).last().click();
  await H.p.waitForTimeout(2500);
  ok('Centro de notificaciones', (await H.p.locator(T('notifications-screen')).count()) > 0);
  ok('Muestra «Tienes una nueva conexión»', (await H.p.getByText('Tienes una nueva conexión').count()) > 0);
  await H.p.screenshot({ path: path.join(SHOTS, '02-centro.png') });
  await H.p.locator(T(`notification-${hugoNote.id}`)).click();
  await H.p.waitForTimeout(2500);
  ok('Tocar la conexión abre su detalle', H.p.url().includes(`/connections/${matchId}`), H.p.url());
  const readNow = (await api('GET', `/me/notifications/${hugoNote.id}`, hugo)).json.readAt !== null;
  ok('Al abrirla queda leída', readNow);
  await go(H.p, '/notifications');
  await H.p.locator(T('notifications-read-all')).click();
  await H.p.waitForTimeout(2500);
  const after = (await api('GET', '/me/notifications/unread-count', hugo)).json;
  ok('«Marcar todas como leídas» deja el contador a 0', after.unreadCount === 0, JSON.stringify(after));
  await go(H.p, '/recommendations');
  ok('La insignia desaparece', (await H.p.locator(T('notification-bell-badge')).count()) === 0);
  await go(H.p, '/notifications/settings');
  ok('Preferencias', (await H.p.locator(T('notification-settings-screen')).count()) > 0);
  ok('En el navegador explica que no hay push', (await H.p.getByText(/no están disponibles en el navegador/).count()) > 0);
  await H.p.screenshot({ path: path.join(SHOTS, '03-preferencias.png'), fullPage: true });
  const before = (await api('GET', '/me/notification-preferences', hugo)).json;
  await H.p.locator(T('pref-push-rewards')).click();
  await H.p.waitForTimeout(2000);
  const saved = (await api('GET', '/me/notification-preferences', hugo)).json;
  ok('Un interruptor de categoría se guarda en el servidor', saved.version === before.version + 1 && saved.categories.find((c) => c.category === 'rewards').push === false);

  // Bloqueo: la conexión deja de estar disponible sin decir por qué.
  await api('POST', '/safety/blocks', lucia, { target: { kind: 'match', id: matchId }, operationId: crypto.randomUUID() });
  const blocked = (await api('GET', `/me/notifications/${hugoNote.id}`, hugo)).json;
  ok('Tras un bloqueo, la notificación de conexión ya no está disponible', blocked.targetAvailable === false);
  await go(H.p, '/notifications');
  ok('El centro muestra «Ya no está disponible» sin mencionar el bloqueo', (await H.p.getByText('Ya no está disponible').count()) > 0 && (await H.p.getByText(/bloque/i).count()) === 0);
  cli('process');
  const blockNotes = (await list(hugo)).items.filter((i) => /bloque|descart/i.test(i.title + i.body));
  ok('Nadie recibe aviso del bloqueo', blockNotes.length === 0);
  await H.p.screenshot({ path: path.join(SHOTS, '04-no-disponible.png') });

  // Pantalla pequeña.
  const S = await login(browser, LUCIA, { viewport: { width: 320, height: 568 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await go(S.p, '/notifications');
  ok('320×568: «Marcar todas como leídas» visible sin desplazar', await inViewport(S.p, T('notifications-read-all')));
  await S.p.screenshot({ path: path.join(SHOTS, '05-320x568.png') });

  // Fase 14: sin demo. Sin sesión no hay campana ni ninguna entrada a una demo.
  const dc = await browser.newContext(iphone);
  const dp = await dc.newPage();
  await dp.goto(`${WEB}/`, { waitUntil: 'networkidle' });
  ok('Sin sesión: no existe «Probar la demo sin cuenta»', (await dp.getByText(/demo/i).count()) === 0);
  ok('Sin sesión: sin campana ni centro', (await dp.locator(T('notification-bell')).count()) === 0);
  await browser.close();

  const failed = R.filter(([pass]) => !pass);
  console.log(`\n${R.length - failed.length}/${R.length} OK`);
  process.exit(failed.length ? 1 : 0);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
