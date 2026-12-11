#!/usr/bin/env bash
# Restore a backup made by backup.sh: database (pg_restore --clean) and photo files, then reconcile.
#
#   infra/scripts/restore.sh <BACKUP_DIR>
#
# DESTRUCTIVE for the target database (its tables are dropped and recreated from the dump), so it
# asks you to type the target database name; non-interactively set RESTORE_CONFIRM=<database name>.
# Existing photo files are NOT deleted: the current `photos/` directory is moved aside to
# `photos.pre-restore.<timestamp>` (delete it yourself once you are happy with the result).
#
# Modes (same variables as backup.sh):
#   Docker (default): target = service `db` / database $POSTGRES_DB / volume `cupii_media`.
#   Mixed:            Docker database + CUPII_MEDIA_ROOT=<dir> (default of `make restore`).
#   Local:            CUPII_DB_URL=postgresql://user:pass@host:5432/<TARGET DB>, CUPII_MEDIA_ROOT=<dir>.
# Finally runs `python -m cupid_api.modules.photos.cli maintenance`, which marks `failed` every
# `ready` row without files and removes orphans, so the data are consistent when it ends.
set -euo pipefail
cd "$(dirname "$0")/../.."

SRC="${1:-}"
[[ -d "$SRC" && -f "$SRC/manifest.txt" && -f "$SRC/db.dump" && -f "$SRC/media.tar" ]] \
  || { echo "Uso: infra/scripts/restore.sh <directorio de la copia (manifest.txt, db.dump, media.tar)>" >&2; exit 2; }

MODE=docker
[[ -n "${CUPII_DB_URL:-}" ]] && MODE=local
# Photo files can live apart from the database: with `make services` + `make api` the database
# runs in Docker but the API writes photos to apps/api/var/media. CUPII_MEDIA_ROOT selects local files.
MEDIA_MODE=docker
[[ $MODE == local || -n "${CUPII_MEDIA_ROOT:-}" ]] && MEDIA_MODE=local
POSTGRES_USER="${POSTGRES_USER:-cupid}"
POSTGRES_DB="${POSTGRES_DB:-cupid}"
MEDIA_ROOT_LOCAL="${CUPII_MEDIA_ROOT:-apps/api/var/media}"
if [[ $MODE == local ]]; then
  TARGET_DB="$(psql "$CUPII_DB_URL" -Atqc 'select current_database()')"
else
  TARGET_DB="$POSTGRES_DB"
fi

# Integrity of the backup itself
want_db="$(grep '^sha256_db_dump=' "$SRC/manifest.txt" | cut -d= -f2)"
want_media="$(grep '^sha256_media_tar=' "$SRC/manifest.txt" | cut -d= -f2)"
[[ "$(sha256sum "$SRC/db.dump" | cut -d' ' -f1)" == "$want_db" ]] || { echo "ERROR: db.dump no coincide con el manifiesto" >&2; exit 1; }
[[ "$(sha256sum "$SRC/media.tar" | cut -d' ' -f1)" == "$want_media" ]] || { echo "ERROR: media.tar no coincide con el manifiesto" >&2; exit 1; }

echo "Copia: $SRC"
sed -n 's/^\(created_at_utc\|accounts\|photo_rows_total\|photo_rows_ready\|photo_files_webp\)=/  \1: /p' "$SRC/manifest.txt"
echo "Destino ($MODE): base de datos «$TARGET_DB»; se SOBRESCRIBIRÁ su contenido."
if [[ "${RESTORE_CONFIRM:-}" != "$TARGET_DB" ]]; then
  if [[ -t 0 ]]; then
    read -r -p "Escribe el nombre de la base de datos para confirmar: " answer
    [[ "$answer" == "$TARGET_DB" ]] || { echo "Cancelado: no coincide." >&2; exit 1; }
  else
    echo "Cancelado: define RESTORE_CONFIRM=$TARGET_DB para confirmar sin terminal." >&2
    exit 1
  fi
fi

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

# 1) Database. Extensions (postgis, plpgsql) are NOT dropped/recreated: they belong to the server
#    (the dump's EXTENSION entries and PostGIS's reference table are filtered out); postgis is created if missing.
LIST="$(mktemp)"; trap 'rm -f "$LIST"' EXIT
if [[ $MODE == local ]]; then
  pg_restore -l "$SRC/db.dump" | grep -Ev ' EXTENSION - |COMMENT - EXTENSION | TABLE DATA public spatial_ref_sys ' > "$LIST"
  psql "$CUPII_DB_URL" -qc 'CREATE EXTENSION IF NOT EXISTS postgis' || echo "AVISO: no se pudo crear postgis (¿ya existe o faltan permisos?)" >&2
  pg_restore --clean --if-exists --no-owner --exit-on-error -L "$LIST" -d "$CUPII_DB_URL" "$SRC/db.dump"
else
  docker compose exec -T db pg_restore -l < "$SRC/db.dump" | grep -Ev ' EXTENSION - |COMMENT - EXTENSION | TABLE DATA public spatial_ref_sys ' > "$LIST"
  docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -qc 'CREATE EXTENSION IF NOT EXISTS postgis'
  docker compose exec -T db sh -c 'cat > /tmp/restore.list' < "$LIST"
  docker compose exec -T db pg_restore --clean --if-exists --no-owner --exit-on-error -L /tmp/restore.list \
    -U "$POSTGRES_USER" -d "$POSTGRES_DB" < "$SRC/db.dump"
  docker compose exec -T db rm -f /tmp/restore.list
fi
echo "✓ Base de datos restaurada"

# 2) Photo files (current ones are moved aside, never deleted)
if [[ $MEDIA_MODE == local ]]; then
  mkdir -p "$MEDIA_ROOT_LOCAL"
  [[ -d "$MEDIA_ROOT_LOCAL/photos" ]] && mv "$MEDIA_ROOT_LOCAL/photos" "$MEDIA_ROOT_LOCAL/photos.pre-restore.$STAMP"
  tar -C "$MEDIA_ROOT_LOCAL" -xpf "$SRC/media.tar"
else
  docker compose run --rm --no-deps -T --entrypoint sh api -c \
    "cd /var/lib/cupii/media && { [ ! -d photos ] || mv photos photos.pre-restore.$STAMP; } && tar -xpf -" < "$SRC/media.tar"
fi
echo "✓ Ficheros restaurados (los anteriores, si había, en photos.pre-restore.$STAMP)"

# 3) Reconcile rows and files (rows without files -> failed; orphans removed)
if [[ $MODE == local ]]; then
  url="${CUPII_DB_URL/#postgresql:\/\//postgresql+psycopg://}"
  media_abs="$(realpath -m "$MEDIA_ROOT_LOCAL")"
  (cd apps/api && DATABASE_URL="$url" MEDIA_ROOT="$media_abs" \
    uv run python -m cupid_api.modules.photos.cli maintenance)
elif [[ $MEDIA_MODE == local ]]; then  # Docker database, local files: the API's apps/api/.env
  media_abs="$(realpath -m "$MEDIA_ROOT_LOCAL")"
  (cd apps/api && MEDIA_ROOT="$media_abs" uv run python -m cupid_api.modules.photos.cli maintenance)
else
  docker compose run --rm --no-deps -T --entrypoint python api -m cupid_api.modules.photos.cli maintenance
fi
echo "✓ Restauración terminada. Comprueba con: make photos-check"
