#!/usr/bin/env bash
# Go back to the release that ran before the last scripts/deploy.sh.
# Usage: scripts/rollback.sh --yes
# Env:   COMPOSE as for backup.sh.
# It restarts the API, worker and web tier on the previous images and leaves the database as it
# is: migrations only add (columns, tables, indexes) within a release line, so the previous
# release runs on the newer schema (docs/operations/DEPLOYMENT.md, "Migrations"). The migrate
# service is not run, because the older image does not know the newer revision. If the release
# you leave changed data in a way the previous one cannot read, restore the backup that deploy
# took (its path is in .deploy/previous) with scripts/restore.sh instead.
set -euo pipefail
cd "$(dirname "$0")/.."
state="${DEPLOY_STATE:-.deploy}"
read -r -a compose <<<"${COMPOSE:-docker compose -f docker-compose.yml -f docker-compose.prod.yml}"
[ "${1:-}" = "--yes" ] || {
  echo "rollback: this restarts the application on the previous release; run with --yes" >&2
  exit 2
}
[ -s "$state/previous" ] || {
  echo "rollback: no previous release recorded in $state/previous" >&2
  exit 1
}
api_image="$(sed -n 's/^SCHOOL_API_IMAGE=//p' "$state/previous")"
web_image="$(sed -n 's/^SCHOOL_WEB_IMAGE=//p' "$state/previous")"
backup="$(sed -n 's/^BACKUP=//p' "$state/previous")"

echo "rollback: starting $api_image and $web_image"
SCHOOL_API_IMAGE="$api_image" SCHOOL_WEB_IMAGE="$web_image" \
  "${compose[@]}" up -d --no-build --no-deps api worker web >/dev/null
if ! SCHOOL_API_IMAGE="$api_image" SCHOOL_WEB_IMAGE="$web_image" scripts/verify-stack.sh; then
  echo "rollback: FAIL: the previous release is not healthy on this database." >&2
  [ -n "$backup" ] && echo "rollback: restore the pre-deploy backup: scripts/restore.sh $backup --yes" >&2
  exit 1
fi
[ -s "$state/current" ] && mv "$state/current" "$state/rolled-back"
mv "$state/previous" "$state/current"
echo "rollback: done ($api_image, $web_image)"
