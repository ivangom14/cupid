# ADR 0002 — Backend Python/FastAPI

**Contexto.** Preferencia inicial por Python. Alternativa evaluada: NestJS (TypeScript compartido con el móvil).

**Decisión.** FastAPI + Pydantic v2 + SQLAlchemy 2 (async, psycopg 3) + Alembic, gestionado con `uv` (lockfile). Calidad: Ruff (lint y formato), mypy estricto, pytest.

**Motivos.** OpenAPI generado de forma nativa a partir de tipos; Pydantic para validación estricta; SQLAlchemy maduro para restricciones, transacciones y control de concurrencia en PostgreSQL; ecosistema Python adecuado para algoritmos de matchmaking y análisis. NestJS aportaría tipos compartidos, pero ese beneficio se obtiene igualmente generando tipos TypeScript desde OpenAPI (Fase 2), por lo que no compensa cambiar.

**Consecuencias.** Dos lenguajes en el repositorio. Los contratos se sincronizan mediante OpenAPI + pruebas de contrato. JSON en camelCase vía `alias_generator`.
