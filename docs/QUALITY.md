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
| Navegador | Playwright (Chromium emulado con UA de iPhone); desde la Fase 3 también contra la API real | local / cloud, por fase |
| Seguridad | Pruebas adversariales `apps/api/tests/security/` (en `make check-api`) + revisión por fase | CI + local |
| Dispositivo físico | Batería manual del README (iPhone del propietario) | propietario |

**Emulación ≠ dispositivo.** En el entorno cloud solo hay Chromium: «emulado» significa ventana y UA de móvil en Chromium de escritorio. Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack y texto grande del sistema solo se validan en el móvil del propietario.

## 2. Estado actual

Última ejecución: **2026-12-09, Fase 3 — validación final** (entorno cloud; `make check` con salida 0; cambios publicados en la rama `claude/cupii-fase-1-dev-n21oq8`). Detalle en [phases/03](phases/03-identity-and-authentication.md).

| Comprobación | Resultado |
|---|---|
| `make check-api` | ✅ Ruff, mypy estricto, pytest **792 passed, 0 skipped** (PostgreSQL 16 real; `tests/identity/`, `tests/security/` y `tests/security/review2/` con configuración equivalente a producción, concurrencia y regresión de fases 1–2). También ✅ con el `apps/api/.env` de `make env` (pruebas herméticas) |
| `make contracts-check` | ✅ OpenAPI (con `/auth`, `/account`, `/legal`) y tipos TS al día |
| `make check-mobile` | ✅ ESLint, Prettier, `tsc`, Jest **768/768** (66 suites) |
| `expo-doctor` · export web | ✅ 20/20 · ✅ |
| Migraciones | ✅ `base→head→base→head`, `0002→0001→0002`, `alembic check` sin deriva (repetido en la validación final) |
| Dependencias | `pip-audit` (Python bloqueado): 0 vulnerabilidades conocidas · `npm audit`: sin cambios (22 moderadas de desarrollo, §4) |
| Revisiones de seguridad | D: 5 hallazgos corregidos (F-01, F-03, F-05, F-06, F-09) · E (final, independiente): 7 corregidos (E-01…E-07), cada uno con prueba de reproducción |
| **Emulado** · Playwright Chromium (UA móvil, toque) contra **API + PostgreSQL reales** | ✅ 4 recorridos: registro, verificación, requisitos, onboarding, cuenta, sesiones, cierre de sesión, recarga, recuperación, eliminación, aislamiento entre cuentas y correo sin verificar (390×844 y 320×568) |
| **Docker real** · Compose PostgreSQL + Mailpit, API (uv y contenedor) | ✅ correos de registro y recuperación entregados y leídos en Mailpit; CSRF/CORS/cookie verificados; 0 códigos en logs |
| **WebKit / Safari real** · Expo Go · SecureStore real · Tailscale real · Apple/Google reales | ❌ no probados (no disponibles en el contenedor) |
| CI de GitHub | ver el documento de fase (se comprueba tras el push) |
| **Dispositivo físico** | ⏳ pendiente: batería A1–A27 del README |

Evolución: Fase 1 → 31 app / 26 API · 1B → 99 / 26 · 1C → 174 / 26 · 2 → 393 / 167 · 2 (revisión final) → 397 / 189 · 2E → 601 / 243 · 3 → 768 / 792.

## 3. Validaciones pendientes (requieren dispositivo o red real)

- Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack, texto grande del sistema, gesto táctil frente a scroll (todas las fases).
- `docker build apps/api` con el `Dockerfile` original fuera del entorno cloud (lo cubre la CI).
- Batería manual de la fase activa (README, «Batería manual Fase 3»).
- Identidad: Safari con cookie `Secure` por HTTPS (Tailscale), Keychain real (SecureStore) en Expo Go, Apple/Google con credenciales reales.

## 4. `npm audit` (apps/mobile) — clasificación

Resultado: **22 avisos, todos de gravedad moderada; 0 bajos, 0 altos, 0 críticos.** Los 22 paquetes listados derivan de **2 librerías raíz**:

| Librería raíz | Avisos (GHSA) | Llega a través de | ¿Se incluye en la app? | Aplicabilidad real |
|---|---|---|---|---|
| `glob` | GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c, GHSA-c6wh-w8c3-cv3g | `jest`, `jest-expo`, `babel-plugin-istanbul` (pruebas y cobertura) | No (solo herramientas de desarrollo) | Baja: los patrones los define el propio proyecto, no entradas de usuarios. |
| `minimatch` | GHSA-g3hv-75wg-m249 (ReDoS), GHSA-c859-jr93-m5j4 | `@expo/fingerprint` (CLI de Expo, tiempo de build) y herramientas de pruebas | No | Baja: se ejecuta en la máquina del desarrollador/CI con patrones propios. |

La «corrección» que propone `npm audit fix --force` es **bajar** `expo` a 52 y `jest-expo` a 56 (cambios de versión mayor que rompen el SDK 58). **Decisión:** no aplicar; no se fuerzan `overrides` sobre dependencias internas de Expo. Revisar en cada actualización de SDK (`npx expo install --check`) y antes de la beta (Fase 13).
