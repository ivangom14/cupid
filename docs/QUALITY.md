# Calidad: pruebas, validaciones pendientes y avisos de seguridad

> Registro del **resultado real** de las verificaciones. Actualizar al cerrar cada fase.

## Fase 1 — Pruebas ejecutadas (2026-12-05, entorno de desarrollo cloud)

| Ámbito | Comando | Resultado |
|---|---|---|
| API lint/formato | `make api-lint` | ✅ Ruff sin incidencias, 26 archivos formateados |
| API tipos | `make api-typecheck` | ✅ mypy estricto, 23 archivos sin errores |
| API pruebas | `make api-test` | ✅ 26/26 (PostgreSQL real: health, readiness 200/503, request-id, errores, OpenAPI, configuración, migraciones arriba/abajo) |
| API manual | `make api-dev` + `curl` | ✅ health 200, ready 200, `/docs` 200, 404 problem+json, ready **503** con la BD parada, logs JSON |
| Móvil lint/formato/tipos | `make check-mobile` | ✅ ESLint 0 avisos, Prettier OK, `tsc` estricto OK |
| Móvil pruebas | `npm test -- --ci` y `--runInBand` | ✅ 31/31 (8 suites), sin procesos colgados |
| Móvil build web | `npx expo export --platform web` | ✅ |
| Móvil dependencias | `npx expo-doctor` | ✅ 20/20 |
| Navegador (Playwright) | recorrido de las 4 pantallas | ✅ contador, cambio de pestañas por rol, persistencia tras recargar, sin errores de consola |
| Imagen Docker API (`Dockerfile` original) | `docker build apps/api` | ⚠️ **No verificable aquí**: el proxy TLS del entorno cloud provoca `invalid peer certificate: UnknownIssuer` en `uv sync`. Con la CA del proxy añadida (solo en una copia temporal, no versionada) la imagen se construyó, arrancó *healthy* y respondió 200. Se valida en el job `docker` de la CI y en Docker Desktop. |

## Pendiente de validación

- Ejecución de la CI en GitHub (primer push de la rama).
- `docker compose up` con el `Dockerfile` original en una red normal (CI y Docker Desktop del propietario).
- Pruebas en dispositivo real con Expo Go (iOS/Android) — batería manual M1–M13 del README.
- Accesibilidad con lectores de pantalla (VoiceOver/TalkBack): no probada.

## Incidencias resueltas en la revisión

- **Jest «A worker process has failed to exit gracefully»**: las pruebas que enviaban una evaluación dejaban un temporizador de 5 min (`gcTime` por defecto de las *mutations* de TanStack Query). Con `--runInBand` la suite no terminaba nunca. Corregido en `src/test/utils.tsx` (`mutations.gcTime: Infinity` en el cliente de pruebas). No afecta a la app.
- `.gitattributes` fuerza finales de línea LF (evita que `entrypoint.sh` falle si se clona en Windows) y `COPY --chmod=0755` garantiza que sea ejecutable en la imagen.

## `npm audit` (apps/mobile) — clasificación

Resultado: **22 avisos, todos de gravedad moderada; 0 bajos, 0 altos, 0 críticos.** Los 22 paquetes listados derivan de **2 librerías raíz**:

| Librería raíz | Avisos (GHSA) | Llega a través de | ¿Se incluye en la app? | Aplicabilidad real |
|---|---|---|---|---|
| `glob` | GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c, GHSA-c6wh-w8c3-cv3g | `jest`, `jest-expo`, `babel-plugin-istanbul` (pruebas y cobertura) | No (solo herramientas de desarrollo) | Baja: los patrones los define el propio proyecto, no entradas de usuarios. |
| `minimatch` | GHSA-g3hv-75wg-m249 (ReDoS), GHSA-c859-jr93-m5j4 | `@expo/fingerprint` (CLI de Expo, tiempo de build) y herramientas de pruebas | No | Baja: se ejecuta en la máquina del desarrollador/CI con patrones propios. |

La «corrección» que propone `npm audit fix --force` es **bajar** `expo` a 52 y `jest-expo` a 56 (cambios de versión mayor que rompen el SDK 58). **Decisión:** no aplicar; no se fuerzan `overrides` sobre dependencias internas de Expo. Revisar en cada actualización de SDK (`npx expo install --check`) y antes de la beta (Fase 13).
