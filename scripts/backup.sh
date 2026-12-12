#!/usr/bin/env bash
# Full backup of the production compose stack: the database and the content bucket.
# Usage: scripts/backup.sh [OUT_DIR]      (default: backups/<UTC time>)
# Env:   COMPOSE  the compose command, default
#                 "docker compose -f docker-compose.yml -f docker-compose.prod.yml"
#                 (add --env-file … to it when the variables live in a file).
#        BACKUP_AGE_RECIPIENTS  path of an age recipients file (public keys, one per line).
#                 When set, OUT_DIR ends up holding only backup.tar.age and its checksum: the
#                 database dump and the files are encrypted before the backup is reported done,
#                 and the plaintext staging copy is deleted. scripts/restore.sh decrypts it with
#                 BACKUP_AGE_IDENTITY (the matching private key, kept away from the server).
# The stack keeps running: pg_dump reads one consistent snapshot, and files are only ever added
# under new keys, so a file uploaded during the copy is at worst missing from it, never torn.
# Copy OUT_DIR off the host (docs/operations/BACKUP_RESTORE.md); it holds personal data.
set -euo pipefail
cd "$(dirname "$0")/.."
read -r -a compose <<<"${COMPOSE:-docker compose -f docker-compose.yml -f docker-compose.prod.yml}"

out="${1:-backups/$(date -u +%Y%m%dT%H%M%SZ)}"
umask 077
mkdir -p "$out"
if [ -n "$(ls -A "$out")" ]; then
  echo "backup: $out is not empty" >&2
  exit 1
fi
out="$(cd "$out" && pwd)"
recipients="${BACKUP_AGE_RECIPIENTS:-}"
if [ -n "$recipients" ]; then
  [ -s "$recipients" ] || { echo "backup: BACKUP_AGE_RECIPIENTS is not a readable file" >&2; exit 2; }
  command -v age >/dev/null || { echo "backup: age is not installed (apt install age)" >&2; exit 2; }
  final="$out"
  out="$final/.staging"
  mkdir "$out"
  trap 'rm -rf -- "$final/.staging"' EXIT
fi

echo "backup: database"
"${compose[@]}" exec -T postgres sh -c \
  'exec pg_dump --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --format=custom --compress=6' \
  >"$out/db.dump"
"${compose[@]}" exec -T postgres sh -c \
  'exec psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -Atc "SELECT version_num FROM alembic_version"' \
  >"$out/schema-version"

echo "backup: files"
mkdir "$out/objects"
"${compose[@]}" run --rm --no-deps -T --user "$(id -u):$(id -g)" -v "$out/objects:/backup" \
  migrate school-api storage-backup --out /backup

(cd "$out" && sha256sum db.dump schema-version objects/manifest.json >SHA256SUMS)
version="$(cat "$out/schema-version")"
if [ -n "$recipients" ]; then
  echo "backup: encrypting"
  tar -C "$out" -cf - . | age --encrypt --recipients-file "$recipients" >"$final/backup.tar.age"
  rm -rf -- "$out"
  out="$final"
  (cd "$out" && sha256sum backup.tar.age >SHA256SUMS)
else
  echo "backup: WARNING: not encrypted; set BACKUP_AGE_RECIPIENTS (docs/operations/BACKUP_RESTORE.md)" >&2
fi
echo "backup: done in $out (schema $version)"
