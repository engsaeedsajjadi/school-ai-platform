#!/usr/bin/env bash
# Restore a backup made by scripts/backup.sh into the production compose stack.
# Usage: scripts/restore.sh BACKUP_DIR --yes
# Env:   COMPOSE  as for backup.sh.
#        BACKUP_AGE_IDENTITY  path of the age private key, for a backup made with
#                 BACKUP_AGE_RECIPIENTS (it holds backup.tar.age). It is decrypted into a private
#                 temporary folder that is deleted when the restore ends, whatever the outcome.
# This REPLACES the database and puts the backup's files back into the bucket. It checks the
# backup's checksums first, stops the API, worker and web tier, restores, runs the migrations
# (a backup from an older release is brought up to the current schema), and starts them again.
# The database and storage services must be running; the PostgreSQL volume must have been
# created with the same SCHOOL_APP_DB_USER (deploy/postgres/init creates that role).
set -euo pipefail
cd "$(dirname "$0")/.."
read -r -a compose <<<"${COMPOSE:-docker compose -f docker-compose.yml -f docker-compose.prod.yml}"

src="${1:?usage: scripts/restore.sh BACKUP_DIR --yes}"
if [ "${2:-}" != "--yes" ]; then
  echo "restore: this replaces the database; run again with --yes to go ahead" >&2
  exit 2
fi
src="$(cd "$src" && pwd)"
origin="$src"

echo "restore: checking the backup"
(cd "$src" && sha256sum --check --quiet SHA256SUMS)
if [ -f "$src/backup.tar.age" ]; then
  identity="${BACKUP_AGE_IDENTITY:-}"
  [ -s "$identity" ] || {
    echo "restore: the backup is encrypted; set BACKUP_AGE_IDENTITY to its private key file" >&2
    exit 2
  }
  command -v age >/dev/null || { echo "restore: age is not installed (apt install age)" >&2; exit 2; }
  umask 077
  plain="$(mktemp -d)"
  trap 'rm -rf -- "$plain"' EXIT
  echo "restore: decrypting"
  age --decrypt --identity "$identity" <"$src/backup.tar.age" | tar -C "$plain" -xf - --no-same-owner
  src="$plain"
  (cd "$src" && sha256sum --check --quiet SHA256SUMS)
fi
"${compose[@]}" run --rm --no-deps -T --user "$(id -u):$(id -g)" -v "$src/objects:/backup:ro" \
  migrate school-api storage-restore --from /backup --verify-only

echo "restore: stopping the application"
"${compose[@]}" stop web worker api

echo "restore: database"
"${compose[@]}" exec -T postgres sh -c '
  set -e
  dropdb --username "$POSTGRES_USER" --if-exists --force "$POSTGRES_DB"
  createdb --username "$POSTGRES_USER" --owner "$POSTGRES_USER" "$POSTGRES_DB"
  # psql quotes the names itself; it does so only for commands read from standard input.
  echo "GRANT CONNECT ON DATABASE :\"db_name\" TO :\"app_user\";" |
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
      -v app_user="$SCHOOL_APP_DB_USER" -v db_name="$POSTGRES_DB"
'
"${compose[@]}" exec -T postgres sh -c \
  'exec pg_restore --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --exit-on-error --single-transaction' \
  <"$src/db.dump"

echo "restore: migrations and table grants"
"${compose[@]}" run --rm --no-deps -T migrate

echo "restore: files"
"${compose[@]}" run --rm --no-deps -T --user "$(id -u):$(id -g)" -v "$src/objects:/backup:ro" \
  migrate school-api storage-restore --from /backup

echo "restore: starting the application"
"${compose[@]}" up -d --no-build api worker web edge
echo "restore: done from $origin (schema at backup time $(cat "$src/schema-version"))"
