#!/usr/bin/env bash
# Wait until every service of the production stack that has a health check is healthy, the
# migrations (if they ran) finished cleanly, and the API answers ready from inside its container.
# Usage: scripts/verify-stack.sh          Env: COMPOSE as for backup.sh; TIMEOUT seconds (300)
set -euo pipefail
cd "$(dirname "$0")/.."
read -r -a compose <<<"${COMPOSE:-docker compose -f docker-compose.yml -f docker-compose.prod.yml}"
deadline=$((SECONDS + ${TIMEOUT:-300}))
while :; do
  bad="$("${compose[@]}" ps --format '{{.Service}} {{.Health}}' | awk '$2 != "" && $2 != "healthy" {print $1}')"
  [ -z "$bad" ] && break
  if [ "$SECONDS" -ge "$deadline" ]; then
    echo "verify: not healthy: $bad" >&2
    exit 1
  fi
  sleep 5
done
migrate="$("${compose[@]}" ps -a --format '{{.Service}} {{.State}} {{.ExitCode}}' | awk '$1 == "migrate"')"
if [ -n "$migrate" ] && [ "$migrate" != "migrate exited 0" ]; then
  echo "verify: migrations did not finish cleanly ($migrate)" >&2
  exit 1
fi
"${compose[@]}" exec -T api python - <<'PY' || { echo "verify: the API is not ready" >&2; exit 1; }
import json, urllib.request
with urllib.request.urlopen("http://127.0.0.1:8000/api/v1/platform/health/ready", timeout=10) as r:
    body = json.load(r)
assert body["status"] == "ready", body
print(f"verify: API {body['version']} ready ({', '.join(f'{k} {v}' for k, v in body['checks'].items())})")
PY
