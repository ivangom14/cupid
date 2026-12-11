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
| E2E de API | `infra/e2e/phase4_multidevice.py --phase setup|after-restart|delete` (API real + Mailpit; dos cuentas, reinicios, eliminación) | local / cloud |
| Copias | `make backup` / `make restore DIR=…` + `make photos-check` | local, por fase |
| Seguridad | Pruebas adversariales `apps/api/tests/security/` (en `make check-api`) + revisión por fase | CI + local |
| Dispositivo físico | Batería manual del README (iPhone del propietario) | propietario |

**Emulación ≠ dispositivo.** En el entorno cloud solo hay Chromium: «emulado» significa ventana y UA de móvil en Chromium de escritorio. Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack y texto grande del sistema solo se validan en el móvil del propietario.

## 2. Estado actual

Última ejecución: **2026-12-11, Fase 4: cierre** (entorno cloud; `make check` con salida 0; **sin commit**, pendiente de autorización). Detalle en [phases/04](phases/04-profile-persistence-and-storage.md).

| Comprobación | Resultado |
|---|---|
| `make check-api` | ✅ Ruff, mypy estricto (`src` + `tests`), pytest **926 passed, 0 skipped**. PostgreSQL 16 + PostGIS reales; incluye `tests/profiles/`, `tests/photos/`, `tests/security/phase4/` (revisión D) y `test_request_hardening.py` |
| `make contracts-check` | ✅ OpenAPI (con `/me/*`, `/catalog/localities`, `/media`) y tipos TS al día; 109 casos de validación compartidos |
| `make check-mobile` | ✅ ESLint, Prettier, `tsc`, Jest **836/836** (76 suites) |
| Export web | ✅ (`EXPO_PUBLIC_API_URL=http://localhost:8000`) |
| Migraciones | ✅ `base→head→base→head`, `0002→0003→0002`, subida desde 0002 con datos, `alembic check` sin deriva |
| Revisión de seguridad D (Fase 4) | 10 hallazgos (F-01…F-10), todos corregidos y convertidos en pruebas de regresión |
| **E2E real de API** (uvicorn + PostgreSQL + Mailpit) | ✅ `setup` 49/49 → reinicio de API y PostgreSQL → `after-restart` 4/4 → `delete` 10/10 (repetido tras las correcciones de D) |
| **Emulado** · Playwright Chromium contra la API real | ✅ asistente completo con consentimiento, municipio y 2 fotos con encuadre; reanudación del borrador; segundo contexto (iPhone 13) ve los mismos datos; recarga; demo sin llamadas a `/me` |
| **Docker real** | ✅ Mailpit en Compose; imagen de la API construida (con la CA del proxy inyectada en una copia temporal) y arrancada; copia y restauración en modo mixto (BD en Docker + fotos en disco) probadas en un proyecto Compose aparte |
| Rendimiento | Medido solo el procesado de fotos (~730 ms y ~340 MB por JPEG de 12 MP). **Sin pruebas de carga** |
| **WebKit / Safari real** · Expo Go · selector nativo (HEIC) · SecureStore real · Tailscale real | ❌ no probados (no disponibles en el contenedor) |
| CI de GitHub | ⏳ pendiente (sin commit) |
| **Dispositivo físico** | ⏳ pendiente: batería P1–P24 del README (y A1–A27) |

Evolución: Fase 1 → 31 app / 26 API · 1B → 99 / 26 · 1C → 174 / 26 · 2 → 393 / 167 · 2 (revisión final) → 397 / 189 · 2E → 601 / 243 · 3 → 768 / 792 · 4 → 836 / 926.

## 3. Validaciones pendientes (requieren dispositivo o red real)

- Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack, texto grande del sistema, gesto táctil frente a scroll (todas las fases).
- `docker build apps/api` con el `Dockerfile` original fuera del entorno cloud (lo cubre la CI).
- Batería manual de la fase activa (README, «Batería manual Fase 4») y regresión A1–A27 ([phases/03, anexo](phases/03-identity-and-authentication.md)).
- Fotos: selector nativo en iOS/Android (HEIC entregado como JPEG), subida por red móvil, cancelación real.
- Identidad: Safari con cookie `Secure` por HTTPS (Tailscale), Keychain real (SecureStore) en Expo Go, Apple/Google con credenciales reales.

## 4. `npm audit` (apps/mobile) — clasificación

Resultado: **22 avisos, todos de gravedad moderada; 0 bajos, 0 altos, 0 críticos.** Los 22 paquetes listados derivan de **2 librerías raíz**:

| Librería raíz | Avisos (GHSA) | Llega a través de | ¿Se incluye en la app? | Aplicabilidad real |
|---|---|---|---|---|
| `glob` | GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c, GHSA-c6wh-w8c3-cv3g | `jest`, `jest-expo`, `babel-plugin-istanbul` (pruebas y cobertura) | No (solo herramientas de desarrollo) | Baja: los patrones los define el propio proyecto, no entradas de usuarios. |
| `minimatch` | GHSA-g3hv-75wg-m249 (ReDoS), GHSA-c859-jr93-m5j4 | `@expo/fingerprint` (CLI de Expo, tiempo de build) y herramientas de pruebas | No | Baja: se ejecuta en la máquina del desarrollador/CI con patrones propios. |

La «corrección» que propone `npm audit fix --force` es **bajar** `expo` a 52 y `jest-expo` a 56 (cambios de versión mayor que rompen el SDK 58). **Decisión:** no aplicar; no se fuerzan `overrides` sobre dependencias internas de Expo. Revisar en cada actualización de SDK (`npx expo install --check`) y antes de la beta (Fase 13).
