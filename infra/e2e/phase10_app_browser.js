// Fase 10 — prueba EMULADA (Chromium) del export web contra la API real: reputación, insignias,
// feedback y ranking.
// Preparación (BD propia `cupid_e2e10`, ver docs/phases/10-ranking-levels-badges.md):
//   connections-scenario PRE_ACCEPT=Lucía con SYNTHETIC_PASSWORD (exportada también aquí);
//   API en 127.0.0.1:8000 sobre cupid_e2e10 con REPUTATION_INTERVAL_SECONDS=0 (el guion procesa con
//   la CLI); export web en localhost:8081 (EXPO_PUBLIC_API_URL=http://localhost:8000).
// Fase A: flujos reales (match por la API, chat de ambos lados, feedback desde la app, alta en el
//   ranking desde la app). Fase B: historial de fixture (`phase10_seed.py`) + altas por la API y
//   clasificación con 6 participantes.
// Fase 13 (C-05): un bundle compilado exige EXPO_PUBLIC_APP_ENV y EXPO_PUBLIC_API_URL (si no,
// falla al arrancar). Exporta así:
//   `EXPO_PUBLIC_APP_ENV=test EXPO_PUBLIC_API_URL=http://localhost:8000 make mobile-export-web`
// Uso: node infra/e2e/phase10_app_browser.js  (capturas en docs/phases/screenshots/10/)
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const { execSync } = require('child_process');
const { chromium, devices } = require('playwright');

const API = 'http://127.0.0.1:8000/api/v1';
const ROOT = path.resolve(__dirname, '../..');
const SHOTS = path.join(ROOT, 'docs/phases/screenshots/10');
const PASS = process.env.SYNTHETIC_PASSWORD;
const DB = 'postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_e2e10';
if (!PASS) {
  console.error('Exporta SYNTHETIC_PASSWORD (la del escenario).');
  process.exit(2);
}
fs.mkdirSync(SHOTS, { recursive: true });
const HUGO = 'mm-escenario-12@example.com';
const LUCIA = 'mm-escenario-6@example.com';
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
  return { status: res.status, text, json: text ? JSON.parse(text) : null };
}
const token = async (email) =>
  (await api('POST', '/auth/login', null, { email, password: PASS })).json.tokens.accessToken;

async function login(b, email, device) {
  const c = await b.newContext({ ...device });
  const p = await c.newPage();
  p.on('pageerror', (e) => console.log('  pageerror', e.message));
  await p.goto('http://localhost:8081/', { waitUntil: 'networkidle' });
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

async function openProfile(p) {
  await p.locator(T('tab-profile')).click();
  await p.waitForTimeout(1500);
}

// Un botón está dentro de la ventana visible (acciones al alcance en 320×568).
async function inViewport(p, selector) {
  const box = await p.locator(selector).first().boundingBox();
  const vp = p.viewportSize();
  return !!box && box.y >= 0 && box.y + box.height <= vp.height + 1;
}

(async () => {
  // ---------- Fase A: flujos reales ----------
  const hugoTok = await token(HUGO);
  const feed = await api('GET', '/recommendations', hugoTok);
  const rec = (feed.json.items || []).find((i) => i.person && i.person.firstName === 'Lucía');
  const dec = rec
    ? await api('POST', `/recommendations/${rec.id}/decision`, hugoTok, { decision: 'interested', operationId: crypto.randomUUID() })
    : { status: 0, json: {} };
  let matchId = dec.json && dec.json.matchId;
  if (!matchId) matchId = ((await api('GET', '/matches', hugoTok)).json.items || [])[0]?.id; // repetición
  ok('El match nace por la segunda aceptación real (API)', !!matchId, String(dec.status));
  const luTok = await token(LUCIA);
  await api('POST', `/conversations/${matchId}/messages`, hugoTok, { clientMessageId: crypto.randomUUID(), body: 'Hola Lucía' });
  await api('POST', `/conversations/${matchId}/messages`, luTok, { clientMessageId: crypto.randomUUID(), body: 'Hola Hugo' });

  // El cliente no puede escribir su reputación: no hay ruta de escritura (405/404) y los campos extra no cambian nada.
  const c1Tok = await token(CUPIDO1);
  const forged = await api('PUT', '/cupid/reputation', c1Tok, { level: 6, badges: ['excellent_judgement'] });
  ok('No existe escritura de reputación desde el cliente', [404, 405].includes(forged.status), String(forged.status));
  const before = await api('GET', '/cupid/reputation', c1Tok);
  // Sin fila previa, la primera lectura recalcula en línea para la propia persona (frescura sin barrido).
  ok('Primera lectura: recálculo en línea (Cupido en prácticas, 3 recomendaciones)', before.json.level === 2 && before.json.stats.recommendations === 3, JSON.stringify(before.json.stats));

  const out = cli('process');
  ok('La CLI procesa la cola (captura del outbox + recálculo)', /dirty|processed|recomput|captur/i.test(out), out.trim().split('\n').pop());
  const after = await api('GET', '/cupid/reputation', c1Tok);
  ok('Tras el match: 1 conexión y la insignia «Primera conexión»', after.json.stats.connections === 1 && after.json.recentBadges.some((b) => b.id === 'first_connection'), JSON.stringify(after.json.stats));
  const leakIds = [rec && rec.id, matchId, (await api('GET', '/account', c1Tok)).json?.id].filter(Boolean);
  const bodies = [after.text, (await api('GET', '/cupid/badges', c1Tok)).text, (await api('GET', '/cupid/reputation/history', c1Tok)).text];
  ok('Las respuestas propias no contienen ids, puntuación ni datos de la pareja', bodies.every((t) => leakIds.every((id) => !t.includes(id)) && !/"score"|"mean"|Lucía|Hugo/.test(t)));

  const b = await chromium.launch();
  // Cupido1 en iPhone 13: tarjeta, pantalla de reputación, insignias y alta en el ranking (insuficiente).
  const C = await login(b, CUPIDO1, devices['iPhone 13']);
  await openProfile(C.p);
  const card = C.p.locator(T('reputation-card'));
  await card.scrollIntoViewIfNeeded().catch(() => {});
  ok('Perfil: tarjeta de reputación visible', await card.isVisible());
  const cardText = (await card.innerText()).replace(/\s+/g, ' ');
  ok('Tarjeta: nivel «Cupido en prácticas» y sin porcentajes', cardText.includes('Cupido en prácticas') && !cardText.includes('%'), cardText.slice(0, 160));
  await card.screenshot({ path: path.join(SHOTS, 'app-card.png') });
  await C.p.locator(T('open-reputation')).click();
  await C.p.waitForTimeout(1500);
  ok('Logros: medallón de nivel y lo que falta para el siguiente', await C.p.locator(T('reputation-screen')).isVisible() && (await C.p.locator(T('level-medallion')).isVisible()) && (await C.p.locator('[data-testid^="requirement-"]').count()) >= 1);
  const screenText = await C.p.locator(T('reputation-screen')).innerText();
  ok('Requisito de acierto sin cifras (pendiente) y sin «Sello»', /Acierto/.test(screenText) && !/0[.,]\d{2}/.test(screenText) && !/Sello/.test(screenText));
  await C.p.screenshot({ path: path.join(SHOTS, 'app-reputation.png'), fullPage: true });
  // R3: la participación voluntaria está en «⋯» (Ajustes de Logros).
  await C.p.locator(T('open-logros-settings')).click();
  await C.p.waitForTimeout(800);
  const toggle = C.p.locator(T('toggle-ranking'));
  await toggle.scrollIntoViewIfNeeded();
  if ((await toggle.getAttribute('aria-checked')) !== 'true') await toggle.click();
  await C.p.waitForTimeout(1500);
  await C.p.locator(T('logros-settings-close')).click();
  const status = await api('GET', '/cupid/reputation', c1Tok);
  ok('Alta voluntaria en la clasificación desde la app', status.json.ranking.participating === true);
  ok('No elegible todavía: falta nivel y resultados', status.json.ranking.missing.includes('level'), JSON.stringify(status.json.ranking.missing));
  await C.p.goto('http://localhost:8081/reputation/badges', { waitUntil: 'networkidle' });
  await C.p.waitForTimeout(1500);
  const badgeTxt = await C.p.locator(T('badge-first_connection')).innerText().catch(() => '');
  ok('Insignias: «Primera conexión» conseguida con fecha', /Primera conexión/.test(badgeTxt) && /\d{4}|dic|ene/.test(badgeTxt), badgeTxt.replace(/\s+/g, ' ').slice(0, 120));
  await C.p.screenshot({ path: path.join(SHOTS, 'app-badges.png'), fullPage: true });
  await C.p.goto('http://localhost:8081/reputation/ranking', { waitUntil: 'networkidle' });
  await C.p.waitForTimeout(1500);
  const rtext = await C.p.locator(T('ranking-screen')).innerText();
  ok('Clasificación: estado honesto con pocos participantes', /suficientes/i.test(rtext), rtext.replace(/\s+/g, ' ').slice(0, 120));
  await C.p.screenshot({ path: path.join(SHOTS, 'app-ranking-empty.png') });

  // Hugo: feedback privado en el detalle de la conexión.
  const H = await login(b, HUGO, devices['iPhone 13']);
  await H.p.goto(`http://localhost:8081/connections/${matchId}`, { waitUntil: 'networkidle' });
  await H.p.waitForTimeout(2000);
  const fb = H.p.locator(T('recommendation-feedback'));
  await fb.scrollIntoViewIfNeeded().catch(() => {});
  ok('Detalle de conexión: pregunta de feedback visible', await fb.isVisible());
  await H.p.locator(T('feedback-positive')).click();
  await H.p.waitForTimeout(1200);
  const fbApi = await api('GET', `/matches/${matchId}/recommendation-feedback`, hugoTok);
  ok('Feedback guardado como «positive» (una fila por persona)', fbApi.json.value === 'positive');
  await fb.screenshot({ path: path.join(SHOTS, 'app-feedback.png') });
  const foreign = await api('GET', `/matches/${matchId}/recommendation-feedback`, c1Tok);
  ok('Un tercero no puede leer el feedback (404 idéntico)', foreign.status === 404, String(foreign.status));

  // ---------- Fase B: clasificación con historial de fixture ----------
  execSync(`uv run python ${path.join(ROOT, 'infra/e2e/phase10_seed.py')}`, {
    cwd: path.join(ROOT, 'apps/api'),
    env: { ...CLI_ENV, DATABASE_URL: DB },
  });
  for (const email of OTHERS) {
    const t = await token(email);
    await api('PUT', '/cupid/reputation/ranking-participation', t, { participate: true });
  }
  cli('reprocess --all --actor e2e10');
  cli('ranking');
  const page = await api('GET', '/cupid/ranking?limit=3', c1Tok);
  ok('Ranking disponible con 6 participantes y paginación', page.json.available && page.json.items.length === 3 && !!page.json.nextCursor, `total=${page.json.total}`);
  ok('Ranking sin ids de cuenta ni puntuación', !/"score"|"accountId"/.test(page.text));
  const page2 = await api('GET', `/cupid/ranking?limit=3&cursor=${encodeURIComponent(page.json.nextCursor)}`, c1Tok);
  const handles = [...page.json.items, ...page2.json.items].map((i) => i.handle);
  ok('Segunda página sin repeticiones', new Set(handles).size === handles.length && page2.json.items.length >= 2);
  ok('Mi posición aparece (me)', !!page.json.me, JSON.stringify(page.json.me));
  const bad = await api('GET', '/cupid/ranking?cursor=xyz', c1Tok);
  ok('Cursor inválido ⇒ 422 invalid_cursor', bad.status === 422 && bad.json.code === 'invalid_cursor');
  const ghost = await api('GET', `/cupid/ranking/${crypto.randomUUID()}`, c1Tok);
  ok('Handle desconocido ⇒ 404 cupid_not_found', ghost.status === 404 && ghost.json.code === 'cupid_not_found');

  // iPhone SE (320×568): clasificación, mi posición y perfil público.
  const S = await login(b, CUPIDO1, { ...devices['iPhone SE'], viewport: { width: 320, height: 568 } });
  await S.p.goto('http://localhost:8081/reputation/ranking', { waitUntil: 'networkidle' });
  await S.p.waitForTimeout(2000);
  ok('320×568: primeras posiciones destacadas', (await S.p.locator('[data-testid^="ranking-top-"]').count()) === 3);
  ok('320×568: mi posición fijada y visible', await inViewport(S.p, T('ranking-me')));
  await S.p.screenshot({ path: path.join(SHOTS, 'app-ranking-320.png') });
  await S.p.locator('[data-testid^="ranking-top-"]').first().click();
  await S.p.waitForTimeout(1500);
  const pub = await S.p.locator(T('public-cupid-screen')).innerText().catch(() => '');
  ok('Perfil público: nivel e insignias, sin fotos', /Cupido/.test(pub) && (await S.p.locator(`${T('public-cupid-screen')} img`).count()) === 0, pub.replace(/\s+/g, ' ').slice(0, 120));
  await S.p.screenshot({ path: path.join(SHOTS, 'app-public-320.png') });
  await S.p.goto('http://localhost:8081/', { waitUntil: 'networkidle' });
  await S.p.waitForTimeout(1500);
  await openProfile(S.p);
  const sCard = S.p.locator(T('reputation-card'));
  await sCard.scrollIntoViewIfNeeded().catch(() => {});
  ok('320×568: tarjeta del perfil con nivel', /Cupido/.test(await sCard.innerText()));
  await sCard.screenshot({ path: path.join(SHOTS, 'app-card-320.png') });
  // Pestaña «Logros» (R3) en la barra inferior: raíz sin «Atrás»; medallón y meta a la vista.
  await S.p.locator(T('tab-reputation')).click();
  await S.p.waitForTimeout(2000);
  ok('320×568: pestaña «Logros» con el medallón y la meta arriba, sin «Atrás»',
    (await inViewport(S.p, T('level-medallion'))) && (await inViewport(S.p, T('reputation-goal'))) && (await S.p.locator(T('reputation-back')).count()) === 0);
  await S.p.screenshot({ path: path.join(SHOTS, 'app-tab-logros-320.png') });

  // Pantalla grande (iPad Pro 11).
  const L = await login(b, CUPIDO1, devices['iPad Pro 11']);
  await L.p.goto('http://localhost:8081/reputation/ranking', { waitUntil: 'networkidle' });
  await L.p.waitForTimeout(2000);
  ok('Pantalla grande: lista completa de la clasificación', (await L.p.locator('[data-testid^="ranking-entry-"]').count()) >= 6);
  await L.p.screenshot({ path: path.join(SHOTS, 'app-ranking-ipad.png') });

  // Baja voluntaria: desaparece al momento.
  await api('PUT', '/cupid/reputation/ranking-participation', c1Tok, { participate: false });
  const afterLeave = await api('GET', '/cupid/ranking?limit=50', c1Tok);
  ok('Baja voluntaria: sale de la clasificación al momento', !afterLeave.json.me && afterLeave.json.items.every((i) => !i.isMe));

  await b.close();
  const failed = R.filter(([pass]) => !pass).length;
  console.log(`\n${R.length - failed}/${R.length} comprobaciones OK`);
  process.exit(failed ? 1 : 0);
})();
