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

## Modules

- `modules/profiles` (Phase 2): profile catalog (`GET /api/v1/catalog/profile`, always mounted) and the **development sandbox** `/api/v1/me/*` (profile, roles, preferences, photo metadata, completeness, public preview). The sandbox is **off by default** and mounted only with an explicit double opt-in — `APP_ENV` set explicitly to `development`/`test` **and** `DEV_SANDBOX_ENABLED=true` (`make api-sandbox` from the repo root); ambiguous flag values and `staging`/`production` stop startup (ADR 0010). It identifies callers with the `X-Dev-User-Id: <uuid>` header (not authentication) and stores data in memory.
- `modules/identity` (Phase 3, ADR 0013): real accounts in PostgreSQL (migration `0002_identity`): `/api/v1/auth/*` (register, email code verification, login, refresh rotation, logout, password reset, OIDC Apple/Google), `/api/v1/account/*` (Bearer: account, age, consents, password, sessions, identities, deletion) and `/api/v1/legal/documents`. Other modules authorize with `current_account` / `require_ready_account` (`modules/identity/application/dependencies.py`); never with client-supplied ids or `X-Dev-User-Id`. Email: `EMAIL_BACKEND=smtp` (Mailpit locally, `make services`), `console` (development only), `memory` (tests). Ops: `python -m cupid_api.modules.identity.cli disable|enable <id>|purge`. Details and parameters: `docs/phases/03-identity-and-authentication.md`.

## Contracts

Pydantic schemas and the catalog are the source of truth (ADR 0008):

```bash
uv run python -m cupid_api.contracts export   # writes ../../contracts/openapi.json and profile-catalog.json
uv run python -m cupid_api.contracts check    # fails if they are stale (also in pytest and CI)
```

From the repo root, `make contracts` also regenerates the app's TypeScript types.
