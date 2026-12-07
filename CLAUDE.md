# CLAUDE.md — instrucciones permanentes (cupii / repo `cupid`)

Nombre comercial **cupii** (minúsculas, centralizado en `apps/mobile/src/config/brand.json` y `APP_NAME` de la API). Nombre técnico: `cupid`.
**Lee siempre primero [README.md](README.md)**: estado actual, fase, comandos y próxima tarea.

## Protocolo de sesión
- Inicio: leer CLAUDE.md y README.md → `git status` → identificar la fase **aprobada** → leer solo los docs/archivos necesarios.
- Trabajo: implementar solo el alcance aprobado → `make check` → corregir → revisar regresiones.
- Cierre: actualizar README (estado, punto de control, próxima tarea), `docs/ROADMAP.md`, `docs/CHANGELOG.md`, ADR si hay decisión nueva; registrar resultados reales de pruebas; dar comandos y pruebas manuales; indicar si se puede hacer /clear; **esperar validación**.
- Nunca avanzar de fase sin aprobación. No commit/push/merge sin autorización explícita.

## Arquitectura (detalle en docs/ARCHITECTURE.md)
- Monorepo: `apps/mobile` (Expo + RN + TS estricto + Expo Router + TanStack Query), `apps/api` (FastAPI + Pydantic + SQLAlchemy async/psycopg3 + Alembic), `infra/`, `docs/`.
- Backend: monolito modular. Módulos nuevos en `src/cupid_api/modules/<m>/{domain,application,infrastructure,presentation}`, creados solo cuando tengan funcionalidad. Entre módulos, solo a través de `application`.
- Móvil: `app/` (rutas finas) → `features/` → `data/` (repositorios) → `domain/`. Las pantallas nunca importan `data/mock`.
- PostgreSQL es la fuente de verdad. Sin Redis/colas/K8s/microservicios sin necesidad medida (ADR).

## Convenciones
- API REST versionada `/api/v1`, JSON camelCase (`ApiModel`), errores `application/problem+json`, paginación por cursor.
- Python: Ruff + mypy --strict + pytest. TS: ESLint + Prettier + tsc strict + Jest/RNTL.
- Reglas de negocio en el servidor con restricciones de BD, transacciones e idempotencia; el cliente solo valida por UX.
- Pruebas que dependan de PostgreSQL usan PostgreSQL real (`cupid_test`), nunca SQLite.
- Textos de UI en español. Sistema de diseño: tokens en `apps/mobile/src/design/tokens.ts` y guía en [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md); evitar rosas/corazones típicos.
- UI móvil:
  - sin colores, tamaños ni espaciados literales en pantallas: usar `@/design` y `@/components`, y `AppText` para todo texto;
  - acciones principales en `Screen footer`, visibles a 320×568;
  - «¡Flechazo!» y «Me interesa» nunca son un match.
  - Cupido es binario (`fit` / `no_fit`) y **sin deshacer** (votos definitivos): no se reintroducen dudas, saltos, motivos ni deshacer sin aprobación. «Para ti» sí tiene deshacer.
  - Las imágenes de perfil solo se cargan con `ProfilePhoto` / `PhotoGallery` (respaldo ilustrado, recorte por `focus` sin deformar). El símbolo de Flechazo es siempre `FlechazoMark`.
  - Sin apellidos ni distancias en el modo Cupido.
- `apps/mobile/tsconfig.json` lo reescribe Expo CLI (excluido de Prettier); no formatearlo a mano.
- Dependencias nuevas: justificar en el informe/CHANGELOG; versiones fijadas por lockfile (npm, uv).
- Documentación sin duplicar: PRODUCT (qué), ARCHITECTURE (cómo), ROADMAP (cuándo), ADR (por qué).

## Seguridad y privacidad
- Nunca secretos en Git (`.env` ignorado; solo `.env.example`). Nunca datos personales reales ni en logs.
- Autorización siempre en el servidor. Validar toda entrada. No criptografía propia.
- Datos públicos del perfil separados de preferencias privadas e internos; ubicación exacta nunca expuesta.
- No usar contenido de chats para puntuar. No exponer rechazos individuales ni rankings de atractivo.
- Datos simulados solo en desarrollo y siempre etiquetados; prohibidos en producción.
- Perfiles de demo: el catálogo ficticio está en `data/mock/catalog` y las fotos en `assets/demo-photos` (manifiesto + `npm run demo-photos:sync`). Nunca se usan fotos de personas reales; reglas en [docs/DEMO_CATALOG.md](docs/DEMO_CATALOG.md).
- No contratar servicios de pago, ni desplegar públicamente, ni acciones destructivas sin autorización.

## Subagentes (Sonnet)
- El orquestador define contratos y asigna **archivos exclusivos** por subagente; integra y valida al final.
- Reparto típico: móvil (`apps/mobile/**`), backend/infra (`apps/api/**`, `docker-compose.yml`, `infra/**`), calidad (pruebas, CI `.github/**`, revisión).
- Paralelizar solo tareas independientes. Pedir resúmenes concisos: archivos tocados, resultados reales de pruebas.
- No afirmar que algo está probado si no se ha ejecutado.
