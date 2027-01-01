// E2E del panel de moderación contra una API REAL (uvicorn + PostgreSQL `cupid_e2e8c2`).
// Preparación: SYNTHETIC_PASSWORD=<clave> apps/admin/tests/setup-e2e.sh · Ejecución: SYNTHETIC_PASSWORD=<la misma> node apps/admin/tests/admin.e2e.mjs
// Cuentas sintéticas del escenario: mm-escenario-20 (supervisora A), -17 (supervisora B),
// -19 (moderadora), -18 (sin rol). Contraseña: SYNTHETIC_PASSWORD del setup.
import { spawn, execFileSync } from 'node:child_process';
import { createHmac, randomBytes } from 'node:crypto';
import { createRequire } from 'node:module';
import { mkdirSync } from 'node:fs';
import zlib from 'node:zlib';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
let pw;
try {
  pw = require('playwright');
} catch {
  pw = require('/opt/node22/lib/node_modules/playwright');
}
const here = dirname(fileURLToPath(import.meta.url));
const API_DIR = resolve(here, '../../api');
const SHOTS = resolve(here, '../../../docs/phases/screenshots/08');
mkdirSync(SHOTS, { recursive: true });

const PORT = 8098;
const ORIGIN = `http://127.0.0.1:${PORT}`;
const DB = 'postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_e2e8c2';
const PASSWORD = process.env.SYNTHETIC_PASSWORD;
if (!PASSWORD) {
  console.error('Exporta SYNTHETIC_PASSWORD (la misma que en setup-e2e.sh).');
  process.exit(2);
}
const ENV = {
  ...process.env,
  DATABASE_URL: DB,
  APP_ENV: 'development',
  // Fase 13 (B-03): secreto aleatorio por ejecución.
  AUTH_TOKEN_SECRET: randomBytes(48).toString('base64url'),
  EMAIL_BACKEND: 'console',
  CORS_ORIGINS: JSON.stringify([ORIGIN]),
  ADMIN_PANEL_ENABLED: 'true',
  AUTH_COOKIE_SECURE: 'false',
  SYNTHETIC_PASSWORD: PASSWORD,
};

const results = [];
let failures = 0;
async function step(name, fn) {
  try {
    await fn();
    results.push(['ok', name]);
    console.log(`  ok   ${name}`);
  } catch (e) {
    failures++;
    results.push(['FAIL', name, String(e.message || e).split('\n')[0]]);
    console.log(`  FAIL ${name}\n       ${String(e.message || e).split('\n').slice(0, 4).join('\n       ')}`);
  }
}
function assert(cond, msg) {
  if (!cond) throw new Error(msg);
}

const psql = (sql) => execFileSync('psql', [DB.replace('+psycopg', ''), '-At', '-c', sql], { encoding: 'utf8' }).trim();
const idOf = (n) => psql(`select id from accounts where email='mm-escenario-${n}@example.com'`);
const cli = (...args) =>
  execFileSync('uv', ['run', 'python', '-m', 'cupid_api.modules.moderation.cli', ...args], { cwd: API_DIR, env: ENV, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
const tryCli = (...args) => {
  try {
    cli(...args);
  } catch {
    /* ya no estaba concedido */
  }
};

// TOTP (RFC 6238, SHA-1, 6 dígitos, 30 s) solo para la prueba.
function totp(base32) {
  const bits = [...base32].map((c) => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(c).toString(2).padStart(5, '0')).join('');
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const mac = createHmac('sha1', key).update(counter).digest();
  const at = mac[mac.length - 1] & 0xf;
  return String((mac.readUInt32BE(at) & 0x7fffffff) % 1_000_000).padStart(6, '0');
}

// ------------------------------------------------------------------ servidor
const server = spawn('uv', ['run', 'uvicorn', 'cupid_api.main:app', '--host', '127.0.0.1', '--port', String(PORT)], { cwd: API_DIR, env: ENV, stdio: ['ignore', 'pipe', 'pipe'] });
let serverLog = '';
server.stdout.on('data', (d) => (serverLog += d));
server.stderr.on('data', (d) => (serverLog += d));
async function waitForServer() {
  for (let i = 0; i < 120; i++) {
    try {
      const r = await fetch(`${ORIGIN}/admin/`);
      if (r.ok) return;
    } catch {
      /* aún no */
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`API no disponible:\n${serverLog.slice(-1500)}`);
}

// ------------------------------------------------------------------ helpers de UI
const SUP_A = { n: 20, role: 'supervisor' };
const SUP_B = { n: 17, role: 'supervisor' };
const MOD = { n: 19, role: 'moderator' };
const NOROLE = { n: 18 };

async function newPage(browser, { width = 1280, height = 900 } = {}) {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, locale: 'es-ES' });
  const page = await context.newPage();
  page.violations = [];
  page.consoleErrors = [];
  page.on('console', (m) => {
    if (m.type() === 'error') page.consoleErrors.push(m.text());
  });
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (e) => {
      (window.__csp = window.__csp || []).push(`${e.violatedDirective} ${e.blockedURI}`);
    });
  });
  return page;
}
async function signIn(page, who, password = PASSWORD) {
  await page.goto(`${ORIGIN}/admin/`);
  await page.getByLabel('Correo electrónico').fill(`mm-escenario-${who.n}@example.com`);
  await page.getByLabel('Contraseña').fill(password);
  await page.getByRole('button', { name: 'Iniciar sesión' }).click();
}
const shot = (page, name, opts = {}) => page.screenshot({ path: `${SHOTS}/admin-${name}.png`, ...opts });
const nav = (page, name) => page.getByRole('navigation', { name: 'Secciones' }).getByRole('link', { name, exact: true });
async function cspClean(page, label) {
  const v = await page.evaluate(() => window.__csp || []);
  assert(v.length === 0, `${label}: violaciones CSP ${JSON.stringify(v)}`);
}

// PNG sintético de 64×80 (degradado; nunca una persona real) para las pruebas con foto simulada.
function makePng(w = 64, h = 80) {
  const crc = (buf) => {
    let c = ~0;
    for (const b of buf) {
      c ^= b;
      for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1));
    }
    return ~c >>> 0;
  };
  const chunk = (type, data) => {
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length);
    const body = Buffer.concat([Buffer.from(type), data]);
    const sum = Buffer.alloc(4);
    sum.writeUInt32BE(crc(body));
    return Buffer.concat([len, body, sum]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0);
  ihdr.writeUInt32BE(h, 4);
  ihdr.set([8, 2, 0, 0, 0], 8);
  const rows = [];
  for (let y = 0; y < h; y++) {
    const row = Buffer.alloc(1 + w * 3);
    for (let x = 0; x < w; x++) row.set([150 + (x % 32), 140 + (y % 40), 190], 1 + x * 3);
    rows.push(row);
  }
  return Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(Buffer.concat(rows))), chunk('IEND', Buffer.alloc(0))]);
}
const PNG = makePng();

// ------------------------------------------------------------------ ejecución
async function main() {
  console.log('Preparando roles…');
  for (const w of [SUP_A, SUP_B, MOD]) {
    tryCli('revoke', idOf(w.n), 'supervisor');
    tryCli('revoke', idOf(w.n), 'moderator');
  }
  cli('grant', idOf(SUP_A.n), 'supervisor', '--note', 'e2e panel');
  cli('grant', idOf(SUP_B.n), 'supervisor', '--note', 'e2e panel');
  cli('grant', idOf(MOD.n), 'moderator', '--note', 'e2e panel');
  await waitForServer();
  const browser = await pw.chromium.launch();
  console.log(`Chromium ${browser.version()} · API ${ORIGIN}`);

  // ---------------------------------------------------------- cabeceras
  await step('el panel se sirve con CSP estricta y sin caché', async () => {
    const r = await fetch(`${ORIGIN}/admin/`);
    const csp = r.headers.get('content-security-policy') || '';
    assert(csp.includes("script-src 'self'") && csp.includes("style-src 'self'") && csp.includes('img-src') && csp.includes('blob:'), `CSP: ${csp}`);
    assert(r.headers.get('cache-control') === 'no-store', 'Cache-Control');
    assert(r.headers.get('x-frame-options') === 'DENY', 'X-Frame-Options');
    const html = await r.text();
    assert(!/<script(?![^>]*\bsrc=)[^>]*>/.test(html) && !/\sstyle=|\sonclick=/.test(html), 'HTML con código o estilos en línea');
  });

  // ---------------------------------------------------------- login y rechazo
  const page = await newPage(browser);
  await step('inicio de sesión: pantalla y error con contraseña incorrecta', async () => {
    await page.goto(`${ORIGIN}/admin/`);
    await page.getByRole('heading', { name: 'cupii · administración' }).waitFor();
    await shot(page, 'login');
    await page.getByLabel('Correo electrónico').fill(`mm-escenario-${SUP_A.n}@example.com`);
    await page.getByLabel('Contraseña').fill('contraseña-incorrecta-1');
    await page.getByRole('button', { name: 'Iniciar sesión' }).click();
    await page.getByRole('alert').filter({ hasText: 'Correo o contraseña incorrectos' }).waitFor();
  });

  await step('usuario sin rol: autenticado pero rechazado (Sin acceso)', async () => {
    const p = await newPage(browser);
    await signIn(p, NOROLE);
    await p.getByRole('heading', { name: 'Sin acceso' }).waitFor();
    await p.getByText('no tiene acceso al panel').waitFor();
    assert((await p.getByRole('navigation', { name: 'Secciones' }).count()) === 0, 'no debe mostrarse la navegación');
    await shot(p, 'sin-acceso');
    await p.context().close();
  });

  await step('supervisora: login, roles y navegación completa', async () => {
    await signIn(page, SUP_A);
    await page.getByRole('heading', { name: 'Resumen', level: 1 }).waitFor();
    assert((await page.getByTestId('roles').innerText()).includes('Supervisión'), 'rol visible');
    for (const s of ['Resumen', 'Casos', 'Apelaciones', 'Fotos', 'Cuenta', 'Auditoría', 'Estadísticas']) await nav(page, s).waitFor();
    await shot(page, 'resumen');
  });

  await step('token en memoria: nada en localStorage/sessionStorage ni cookies legibles', async () => {
    const stored = await page.evaluate(() => JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage), document.cookie]));
    assert(stored === '[[],[],""]', `almacenamiento: ${stored}`);
  });

  await step('recargar mantiene la sesión (refresh por cookie HttpOnly)', async () => {
    await page.reload();
    await page.getByRole('heading', { name: 'Resumen', level: 1 }).waitFor();
  });

  await step('resumen muestra colas con enlaces', async () => {
    await page.getByRole('link', { name: 'Casos sin asignar' }).waitFor();
    const n = await page.getByRole('table', { name: 'Casos por estado' }).count();
    assert(n === 1, 'tabla por estado');
  });

  // ---------------------------------------------------------- cola
  await step('cola de casos: filas, filtros y casos restringidos visibles para supervisión', async () => {
    await nav(page, 'Casos').click();
    await page.getByRole('heading', { name: 'Cola de casos' }).waitFor();
    const table = page.getByRole('table', { name: 'Cola de casos' });
    await table.waitFor();
    const total = await table.locator('tbody tr').count();
    assert(total >= 5, `casos en cola: ${total}`);
    assert((await table.getByText('Restringido', { exact: true }).count()) >= 1, 'caso restringido (supervisión)');
    await shot(page, 'cola', { fullPage: true });
    await page.getByLabel('Categoría').selectOption('harassment');
    await page.getByRole('button', { name: 'Filtrar' }).click();
    await page.waitForFunction(() => location.hash.includes('category=harassment'));
    await page.waitForFunction(() => [...document.querySelectorAll('tbody tr')].every((tr) => tr.textContent.includes('Acoso')));
    await page.getByLabel('Restringidos').selectOption('true');
    await page.getByLabel('Categoría').selectOption('');
    await page.getByRole('button', { name: 'Filtrar' }).click();
    await page.waitForFunction(() => [...document.querySelectorAll('tbody tr')].every((tr) => tr.textContent.includes('Restringido')) && document.querySelectorAll('tbody tr').length >= 1);
  });

  // ---------------------------------------------------------- detalle, transición, medida
  let caseHref = '';
  await step('detalle de caso (acoso): seudónimos, evidencia bajo demanda, historial', async () => {
    await page.goto(`${ORIGIN}/admin/#/casos?category=harassment`);
    const link = page.locator('tbody tr').first().getByRole('link');
    await link.waitFor();
    caseHref = await link.getAttribute('href');
    await link.click();
    await page.getByRole('heading', { level: 1, name: /^Caso / }).waitFor();
    await page.getByText(/^Denunciante \d+$/).first().waitFor();
    await page.getByRole('heading', { name: /Evidencias/ }).waitFor();
    assert((await page.locator('img').count()) === 0, 'no debe cargarse ninguna imagen automáticamente');
    await page.getByRole('button', { name: 'Ver evidencia' }).first().click();
    await page.getByRole('heading', { name: 'Historial' }).waitFor();
    await shot(page, 'caso', { fullPage: true });
  });

  await step('asignarse y pasar a «En revisión» con expectedVersion', async () => {
    if (await page.getByRole('button', { name: 'Asignármelo' }).count()) {
      await page.getByRole('button', { name: 'Asignármelo' }).click();
      await page.getByRole('button', { name: 'Cambiar estado' }).waitFor();
      await page.getByText('Yo', { exact: true }).first().waitFor();
    }
    if ((await page.getByLabel('Pasar a').count()) && (await page.getByLabel('Pasar a').locator('option[value=in_review]').count())) {
      await page.getByLabel('Pasar a').selectOption('in_review');
      await page.getByRole('button', { name: 'Cambiar estado' }).click();
      await page.getByRole('heading', { level: 1, name: /En revisión/ }).waitFor();
    }
  });

  await step('añadir nota interna', async () => {
    await page.getByLabel('Añadir nota').fill('Nota E2E: revisado el historial.');
    await page.getByRole('button', { name: 'Guardar nota' }).click();
    await page.getByText('Nota E2E: revisado el historial.').waitFor();
  });

  await step('aplicar medida: cancelar no aplica; confirmar sí (restringir contacto 1 h)', async () => {
    await page.getByLabel('Medida', { exact: true }).selectOption('restrict_contact');
    await page.getByLabel('Duración en horas').fill('1');
    await page.getByLabel('Justificación interna (obligatoria)', { exact: true }).fill('Justificación interna E2E sintética.');
    await page.getByRole('button', { name: 'Revisar y aplicar…' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('heading', { name: 'Confirmar medida' }).waitFor();
    await dialog.getByText('Restringir contacto').waitFor();
    await shot(page, 'confirmar-medida');
    await dialog.getByRole('button', { name: 'Cancelar' }).click();
    assert((await page.getByRole('button', { name: 'Revocar medida' }).count()) === 0, 'cancelar no debe aplicar nada');
    await page.getByRole('button', { name: 'Revisar y aplicar…' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Confirmar y aplicar' }).click();
    await page.getByRole('button', { name: 'Revocar medida' }).waitFor();
    await page.getByText('Restringir contacto').first().waitFor();
  });

  let subjectEmail = '';
  await step('la persona sancionada apela por la API de usuario (no suspende la medida)', async () => {
    const caseId = caseHref.split('/').pop();
    subjectEmail = psql(`select a.email from moderation_cases c join accounts a on a.id=c.subject_account_id where c.id='${caseId}'`);
    assert(subjectEmail, 'correo del sujeto sintético');
    const login = await fetch(`${ORIGIN}/api/v1/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: subjectEmail, password: PASSWORD }) });
    assert(login.ok, `login del sujeto ${login.status}`);
    const token = (await login.json()).tokens.accessToken;
    const auth = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };
    const measures = await (await fetch(`${ORIGIN}/api/v1/me/measures`, { headers: auth })).json();
    const m = measures.items.find((x) => x.kind === 'restrict_contact' && x.appealable && !x.appeal);
    assert(m, 'medida apelable');
    const ap = await fetch(`${ORIGIN}/api/v1/me/measures/${m.id}/appeal`, { method: 'POST', headers: auth, body: JSON.stringify({ statement: 'Declaración E2E sintética.', operationId: crypto.randomUUID() }) });
    assert(ap.status === 201 || ap.status === 200, `apelación ${ap.status}`);
  });

  // ---------------------------------------------------------- cuenta
  await step('cuenta: se llega por enlace desde el caso; auditada', async () => {
    await page.reload();
    await page.getByRole('link', { name: /^Cuenta [0-9a-f]{8}$/ }).first().click();
    await page.getByRole('heading', { level: 1, name: /^Cuenta / }).waitFor();
    await page.getByRole('heading', { name: /Restricciones activas \(1\)/ }).waitFor();
    await page.getByRole('heading', { name: /Medidas/ }).waitFor();
    await shot(page, 'cuenta', { fullPage: true });
    await page.goBack();
    await page.getByRole('heading', { level: 1, name: /^Caso / }).waitFor();
  });

  // ---------------------------------------------------------- apelaciones
  await step('apelaciones: la misma persona que aplicó la medida no puede resolverla; otra supervisora sí', async () => {
    await nav(page, 'Apelaciones').click();
    await page.getByRole('table', { name: 'Apelaciones' }).waitFor();
    await page.locator('tbody tr').first().getByRole('link').click();
    await page.getByRole('heading', { level: 1, name: /^Apelación / }).waitFor();
    await page.getByText('Declaración E2E sintética.').waitFor();
    await page.getByLabel('Resultado').selectOption('upheld');
    await page.getByRole('button', { name: 'Resolver apelación…' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Confirmar resolución' }).click();
    await page.getByRole('alert').filter({ hasText: 'otra persona distinta' }).waitFor();
    await shot(page, 'apelacion-conflicto');
    const apHash = await page.evaluate(() => location.hash);
    // segunda supervisora
    const p2 = await newPage(browser);
    await signIn(p2, SUP_B);
    await p2.getByRole('heading', { name: 'Resumen', level: 1 }).waitFor();
    await p2.goto(`${ORIGIN}/admin/${apHash}`);
    await p2.getByRole('heading', { level: 1, name: /^Apelación / }).waitFor();
    await shot(p2, 'apelacion');
    await p2.getByLabel('Resultado').selectOption('upheld');
    await p2.getByLabel('Nota de resolución (opcional)').fill('Estimada en E2E.');
    await p2.getByRole('button', { name: 'Resolver apelación…' }).click();
    await p2.getByRole('dialog').getByRole('button', { name: 'Confirmar resolución' }).click();
    await p2.getByRole('heading', { level: 1, name: /Estimada/ }).waitFor();
    await p2.context().close();
  });

  await step('la medida estimada queda revocada; revocación manual de otra medida con motivo', async () => {
    await page.goto(`${ORIGIN}/admin/${caseHref}`);
    await page.getByRole('heading', { level: 1, name: /^Caso / }).waitFor();
    await page.getByText('Revocada', { exact: false }).first().waitFor();
    // aplica otra restricción y la revoca con motivo
    await page.getByLabel('Medida', { exact: true }).selectOption('restrict_publish');
    await page.getByLabel('Duración en horas').fill('2');
    await page.getByLabel('Justificación interna (obligatoria)', { exact: true }).fill('Justificación interna E2E sintética.');
    await page.getByRole('button', { name: 'Revisar y aplicar…' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Confirmar y aplicar' }).click();
    await page.getByRole('button', { name: 'Revocar medida' }).waitFor();
    await page.getByLabel('Motivo de la revocación (obligatorio)').fill('Revocada en E2E.');
    await page.getByRole('button', { name: 'Revocar medida' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Revocar medida' }).click();
    await page.getByText('Revocada en E2E.').waitFor();
  });

  // ---------------------------------------------------------- auditoría y estadísticas
  await step('auditoría: lista paginada con las acciones recientes', async () => {
    await nav(page, 'Auditoría').click();
    const t = page.getByRole('table', { name: 'Registro de auditoría' });
    await t.waitFor();
    assert((await t.locator('tbody tr').count()) >= 5, 'entradas');
    await t.getByText('case.action_applied', { exact: false }).first().waitFor().catch(async () => {
      const text = await t.innerText();
      assert(/action|case|report/.test(text), 'acciones de caso en auditoría');
    });
    await shot(page, 'auditoria');
    await page.getByLabel('Recurso (tipo o tipo:id)').fill('case');
    await page.getByRole('button', { name: 'Filtrar' }).click();
    await page.waitForFunction(() => location.hash.includes('resource=case'));
  });

  await step('estadísticas: denuncias, infracciones y medidas por separado', async () => {
    await nav(page, 'Estadísticas').click();
    await page.getByRole('heading', { name: 'Denuncias recibidas' }).waitFor();
    await page.getByRole('heading', { name: 'Casos e infracciones confirmadas' }).waitFor();
    await page.getByRole('heading', { name: 'Medidas', exact: true }).waitFor();
    await page.getByLabel('Incluir datos sintéticos (desarrollo)').check();
    await page.getByRole('button', { name: 'Actualizar' }).click();
    await page.waitForFunction(() => location.hash.includes('includeSynthetic=true'));
    await page.getByRole('table', { name: 'Denuncias recibidas' }).waitFor();
    await page.waitForFunction(() => Number(document.querySelector('[role=region][aria-label="Denuncias recibidas"] tbody tr td:nth-child(2)')?.textContent) >= 6, null, { timeout: 15000 }).catch(() => {
      throw new Error('denuncias recibidas con datos sintéticos < 6');
    });
    await shot(page, 'estadisticas', { fullPage: true });
  });

  // ---------------------------------------------------------- simulaciones de respuestas (UI)
  await step('fotos (respuestas simuladas): no se cargan hasta «Mostrar foto»; se muestran como blob', async () => {
    const fakeId = '11111111-1111-4111-8111-111111111111';
    let imageRequests = 0;
    await page.route('**/api/v1/admin/photos/review*', (r) => r.fulfill({ json: { items: [{ photoId: fakeId, createdAt: new Date().toISOString(), position: 0 }], nextCursor: null } }));
    await page.route(`**/api/v1/admin/photos/${fakeId}/image*`, (r) => {
      imageRequests++;
      assert((r.request().headers()['authorization'] || '').startsWith('Bearer '), 'la foto se pide con Authorization');
      return r.fulfill({ status: 200, contentType: 'image/png', body: PNG });
    });
    await page.route(`**/api/v1/admin/photos/${fakeId}/review`, (r) => r.fulfill({ json: { photoId: fakeId, status: 'approved' } }));
    await nav(page, 'Fotos').click();
    await page.getByRole('heading', { name: 'Revisión de fotos' }).waitFor();
    await page.getByRole('button', { name: 'Mostrar foto' }).waitFor();
    assert(imageRequests === 0 && (await page.locator('img').count()) === 0, 'sin carga automática');
    await page.getByRole('button', { name: 'Mostrar foto' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Mostrar foto' }).click();
    const img = page.getByRole('img', { name: 'Foto bajo revisión' });
    await img.waitFor();
    assert((await img.getAttribute('src')).startsWith('blob:'), 'URL blob');
    assert(imageRequests === 1, 'una sola petición');
    await page.waitForFunction(() => document.querySelector('img.review-photo').naturalWidth > 0);
    await shot(page, 'fotos');
    await page.getByRole('button', { name: 'Aprobar' }).click();
    await page.getByText('Decisión registrada: aprobada').waitFor();
    await page.unroute('**/api/v1/admin/photos/review*');
    await page.goBack().catch(() => {});
  });

  await step('errores: 409 ofrece recargar; reautenticación pide volver a iniciar sesión; MFA caducada pide el código', async () => {
    await page.goto(`${ORIGIN}/admin/${caseHref}`);
    await page.getByRole('heading', { level: 1, name: /^Caso / }).waitFor();
    await page.route('**/api/v1/admin/cases/*/actions', (r) => r.fulfill({ status: 403, contentType: 'application/problem+json', body: JSON.stringify({ type: 'x', title: 'x', status: 403, detail: 'Sign in again', code: 'reauthentication_required' }) }));
    await page.getByLabel('Medida', { exact: true }).selectOption('warning');
    await page.getByLabel('Justificación interna (obligatoria)', { exact: true }).fill('Justificación interna E2E sintética.');
    await page.getByRole('button', { name: 'Revisar y aplicar…' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Confirmar y aplicar' }).click();
    await page.getByRole('alert').filter({ hasText: 'Vuelve a iniciar sesión' }).waitFor();
    await shot(page, 'reautenticacion');
    await page.unroute('**/api/v1/admin/cases/*/actions');
    await page.route('**/api/v1/admin/cases/*/notes', (r) => r.fulfill({ status: 409, contentType: 'application/problem+json', body: JSON.stringify({ type: 'x', title: 'x', status: 409, detail: 'conflict', code: 'version_conflict' }) }));
    await page.getByLabel('Añadir nota').fill('x');
    await page.getByRole('button', { name: 'Guardar nota' }).click();
    await page.getByRole('alert').filter({ hasText: 'ha cambiado' }).waitFor();
    await page.getByRole('button', { name: 'Recargar' }).waitFor();
    await page.unroute('**/api/v1/admin/cases/*/notes');
    await page.route('**/api/v1/admin/overview', (r) => r.fulfill({ status: 403, contentType: 'application/problem+json', body: JSON.stringify({ type: 'x', title: 'x', status: 403, detail: 'mfa', code: 'admin_mfa_required' }) }));
    await nav(page, 'Resumen').click();
    await page.getByRole('heading', { name: 'Verificación en dos pasos' }).waitFor();
    await page.unroute('**/api/v1/admin/overview');
    await page.reload(); // la sesión sigue: se vuelve al panel
    await page.getByRole('heading', { name: 'Resumen', level: 1 }).waitFor();
  });

  await step('MFA real: alta por CLI, pantalla de código y acceso tras verificar', async () => {
    const out = cli('mfa-enroll', '--account', idOf(SUP_B.n));
    const secret = /secret-base32: ([A-Z2-7]+)/.exec(out)[1];
    // primer acceso: factor pendiente (desarrollo no lo exige); se activa y después se pide
    const first = await newPage(browser);
    await signIn(first, SUP_B);
    await first.getByRole('heading', { name: 'Resumen', level: 1 }).waitFor();
    await first.context().close();
    psql(`update admin_mfa_factors set status='active', activated_at=now() where account_id='${idOf(SUP_B.n)}'`);
    const p = await newPage(browser);
    await signIn(p, SUP_B);
    await p.getByRole('heading', { name: 'Verificación en dos pasos' }).waitFor();
    await shot(p, 'mfa');
    await p.getByLabel('Código', { exact: true }).fill(totp(secret));
    await p.getByRole('button', { name: 'Verificar' }).click();
    await p.getByRole('heading', { name: 'Resumen', level: 1 }).waitFor();
    await cspClean(p, 'MFA');
    await p.context().close();
    cli('mfa-reset', '--account', idOf(SUP_B.n), '--confirm');
  });

  await step('sin violaciones de CSP ni errores de consola inesperados durante la sesión', async () => {
    await cspClean(page, 'sesión de supervisión');
    const unexpected = page.consoleErrors.filter((t) => !/status of (40[0-9]|409|503|403)|Failed to load resource/.test(t));
    assert(unexpected.length === 0, `consola: ${unexpected.join(' | ')}`);
  });

  // ---------------------------------------------------------- moderación (rol menor)
  await step('moderadora: sin Auditoría/Estadísticas ni casos restringidos; ruta directa rechazada', async () => {
    const p = await newPage(browser);
    await signIn(p, MOD);
    await p.getByRole('heading', { name: 'Resumen', level: 1 }).waitFor();
    assert((await nav(p, 'Auditoría').count()) === 0 && (await nav(p, 'Estadísticas').count()) === 0 && (await nav(p, 'Apelaciones').count()) === 0, 'secciones no permitidas ocultas');
    await nav(p, 'Casos').click();
    await p.getByRole('table', { name: 'Cola de casos' }).waitFor();
    const rows = await p.locator('tbody tr').allInnerTexts();
    assert(rows.length >= 3 && !rows.some((t) => t.includes('Restringido') || t.includes('menor')), 'sin casos restringidos');
    await p.goto(`${ORIGIN}/admin/#/auditoria`);
    await p.getByText('Tu rol no incluye esta sección').waitFor();
    await shot(p, 'moderadora-sin-permiso');
    await p.context().close();
  });

  // ---------------------------------------------------------- revocación del rol
  await step('revocar el rol corta el acceso en la siguiente petición', async () => {
    cli('revoke', idOf(SUP_A.n), 'supervisor');
    await nav(page, 'Casos').click();
    await page.getByRole('heading', { name: 'Sin acceso' }).waitFor({ timeout: 8000 }).catch(async (e) => {
      throw new Error(`${e.message.split('\n')[0]} · pantalla: ${(await page.locator('body').innerText()).slice(0, 300).replace(/\n/g, ' | ')}`);
    });
    await page.getByText('Tu acceso al panel ha sido retirado').waitFor();
    await shot(page, 'acceso-retirado');
    await page.getByRole('button', { name: 'Volver al inicio de sesión' }).click();
    await page.getByRole('heading', { name: 'cupii · administración' }).waitFor();
    cli('grant', idOf(SUP_A.n), 'supervisor', '--note', 'e2e panel');
  });

  await step('cerrar sesión: vuelve el login y la cookie ya no refresca', async () => {
    await signIn(page, SUP_A);
    await page.getByRole('heading', { name: 'Resumen', level: 1 }).waitFor();
    await page.getByRole('button', { name: 'Cerrar sesión' }).click();
    await page.getByText('Has cerrado la sesión.').waitFor();
    await page.reload();
    await page.getByRole('button', { name: 'Iniciar sesión' }).waitFor();
  });

  await step('pantalla estrecha (móvil): el panel sigue siendo usable', async () => {
    const p = await newPage(browser, { width: 390, height: 780 });
    await signIn(p, SUP_A);
    await p.getByRole('heading', { name: 'Resumen', level: 1 }).waitFor();
    await shot(p, 'movil');
    const overflow = await p.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    assert(!overflow, 'desbordamiento horizontal de la página');
    await p.context().close();
  });

  await browser.close();
}

try {
  await main();
} catch (e) {
  failures++;
  console.log('ERROR GENERAL', e);
} finally {
  server.kill('SIGTERM');
}
console.log(`\n${results.filter((r) => r[0] === 'ok').length} correctos, ${failures} fallos`);
process.exit(failures ? 1 : 0);
