#!/bin/sh
set -eu
# Phase 13 (B-03): never start without an explicit environment (the API refuses it too).
: "${APP_ENV:?APP_ENV must be set (development|test|staging|production)}"
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  alembic upgrade head
fi
exec uvicorn cupid_api.main:app --host 0.0.0.0 --port 8000 --proxy-headers --ws-max-size 65536
