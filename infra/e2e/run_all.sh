#!/usr/bin/env bash
# Runs the API E2E scripts (real uvicorn + real PostgreSQL), each on a database of its own that is
# DROPPED and re-created. Synthetic data only; no external services (email: memory/console).
# Usage: infra/e2e/run_all.sh [phase4 phase5 phase6 phase7 phase8 chat phase15]   (default: all)
# Database administration (CREATE/DROP DATABASE + postgis needs a superuser):
#   E2E_DB_BASE  URL without database (default postgresql://cupid:cupid_dev_password@127.0.0.1:5432)
#   E2E_ADMIN=su use `su postgres -c psql` instead (local containers where `cupid` is not superuser)
set -uo pipefail
cd "$(dirname "$0")/../../apps/api" || exit 1
BASE="${E2E_DB_BASE:-postgresql://cupid:cupid_dev_password@127.0.0.1:5432}"
PY="uv run python"

admin_sql() { # <database> <sql>
  if [[ "${E2E_ADMIN:-}" == su ]]; then
    su postgres -c "psql -q -v ON_ERROR_STOP=1 -d $1 -c \"$2\""
  else
    psql -q -v ON_ERROR_STOP=1 "$BASE/$1" -c "$2"
  fi
}

fresh_db() { # <name>: drop, create (owner cupid), postgis, migrate
  [[ "$1" == cupid_e2e* ]] || { echo "refusing to drop $1" >&2; return 1; }
  admin_sql postgres "DROP DATABASE IF EXISTS $1" &&
    admin_sql postgres "CREATE DATABASE $1 OWNER cupid" &&
    admin_sql "$1" "CREATE EXTENSION IF NOT EXISTS postgis" || return 1
  export DATABASE_URL="postgresql+psycopg://${BASE#postgresql://}/$1"
  $PY -m alembic upgrade head >/dev/null
}

export APP_ENV=development
AUTH_TOKEN_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
export AUTH_TOKEN_SECRET

phase4() { # needs a running API: started here, restarted between phases (console email backend)
  local tmp port=8794 pid="" rc=0 url="http://127.0.0.1:8794"
  tmp="$(mktemp -d)"
  start_api() {
    EMAIL_BACKEND=console PYTHONUNBUFFERED=1 MEDIA_ROOT="$tmp/media" AUTH_COOKIE_SECURE=false \
      .venv/bin/python -m uvicorn cupid_api.main:app --host 127.0.0.1 --port $port >>"$tmp/api.log" 2>&1 &
    pid=$!
    for _ in $(seq 80); do
      curl -fs "$url/api/v1/health" >/dev/null 2>&1 && return 0
      sleep 0.5
    done
    echo "API did not start:" >&2; tail -20 "$tmp/api.log" >&2; return 1
  }
  stop_api() { [[ -n "$pid" ]] && kill "$pid" 2>/dev/null && wait "$pid" 2>/dev/null; pid=""; }
  local script=../../infra/e2e/phase4_multidevice.py
  start_api &&
    $PY $script --api "$url" --mail-log "$tmp/api.log" --phase setup --state "$tmp/state.json" &&
    { stop_api; start_api; } &&
    $PY $script --api "$url" --phase after-restart --state "$tmp/state.json" &&
    $PY $script --api "$url" --phase delete --state "$tmp/state.json" || rc=1
  stop_api
  rm -rf "$tmp"
  return $rc
}

declare -A DB=([phase4]=cupid_e2e4 [phase5]=cupid_e2e5 [phase6]=cupid_e2e6 [phase7]=cupid_e2e7 [phase8]=cupid_e2e8 [chat]=cupid_e2e9 [phase15]=cupid_e2e15)
declare -A SCRIPT=([phase5]=phase5_matchmaking.py [phase6]=phase6_evaluations.py [phase7]=phase7_connections.py [phase8]=phase8_trust_safety.py [chat]=chat_e2e.py [phase15]=phase15_readiness.py)
targets=("$@")
[[ ${#targets[@]} -eq 0 ]] && targets=(phase4 phase5 phase6 phase7 phase8 chat phase15)
failed=()
for t in "${targets[@]}"; do
  [[ -n "${DB[$t]:-}" ]] || { echo "unknown target: $t" >&2; exit 2; }
  echo "=== $t (${DB[$t]})"
  if ! fresh_db "${DB[$t]}"; then failed+=("$t:db"); continue; fi
  if [[ $t == phase4 ]]; then phase4 || failed+=("$t"); else $PY "../../infra/e2e/${SCRIPT[$t]}" || failed+=("$t"); fi
done
if [[ ${#failed[@]} -gt 0 ]]; then echo "E2E FAILED: ${failed[*]}" >&2; exit 1; fi
echo "E2E OK: ${targets[*]}"
