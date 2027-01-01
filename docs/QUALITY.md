# Calidad: estrategia, estado actual y avisos

> Qué se comprueba, cómo y con qué resultado **actual**. El registro detallado de cada fase (comandos, conteos, recorridos de navegador, incidencias) vive en su documento de [phases/](phases/INDEX.md). Actualizar al cerrar cada bloque de trabajo.

## 1. Qué se ejecuta

| Ámbito | Comando | Dónde |
|---|---|---|
| API: lint, formato, tipos, pruebas (PostgreSQL real, nunca SQLite) | `make check-api` | CI + local (`make services`) |
| Contratos (OpenAPI y catálogo frescos; tipos TS generados al día) | `make contracts-check` | CI + local |
| App: ESLint, Prettier, `tsc` estricto, Jest + RNTL | `make check-mobile` | CI + local |
| Build web | `make mobile-export-web` | CI + local |
| Dependencias Expo | `cd apps/mobile && npx expo-doctor` | local |
| Fotos de demo | `cd apps/mobile && npm run demo-photos:sync -- --check` | Jest |
| Navegador | Playwright (Chromium emulado con UA de iPhone); desde la Fase 3 también contra la API real; desde la Fase 4 con dos contextos (dos «dispositivos») | local / cloud, por fase |
| E2E de API | `infra/e2e/phase4_multidevice.py --phase setup|after-restart|delete` (API real + Mailpit; dos cuentas, reinicios, eliminación) · `make matchmaking-e2e` (Fase 5: motor, asignaciones, invalidación, reinicio) · `make evaluations-e2e` (Fase 6: votos, idempotencia, respaldo, invalidación, reinicio, conciliación) · `make connections-e2e` (Fase 7: aceptación mutua, match único, celebración, caducidad, retirada, consentimiento, cuenta eliminada, reinicio) | local / cloud |
| Motor de emparejamiento | `make matchmaking-simulate` (estrategias A/B/C, en memoria) · `make matchmaking-bench` (PostgreSQL real, `cupid_bench`) → [docs/matchmaking/](matchmaking/) | local / cloud, por fase |
| Personas de prueba (desarrollo) | `tests/devtools/test_people.py` (8, PostgreSQL real): correos, guardas, alcance a Cupido y «Para ti» con votos reales, limpieza y devolución de la exposición | local / cloud |
| Demo completa (desarrollo) | `tests/devtools/test_showcase.py` (4, PostgreSQL real): perfiles dentro de los límites, plan recíproco con 5 votantes externos, ranking real sin anomalías (dominio `rep-1`), carga completa por los servicios (login Argon2id, 4 matches, 22 mensajes, 8/4/4 recomendaciones, 5 en el ranking con 2 posiciones), idempotencia y limpieza | local / cloud |
| Evaluaciones | `make evaluations-reconcile` (agregados ≡ votos) · `python -m cupid_api.devtools.evaluations.simulate` (regla de respaldo, en memoria) · `make evaluations-bench` (PostgreSQL real, `cupid_bench`) → [docs/evaluations/](evaluations/) | local / cloud, por fase |
| Recomendaciones y matches | `make connections-reconcile` · `make connections-simulate` (en memoria) · `make connections-bench` (PostgreSQL real, `cupid_bench7`) → [docs/connections/](connections/) | local / cloud, por fase |
| Copias | `make backup` / `make restore DIR=…` + `make photos-check` | local, por fase |
| Seguridad | Pruebas adversariales `apps/api/tests/security/` (en `make check-api`) + revisión por fase | CI + local |
| Seguridad y moderación | `make moderation-audit-verify` (cadena de auditoría) · `make moderation-e2e` (Fase 8, `cupid_e2e8`) · `make moderation-bench` + `infra/e2e/phase8_bench.py` → [docs/trust-safety/](trust-safety/) · panel: `apps/admin/tests/admin.e2e.mjs` | local / cloud, por fase |
| Chat y tiempo real | `tests/chat/` y `tests/chat/realtime/` (uvicorn real en proceso + cliente `websockets`, en `make check-api`) · `make chat-e2e` (Fase 9, `cupid_e2e9`, con reinicio) · `infra/e2e/phase9_app_browser.js` (export web + API real, dos contextos) · `reconcile_counters` | CI + local / cloud, por fase |
| Reputación y ranking | `tests/reputation/domain/` (puro) y `tests/reputation/db/` (PostgreSQL real; en `make check-api`) · `infra/e2e/phase10_app_browser.js` (export web + API real sobre `cupid_e2e10`, con `infra/e2e/phase10_seed.py` como fixture) · `make reputation-stats` / `reputation-reprocess` | CI + local / cloud, por fase |
| Recompensas y «Descubrir» | (R3) `src/domain/logros.test.ts`, `features/{reputation,rewards}/*.test.tsx` · `tests/reputation/domain/test_rewards.py` (puro) y `tests/reputation/db/test_{rewards,spotlight,rewards_api}.py` (PostgreSQL real; en `make check-api`) · `infra/e2e/phase11_app_browser.js` (export web + API real sobre `cupid_e2e11`) · `make rewards-stats` | CI + local / cloud, por fase |
| Dispositivo físico | Batería manual del README (iPhone del propietario) | propietario |

**Emulación ≠ dispositivo.** En el entorno cloud solo hay Chromium: «emulado» significa ventana y UA de móvil en Chromium de escritorio. Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack y texto grande del sistema solo se validan en el móvil del propietario.

## 2. Estado actual

Fase 15 — batería P1–P23 (2027-01-01): **P23 Docker ✅** (imagen construida con las 8 páginas, contenedor `healthy` con Compose, `/cuenta/eliminar/` y `/legal/*` 200 en desarrollo, staging y producción, eliminación web completa dentro del contenedor con Mailpit local, fallo seguro sin las variables obligatorias); nuevo E2E `infra/e2e/phase15_readiness.py` **73/73** (P1–P6, P8–P18, P21, P22 y registros, con tiempo emulado en la BD para P4 y P22); `make e2e` completo **415/415**. Sin cambios de código de producto desde la validación final (no se repitieron `pytest` ni Jest). Pendiente: manual, dispositivo (P19), jurídica (P20) ([phases/15](phases/15-production-readiness.md#batería-p1p23-resultados-reales-2027-01-01)).

Fase 15 — validación final (2027-01-01, árbol de trabajo sin commit, tras la segunda revisión de seguridad): API Ruff (737), formato, mypy (715) ✅; `pytest` completo **2726/2726** (34 min; una pasada intermedia tuvo 1 fallo previo y dependiente de la fecha en `devtools/showcase.py`, corregido y suite repetida entera); migraciones desde BD limpia y desde `0018` con datos sembrados por el código anterior, ida y vuelta ✅; `make contracts-check` ✅; `make e2e` **342/342**; panel Playwright **26/26**; app ESLint, Prettier, `tsc`, Jest **1305/1305**. `docker build` **no ejecutado** (sin Docker). Sin proveedores reales ni dispositivo físico ([phases/15](phases/15-production-readiness.md#ejecución-final-2027-01-01-tras-todas-las-correcciones-árbol-sin-commit)).

Fase 15 — preparación para producción (2026-12-31, árbol de trabajo sin commit): API Ruff, formato (716), mypy (715) ✅; `pytest` completo **2708/2718** en la primera pasada: las 10 de `tests/devtools` fallaban por una fuga de estado de una prueba nueva (la app de producción dejaba la política de fotos global en `pre_review`); corregida, `tests/core` + `tests/devtools` **106/106**, y moderación, fase 8, E2E de pytest y privacidad repetidas tras las correcciones de la revisión de seguridad **194/194**; no se repitió la suite completa. Migración `0019` reversible sin deriva; `make contracts-check` ✅; `make e2e` **342/342**; panel Playwright 26/26. App: ESLint, Prettier, `tsc`, Jest **1305/1305** (114 suites, sin omitidas). Emulado en Chromium: eliminación web de extremo a extremo con una cuenta local. **Sin proveedores reales ni dispositivo físico** ([phases/15](phases/15-production-readiness.md#pruebas-ejecutadas-y-resultados-reales)).

Bloque 14B — teléfono y vinculación de métodos (2026-12-31, árbol de trabajo sin commit): API Ruff ✅, formato ✅, mypy (674 archivos) ✅; `pytest` completo **2647/2651** en la primera pasada (53 min): las 4 que fallaron eran aserciones exactas de la respuesta de `/auth/providers`, un `make_settings` de pruebas que usaba SMS `memory` fuera de `test` y una prueba nueva con el token de acceso caducado. Corregidas, los archivos afectados pasan **446/446** (identity, safety/evasión, matchmaking/ops, review2/production_config); no se repitió la suite completa. Pruebas nuevas: `test_phone.py` (45), `test_methods_linking.py` (20), `test_sms_adapters.py` (15), evasión con teléfono (1). `make contracts-check` ✅. App: ESLint, Prettier, `tsc`, Jest **1287 passed + 1 skipped** (114 suites; la omitida depende de la fecha y ya existía). Emulado en Chromium (API de desarrollo con `SMS_PROVIDER=file` y BD desechable): portada a 390×844 y 320×568, alta con teléfono → documentos → requisitos, nuevo inicio con el mismo número y «Métodos de acceso» ✅. **Ningún SMS real ni proveedor contratado; sin dispositivo físico.**

Fase 14 — autenticación real, retirada de la demo y cuentas de prueba (2026-12-30, árbol de trabajo sin commit): `make check` ✅ salida 0 — API Ruff, formato (687), mypy (667), `pytest` **2570/2570**; `make contracts-check` ✅; app ESLint, Prettier, `tsc`, Jest **1250/1250** (111 suites). `expo export --platform web` ✅ (5,4 MB, sin textos ni fotos de la demo). **Sin proveedores reales** (SMTP, Google y Apple solo con dobles en las pruebas), **sin correos reales**, E2E de API `make e2e` ✅ 342/342; recorrido de acceso emulado en Chromium 320×568 ✅; sin dispositivo físico ([phases/14](phases/14-real-auth-and-demo-removal.md)).

R3 — pestaña «Logros» (2026-12-29, árbol de trabajo sin commit): app Prettier, ESLint y `tsc` ✅, Jest **1300/1300** (112 suites); API Ruff, formato y mypy ✅, `pytest` **2538/2538** (en dos tandas por el límite de tiempo del entorno) y `make contracts-check` ✅; `expo export --platform web` ✅; vista emulada en Chromium a 320×568, 375×812, 390×844 y 400×860 con la demo completa. E2E de navegador de las Fases 10–11 adaptados pero **no ejecutados**; dispositivo físico **no probado** ([phases/R3](phases/R3-ranking-rewards-redesign-proposal.md)).

S1 — perfil simplificado y frases de Cupido (2026-12-28, árbol de trabajo sin commit): API Ruff + formato (678) + mypy (660) ✅, `pytest` completo **2534/2534** (base limpia en `HEAD`: 2450/2450), `make contracts-check` ✅; app `tsc`, ESLint, Prettier ✅, Jest **1283/1283** (111 suites; base 1293/110: se retiraron pruebas de funciones eliminadas y se añadieron las nuevas), `expo export --platform web` ✅; vista de la demo emulada en Chromium a 320×568 y 390×844. **Sin llamadas reales a ningún LLM** (proveedor simulado). E2E de `infra/` y dispositivo físico **no ejecutados** ([phases/S1](phases/S1-simplified-profile-and-quips.md)).

Rediseño R2 (2026-12-27, solo app móvil): `make check-mobile` ✅ ESLint, Prettier, `tsc`, Jest **1293/1293** (110 suites, bloques 1–3); revisión visual en Chromium emulado ([phases/R2](phases/R2-verbena-implementation.md)). La API no cambió.

Última ejecución: **2026-12-25, Fase 13: hardening y preparación para beta** (entorno cloud, árbol de trabajo sin commit). Tabla completa en [phases/13 §Resultados reales](phases/13-hardening-beta-readiness.md#resultados-reales).

| Comprobación | Resultado |
|---|---|
| `make check-api` | ✅ Ruff, formato (655), mypy (639). Suite completa **2449 passed, 1 failed** → fallo de fixture corregido y `tests/devtools` repetido 64/64 |
| `make contracts-check` | ✅ |
| `make check-mobile` | ✅ ESLint, Prettier, `tsc`, Jest **1288/1288** (109 suites) |
| Migraciones | ✅ `0013_hardening` sin deriva; reversible (`test_migration_0013`) |
| E2E de API (`make e2e`) | ✅ Fases 4–8 + chat (342 comprobaciones); recorrido completo `tests/e2e` 9/9 (desde la Fase 15 también `phase15`: 415 en total) |
| Carga (`make load-test`) | medido en un proceso: ~50–57 req/s, p95 3 s / 10 s / 23 s a 100 / 250 / 500 usuarios ([RESULTS](../infra/load/RESULTS.md)) |
| CI en GitHub | ⏳ no ejecutada (sin push); nuevo job `e2e` |
| **Emulado** (Chromium, Fases 8–12, panel) | ⏸ no repetido en la Fase 13 |
| **Dispositivo físico** | ⏳ checklist de la Fase 13 y baterías N1–N22, W1–W14, G1–G16 |

Desde la Fase 13 las pruebas exigen `APP_ENV=test` (lo fija `tests/conftest.py`) y se niegan a usar una BD cuyo nombre no contenga `test`.

Evolución: Fase 1 → 31 app / 26 API · 1B → 99 / 26 · 1C → 174 / 26 · 2 → 393 / 167 · 2 (revisión final) → 397 / 189 · 2E → 601 / 243 · 3 → 768 / 792 · 4 → 836 / 926 (837 tras `8b4d865`) · 5 → 869 / 1161 · 6 → 926 / 1480 · 7 → 998 / 1770 · 8 → 1033 / 1965 · 9 → 1123 / 2088 · 10 → 1170 / 2199 · 11 → 1199 / 2248 · 12 → 1273 / 2380+ · 13 → 1288 / 2450 · S1 → 1283 / 2534 · R3 → 1300 / 2538 · 14 → 1250 / 2570 · 14B → 1287 / 2651 · 15 → 1305 / 2726.

## 3. Validaciones pendientes (requieren dispositivo o red real)

- Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack, texto grande del sistema, gesto táctil frente a scroll (todas las fases).
- `docker build` con el `Dockerfile` original y sin la CA del proxy del entorno cloud (lo cubre la CI; en P23 se compiló con la CA solo en la etapa builder y `docker compose build` funcionó con el original gracias a la caché).
- Batería manual de la fase activa (README, «Batería manual Fase 12», N1–N22), W1–W14 de la Fase 11, G1–G16 de la Fase 10, M1–M17 de la Fase 9 sin registro individual y regresión S1–S24 ([phases/08, anexo](phases/08-trust-safety-and-moderation.md)), R1–R20 ([phases/07, anexo](phases/07-recommendations-and-matches.md)), V1–V21 ([phases/06, anexo](phases/06-community-evaluations.md)), Q1–Q21 ([phases/05, anexo](phases/05-matchmaking-engine.md)), P1–P24 ([phases/04, anexo](phases/04-profile-persistence-and-storage.md)) y A1–A27 ([phases/03, anexo](phases/03-identity-and-authentication.md)).
- Notificaciones: push real con *development build* y credenciales (permiso, primer plano, segundo plano, app cerrada, arranque en frío, `DeviceNotRegistered`, recibos), canales de Android, bandeja al cambiar de cuenta, VoiceOver en la campana y el centro.
- Recompensas: celebración y centro con VoiceOver y texto grande, interruptor de Descubrir en Safari y Expo Go, caducidad real de una ventana de 14/30 días; recalibrar topes de Descubrir con datos reales.
- Chat: teclado de iOS y zona segura con el compositor, `wss://` por `tailscale serve`, reconexión al volver de segundo plano y con red móvil, VoiceOver en burbujas, Expo Go sin `Origin`, dos dispositivos reales a la vez; carga con muchos sockets.
- Seguridad: hojas de bloquear/denunciar con VoiceOver y texto grande, pantalla de cuenta suspendida y apelación en el iPhone; panel `/admin/` en Safari por la tailnet; reautenticación con un navegador real; repetir el benchmark en reposo.
- Conexiones: pantalla de match con «reducir movimiento», confirmación de finalizar, cola de decisiones con red cortada en el iPhone; recalibrar la caducidad con datos reales.
- Evaluaciones: gesto, animación, háptica y reintentos con red cortada en el iPhone; recalibrar umbrales con datos reales.
- Motor: rendimiento en el hardware de destino, detrás de HTTP y con varios *workers*, antes de abrir a usuarios externos.
- Fotos: selector nativo en iOS/Android (HEIC entregado como JPEG), subida por red móvil, cancelación real.
- Fase 15: validación **manual** de P1–P18, P21 y P22 en app y panel, P19 en dispositivo y P20 jurídica ([phases/15](phases/15-production-readiness.md#batería-p1p23-resultados-reales-2027-01-01)); MFA con una app TOTP real; eliminación web en Safari real; correo y SMS reales cuando se contraten.
- Identidad: Safari con cookie `Secure` por HTTPS (Tailscale), Keychain real (SecureStore) en Expo Go, Apple/Google con credenciales reales.

## 4. `npm audit` (apps/mobile) — clasificación

Resultado (2026-12-25): **29 avisos: 22 moderados y 7 altos; 0 críticos.** Los 22 moderados son los de antes (2 librerías raíz, abajo). Los **7 altos son avisos nuevos** publicados sobre versiones que ya estaban en el lockfile (la Fase 12 solo añade `expo-notifications`, `expo-application`, `badgin`, `abort-controller` y `event-target-shim`, ninguno afectado):

- `parse5` (DoS con pares sustitutos) → `jsdom`, `@types/jsdom`, `jest-environment-jsdom`, `jest-expo`: solo pruebas; no entra en la app. Aplicabilidad baja (HTML propio de las pruebas).
- `css-select`/`css-what`/`domutils` (coste cuadrático o desbordamiento con selectores o documentos muy anidados) → `react-native-svg`: **sí** entra en la app, pero solo procesa SVG propios del paquete (iconos e ilustraciones), nunca SVG de usuarios. Aplicabilidad baja. Revisar al actualizar `react-native-svg` con el SDK.

| Librería raíz | Avisos (GHSA) | Llega a través de | ¿Se incluye en la app? | Aplicabilidad real |
|---|---|---|---|---|
| `glob` | GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c, GHSA-c6wh-w8c3-cv3g | `jest`, `jest-expo`, `babel-plugin-istanbul` (pruebas y cobertura) | No (solo herramientas de desarrollo) | Baja: los patrones los define el propio proyecto, no entradas de usuarios. |
| `minimatch` | GHSA-g3hv-75wg-m249 (ReDoS), GHSA-c859-jr93-m5j4 | `@expo/fingerprint` (CLI de Expo, tiempo de build) y herramientas de pruebas | No | Baja: se ejecuta en la máquina del desarrollador/CI con patrones propios. |

La «corrección» que propone `npm audit fix --force` es **bajar** `expo` a 52 y `jest-expo` a 56 (cambios de versión mayor que rompen el SDK 58). **Decisión:** no aplicar; no se fuerzan `overrides` sobre dependencias internas de Expo. Revisar en cada actualización de SDK (`npx expo install --check`) y antes de la beta (Fase 13).
