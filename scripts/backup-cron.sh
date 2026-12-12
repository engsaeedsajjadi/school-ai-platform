#!/usr/bin/env bash
# Scheduled backup with retention (docs/operations/BACKUP_RESTORE.md): a new backup under
# BACKUP_ROOT, then backups older than BACKUP_KEEP_DAYS are deleted. Copy BACKUP_ROOT off the
# host with your own tool (rsync, restic, rclone); a backup on the same disk is no backup.
# Usage: scripts/backup-cron.sh
# Env:   COMPOSE           as for backup.sh (with --env-file …)
#        BACKUP_ROOT       default <repo>/backups
#        BACKUP_KEEP_DAYS  default 14 (at least 1)
#        BACKUP_AGE_RECIPIENTS  required: the age public keys the backups are encrypted to
#        BACKUP_ALLOW_PLAINTEXT=1  keep unencrypted scheduled backups anyway (not recommended)
# Example cron line, every night at 02:30 server time:
#   30 2 * * * cd /srv/school-ai-platform && COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file .env.production" scripts/backup-cron.sh >>/var/log/school-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
root="${BACKUP_ROOT:-$PWD/backups}"
keep="${BACKUP_KEEP_DAYS:-14}"
case "$keep" in '' | *[!0-9]* | 0)
  echo "backup-cron: BACKUP_KEEP_DAYS must be a whole number of days, 1 or more" >&2
  exit 2
  ;;
esac
if [ -z "${BACKUP_AGE_RECIPIENTS:-}" ] && [ "${BACKUP_ALLOW_PLAINTEXT:-0}" != 1 ]; then
  echo "backup-cron: set BACKUP_AGE_RECIPIENTS so the backups are encrypted" \
    "(or BACKUP_ALLOW_PLAINTEXT=1 to accept plaintext backups)" >&2
  exit 2
fi
mkdir -p "$root"
root="$(cd "$root" && pwd)"
[ "$root" != / ] || { echo "backup-cron: BACKUP_ROOT must not be /" >&2; exit 2; }

out="$root/$(date -u +%Y%m%dT%H%M%SZ)"
scripts/backup.sh "$out"
# Only folders this script names (UTC stamps) and that hold a finished backup are pruned.
find "$root" -mindepth 1 -maxdepth 1 -type d -name '20[0-9][0-9][01][0-9][0-3][0-9]T*Z' \
  -mtime +"$((keep - 1))" -exec test -f '{}/SHA256SUMS' ';' -print0 |
  while IFS= read -r -d '' old; do
    [ "$old" = "$out" ] && continue
    rm -rf -- "$old"
    echo "backup-cron: removed $old"
  done
echo "backup-cron: kept backups younger than $keep days in $root"
