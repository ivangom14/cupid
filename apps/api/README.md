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

- `modules/profiles` (Phase 2 → 4, ADR 0015): profiles in PostgreSQL (migration `0003_profiles`): `GET /api/v1/catalog/profile` and `/catalog/localities` (8,132 Spanish municipalities, GeoNames CC BY 4.0; reload with `python -m cupid_api.modules.profiles.cli localities-sync`), and the real `/api/v1/me/*` routes behind `require_ready_account`: profile (`expectedVersion` → 409 `version_conflict`), roles, preferences, onboarding draft, preview. Birth date comes only from the account. «Seeking», gender and preferences need the `sensitive_profile_data` consent (403 `consent_required`). The Phase 2 development sandbox (`X-Dev-User-Id`, in-memory store) is gone.
- `modules/matchmaking` (Phase 5, ADR 0016): migration `0005_matchmaking`. Internal candidate index (synced in the same transaction through `core.account_changes`), bounded reciprocal PostGIS search, hybrid generation (API loop every `MATCHMAKING_GENERATION_INTERVAL_SECONDS`, CLI, bounded on-demand top-up; one generator via advisory lock), canonical pairs, temporary Cupid assignments with caps and exposure. Routes: `/api/v1/cupid/assignments*` (Cupid role required; identity only from the token) and `GET /api/v1/media/assignments/{id}/{slot}/{position}/{variant}` (signed, bound to an open assignment). Nobody imports `matchmaking`. Ops: `python -m cupid_api.modules.matchmaking.cli generate|stats|reconcile|expire` (`make matchmaking-generate|-stats|-reconcile`). Development-only tools (synthetic data, simulation, benchmark, iPhone scenario): `cupid_api.devtools.matchmaking` (`make matchmaking-*`), see `docs/matchmaking/`.
- `modules/photos` (Phase 4, ADR 0014): migration `0004_photos`; `/api/v1/me/photos*` (idempotent reservation by `clientUploadId`, streamed binary `PUT …/content` ≤ 10 MiB, crop, order, delete; at most 6) and `GET /api/v1/media/photos/{id}/{variant}` (HMAC-signed URL + database check). Pillow re-encodes to WebP `full`/`thumb` without metadata. Files under `MEDIA_ROOT` (default `apps/api/var/media`, `cupii_media` volume in Compose). Ops: `python -m cupid_api.modules.photos.cli maintenance|check` (`make photos-maintenance`, `make photos-check`); backups with `make backup` / `make restore DIR=…`.
- `modules/identity` (Phase 3, ADR 0013): real accounts in PostgreSQL (migration `0002_identity`): `/api/v1/auth/*` (register, email code verification, login, refresh rotation, logout, password reset, OIDC Apple/Google), `/api/v1/account/*` (Bearer: account, age, consents, password, sessions, identities, deletion) and `/api/v1/legal/documents`. Other modules authorize with `current_account` / `require_ready_account` (`modules/identity/application/dependencies.py`); never with client-supplied ids or `X-Dev-User-Id`. Email: `EMAIL_BACKEND=smtp` (Mailpit locally, `make services`), `console` (development only), `memory` (tests). Ops: `python -m cupid_api.modules.identity.cli disable|enable <id>|purge`. Details and parameters: `docs/phases/03-identity-and-authentication.md`.

## Contracts

Pydantic schemas and the catalog are the source of truth (ADR 0008):

```bash
uv run python -m cupid_api.contracts export   # writes ../../contracts/openapi.json and profile-catalog.json
uv run python -m cupid_api.contracts check    # fails if they are stale (also in pytest and CI)
```

From the repo root, `make contracts` also regenerates the app's TypeScript types.
