# Changelog

Formato: fecha · fase · cambios relevantes (no cada commit).

## 2026-12-05 · Fase 1 — revisión previa al commit

- Corregido el temporizador abierto en las pruebas Jest (`gcTime` de *mutations* en el cliente de pruebas); la suite ya no se cuelga con `--runInBand`.
- `.gitattributes` (LF) y `COPY --chmod=0755 entrypoint.sh` para compatibilidad con Windows/WSL.
- Clasificación de `npm audit` y registro de pruebas en `docs/QUALITY.md`; instrucciones para WSL 2 + Docker Desktop en el README.

## 2026-12-04 · Fase 1 — Fundamentos técnicos y primera interfaz (pendiente de validación)

- Monorepo: `apps/mobile`, `apps/api`, `infra/`, `docs/`, `Makefile`, CI en `.github/workflows/ci.yml`.
- **Móvil:** Expo SDK 58 (RN 0.88, React 19.3), TypeScript 6 estricto, Expo Router 58, TanStack Query 5, AsyncStorage, `expo-linear-gradient` (avatares sintéticos). ESLint 9 + Prettier 3 + Jest (`jest-expo`) + RNTL 14 (requiere `test-renderer`).
  - Pantallas Bienvenida, Cupido (modalidad A simulada), Recomendaciones y Perfil; navegación inferior filtrada por roles; roles persistidos.
  - Repositorios intercambiables (`mock` / `api`, este último pendiente) con guarda que bloquea datos simulados en producción.
  - Sistema de diseño en `src/design/tokens.ts`; identidad en `src/config/brand.json` (Expo no permite importar `.ts` desde `app.config.ts`).
- **API:** FastAPI 0.165, Pydantic 2.14, SQLAlchemy 2.1 (async, psycopg 3.3), Alembic 1.20, uvicorn 0.55; Ruff 0.17, mypy 2.4 (estricto), pytest 9.2. Gestión con `uv` + `uv.lock`.
  - `/api/v1/health`, `/api/v1/health/ready`, OpenAPI, errores problem+json, `X-Request-ID`, logs JSON, configuración por entorno con guarda de producción, migración `0001_baseline`.
- **Infra:** Docker Compose con PostGIS 16 (`db`) y API (`api`), BD `cupid_test`, puertos ligados a `127.0.0.1`.
- Integración del orquestador: perfiles en dos columnas en la pantalla Cupido, etiquetas de estadísticas sin cortes de palabra y `test_defaults` aislado del entorno.
