# Fase 1 — Fundamentos técnicos y primera interfaz

**Estado:** ✅ Implementada · 🧪 Probada automáticamente · 👤 Validada por el propietario (navegador del móvil) · ☁️ `8d0d2c2` (2026-12-05), CI en verde (API, Mobile, Docker).
**Fuentes de este resumen:** CHANGELOG (2026-12-04 y 2026-12-05), QUALITY, ROADMAP y `git show --stat 8d0d2c2` (132 archivos).

## Objetivo
Base técnica sólida (monorepo, API, BD, CI) y una primera experiencia visual interactiva con datos sintéticos.

## Alcance
- Incluido: monorepo, API mínima con salud y OpenAPI, BD en Docker, app Expo con 4 pantallas, capa de datos intercambiable, CI.
- Fuera: autenticación, perfiles persistentes, emparejamiento real.

## Dependencias
Ninguna.

## Funcionalidades implementadas
- **API:** factory `create_app`, configuración por entorno con guarda de producción, `/api/v1/health` y `/health/ready` (503 sin BD), OpenAPI, errores RFC 9457, `X-Request-ID`, logs JSON sin datos personales, SQLAlchemy async + Alembic (`0001_baseline`).
- **Infra:** Docker Compose (PostGIS 16 + API, puertos en `127.0.0.1`), BD `cupid_test`, Makefile, CI de GitHub Actions (lint, tipos, pruebas, build web, imagen Docker).
- **App:** Bienvenida, Cupido (modalidad A simulada), Recomendaciones y Perfil; pestañas filtradas por roles persistidos; repositorios `mock`/`api` (este último pendiente) con guarda que impide datos simulados en producción.

## Módulos y archivos relevantes
`apps/api/src/cupid_api/{core,health,api/v1}`, `apps/api/migrations`, `docker-compose.yml`, `infra/postgres/init`, `.github/workflows/ci.yml`, `apps/mobile/src/{app,data,domain,design,config}`.

## Decisiones técnicas
[ADR 0001](../decisions/0001-monolito-modular-y-monorepo.md) monolito modular · [0002](../decisions/0002-stack-backend-fastapi.md) FastAPI · [0003](../decisions/0003-stack-movil-expo.md) Expo · [0004](../decisions/0004-postgresql-fuente-de-verdad.md) PostgreSQL sin SQLite en pruebas · [0005](../decisions/0005-datos-simulados-intercambiables.md) datos simulados intercambiables.

## Cambios en contratos de API
Nuevos: `GET /api/v1/health`, `GET /api/v1/health/ready`, `/api/v1/openapi.json`; `/docs` y `/redoc` desactivados en producción.

## Cambios en el modelo de datos
Migración base vacía con convención de nombres de restricciones. Sin tablas de negocio.

## Dependencias nuevas
Stack inicial (versiones en CHANGELOG 2026-12-04): Expo SDK 58, RN 0.88, React 19.3, TS 6, Expo Router, TanStack Query 5, AsyncStorage; FastAPI, Pydantic 2, SQLAlchemy 2 + psycopg 3, Alembic, uvicorn; Ruff, mypy, pytest, ESLint 9, Prettier 3, Jest + RNTL.

## Pruebas ejecutadas y resultados reales (2026-12-05, entorno cloud)
- API: Ruff, mypy estricto, pytest **26/26** con PostgreSQL real; prueba manual con `curl` (health, ready 200/503, problem+json).
- App: ESLint, Prettier, `tsc`, Jest **31/31** (8 suites), export web, `expo-doctor` 20/20; Playwright (Chromium) recorrido de 4 pantallas.
- Imagen Docker: no construible en el entorno cloud (proxy TLS); validada en la CI.

## Instrucciones de validación
Batería M1–M13 (histórica; sustituida por las de fases posteriores). API: `make db-up && make api-dev`, `curl localhost:8000/api/v1/health/ready`.

## Limitaciones · deuda técnica
- `EXPO_PUBLIC_DATA_SOURCE=api` falla de forma explícita hasta la Fase 4.
- `npm audit`: 22 avisos moderados en herramientas de desarrollo (clasificados en [QUALITY](../QUALITY.md)).

## Impacto sobre fases posteriores
Convención de módulos del backend (`modules/<m>/{domain,application,infrastructure,presentation}`), `ApiModel` camelCase y errores problem+json son la base de todos los contratos posteriores.

## Anexo — Registro detallado de pruebas (trasladado de QUALITY.md)

### Fase 1 — Pruebas ejecutadas (2026-12-05, entorno de desarrollo cloud)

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

### Incidencias resueltas en la revisión

- **Jest «A worker process has failed to exit gracefully»**: las pruebas que enviaban una evaluación dejaban un temporizador de 5 min (`gcTime` por defecto de las *mutations* de TanStack Query). Con `--runInBand` la suite no terminaba nunca. Corregido en `src/test/utils.tsx` (`mutations.gcTime: Infinity` en el cliente de pruebas). No afecta a la app.
- `.gitattributes` fuerza finales de línea LF (evita que `entrypoint.sh` falle si se clona en Windows) y `COPY --chmod=0755` garantiza que sea ejecutable en la imagen.

