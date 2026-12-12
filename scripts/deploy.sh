#!/usr/bin/env bash
# Deploy a release to the production compose stack (docs/operations/DEPLOYMENT.md).
# Usage: scripts/deploy.sh API_IMAGE WEB_IMAGE      e.g. registry/school-api:1.4.0 registry/school-web:1.4.0
# Env:   COMPOSE       as for backup.sh (add --env-file …, and --profile monitoring if used)
#        SKIP_BACKUP=1 skip the backup taken before the migrations run
# Steps: make sure both images are here (pulling them if not), remember the release that is
#        running now, back it up, start the new release (the migrate service runs the
#        migrations before the API starts), wait until every service is healthy and the API
#        answers ready, then record the new release. On failure it prints how to go back.
set -euo pipefail
cd "$(dirname "$0")/.."
read -r -a compose <<<"${COMPOSE:-docker compose -f docker-compose.yml -f docker-compose.prod.yml}"
api_image="${1:?usage: scripts/deploy.sh API_IMAGE WEB_IMAGE}"
web_image="${2:?usage: scripts/deploy.sh API_IMAGE WEB_IMAGE}"
state="${DEPLOY_STATE:-.deploy}"
mkdir -p "$state"

for image in "$api_image" "$web_image"; do
  docker image inspect "$image" >/dev/null 2>&1 || docker pull --quiet "$image" >/dev/null
done

running_image() {
  local id
  id="$("${compose[@]}" ps -q "$1" 2>/dev/null | head -1)"
  [ -n "$id" ] && docker inspect -f '{{.Config.Image}}' "$id"
}
previous_api="$(running_image api || true)"
previous_web="$(running_image web || true)"
if [ -n "$previous_api" ] && [ -n "$previous_web" ]; then
  printf 'SCHOOL_API_IMAGE=%s\nSCHOOL_WEB_IMAGE=%s\n' "$previous_api" "$previous_web" \
    >"$state/previous"
  if [ "${SKIP_BACKUP:-0}" != 1 ]; then
    backup="backups/pre-deploy-$(date -u +%Y%m%dT%H%M%SZ)"
    scripts/backup.sh "$backup"
    echo "BACKUP=$backup" >>"$state/previous"
  fi
fi

fail() {
  echo "deploy: FAIL: $*" >&2
  "${compose[@]}" ps -a >&2 || true
  if [ -s "$state/previous" ]; then
    echo "deploy: to go back to the previous release run: scripts/rollback.sh --yes" >&2
  fi
  exit 1
}

echo "deploy: starting $api_image and $web_image"
SCHOOL_API_IMAGE="$api_image" SCHOOL_WEB_IMAGE="$web_image" \
  "${compose[@]}" up -d --no-build >/dev/null || fail "compose up"
SCHOOL_API_IMAGE="$api_image" SCHOOL_WEB_IMAGE="$web_image" scripts/verify-stack.sh ||
  fail "the new release is not healthy"
[ "$(running_image api)" = "$api_image" ] || fail "the API is not running $api_image"
printf 'SCHOOL_API_IMAGE=%s\nSCHOOL_WEB_IMAGE=%s\n' "$api_image" "$web_image" >"$state/current"
echo "deploy: done ($api_image, $web_image)"
