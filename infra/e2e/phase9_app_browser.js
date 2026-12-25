// Fase 9 — prueba EMULADA (Chromium, iPhone 13) del export web contra la API real (chat).
// Preparación (desarrollo): BD con `connections-scenario PRE_ACCEPT=Lucía` y SYNTHETIC_PASSWORD=<clave inventada>
// (exportada también aquí); API en 127.0.0.1:8000 (`make api`); export web (`make mobile-export-web`) en localhost:8081.
// El match se crea por la API real (Hugo responde «Me interesa» a Lucía, que ya había aceptado); el resto, por la app.
// Fase 13 (C-05): un bundle compilado exige EXPO_PUBLIC_APP_ENV y EXPO_PUBLIC_API_URL (si no,
// falla al arrancar). Exporta así:
//   `EXPO_PUBLIC_APP_ENV=test EXPO_PUBLIC_API_URL=http://localhost:8000 make mobile-export-web`
// Uso: node infra/e2e/phase9_app_browser.js  (capturas en docs/phases/screenshots/09/app-*.png)
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const { chromium, devices } = require('playwright');

const API = 'http://127.0.0.1:8000/api/v1';
const SHOTS = path.resolve(__dirname, '../../docs/phases/screenshots/09');
const PASS = process.env.SYNTHETIC_PASSWORD;
if (!PASS) {
  console.error('Exporta SYNTHETIC_PASSWORD (la del escenario).');
  process.exit(2);
}
fs.mkdirSync(SHOTS, { recursive: true });
const HUGO = 'mm-escenario-12@example.com';
const LUCIA = 'mm-escenario-6@example.com';
const R = [];
const ok = (name, cond, extra = '') => {
  R.push([!!cond, name]);
  console.log(cond ? 'OK  ' : 'FAIL', name, extra);
};
const T = (id) => `[data-testid="${id}"]`;

async function api(method, url, token, body) {
  const res = await fetch(API + url, {
    method,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  return { status: res.status, json: text ? JSON.parse(text) : null };
}

async function login(b, email) {
  const c = await b.newContext({ ...devices['iPhone 13'] });
  const p = await c.newPage();
  p.calls = [];
  p.sockets = [];
  p.on('response', (r) => {
    if (r.url().includes(':8000')) p.calls.push(`${r.request().method()} ${r.url().replace('http://localhost:8000/api/v1', '')} ${r.status()}`);
  });
  p.on('websocket', (ws) => {
    p.sockets.push(ws.url());
    ws.on('framesent', (f) => { p.lastSent = String(f.payload); });
  });
  p.on('pageerror', (e) => console.log('  pageerror', e.message));
  await p.goto('http://localhost:8081/', { waitUntil: 'networkidle' });
  await p.getByText('Ya tengo cuenta').click();
  await p.getByLabel('Correo electrónico').fill(email);
  await p.getByLabel('Contraseña', { exact: true }).fill(PASS);
  await p.getByRole('button', { name: 'Iniciar sesión' }).click();
  await p.waitForTimeout(3500);
  await dismissMoment(p);
  return { c, p };
}
// Celebración del match (Fase 7): se cierra con «Seguir descubriendo» si aparece.
async function dismissMoment(p) {
  const b = p.getByRole('button', { name: 'Seguir descubriendo' });
  if (await b.count()) {
    await b.first().click();
    await p.waitForTimeout(800);
  }
}
const body = (p) => p.locator('body').innerText();
async function inView(p, sel, h) {
  const bb = await p.locator(sel).last().boundingBox();
  return !!bb && bb.y >= 0 && bb.y + bb.height <= h;
}

(async () => {
  // 0. Match real por la API (Lucía ya había aceptado).
  const hugoTok = (await api('POST', '/auth/login', null, { email: HUGO, password: PASS })).json.tokens.accessToken;
  const feed = await api('GET', '/recommendations', hugoTok);
  const rec = (feed.json.items || []).find((i) => i.person && i.person.firstName === 'Lucía');
  let matchId;
  if (rec) {
    const dec = await api('POST', `/recommendations/${rec.id}/decision`, hugoTok, { decision: 'interested', operationId: crypto.randomUUID() });
    matchId = dec.json && dec.json.matchId;
    ok('La segunda aceptación crea el match (API)', [200, 201].includes(dec.status) && !!matchId, String(dec.status));
  } else {
    // Reejecución sobre el mismo escenario: el match ya existe.
    const ms = await api('GET', '/matches', hugoTok);
    const m = (ms.json.items || []).find((i) => i.person && i.person.firstName === 'Lucía');
    matchId = m && m.id;
    ok('Match Hugo–Lucía ya existente (API)', !!matchId);
  }
  const notMember = await api('GET', `/conversations/${crypto.randomUUID()}`, hugoTok);
  ok('Conversación desconocida ⇒ 404', notMember.status === 404);

  const b = await chromium.launch();
  // 1. Lucía abre Mensajes: la conversación existe (sin mensajes)
  const L = await login(b, LUCIA);
  // (Una carga en frío de una pestaña cae en Perfil mientras se cargan los roles, igual que «Para ti»: se navega por la barra.)
  await L.p.locator(T('tab-messages')).click();
  await L.p.waitForTimeout(2500);
  await dismissMoment(L.p);
  ok('Lucía ve la pestaña Mensajes con Hugo', (await body(L.p)).includes('Hugo'));
  await L.p.screenshot({ path: `${SHOTS}/app-lista-lucia.png` });
  await L.p.locator(T(`conversation-${matchId}`)).click();
  await L.p.waitForTimeout(2500);
  ok('Lucía abre la conversación', (await L.p.locator(T('conversation-screen')).count()) > 0);
  ok('Socket sin token en la URL', L.p.sockets.length > 0 && L.p.sockets.every((u) => !/token|access/i.test(u)), L.p.sockets.join(' '));

  // 2. Hugo, desde «Mis conexiones», abre el chat con «Enviar mensaje»
  const H = await login(b, HUGO);
  await H.p.goto('http://localhost:8081/connections', { waitUntil: 'networkidle' });
  await H.p.waitForTimeout(2500);
  await H.p.locator(T(`connection-${matchId}`)).click();
  await H.p.waitForTimeout(2500);
  ok('Detalle de la conexión con «Enviar mensaje»', (await H.p.locator(T('send-message')).count()) > 0);
  await H.p.locator(T('send-message')).click();
  await H.p.waitForTimeout(2500);
  ok('Hugo entra en la conversación', (await H.p.locator(T('conversation-screen')).count()) > 0);
  const text = 'Hola Lucía <b>sin HTML</b> https://ejemplo.com';
  await H.p.locator(T('chat-input')).fill(text);
  await H.p.locator(T('chat-send')).click();
  await H.p.waitForTimeout(1500);
  const posts = H.p.calls.filter((x) => x.startsWith(`POST /conversations/${matchId}/messages`));
  ok('Un solo POST del mensaje (201)', posts.length === 1 && posts[0].endsWith('201'), posts.join('|'));
  ok('Hugo ve su mensaje como texto literal', (await body(H.p)).includes(text));
  await H.p.screenshot({ path: `${SHOTS}/app-conversacion-hugo.png` });

  // 3. Lucía lo recibe en tiempo real (sin recargar) y lo marca leído
  await L.p.waitForTimeout(2500);
  ok('Lucía recibe el mensaje en tiempo real', (await body(L.p)).includes(text));
  ok('Sin enlaces creados a partir del texto', (await L.p.locator('a[href*="ejemplo.com"]').count()) === 0);
  await L.p.waitForTimeout(1500);
  ok('Lucía marca leído (POST /read)', L.p.calls.some((x) => x.startsWith(`POST /conversations/${matchId}/read`)), L.p.calls.filter((x) => x.includes('/read')).join('|'));
  await L.p.screenshot({ path: `${SHOTS}/app-conversacion-lucia.png` });
  await H.p.waitForTimeout(2500);
  ok('Hugo ve «Leído»', /Leído/.test(await body(H.p)));

  // 4. Lucía responde; pantalla pequeña: compositor y «Enviar» visibles a 320×568
  await L.p.setViewportSize({ width: 320, height: 568 });
  await L.p.waitForTimeout(600);
  ok('320×568: campo visible', await inView(L.p, T('chat-input'), 568));
  ok('320×568: «Enviar» visible', await inView(L.p, T('chat-send'), 568));
  const fontSize = await L.p.locator(T('chat-input')).evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
  ok('Campo con fuente ≥ 16 px (sin zoom de Safari)', fontSize >= 16, String(fontSize));
  await L.p.locator(T('chat-input')).fill('¡Hola Hugo! 🙂');
  await L.p.locator(T('chat-send')).click();
  await L.p.waitForTimeout(2500);
  await L.p.screenshot({ path: `${SHOTS}/app-conversacion-320.png` });
  ok('Hugo recibe la respuesta en tiempo real', (await body(H.p)).includes('¡Hola Hugo! 🙂'));

  // 5. Recarga completa: el historial vuelve del servidor, sin duplicados
  await H.p.reload({ waitUntil: 'networkidle' });
  await H.p.waitForTimeout(3500);
  const after = await body(H.p);
  ok('Tras recargar, historial completo', after.includes(text) && after.includes('¡Hola Hugo! 🙂'));
  ok('Sin duplicados', after.split(text).length - 1 === 1);

  // 6. Lista de Hugo: vista previa y orden
  await H.p.locator(T('chat-back')).click();
  await H.p.waitForTimeout(1000);
  if (!(await H.p.locator(T('tab-messages')).count())) await H.p.goto('http://localhost:8081/connections', { waitUntil: 'networkidle' });
  await H.p.locator(T('tab-messages')).click().catch(() => {});
  await H.p.waitForTimeout(2500);
  ok('Lista de Hugo con vista previa del último mensaje', (await body(H.p)).includes('¡Hola Hugo!'));
  await H.p.screenshot({ path: `${SHOTS}/app-lista-hugo.png` });

  // 7. Hugo denuncia el mensaje de Lucía (solo ese) — por la API, con el id que ve la app
  const msgs = await api('GET', `/conversations/${matchId}/messages`, hugoTok);
  const hers = msgs.json.items.find((m) => !m.sentByMe);
  const mine = msgs.json.items.find((m) => m.sentByMe);
  const repOwn = await api('POST', '/reports', hugoTok, { target: { kind: 'message', id: mine.id }, category: 'spam', operationId: crypto.randomUUID() });
  ok('Denunciar un mensaje propio ⇒ 404', repOwn.status === 404, String(repOwn.status));
  const rep = await api('POST', '/reports', hugoTok, { target: { kind: 'message', id: hers.id }, category: 'spam', operationId: crypto.randomUUID() });
  ok('Denunciar el mensaje de Lucía ⇒ 201', rep.status === 201, String(rep.status));

  // 8. Hugo bloquea desde el chat (menú «⋯»): Lucía ve «no disponible» sin motivo
  await H.p.goto(`http://localhost:8081/chat/${matchId}`, { waitUntil: 'networkidle' });
  await H.p.waitForTimeout(2500);
  await H.p.locator(T('chat-safety-menu')).click();
  await H.p.waitForTimeout(600);
  await H.p.screenshot({ path: `${SHOTS}/app-menu-chat.png` });
  await H.p.locator(T('safety-block')).click();
  await H.p.waitForTimeout(600);
  await H.p.locator(T('block-confirm')).click();
  await H.p.locator(T('block-done')).waitFor({ timeout: 8000 }).catch(() => {});
  ok('Bloqueo confirmado desde el chat', (await H.p.locator(T('block-done')).count()) > 0);
  await L.p.waitForTimeout(4000);
  const lu = await body(L.p);
  ok('Lucía ve «ya no está disponible»', /ya no está disponible/i.test(lu));
  ok('Nada menciona un bloqueo a Lucía', !/bloque/i.test(lu));
  await L.p.screenshot({ path: `${SHOTS}/app-no-disponible.png` });
  const luTok = (await api('POST', '/auth/login', null, { email: LUCIA, password: PASS })).json.tokens.accessToken;
  const send = await api('POST', `/conversations/${matchId}/messages`, luTok, { clientMessageId: crypto.randomUUID(), body: 'sigo aquí' });
  ok('Lucía ya no puede escribir (410)', send.status === 410, String(send.status));
  const list = await api('GET', '/conversations', luTok);
  ok('La conversación sale de la lista de Lucía', list.json.items.length === 0);
  // El registro de la API (si se indica) nunca contiene el texto de los mensajes.
  if (process.env.API_LOG) {
    const log = fs.readFileSync(process.env.API_LOG, 'utf8');
    ok('El registro de la API no contiene texto de mensajes', !log.includes('sin HTML') && !log.includes('Hola Hugo') && !log.includes('sigo aquí'));
  }

  await b.close();
  const failed = R.filter(([pass]) => !pass);
  console.log(`\n${R.length - failed.length}/${R.length} OK`);
  process.exit(failed.length ? 1 : 0);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
