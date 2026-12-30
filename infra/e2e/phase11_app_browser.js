// Fase 11 — prueba EMULADA (Chromium) del export web contra la API real: recompensas, celebración,
// «Descubrir Cupidos» y tarjeta pública.
// Preparación (BD propia `cupid_e2e11`, ver docs/phases/11-rewards-and-visibility.md §Cómo validar):
//   alembic upgrade head; connections-scenario PRE_ACCEPT=Lucía con SYNTHETIC_PASSWORD (exportada
//   también aquí); `infra/e2e/phase10_seed.py`; `reputation.cli reprocess --all`; API en
//   127.0.0.1:8000 sobre cupid_e2e11 con REPUTATION_INTERVAL_SECONDS=0; export web en
//   localhost:8081 (EXPO_PUBLIC_API_URL=http://localhost:8000).
// Fase 13 (C-05): un bundle compilado exige EXPO_PUBLIC_APP_ENV y EXPO_PUBLIC_API_URL (si no,
// falla al arrancar). Exporta así:
//   `EXPO_PUBLIC_APP_ENV=test EXPO_PUBLIC_API_URL=http://localhost:8000 make mobile-export-web`
// Uso: node infra/e2e/phase11_app_browser.js  (capturas en docs/phases/screenshots/11/)
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const { execSync } = require('child_process');
const { chromium, devices } = require('playwright');

const API = 'http://127.0.0.1:8000/api/v1';
const WEB = 'http://localhost:8081';
const ROOT = path.resolve(__dirname, '../..');
const SHOTS = path.join(ROOT, 'docs/phases/screenshots/11');
const PASS = process.env.SYNTHETIC_PASSWORD;
const DB =
  process.env.E2E_DATABASE_URL ||
  'postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_e2e11';
if (!PASS) {
  console.error('Exporta SYNTHETIC_PASSWORD (la del escenario).');
  process.exit(2);
}
fs.mkdirSync(SHOTS, { recursive: true });
const CUPIDO1 = 'mm-escenario-100@example.com';
const OTHERS = [101, 102, 103, 104, 105].map((n) => `mm-escenario-${n}@example.com`);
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

function cli(args) {
  return execSync(`uv run python -m cupid_api.modules.reputation.cli ${args}`, {
    cwd: path.join(ROOT, 'apps/api'),
    env: { ...CLI_ENV, DATABASE_URL: DB },
    encoding: 'utf8',
  });
}

async function api(method, url, token, body) {
  const res = await fetch(API + url, {
    method,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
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
  const later = p.getByText('Seguir descubriendo');
  if (await later.count()) await later.first().click().catch(() => {});
  return { c, p };
}

async function inViewport(p, selector) {
  const box = await p.locator(selector).first().boundingBox();
  const vp = p.viewportSize();
  return !!box && box.y >= 0 && box.y + box.height <= vp.height + 1;
}

async function go(p, url) {
  await p.goto(`${WEB}${url}`, { waitUntil: 'networkidle' });
  await p.waitForTimeout(2000);
}

(async () => {
  // ---------- Fase A: API ----------
  const c1 = await token(CUPIDO1);
  const accountId = (await api('GET', '/account', c1)).json?.id;
  const ov = await api('GET', '/cupid/rewards', c1);
  const byId = Object.fromEntries((ov.json.items || []).map((i) => [i.id, i]));
  ok('Catálogo de recompensas (rewards-2) con 5 recompensas', ov.status === 200 && ov.json.items.length === 5, ov.json.catalogVersion);
  ok('Marco obtenido (permanente) y ventana de visibilidad activa', byId.featured_frame?.state === 'unlocked' && byId.level_spotlight?.state === 'active', `${byId.featured_frame?.state}/${byId.level_spotlight?.state}`);
  ok('Ventana temporal con fin en UTC a 30 días', !!byId.level_spotlight?.current?.endsAt && Math.round((Date.parse(byId.level_spotlight.current.endsAt) - Date.parse(byId.level_spotlight.current.startsAt)) / 864e5) === 30);
  ok('Celebraciones pendientes (no vistas)', ov.json.celebrate.length >= 2, String(ov.json.celebrate.length));
  ok('Sin puntuación ni id de cuenta en las respuestas', !/"score"|"mean"|"accountId"/.test(ov.text) && !ov.text.includes(accountId));
  const forged = [
    await api('PUT', '/cupid/rewards', c1, { items: [{ id: 'trusted_seal', state: 'active' }] }),
    await api('POST', '/cupid/rewards/trusted_seal', c1, { state: 'active' }),
    await api('PUT', '/cupid/rewards/trusted_seal', c1, { state: 'active' }),
  ];
  ok('Ninguna ruta permite concederse una recompensa (404/405)', forged.every((f) => [404, 405].includes(f.status)), forged.map((f) => f.status).join(','));
  const unknown = await api('GET', '/cupid/rewards/no_existe', c1);
  ok('Recompensa desconocida ⇒ 404 reward_not_found', unknown.status === 404 && unknown.json.code === 'reward_not_found');
  const h1 = await api('GET', '/cupid/rewards/history?limit=1', c1);
  const h2 = h1.json.nextCursor ? await api('GET', `/cupid/rewards/history?limit=1&cursor=${encodeURIComponent(h1.json.nextCursor)}`, c1) : { json: { items: [] } };
  ok('Historial paginado por cursor sin repeticiones', h1.json.items.length === 1 && h2.json.items.length === 1 && h1.json.items[0].id !== h2.json.items[0].id);
  const badCursor = await api('GET', '/cupid/rewards/history?cursor=xyz', c1);
  ok('Cursor inválido ⇒ 422 invalid_cursor', badCursor.status === 422 && badCursor.json.code === 'invalid_cursor');
  const o1 = await token(OTHERS[0]);
  const foreignGrant = (await api('GET', '/cupid/rewards', o1)).json.celebrate[0];
  const seenForeign = await api('PUT', '/cupid/rewards/seen', c1, { grantIds: [foreignGrant.id, crypto.randomUUID()] });
  const stillUnseen = (await api('GET', '/cupid/rewards', o1)).json.celebrate.some((g) => g.id === foreignGrant.id);
  ok('Marcar vistas concesiones ajenas no hace nada (0, sin oráculo)', seenForeign.status === 200 && seenForeign.json.acknowledged === 0 && stillUnseen);

  const empty = await api('GET', '/cupid/discover', c1);
  ok('«Descubrir» sin participantes: no disponible', empty.status === 200 && empty.json.available === false);
  for (const email of OTHERS) {
    const t = await token(email);
    await api('PUT', '/cupid/spotlight-participation', t, { participate: true });
  }
  cli('spotlight');
  const disc = await api('GET', '/cupid/discover', c1);
  const featured = (disc.json.sections || []).find((s) => s.id === 'featured');
  ok('«Descubrir»: «En temporada» con consentimiento (5 voluntarios)', disc.json.available && featured && featured.items.length === 5, JSON.stringify((disc.json.sections || []).map((s) => [s.id, s.items.length])));
  ok('«Descubrir» sin fotos, ids ni puntuación; con marcas', featured && featured.items.every((i) => i.recognitions.includes('public_frame')) && !/"score"|"accountId"|photo|url/i.test(disc.text));
  const pub = await api('GET', `/cupid/public/${featured.items[0].handle}`, c1);
  ok('Tarjeta pública por «Descubrir» (sin posición de ranking)', pub.status === 200 && pub.json.position === null && pub.json.spotlight === 'featured', JSON.stringify({ p: pub.json.position, s: pub.json.spotlight }));
  const ghost = await api('GET', `/cupid/public/${crypto.randomUUID()}`, c1);
  ok('Alias desconocido ⇒ 404 cupid_not_found', ghost.status === 404 && ghost.json.code === 'cupid_not_found');
  const leaver = await token(OTHERS[1]);
  const leaverHandle = (await api('GET', '/cupid/discover', o1)).json.sections[0].items.find(Boolean);
  await api('PUT', '/cupid/spotlight-participation', leaver, { participate: false });
  const afterLeave = await api('GET', '/cupid/discover', c1);
  const left = (await api('GET', '/cupid/discover', o1)).json;
  ok('Baja voluntaria: desaparece de «Descubrir» al momento', afterLeave.json.sections[0].items.length === 4 && !!leaverHandle && left.sections[0].items.length <= 4);
  const self = await api('GET', '/cupid/discover', o1);
  const selfHandle = (await api('GET', '/cupid/rewards', o1)).json; // propio estado
  ok('Quien mira no se ve a sí mismo', self.json.sections[0].items.length === 3 && selfHandle.spotlight.featuredNow === 'featured', `${self.json.sections[0].items.length} ${selfHandle.spotlight.featuredNow}`);

  // ---------- Fase B: app (iPhone 13) ----------
  const b = await chromium.launch();
  const C = await login(b, CUPIDO1, devices['iPhone 13']);
  await go(C.p, '/rewards');
  ok('«Tu camino» (centro de recompensas) visible', await C.p.locator(T('rewards-screen')).isVisible());
  const cel = C.p.locator(T('reward-celebration'));
  ok('Celebración única de los desbloqueos visible', (await cel.isVisible().catch(() => false)) && (await cel.count()) === 1);
  await C.p.screenshot({ path: path.join(SHOTS, 'app-celebration.png') });
  let dismissed = 0;
  while ((await cel.count()) && (await cel.isVisible().catch(() => false)) && dismissed < 5) {
    await C.p.locator(T('celebration-dismiss')).click();
    await C.p.waitForTimeout(1200);
    dismissed += 1;
  }
  const afterSeen = await api('GET', '/cupid/rewards', c1);
  ok('Al cerrarla se marca vista en el servidor (no se repite)', afterSeen.json.celebrate.length === 0, `${dismissed} cerradas`);
  await go(C.p, '/rewards');
  ok('Recargar no vuelve a celebrar', (await C.p.locator(T('reward-celebration')).count()) === 0);
  const rtext = (await C.p.locator(T('rewards-screen')).innerText()).replace(/\s+/g, ' ');
  ok('Tu camino: seis niveles y recompensas por nivel e insignias', (await C.p.locator('[data-testid^="path-level-"]').count()) === 6 && /Tu nivel/.test(rtext) && /Marco de nivel/.test(rtext), rtext.slice(0, 160));
  ok('Tu camino sin cifras de puntuación ni porcentajes', !/%|0[.,]\d{2}/.test(rtext));
  await C.p.screenshot({ path: path.join(SHOTS, 'app-rewards.png'), fullPage: true });
  // R3: el consentimiento de «Descubrir» está en «⋯» de la pestaña «Logros».
  await go(C.p, '/');
  await C.p.locator(T('tab-reputation')).click();
  await C.p.waitForTimeout(2500);
  await C.p.locator(T('open-logros-settings')).click();
  await C.p.waitForTimeout(800);
  const tg = C.p.locator(T('toggle-spotlight'));
  await tg.scrollIntoViewIfNeeded();
  if ((await tg.getAttribute('aria-checked')) !== 'true') await tg.click();
  await C.p.waitForTimeout(1500);
  const st = await api('GET', '/cupid/rewards', c1);
  ok('Alta voluntaria en «Descubrir» desde la app', st.json.spotlight.participating === true);
  await C.p.locator(T('spotlight-settings')).screenshot({ path: path.join(SHOTS, 'app-spotlight-toggle.png') });
  await C.p.locator(T('logros-settings-close')).click();
  await go(C.p, '/rewards/level_spotlight');
  const dtext = (await C.p.locator(T('reward-detail-screen')).innerText()).replace(/\s+/g, ' ');
  ok('Detalle: beneficio, duración y fecha de fin', /30 días/.test(dtext) && /Hasta|hasta|Termina|termina/.test(dtext), dtext.slice(0, 200));
  await C.p.screenshot({ path: path.join(SHOTS, 'app-reward-detail.png'), fullPage: true });
  await go(C.p, '/rewards/history');
  ok('Historial en la app', (await C.p.locator('[data-testid^="history-"]').count()) >= 2);
  // R3: «Descubrir» es una pestaña propia de la clasificación (fuera de la pantalla principal).
  await go(C.p, '/reputation/ranking?tab=discover');
  const dc = C.p.locator(T('discover-cupids'));
  await dc.scrollIntoViewIfNeeded().catch(() => {});
  ok('Clasificación › «Descubrir»: «En temporada» con tarjetas', (await dc.isVisible()) && (await C.p.locator(`${T('discover-section-featured')} [data-testid^="discover-"]`).count()) >= 3);
  ok('«Descubrir» sin imágenes', (await dc.locator('img').count()) === 0);
  await dc.screenshot({ path: path.join(SHOTS, 'app-discover.png') });
  const firstCard = C.p.locator(`${T('discover-section-featured')} [data-testid^="discover-"]`).first();
  await firstCard.click();
  await C.p.waitForTimeout(1800);
  const ptext = (await C.p.locator(T('public-cupid-screen')).innerText().catch(() => '')).replace(/\s+/g, ' ');
  ok('Tarjeta pública desde «Descubrir»: nivel y marcas, sin fotos', /Cupido/.test(ptext) && (await C.p.locator(`${T('public-cupid-screen')} img`).count()) === 0, ptext.slice(0, 160));
  await C.p.screenshot({ path: path.join(SHOTS, 'app-public-card.png') });

  // ---------- 320×568 ----------
  const S = await login(b, CUPIDO1, { ...devices['iPhone SE'], viewport: { width: 320, height: 568 } });
  await go(S.p, '/rewards');
  ok('320×568: «Historial» del pie visible sin desplazarse', await inViewport(S.p, T('open-reward-history')));
  await S.p.screenshot({ path: path.join(SHOTS, 'app-rewards-320.png') });
  await go(S.p, '/rewards/featured_frame');
  ok('320×568: detalle legible', await S.p.locator(T('reward-detail-screen')).isVisible());
  await S.p.screenshot({ path: path.join(SHOTS, 'app-reward-detail-320.png') });
  await go(S.p, '/reputation/ranking');
  await S.p.locator(T('ranking-tab-discover')).click();
  await S.p.waitForTimeout(2000);
  await S.p.screenshot({ path: path.join(SHOTS, 'app-discover-320.png') });
  ok('320×568: «Descubrir» visible en su pestaña', await S.p.locator(T('discover-cupids')).isVisible());

  // ---------- Pantalla grande ----------
  const L = await login(b, CUPIDO1, devices['iPad Pro 11']);
  await go(L.p, '/rewards');
  ok('Pantalla grande: centro de recompensas', await L.p.locator(T('rewards-screen')).isVisible());
  await L.p.screenshot({ path: path.join(SHOTS, 'app-rewards-ipad.png'), fullPage: true });

  // ---------- Revocación por CLI ----------
  const sim = cli(`rewards-revoke --cupid ${(await api('GET', '/account', o1)).json.id} --reward featured_frame --reason fraud_confirmed --actor e2e11`);
  ok('Revocación sin --confirm: simulacro', /dry run|simulacro/i.test(sim), sim.trim().split('\n').pop());
  cli(`rewards-revoke --cupid ${(await api('GET', '/account', o1)).json.id} --reward featured_frame --reason fraud_confirmed --actor e2e11 --confirm`);
  const rv = (await api('GET', '/cupid/rewards/featured_frame', o1)).json;
  ok('Revocada con motivo general (sin detalle de seguridad)', rv.reward.state === 'revoked' && rv.grants[0].revokeReason === 'integrity_review', JSON.stringify(rv.grants[0]?.revokeReason));
  cli('reprocess --all --actor e2e11');
  const rv2 = (await api('GET', '/cupid/rewards/featured_frame', o1)).json;
  ok('Reprocesar no la reconcede', rv2.reward.state === 'revoked' && rv2.grants.length === 1);
  const disc2 = await api('GET', '/cupid/discover', c1);
  const withoutFrame = (disc2.json.sections || []).flatMap((s) => s.items).filter((i) => !i.recognitions.includes('public_frame'));
  ok('La marca revocada desaparece al momento de lo público (solo esa tarjeta)', withoutFrame.length === 1, String(withoutFrame.length));

  await b.close();
  const log = fs.existsSync(process.env.API_LOG || '') ? fs.readFileSync(process.env.API_LOG, 'utf8') : '';
  if (log) ok('El registro de la API no contiene errores 500', !/ 500 |Traceback/.test(log));
  const failed = R.filter(([pass]) => !pass).length;
  console.log(`\n${R.length - failed}/${R.length} comprobaciones OK`);
  process.exit(failed ? 1 : 0);
})();
