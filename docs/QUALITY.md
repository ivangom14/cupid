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
| Evaluaciones | `make evaluations-reconcile` (agregados ≡ votos) · `python -m cupid_api.devtools.evaluations.simulate` (regla de respaldo, en memoria) · `make evaluations-bench` (PostgreSQL real, `cupid_bench`) → [docs/evaluations/](evaluations/) | local / cloud, por fase |
| Recomendaciones y matches | `make connections-reconcile` · `make connections-simulate` (en memoria) · `make connections-bench` (PostgreSQL real, `cupid_bench7`) → [docs/connections/](connections/) | local / cloud, por fase |
| Copias | `make backup` / `make restore DIR=…` + `make photos-check` | local, por fase |
| Seguridad | Pruebas adversariales `apps/api/tests/security/` (en `make check-api`) + revisión por fase | CI + local |
| Seguridad y moderación | `make moderation-audit-verify` (cadena de auditoría) · `make moderation-e2e` (Fase 8, `cupid_e2e8`) · `make moderation-bench` + `infra/e2e/phase8_bench.py` → [docs/trust-safety/](trust-safety/) · panel: `apps/admin/tests/admin.e2e.mjs` | local / cloud, por fase |
| Dispositivo físico | Batería manual del README (iPhone del propietario) | propietario |

**Emulación ≠ dispositivo.** En el entorno cloud solo hay Chromium: «emulado» significa ventana y UA de móvil en Chromium de escritorio. Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack y texto grande del sistema solo se validan en el móvil del propietario.

## 2. Estado actual

Última ejecución: **2026-12-20, Fase 8: cierre de la implementación** (entorno cloud; `make check` con salida 0; sin commit). Detalle en [phases/08](phases/08-trust-safety-and-moderation.md).

| Comprobación | Resultado |
|---|---|
| `make check-api` | ✅ Ruff, mypy estricto (462 ficheros), pytest **1965 passed, 0 skipped** (27 min 43 s; PostgreSQL 16 + PostGIS reales, `fsync` desactivado solo en el clúster de pruebas del contenedor). Incluye `tests/safety/`, `tests/moderation/` y `tests/security/phase8/` (57 adversariales) |
| `make contracts-check` | ✅ OpenAPI (`/safety/*`, `/reports*`, `/me/measures*`, `/admin/*`) y tipos TS al día |
| `make check-mobile` | ✅ ESLint, Prettier, `tsc`, Jest **1033/1033** (89 suites) |
| Export web | ✅ (`expo export --platform web`) |
| `npx expo-doctor` | No repetido (sin dependencias nuevas) |
| Migraciones | ✅ `0008_trust_safety`: instalación limpia, bajada a `0007` y nueva subida, `alembic check` sin deriva; **actualización desde la Fase 7 con datos** (escenario sembrado con el código de la Fase 7 y migrado; recuentos idénticos) |
| Revisión de seguridad D2 (Fase 8) | 7 hallazgos: D-01, D-02 y D-04 altos; D-03 medio; D-05 medio-bajo; D-06 y D-07 bajos de rendimiento. **Todos corregidos**, con regresión salvo D-06/D-07 (rendimiento, sin volver a medir) ([informe D2](phases/contracts/08-report-D2.md)) |
| **E2E real de la Fase 8** (uvicorn + PostgreSQL, roles por CLI, con reinicio) | ✅ 69/69 (`make moderation-e2e`) |
| **Emulado** · app en Chromium (iPhone 13) contra la API real | ✅ 21/21 (`infra/e2e/phase8_app_browser.js`): bloquear desde «Para ti», centro, bloqueados, normas, denuncia desde Cupido sin voto, 320×568 |
| **Emulado** · panel `/admin/` en Chromium contra la API real | ✅ 25/25 (`apps/admin/tests/admin.e2e.mjs`; foto, reautenticación, 409 y 503 simulados) |
| Rendimiento | ✅ 1k/10k/100k bloqueos: comprobación plana (`authorize_pairs` de 50 pares ≈ 10 ms, `safety_of_many` ≈ 2,4 ms). Feed, decisión y voto entre 1,2× y 1,9× la Fase 7, en una máquina cargada (no aislado). Votos hasta 1.249; sin 1M ([performance.md](trust-safety/performance.md)) |
| **WebKit / Safari real** · Expo Go · Tailscale real | ❌ no probados (no disponibles en el contenedor) |
| CI de GitHub | Sin ejecutar: no hay commit (pendiente de autorización) |
| **Dispositivo físico** | ⏳ pendiente: batería S1–S24 del README |

Evolución: Fase 1 → 31 app / 26 API · 1B → 99 / 26 · 1C → 174 / 26 · 2 → 393 / 167 · 2 (revisión final) → 397 / 189 · 2E → 601 / 243 · 3 → 768 / 792 · 4 → 836 / 926 (837 tras `8b4d865`) · 5 → 869 / 1161 · 6 → 926 / 1480 · 7 → 998 / 1770 · 8 → 1033 / 1965.

## 3. Validaciones pendientes (requieren dispositivo o red real)

- Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack, texto grande del sistema, gesto táctil frente a scroll (todas las fases).
- `docker build apps/api` con el `Dockerfile` original fuera del entorno cloud (lo cubre la CI).
- Batería manual de la fase activa (README, «Batería manual Fase 8», S1–S24) y regresión R1–R20 ([phases/07, anexo](phases/07-recommendations-and-matches.md)), V1–V21 ([phases/06, anexo](phases/06-community-evaluations.md)), Q1–Q21 ([phases/05, anexo](phases/05-matchmaking-engine.md)), P1–P24 ([phases/04, anexo](phases/04-profile-persistence-and-storage.md)) y A1–A27 ([phases/03, anexo](phases/03-identity-and-authentication.md)).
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
