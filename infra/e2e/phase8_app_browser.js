// Fase 8 — prueba EMULADA (Chromium, iPhone 13) del export web contra la API real.
// Preparación (desarrollo): BD con `connections-scenario PRE_ACCEPT=Lucía` y SYNTHETIC_PASSWORD=<clave inventada> (exportada también aquí);
// API en 127.0.0.1:8000 (`make api`); export web (`make mobile-export-web`) servido en localhost:8081.
// Fase 13 (C-05): un bundle compilado exige EXPO_PUBLIC_APP_ENV y EXPO_PUBLIC_API_URL (si no,
// falla al arrancar). Exporta así:
//   `EXPO_PUBLIC_APP_ENV=test EXPO_PUBLIC_API_URL=http://localhost:8000 make mobile-export-web`
// Uso: node infra/e2e/phase8_app_browser.js  (escribe capturas en docs/phases/screenshots/08/app-*.png)
const path = require('path');
const { chromium, devices } = require('playwright');
const SHOTS = path.resolve(__dirname, '../../docs/phases/screenshots/08');
const PASS = process.env.SYNTHETIC_PASSWORD;
if (!PASS) { console.error('Exporta SYNTHETIC_PASSWORD (la del escenario).'); process.exit(2); }
const R = [];
const ok = (name, cond, extra = '') => { R.push([!!cond, name]); console.log(cond ? 'OK  ' : 'FAIL', name, extra); };
const T = (id) => `[data-testid="${id}"]`;
async function login(b, email) {
  const c = await b.newContext({ ...devices['iPhone 13'] });
  const p = await c.newPage();
  p.calls = [];
  p.on('response', (r) => { if (r.url().includes(':8000')) p.calls.push(`${r.request().method()} ${r.url().replace('http://localhost:8000/api/v1', '')} ${r.status()}`); });
  p.on('pageerror', (e) => console.log('  pageerror', e.message));
  await p.goto('http://localhost:8081/', { waitUntil: 'networkidle' });
  await p.getByText('Ya tengo cuenta').click();
  await p.getByLabel('Correo electrónico').fill(email);
  await p.getByLabel('Contraseña', { exact: true }).fill(PASS);
  await p.getByRole('button', { name: 'Iniciar sesión' }).click();
  await p.waitForTimeout(3500);
  return { c, p };
}
const body = (p) => p.locator('body').innerText();
async function inView(p, sel, h) { const bb = await p.locator(sel).last().boundingBox(); return !!bb && bb.y >= 0 && bb.y + bb.height <= h; }
async function gotoTab(p, name) { await p.getByRole('tab', { name: new RegExp(name) }).first().click().catch(() => p.getByText(name).last().click()); await p.waitForTimeout(2500); }

(async () => {
  const b = await chromium.launch();
  // 1. Hugo bloquea a Lucía desde «Para ti» (Lucía ya había aceptado)
  let { c, p } = await login(b, 'mm-escenario-12@example.com');
  await gotoTab(p, 'Para ti');
  ok('Hugo ve a Lucía en «Para ti»', (await body(p)).includes('Lucía'));
  await p.locator(T('rec-safety-menu')).click(); await p.waitForTimeout(600);
  await p.screenshot({ path: `${SHOTS}/app-menu-para-ti.png` });
  await p.locator(T('safety-block')).click(); await p.waitForTimeout(600);
  const eff = await body(p);
  ok('Hoja de bloqueo con efectos', await p.locator(T('block-effects')).count() > 0);
  ok('La hoja no dice «te han bloqueado»', !/te han bloqueado/i.test(eff));
  await p.screenshot({ path: `${SHOTS}/app-bloquear.png` });
  await p.setViewportSize({ width: 320, height: 568 }); await p.waitForTimeout(600);
  ok('320×568: «Bloquear» visible en el pie de la hoja', await inView(p, T('block-confirm'), 568));
  await p.screenshot({ path: `${SHOTS}/app-bloquear-320.png` });
  await p.setViewportSize({ width: 390, height: 664 }); await p.waitForTimeout(400);
  await p.locator(T('block-confirm')).click();
  await p.locator(T('block-done')).waitFor({ timeout: 8000 }).catch(() => {});
  ok('Confirmación de bloqueo', await p.locator(T('block-done')).count() > 0);
  ok('Un solo POST /safety/blocks 201', p.calls.filter((x) => x.startsWith('POST /safety/blocks')).length === 1, p.calls.filter((x) => x.includes('/safety/blocks')).join('|'));
  await p.locator(T('block-finish')).click(); await p.waitForTimeout(2500);
  const after = await body(p);
  ok('Lucía desaparece de «Para ti» de Hugo', !after.includes('Lucía, '));
  await p.screenshot({ path: `${SHOTS}/app-para-ti-tras-bloquear.png` });
  // Centro de seguridad
  await p.goto('http://localhost:8081/safety', { waitUntil: 'networkidle' }); await p.waitForTimeout(2000);
  const center = await body(p);
  ok('Centro de seguridad abre', /Centro de seguridad/.test(center));
  ok('Sin botón de emergencia/GPS', !/ubicación|GPS/i.test(center));
  await p.screenshot({ path: `${SHOTS}/app-centro.png` });
  await p.goto('http://localhost:8081/safety/blocked', { waitUntil: 'networkidle' }); await p.waitForTimeout(2000);
  ok('Bloqueados lista a Lucía', (await body(p)).includes('Lucía'));
  await p.screenshot({ path: `${SHOTS}/app-bloqueados.png` });
  await p.goto('http://localhost:8081/safety/guide', { waitUntil: 'networkidle' }); await p.waitForTimeout(2000);
  const guide = await body(p);
  ok('Normas/ayuda con 112 y aviso de borrador', /112/.test(guide) && /borrador/i.test(guide));
  await p.screenshot({ path: `${SHOTS}/app-normas.png`, fullPage: true });
  await c.close();

  // 2. Lucía: Hugo ya no aparece, nada dice «bloque»
  ({ c, p } = await login(b, 'mm-escenario-6@example.com'));
  await gotoTab(p, 'Para ti');
  const lu = await body(p);
  ok('Lucía no ve a Hugo', !lu.includes('Hugo'));
  ok('Nada menciona un bloqueo', !/bloque/i.test(lu));
  await p.screenshot({ path: `${SHOTS}/app-para-ti-bloqueada.png` });
  await c.close();

  // 3. Un Cupido con pareja pendiente denuncia a una persona de su pareja: sin voto
  let hasPair = 0;
  for (const email of ['mm-escenario-0@example.com', 'mm-escenario-106@example.com', 'mm-escenario-107@example.com', 'mm-escenario-105@example.com']) {
    ({ c, p } = await login(b, email));
    const tut = p.getByText('Prueba aquí: no se guarda nada', { exact: false });
    await tut.waitFor({ timeout: 10000 }).catch(() => {});
    if (await tut.count()) {
      await p.locator(T('action-fit')).click().catch(() => {}); await p.waitForTimeout(800);
      await p.getByText('Empezar', { exact: true }).click().catch(() => {}); await p.waitForTimeout(2000);
    }
    const menu = p.locator(`${T('pair-safety-menu')}:not([disabled])`);
    await menu.waitFor({ timeout: 20000 }).catch(() => {});
    hasPair = await menu.count();
    console.log('  Cupido', email, 'pareja:', hasPair);
    if (hasPair) break;
    await c.close();
  }
  await p.screenshot({ path: `${SHOTS}/app-cupido-pareja.png` });
  ok('Un Cupido con pareja tiene el menú «⋯» activo', hasPair > 0);
  if (hasPair) {
    await p.locator(T('pair-safety-menu')).click(); await p.waitForTimeout(500);
    await p.locator(T('safety-report')).click(); await p.waitForTimeout(500);
    await p.screenshot({ path: `${SHOTS}/app-cupido-elegir-persona.png` });
    await p.locator(T('safety-pick-a')).click(); await p.waitForTimeout(1200);
    await p.locator('[data-testid^="report-reason-"]').first().click();
    await p.screenshot({ path: `${SHOTS}/app-denuncia-motivo.png` });
    await p.locator(T('report-next')).click(); await p.waitForTimeout(400);
    await p.locator(`${T('report-description')} textarea, ${T('report-description')} input, textarea${T('report-description')}, input${T('report-description')}`).first().fill('Texto de prueba sintético.');
    await p.locator(T('report-review')).click(); await p.waitForTimeout(400);
    ok('Revisión de la denuncia', await p.locator(T('report-summary')).count() > 0);
    await p.screenshot({ path: `${SHOTS}/app-denuncia-revision.png` });
    await p.setViewportSize({ width: 320, height: 568 }); await p.waitForTimeout(500);
    ok('320×568: «Enviar denuncia» visible', await inView(p, T('report-send'), 568));
    await p.setViewportSize({ width: 390, height: 664 }); await p.waitForTimeout(400);
    await p.locator(T('report-send')).click();
    await p.locator(T('report-done')).waitFor({ timeout: 8000 }).catch(() => {});
    ok('«Hemos recibido tu denuncia»', /Hemos recibido tu denuncia/.test(await body(p)));
    ok('Se ofrece bloquear (opcional)', await p.locator(T('report-then-block')).count() > 0);
    await p.screenshot({ path: `${SHOTS}/app-denuncia-recibida.png` });
    ok('Un solo POST /reports 201', p.calls.filter((x) => /^POST \/reports 201/.test(x)).length === 1, p.calls.filter((x) => x.includes('/reports')).join('|'));
    ok('Ningún voto enviado', !p.calls.some((x) => x.includes('/evaluation')));
    await p.locator(T('report-finish')).click(); await p.waitForTimeout(2000);
    await p.goto('http://localhost:8081/safety/reports', { waitUntil: 'networkidle' }); await p.waitForTimeout(2000);
    ok('Mis denuncias muestra la denuncia', /Recibida|recibida/.test(await body(p)));
    await p.screenshot({ path: `${SHOTS}/app-mis-denuncias.png` });
  }
  await c.close();
  await b.close();
  const fails = R.filter((r) => !r[0]).length;
  console.log(`\n${R.length - fails}/${R.length} OK`);
  process.exit(fails ? 1 : 0);
})();
