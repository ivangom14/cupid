#!/usr/bin/env bash
# Backup of cupii data: PostgreSQL (pg_dump -Fc) FIRST, then the photo files, plus a manifest.
#
#   infra/scripts/backup.sh [DEST_DIR]          (default: ./backups, one timestamped sub-directory)
#
# Why this order: rows written after the dump may lack files in the backup, never the reverse; a
# file without a row is an orphan the maintenance job removes, while a row without a file is
# reconciled (`failed`) on restore. Both are handled, nothing is silently inconsistent.
#
# Modes (nothing is ever deleted or overwritten):
#   Docker (default): `docker compose exec db pg_dump` + the `cupii_media` volume read through the
#                     API image (`docker compose run --rm --no-deps api tar`).
#   Mixed (`make services` + `make api`): Docker database + CUPII_MEDIA_ROOT=apps/api/var/media
#                     (what `make backup` passes unless API_IN_DOCKER=1).
#   Local PostgreSQL: set CUPII_DB_URL=postgresql://user:pass@host:5432/dbname (libpq URI) and
#                     CUPII_MEDIA_ROOT=<dir> (default apps/api/var/media).
# The backup holds personal data (photos, profiles) and is NOT encrypted: keep it private
# (umask 077 is applied) and store it encrypted if it leaves this machine.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."

DEST_ROOT="${1:-${BACKUP_DIR:-backups}}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$DEST_ROOT/$STAMP"
mkdir -p "$OUT"
chmod 700 "$DEST_ROOT" "$OUT"

MODE=docker
[[ -n "${CUPII_DB_URL:-}" ]] && MODE=local
# Photo files can live apart from the database: with `make services` + `make api` the database
# runs in Docker but the API writes photos to apps/api/var/media. CUPII_MEDIA_ROOT selects local files.
MEDIA_MODE=docker
[[ $MODE == local || -n "${CUPII_MEDIA_ROOT:-}" ]] && MEDIA_MODE=local
POSTGRES_USER="${POSTGRES_USER:-cupid}"
POSTGRES_DB="${POSTGRES_DB:-cupid}"
MEDIA_ROOT_LOCAL="${CUPII_MEDIA_ROOT:-apps/api/var/media}"

psql_q() { # psql_q "<sql>" -> unaligned, tuples-only result
  if [[ $MODE == local ]]; then psql "$CUPII_DB_URL" -Atqc "$1"
  else docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atqc "$1"; fi
}

echo "· Modo: BD $MODE, fotos $MEDIA_MODE · destino: $OUT"

# 1) Database (consistent snapshot, custom format)
if [[ $MODE == local ]]; then pg_dump -Fc --no-owner --exclude-table-data=public.spatial_ref_sys "$CUPII_DB_URL" > "$OUT/db.dump"
else docker compose exec -T db pg_dump -Fc --no-owner --exclude-table-data=public.spatial_ref_sys -U "$POSTGRES_USER" -d "$POSTGRES_DB" > "$OUT/db.dump"; fi
[[ -s "$OUT/db.dump" ]] || { echo "ERROR: el volcado de la base de datos está vacío" >&2; exit 1; }

# 2) Photo files (after the dump)
if [[ $MEDIA_MODE == local ]]; then
  mkdir -p "$MEDIA_ROOT_LOCAL"
  tar -C "$MEDIA_ROOT_LOCAL" -cpf "$OUT/media.tar" .
else
  docker compose run --rm --no-deps -T --entrypoint tar api -C /var/lib/cupii/media -cpf - . > "$OUT/media.tar"
fi

# 3) Manifest: date, counts and checksums (verified by restore.sh)
FILES="$(tar -tf "$OUT/media.tar" | grep -c '\.webp$' || true)"
{
  echo "format=cupii-backup-1"
  echo "created_at_utc=$STAMP"
  echo "mode=$MODE"
  echo "media_mode=$MEDIA_MODE"
  echo "database=$([[ $MODE == local ]] && psql_q 'select current_database()' || echo "$POSTGRES_DB")"
  echo "accounts=$(psql_q 'select count(*) from accounts')"
  echo "photo_rows_total=$(psql_q 'select count(*) from profile_photos')"
  for st in ready pending_upload processing failed deleted; do
    echo "photo_rows_$st=$(psql_q "select count(*) from profile_photos where status = '$st'")"
  done
  echo "photo_files_webp=$FILES"
  echo "media_tar_bytes=$(stat -c %s "$OUT/media.tar")"
  echo "db_dump_bytes=$(stat -c %s "$OUT/db.dump")"
  echo "sha256_db_dump=$(sha256sum "$OUT/db.dump" | cut -d' ' -f1)"
  echo "sha256_media_tar=$(sha256sum "$OUT/media.tar" | cut -d' ' -f1)"
} > "$OUT/manifest.txt"
chmod 600 "$OUT"/*
echo "✓ Copia creada en $OUT"
cat "$OUT/manifest.txt"
