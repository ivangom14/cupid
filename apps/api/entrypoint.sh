#!/bin/sh
set -eu
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  alembic upgrade head
fi
exec uvicorn cupid_api.main:app --host 0.0.0.0 --port 8000 --proxy-headers --ws-max-size 65536
