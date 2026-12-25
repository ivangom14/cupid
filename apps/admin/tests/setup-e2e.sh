#!/usr/bin/env bash
# Prepara la base propia del E2E del panel (cupid_e2e8c2) con cuentas y denuncias SINTÉTICAS.
# Uso: SYNTHETIC_PASSWORD=<clave inventada> apps/admin/tests/setup-e2e.sh   (PostgreSQL en localhost:5432; solo desarrollo)
# La misma SYNTHETIC_PASSWORD debe exportarse al ejecutar admin.e2e.mjs. Nunca se guarda en Git.
set -euo pipefail
: "${SYNTHETIC_PASSWORD:?exporta SYNTHETIC_PASSWORD (clave inventada; la misma para admin.e2e.mjs)}"
API="$(cd "$(dirname "$0")/../../api" && pwd)"
export DATABASE_URL="postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_e2e8c2"
export APP_ENV=development EMAIL_BACKEND=console SYNTHETIC_PASSWORD
# Fase 13 (B-03): development exige un secreto explícito; aleatorio por ejecución, nunca en Git.
AUTH_TOKEN_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
export AUTH_TOKEN_SECRET
su postgres -c "psql -q -c 'DROP DATABASE IF EXISTS cupid_e2e8c2'"
su postgres -c "createdb -O cupid cupid_e2e8c2"
su postgres -c "psql -q -d cupid_e2e8c2 -c 'CREATE EXTENSION IF NOT EXISTS postgis'"
cd "$API"
uv run alembic upgrade head
uv run python -m cupid_api.devtools.connections.scenario setup --yes
uv run python -m cupid_api.devtools.moderation.seed --dataset escenario --yes
