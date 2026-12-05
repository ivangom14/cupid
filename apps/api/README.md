# cupii API

FastAPI backend. Python 3.13, managed with [uv](https://docs.astral.sh/uv/).

```bash
uv sync                                   # install deps
cp .env.example .env                      # local config
docker compose up -d db                   # (repo root) PostgreSQL/PostGIS
uv run alembic upgrade head               # apply migrations
uv run uvicorn cupid_api.main:app --reload
uv run pytest                             # needs the db (TEST_DATABASE_URL)
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests
uv run alembic revision -m "msg"          # new migration
```

Docs (non-production only): `/docs`, `/redoc`. OpenAPI: `/api/v1/openapi.json`.

Future business modules go in `src/cupid_api/modules/<name>/{domain,application,infrastructure,presentation}`.
