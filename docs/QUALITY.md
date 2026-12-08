# Calidad: estrategia, estado actual y avisos

> Qué se comprueba, cómo y con qué resultado **actual**. El registro detallado de cada fase (comandos, conteos, recorridos de navegador, incidencias) vive en su documento de [phases/](phases/INDEX.md). Actualizar al cerrar cada bloque de trabajo.

## 1. Qué se ejecuta

| Ámbito | Comando | Dónde |
|---|---|---|
| API: lint, formato, tipos, pruebas (PostgreSQL real, nunca SQLite) | `make check-api` | CI + local (`make db-up`) |
| Contratos (OpenAPI y catálogo frescos; tipos TS generados al día) | `make contracts-check` | CI + local |
| App: ESLint, Prettier, `tsc` estricto, Jest + RNTL | `make check-mobile` | CI + local |
| Build web | `make mobile-export-web` | CI + local |
| Dependencias Expo | `cd apps/mobile && npx expo-doctor` | local |
| Fotos de demo | `cd apps/mobile && npm run demo-photos:sync -- --check` | Jest |
| Navegador | Playwright (Chromium emulado con UA de iPhone) | local / cloud, por fase |
| Dispositivo físico | Batería manual del README (iPhone del propietario) | propietario |

**Emulación ≠ dispositivo.** En el entorno cloud solo hay Chromium: «emulado» significa ventana y UA de móvil en Chromium de escritorio. Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack y texto grande del sistema solo se validan en el móvil del propietario.

## 2. Estado actual

Última ejecución: **2026-12-08, Fase 2E — refinamiento de la experiencia** (entorno cloud; `make check` con salida 0; base `eac792f`). Detalle en [phases/02E](phases/02E-ux-refinement.md).

| Comprobación | Resultado |
|---|---|
| `make check-api` | ✅ Ruff, mypy estricto, pytest **243/243** (PostgreSQL 16 real; incluye 32 pruebas de activación del sandbox) |
| `make contracts-check` | ✅ OpenAPI, catálogo y tipos TS al día; el generador tiene 7 pruebas (incluido `--check` con archivo desfasado) |
| `make check-mobile` | ✅ ESLint, Prettier, `tsc`, Jest **601/601** (46 suites; incluye `touchIdentifiers` y `multitouch`, que dependen del parche de RNW) |
| `expo-doctor` · export web | ✅ 20/20 · ✅ |
| Casos de validación compartidos | ✅ 132 en `contracts/validation-cases.json` (antes 94), ejecutados por pytest y Jest |
| **Emulado** · Playwright Chromium (UA de iPhone, toque emulado) | ✅ 85/85 en 320×568, 375×667, 390×844 y 430×932; 0 errores de consola (salvo `blob:` tras recargar) |
| **WebKit / Safari real** | ❌ no probado (WebKit no disponible en el contenedor): los arreglos de Safari no se dan por resueltos |
| CI de GitHub | ⏳ se ejecutará con el push de la 2E (última CI verde: `6dc5f31`) |
| **Dispositivo físico** (Safari iPhone, Expo Go, selector y cámara nativos, pellizco real, VoiceOver) | ⏳ pendiente: batería 2E del README |

Evolución: Fase 1 → 31 app / 26 API · 1B → 99 / 26 · 1C → 174 / 26 · 2 → 393 / 167 · 2 (revisión final) → 397 / 189 · 2E → 601 / 243.

## 3. Validaciones pendientes (requieren dispositivo o red real)

- Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack, texto grande del sistema, gesto táctil frente a scroll (todas las fases).
- `docker build apps/api` con el `Dockerfile` original fuera del entorno cloud (lo cubre la CI).
- Batería manual de la fase activa (README, «Batería manual Fase 2E»).

## 4. `npm audit` (apps/mobile) — clasificación

Resultado: **22 avisos, todos de gravedad moderada; 0 bajos, 0 altos, 0 críticos.** Los 22 paquetes listados derivan de **2 librerías raíz**:

| Librería raíz | Avisos (GHSA) | Llega a través de | ¿Se incluye en la app? | Aplicabilidad real |
|---|---|---|---|---|
| `glob` | GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c, GHSA-c6wh-w8c3-cv3g | `jest`, `jest-expo`, `babel-plugin-istanbul` (pruebas y cobertura) | No (solo herramientas de desarrollo) | Baja: los patrones los define el propio proyecto, no entradas de usuarios. |
| `minimatch` | GHSA-g3hv-75wg-m249 (ReDoS), GHSA-c859-jr93-m5j4 | `@expo/fingerprint` (CLI de Expo, tiempo de build) y herramientas de pruebas | No | Baja: se ejecuta en la máquina del desarrollador/CI con patrones propios. |

La «corrección» que propone `npm audit fix --force` es **bajar** `expo` a 52 y `jest-expo` a 56 (cambios de versión mayor que rompen el SDK 58). **Decisión:** no aplicar; no se fuerzan `overrides` sobre dependencias internas de Expo. Revisar en cada actualización de SDK (`npx expo install --check`) y antes de la beta (Fase 13).
