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
| E2E de API | `infra/e2e/phase4_multidevice.py --phase setup|after-restart|delete` (API real + Mailpit; dos cuentas, reinicios, eliminación) · `make matchmaking-e2e` (Fase 5: motor, asignaciones, invalidación, reinicio) · `make evaluations-e2e` (Fase 6: votos, idempotencia, respaldo, invalidación, reinicio, conciliación) | local / cloud |
| Motor de emparejamiento | `make matchmaking-simulate` (estrategias A/B/C, en memoria) · `make matchmaking-bench` (PostgreSQL real, `cupid_bench`) → [docs/matchmaking/](matchmaking/) | local / cloud, por fase |
| Evaluaciones | `make evaluations-reconcile` (agregados ≡ votos) · `python -m cupid_api.devtools.evaluations.simulate` (regla de respaldo, en memoria) · `make evaluations-bench` (PostgreSQL real, `cupid_bench`) → [docs/evaluations/](evaluations/) | local / cloud, por fase |
| Copias | `make backup` / `make restore DIR=…` + `make photos-check` | local, por fase |
| Seguridad | Pruebas adversariales `apps/api/tests/security/` (en `make check-api`) + revisión por fase | CI + local |
| Dispositivo físico | Batería manual del README (iPhone del propietario) | propietario |

**Emulación ≠ dispositivo.** En el entorno cloud solo hay Chromium: «emulado» significa ventana y UA de móvil en Chromium de escritorio. Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack y texto grande del sistema solo se validan en el móvil del propietario.

## 2. Estado actual

Última ejecución: **2026-12-13, Fase 6: cierre** (entorno cloud; `make check` con salida 0; commit `53ae7ad`). Detalle en [phases/06](phases/06-community-evaluations.md).

| Comprobación | Resultado |
|---|---|
| `make check-api` | ✅ Ruff, mypy estricto, pytest **1480 passed, 0 skipped**. PostgreSQL 16 + PostGIS reales; incluye `tests/evaluations/` (dominio puro, registro, concurrencia, agregados ≡ `replay`, ciclos, migración), `tests/security/phase6/` (revisión D1) y `tests/devtools/` |
| `make contracts-check` | ✅ OpenAPI (con `/cupid/assignments/{id}/evaluation`, `/cupid/activity`, `/cupid/evaluations*`; sin `preview-skip`) y tipos TS al día |
| `make check-mobile` | ✅ ESLint, Prettier, `tsc`, Jest **926/926** (81 suites; 2026-12-19, tras el ajuste de «sin parejas») |
| Export web | ✅ |
| `npx expo-doctor` | ⚠️ 19/20, igual que en la Fase 5 (sin cambios de dependencias) |
| Migraciones | ✅ `0006_evaluations` reversible, `alembic check` sin deriva |
| Revisión de seguridad D1 (Fase 6) | 0 hallazgos medios o altos; D1-01 y D1-02 (bajos) corregidos con pruebas; riesgos residuales en phases/06 |
| **E2E real de la Fase 6** (uvicorn + PostgreSQL) | ✅ 61/61 |
| **E2E real de la Fase 5** (sin `preview-skip`) | ✅ 34/34 |
| **Emulado** · Playwright Chromium (iPhone 13) contra la API real | ✅ 13/13: el tutorial no vota; pareja real; Flechazo y «No encajan» con un `operationId` por asignación; «Mi actividad» del servidor tras recargar y en otro contexto; sin Cupido para «solo busca»; demo sin `/cupid` |
| Simulaciones del respaldo | ✅ `sup-1` con 30×10: falsos positivos 2,7 %, falsos negativos 9,3 % (datos sintéticos; [simulations.md](evaluations/simulations.md)) |
| Rendimiento | ✅ de 1.000 a 1.000.000 de votos; voto p50 ≈ 34 ms sin crecer con el volumen; conciliación final limpia (82.717 ciclos). **Sin cifras de capacidad** ([performance.md](evaluations/performance.md)) |
| **WebKit / Safari real** · Expo Go · Tailscale real | ❌ no probados (no disponibles en el contenedor) |
| CI de GitHub | ✅ `53ae7ad` (API, móvil y Docker) |
| **Dispositivo físico** | ⏳ pendiente: batería V1–V21 del README |

Evolución: Fase 1 → 31 app / 26 API · 1B → 99 / 26 · 1C → 174 / 26 · 2 → 393 / 167 · 2 (revisión final) → 397 / 189 · 2E → 601 / 243 · 3 → 768 / 792 · 4 → 836 / 926 (837 tras `8b4d865`) · 5 → 869 / 1161 · 6 → 926 / 1480.

## 3. Validaciones pendientes (requieren dispositivo o red real)

- Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack, texto grande del sistema, gesto táctil frente a scroll (todas las fases).
- `docker build apps/api` con el `Dockerfile` original fuera del entorno cloud (lo cubre la CI).
- Batería manual de la fase activa (README, «Batería manual Fase 6», V1–V21) y regresión Q1–Q21 ([phases/05, anexo](phases/05-matchmaking-engine.md)), P1–P24 ([phases/04, anexo](phases/04-profile-persistence-and-storage.md)) y A1–A27 ([phases/03, anexo](phases/03-identity-and-authentication.md)).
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
