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
| Evaluaciones | `make evaluations-reconcile` (agregados ≡ votos) · `python -m cupid_api.devtools.evaluations.simulate` (regla de respaldo, en memoria) · `make evaluations-bench` (PostgreSQL real, `cupid_bench`) → [docs/evaluations/](evaluations/) | local / cloud, por fase |
| Recomendaciones y matches | `make connections-reconcile` · `make connections-simulate` (en memoria) · `make connections-bench` (PostgreSQL real, `cupid_bench7`) → [docs/connections/](connections/) | local / cloud, por fase |
| Copias | `make backup` / `make restore DIR=…` + `make photos-check` | local, por fase |
| Seguridad | Pruebas adversariales `apps/api/tests/security/` (en `make check-api`) + revisión por fase | CI + local |
| Seguridad y moderación | `make moderation-audit-verify` (cadena de auditoría) · `make moderation-e2e` (Fase 8, `cupid_e2e8`) · `make moderation-bench` + `infra/e2e/phase8_bench.py` → [docs/trust-safety/](trust-safety/) · panel: `apps/admin/tests/admin.e2e.mjs` | local / cloud, por fase |
| Chat y tiempo real | `tests/chat/` y `tests/chat/realtime/` (uvicorn real en proceso + cliente `websockets`, en `make check-api`) · `make chat-e2e` (Fase 9, `cupid_e2e9`, con reinicio) · `infra/e2e/phase9_app_browser.js` (export web + API real, dos contextos) · `reconcile_counters` | CI + local / cloud, por fase |
| Reputación y ranking | `tests/reputation/domain/` (puro) y `tests/reputation/db/` (PostgreSQL real; en `make check-api`) · `infra/e2e/phase10_app_browser.js` (export web + API real sobre `cupid_e2e10`, con `infra/e2e/phase10_seed.py` como fixture) · `make reputation-stats` / `reputation-reprocess` | CI + local / cloud, por fase |
| Recompensas y «Descubrir» | `tests/reputation/domain/test_rewards.py` (puro) y `tests/reputation/db/test_{rewards,spotlight,rewards_api}.py` (PostgreSQL real; en `make check-api`) · `infra/e2e/phase11_app_browser.js` (export web + API real sobre `cupid_e2e11`) · `make rewards-stats` | CI + local / cloud, por fase |
| Dispositivo físico | Batería manual del README (iPhone del propietario) | propietario |

**Emulación ≠ dispositivo.** En el entorno cloud solo hay Chromium: «emulado» significa ventana y UA de móvil en Chromium de escritorio. Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack y texto grande del sistema solo se validan en el móvil del propietario.

## 2. Estado actual

Última ejecución: **2026-12-24, Fase 11: cierre de la implementación** (entorno cloud). Detalle en [phases/11](phases/11-rewards-and-visibility.md).

| Comprobación | Resultado |
|---|---|
| `make check-api` | ✅ Ruff, `ruff format` (574 ficheros), mypy estricto (573 ficheros), pytest **2248 passed, 0 failed** (30 min 28 s) (PostgreSQL 16 + PostGIS reales, con el código final). Incluye `tests/reputation/` (dominio puro + PostgreSQL: recompensas, Descubrir, API, migración) |
| `make contracts-check` | ✅ OpenAPI (rutas `/cupid/rewards*`, `/cupid/spotlight-participation`, `/cupid/discover`) y tipos TS al día |
| `make check-mobile` | ✅ ESLint, Prettier, `tsc`, Jest **1199/1199** (102 suites) |
| Migraciones | ✅ `0011_rewards`: subida, bajada y sin deriva (`test_migration`); además, ida y vuelta manual con datos (las recompensas se reconceden al volver a subir) |
| Revisión independiente C (Fase 11) | 9 hallazgos, ninguno alto: C-01, C-02, C-03, C-04, C-06, C-08, C-09 **corregidos con prueba**; C-05 y C-07 aceptados y documentados ([informe C](phases/contracts/11-report-C.md)) |
| **Emulado** · app en Chromium (iPhone 13, iPhone SE 320×568, iPad Pro 11) contra la API real | ✅ 38/38 (`infra/e2e/phase11_app_browser.js`, repetido con el código final): centro, detalle, historial, celebración única, Descubrir con topes y bloqueos, revocación por CLI, pausa, 404/422, log sin datos |
| Volumen de Descubrir y del recálculo con recompensas | ❌ no medido (sin benchmark) |
| **WebKit / Safari real** · Expo Go | ❌ no probados (no disponibles en el contenedor) |
| **Dispositivo físico** | ⏳ pendiente: baterías W1–W14 (Fase 11) y G1–G16 (Fase 10) del README |

Evolución: Fase 1 → 31 app / 26 API · 1B → 99 / 26 · 1C → 174 / 26 · 2 → 393 / 167 · 2 (revisión final) → 397 / 189 · 2E → 601 / 243 · 3 → 768 / 792 · 4 → 836 / 926 (837 tras `8b4d865`) · 5 → 869 / 1161 · 6 → 926 / 1480 · 7 → 998 / 1770 · 8 → 1033 / 1965 · 9 → 1123 / 2088 · 10 → 1170 / 2199 · 11 → 1199 / 2248.

## 3. Validaciones pendientes (requieren dispositivo o red real)

- Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack, texto grande del sistema, gesto táctil frente a scroll (todas las fases).
- `docker build apps/api` con el `Dockerfile` original fuera del entorno cloud (lo cubre la CI).
- Batería manual de la fase activa (README, «Batería manual Fase 11», W1–W14), G1–G16 de la Fase 10, M1–M17 de la Fase 9 sin registro individual y regresión S1–S24 ([phases/08, anexo](phases/08-trust-safety-and-moderation.md)), R1–R20 ([phases/07, anexo](phases/07-recommendations-and-matches.md)), V1–V21 ([phases/06, anexo](phases/06-community-evaluations.md)), Q1–Q21 ([phases/05, anexo](phases/05-matchmaking-engine.md)), P1–P24 ([phases/04, anexo](phases/04-profile-persistence-and-storage.md)) y A1–A27 ([phases/03, anexo](phases/03-identity-and-authentication.md)).
- Recompensas: celebración y centro con VoiceOver y texto grande, interruptor de Descubrir en Safari y Expo Go, caducidad real de una ventana de 14/30 días; recalibrar topes de Descubrir con datos reales.
- Chat: teclado de iOS y zona segura con el compositor, `wss://` por `tailscale serve`, reconexión al volver de segundo plano y con red móvil, VoiceOver en burbujas, Expo Go sin `Origin`, dos dispositivos reales a la vez; carga con muchos sockets.
- Seguridad: hojas de bloquear/denunciar con VoiceOver y texto grande, pantalla de cuenta suspendida y apelación en el iPhone; panel `/admin/` en Safari por la tailnet; reautenticación con un navegador real; repetir el benchmark en reposo.
- Conexiones: pantalla de match con «reducir movimiento», confirmación de finalizar, cola de decisiones con red cortada en el iPhone; recalibrar la caducidad con datos reales.
- Evaluaciones: gesto, animación, háptica y reintentos con red cortada en el iPhone; recalibrar umbrales con datos reales.
- Motor: rendimiento en el hardware de destino, detrás de HTTP y con varios *workers*, antes de abrir a usuarios externos.
- Fotos: selector nativo en iOS/Android (HEIC entregado como JPEG), subida por red móvil, cancelación real.
- Identidad: Safari con cookie `Secure` por HTTPS (Tailscale), Keychain real (SecureStore) en Expo Go, Apple/Google con credenciales reales.

## 4. `npm audit` (apps/mobile) — clasificación

Resultado: **22 avisos, todos de gravedad moderada; 0 bajos, 0 altos, 0 críticos.** Los 22 paquetes listados derivan de **2 librerías raíz**:

| Librería raíz | Avisos (GHSA) | Llega a través de | ¿Se incluye en la app? | Aplicabilidad real |
|---|---|---|---|---|
| `glob` | GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c, GHSA-c6wh-w8c3-cv3g | `jest`, `jest-expo`, `babel-plugin-istanbul` (pruebas y cobertura) | No (solo herramientas de desarrollo) | Baja: los patrones los define el propio proyecto, no entradas de usuarios. |
| `minimatch` | GHSA-g3hv-75wg-m249 (ReDoS), GHSA-c859-jr93-m5j4 | `@expo/fingerprint` (CLI de Expo, tiempo de build) y herramientas de pruebas | No | Baja: se ejecuta en la máquina del desarrollador/CI con patrones propios. |

La «corrección» que propone `npm audit fix --force` es **bajar** `expo` a 52 y `jest-expo` a 56 (cambios de versión mayor que rompen el SDK 58). **Decisión:** no aplicar; no se fuerzan `overrides` sobre dependencias internas de Expo. Revisar en cada actualización de SDK (`npx expo install --check`) y antes de la beta (Fase 13).
