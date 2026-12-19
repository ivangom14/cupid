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
| Dispositivo físico | Batería manual del README (iPhone del propietario) | propietario |

**Emulación ≠ dispositivo.** En el entorno cloud solo hay Chromium: «emulado» significa ventana y UA de móvil en Chromium de escritorio. Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack y texto grande del sistema solo se validan en el móvil del propietario.

## 2. Estado actual

Última ejecución: **2026-12-19, Fase 7: cierre de la implementación** (entorno cloud; `make check` con salida 0; commit `1517ca0`). Detalle en [phases/07](phases/07-recommendations-and-matches.md).

| Comprobación | Resultado |
|---|---|
| `make check-api` | ✅ Ruff, mypy estricto (`src` y `tests`, 357 ficheros), pytest **1770 passed, 0 skipped** (19 min). PostgreSQL 16 + PostGIS reales; incluye `tests/connections/` (dominio, motor, decisiones, concurrencia, deshacer, matches, ciclo de vida, fotos, API) y `tests/security/phase7/` (99 pruebas) |
| `make contracts-check` | ✅ OpenAPI (`/recommendations*`, `/matches*`, `/cupid/impact`, `/media/connections/…`) y tipos TS al día |
| `make check-mobile` | ✅ ESLint, Prettier, `tsc`, Jest **998/998** (87 suites; repetido tras el último ajuste de UI) |
| Export web | ✅ (`expo export --platform web`) |
| `npx expo-doctor` | No repetido (sin cambios de dependencias desde la Fase 5: 19/20) |
| Migraciones | ✅ `0007_connections`: upgrade, downgrade, re-upgrade, `alembic check` sin deriva; subida desde `0006` con datos (`tests/connections/test_migration.py`, 3 pruebas añadidas tras `make check` y ejecutadas aparte) |
| Revisión de seguridad D (Fase 7) | 0 hallazgos altos; D-06 (medio, rendimiento), D-01 y D-05 (bajos) corregidos con pruebas; 3 informativos ([informe D](phases/contracts/07-report-D.md)) |
| **E2E real de la Fase 7** (uvicorn + PostgreSQL, con reinicio) | ✅ 83/83 |
| **Emulado** · Playwright Chromium (iPhone 13 y 320×568) contra la API real con el escenario | ✅ 25/25: Para ti real sin cifras ni distancia; una sola decisión; «¡Habéis conectado!» y `celebrated` una vez por persona; persistencia tras recargar y en otro contexto; descarte invisible para la otra persona; «Mi impacto» sin nombres; pies visibles a 320×568 |
| Simulaciones | ✅ 84 días × 300 personas × 3 semillas; caducidad 7/14/30 días y topes (datos sintéticos; [simulations.md](connections/simulations.md)) |
| Rendimiento | ✅ 1k/10k/100k: decisión p50 15→21 ms, creación del match 19→29 ms, 0 matches duplicados con aceptaciones simultáneas; pasada de generación con 100k (D-06) de 37 s a 6 s; **1M no ejecutado**; sin cifras de capacidad ([performance.md](connections/performance.md)) |
| **WebKit / Safari real** · Expo Go · Tailscale real | ❌ no probados (no disponibles en el contenedor) |
| CI de GitHub | `1517ca0`: móvil ✅, Docker ✅; la API se canceló por el límite de 15 min (la suite tarda ~19 min) → límite subido a 30 min · `150551d`: ✅ API (15 min 19 s), móvil y Docker |
| **Dispositivo físico** | ⏳ pendiente: batería R1–R20 del README |

Evolución: Fase 1 → 31 app / 26 API · 1B → 99 / 26 · 1C → 174 / 26 · 2 → 393 / 167 · 2 (revisión final) → 397 / 189 · 2E → 601 / 243 · 3 → 768 / 792 · 4 → 836 / 926 (837 tras `8b4d865`) · 5 → 869 / 1161 · 6 → 926 / 1480 · 7 → 998 / 1770.

## 3. Validaciones pendientes (requieren dispositivo o red real)

- Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack, texto grande del sistema, gesto táctil frente a scroll (todas las fases).
- `docker build apps/api` con el `Dockerfile` original fuera del entorno cloud (lo cubre la CI).
- Batería manual de la fase activa (README, «Batería manual Fase 7», R1–R20) y regresión V1–V21 ([phases/06, anexo](phases/06-community-evaluations.md)), Q1–Q21 ([phases/05, anexo](phases/05-matchmaking-engine.md)), P1–P24 ([phases/04, anexo](phases/04-profile-persistence-and-storage.md)) y A1–A27 ([phases/03, anexo](phases/03-identity-and-authentication.md)).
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
