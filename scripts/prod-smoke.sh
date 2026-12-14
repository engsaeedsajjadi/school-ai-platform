#!/usr/bin/env bash
# End-to-end check of the production compose stack on one machine (CI job "production"):
# brings it up with freshly generated secrets, checks every service's health, the edge's TLS
# and security headers, a login, that /metrics is closed at the edge and scraped by Prometheus,
# then makes an encrypted backup, wipes every volume, restores, and checks the data came back.
# Usage: scripts/prod-smoke.sh            (uses images school-api:local and school-web:local)
# Env:   SCHOOL_API_IMAGE / SCHOOL_WEB_IMAGE to test other tags; KEEP=1 leaves the stack up.
set -euo pipefail
cd "$(dirname "$0")/.."

work="$(mktemp -d)"
chmod 700 "$work"
rand() { head -c 64 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "${1:-40}"; }
cat >"$work/prod.env" <<EOF
COMPOSE_PROJECT_NAME=school-prod-smoke
POSTGRES_USER=school
POSTGRES_PASSWORD=$(rand)
POSTGRES_DB=school
SCHOOL_APP_DB_USER=school_app
SCHOOL_APP_DB_PASSWORD=$(rand)
VALKEY_PASSWORD=$(rand 40)
SCHOOL_JWT_SECRET=$(rand 48)
SCHOOL_DATA_ENCRYPTION_KEY=$(head -c 32 /dev/urandom | base64)
SCHOOL_STORAGE_ACCESS_KEY=$(rand 20)
SCHOOL_STORAGE_SECRET_KEY=$(rand 40)
SCHOOL_METRICS_TOKEN=$(rand 40)
SCHOOL_PUBLIC_WEB_URL=https://localhost:9443
SCHOOL_SMTP_HOST=smtp.invalid
SCHOOL_SMTP_FROM=no-reply@school.example.com
SITE_ADDRESS=localhost
EDGE_BIND=127.0.0.1
EDGE_HTTP_PORT=9080
EDGE_HTTPS_PORT=9443
PROMETHEUS_PORT=9099
ALERTMANAGER_PORT=9098
GRAFANA_PORT=9097
GRAFANA_ADMIN_PASSWORD=$(rand 32)
SCHOOL_API_IMAGE=${SCHOOL_API_IMAGE:-school-api:local}
SCHOOL_WEB_IMAGE=${SCHOOL_WEB_IMAGE:-school-web:local}
EOF
# Only prod.env may configure the stack, as on a server. Compose lets the caller's environment
# win over --env-file, and CI exports test values for its other jobs (a localhost storage
# endpoint, test secrets, SCHOOL_ENVIRONMENT=test), so drop every variable the compose files
# read. The two image tags the caller may set are already in prod.env.
while read -r var; do unset "$var"; done < <(
  grep -ohE '\$\{[A-Z_][A-Z0-9_]*' docker-compose.yml docker-compose.prod.yml | cut -c3- | sort -u
)
export COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file $work/prod.env"
read -r -a dc <<<"$COMPOSE --profile monitoring"

cleanup() {
  if [ "${KEEP:-0}" != "1" ]; then "${dc[@]}" down -v --remove-orphans >/dev/null 2>&1 || true; fi
  rm -rf "$work"
}
trap cleanup EXIT

fail() {
  echo "prod-smoke: FAIL: $*" >&2
  "${dc[@]}" ps -a >&2 || true
  "${dc[@]}" logs --tail 40 >&2 || true
  exit 1
}
edge() { curl -sk --resolve localhost:9443:127.0.0.1 "$@"; }
code() { edge -o /dev/null -w '%{http_code}' "$@"; }
wait_healthy() {
  for _ in $(seq 1 60); do
    local bad
    bad="$("${dc[@]}" ps --format '{{.Service}} {{.Health}}' | awk '$2 != "healthy" && $1 != "prometheus" {print $1}')"
    [ -z "$bad" ] && return 0
    sleep 5
  done
  fail "not healthy: $bad"
}

echo "prod-smoke: starting the stack"
"${dc[@]}" up -d --no-build >/dev/null 2>&1 || fail "compose up"
wait_healthy
[ "$("${dc[@]}" ps -a --format '{{.Service}} {{.ExitCode}}' | awk '$1 == "migrate" {print $2}')" = 0 ] ||
  fail "migrations did not finish cleanly"

echo "prod-smoke: resource limits"
for svc in api worker web postgres valkey objectstore edge; do
  limits="$(docker inspect -f '{{.HostConfig.Memory}} {{.HostConfig.PidsLimit}}' "$("${dc[@]}" ps -q "$svc")")"
  case "$limits" in "0 "* | *" 0" | *"<nil>"*) fail "$svc runs without a memory or process limit ($limits)" ;; esac
done
echo "prod-smoke: valkey asks for a password"
# Inside the compose network, a client without the password must be refused (SEC-14).
grep -q NOAUTH <<<"$("${dc[@]}" exec -T valkey valkey-cli ping 2>&1)" ||
  fail "valkey answers without a password"
cmdlines="$("${dc[@]}" exec -T valkey sh -c 'cat /proc/[0-9]*/cmdline 2>/dev/null' | tr '\0' ' ')"
! grep -qF "$(grep '^VALKEY_PASSWORD=' "$work/prod.env" | cut -d= -f2)" <<<"$cmdlines" ||
  fail "the valkey password is on a command line"
echo "prod-smoke: networks and trusted proxy"
# The data services sit only on the internal backend network; the API trusts X-Forwarded-For
# only from the web container's fixed address (SEC-09, REM-018).
backend_net=school-prod-smoke_backend
[ "$(docker network inspect -f '{{.Internal}}' "$backend_net")" = true ] ||
  fail "$backend_net is not internal"
for svc in postgres valkey objectstore; do
  nets="$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$("${dc[@]}" ps -q "$svc")")"
  [ "$nets" = "$backend_net " ] || fail "$svc is on networks: $nets"
done
web_ip="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$("${dc[@]}" ps -q web)")"
trusted="$("${dc[@]}" exec -T api printenv FORWARDED_ALLOW_IPS)"
[ -n "$web_ip" ] && [ "$trusted" = "$web_ip" ] ||
  fail "the API trusts X-Forwarded-For from '$trusted', web is at '$web_ip'"
# Any HTTP status line (the object store answers 403 to an anonymous request) means it is reachable.
! grep -q 'HTTP/' <<<"$("${dc[@]}" exec -T edge wget -S -T 3 -O /dev/null http://objectstore:8333/ 2>&1 || true)" ||
  fail "the edge reaches the object store"
echo "prod-smoke: health and edge"
[ "$(code https://localhost:9443/api/v1/platform/health/live)" = 200 ] || fail "live"
grep -q '"database":"ok","redis":"ok"' <<<"$(edge https://localhost:9443/api/v1/platform/health/ready)" ||
  fail "ready"
[ "$(code https://localhost:9443/login)" = 200 ] || fail "login page"
[ "$(code https://localhost:9443/sw.js)" = 200 ] || fail "service worker (public/) missing"
[ "$(code https://localhost:9443/metrics)" = 404 ] || fail "/metrics must not be public"
[ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:9080/login)" = 308 ] ||
  fail "plain HTTP must redirect to HTTPS"
headers="$(edge -sI https://localhost:9443/login)"
for h in strict-transport-security content-security-policy x-content-type-options; do
  grep -qi "^$h:" <<<"$headers" || fail "header $h missing"
done
! grep -qi '^x-powered-by:' <<<"$headers" || fail "X-Powered-By must be removed"
# Scripts run only with the per-request nonce (SEC-05): no 'unsafe-inline' for scripts.
script_src="$(grep -i '^content-security-policy:' <<<"$headers" | tr ';' '\n' | grep -E '^ ?script-src ')"
grep -q "'nonce-" <<<"$script_src" || fail "page CSP has no nonce"
! grep -q "unsafe-inline" <<<"$script_src" || fail "page CSP allows inline scripts"
[ "$(edge -sI https://localhost:9443/login | grep -i '^content-security-policy:')" != \
  "$(grep -i '^content-security-policy:' <<<"$headers")" ] || fail "CSP nonce is not fresh per request"
# Only the edge may publish a port to the network; the monitoring services only on 127.0.0.1.
for id in $("${dc[@]}" ps -q); do
  name="$(docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}' "$id")"
  published="$(docker port "$id" || true)"
  case "$name" in
    edge) ;;
    prometheus | alertmanager | grafana)
      if [ -n "$published" ] && grep -qv -- '-> 127\.0\.0\.1:' <<<"$published"; then
        fail "$name publishes beyond 127.0.0.1: $published"
      fi
      ;;
    *) [ -z "$published" ] || fail "$name publishes $published" ;;
  esac
done

echo "prod-smoke: login"
admin_pw="$(rand 32)"
"${dc[@]}" exec -T -e SCHOOL_BOOTSTRAP_ADMIN_PASSWORD="$admin_pw" api \
  school-api bootstrap-admin --email ops@school.example.com --display-name Ops >/dev/null
login() {
  code -X POST https://localhost:9443/api/v1/auth/login -H 'content-type: application/json' \
    -d "{\"email\":\"ops@school.example.com\",\"password\":\"$admin_pw\"}"
}
[ "$(login)" = 200 ] || fail "login through the edge"
"${dc[@]}" exec -T api python - <<'PY' >/dev/null
import io

from school_api.core.config import get_settings
from school_api.core.storage import get_store

store = get_store(get_settings())
store.put("smoke/one.txt", io.BytesIO("فایل آزمون".encode()), "text/plain; charset=utf-8")
store.put("smoke/two.bin", io.BytesIO(bytes(range(256)) * 1000), "application/octet-stream")
PY

echo "prod-smoke: monitoring"
for _ in $(seq 1 30); do
  up="$(curl -s 'http://127.0.0.1:9099/api/v1/query?query=up%7Bjob%3D%22school-api%22%7D' |
    python3 -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "")')"
  [ "$up" = 1 ] && break
  sleep 5
done
[ "$up" = 1 ] || fail "Prometheus does not scrape the API"
rules="$(curl -s http://127.0.0.1:9099/api/v1/rules |
  python3 -c 'import json,sys; print(sum(len(g["rules"]) for g in json.load(sys.stdin)["data"]["groups"]))')"
[ "$rules" -ge 7 ] || fail "alert rules not loaded"
am="$(curl -s http://127.0.0.1:9099/api/v1/alertmanagers |
  python3 -c 'import json,sys; print(len(json.load(sys.stdin)["data"]["activeAlertmanagers"]))')"
[ "$am" -ge 1 ] || fail "Prometheus has no Alertmanager to send alerts to"
gpass="$(sed -n 's/^GRAFANA_ADMIN_PASSWORD=//p' "$work/prod.env")"
[ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:9097/api/search)" = 401 ] ||
  fail "Grafana answers without a sign-in"
[ "$(curl -s -o /dev/null -w '%{http_code}' -u admin:admin http://127.0.0.1:9097/api/search)" = 401 ] ||
  fail "Grafana accepts its default password"
# The provisioned dashboard's queries return data through the provisioned data source.
ok="$(curl -s -u "admin:$gpass" -H 'Content-Type: application/json' http://127.0.0.1:9097/api/ds/query \
  -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"school-prometheus"},"expr":"up{job=\"school-api\"}","instant":true}]}' |
  python3 -c 'import json,sys; f=json.load(sys.stdin)["results"]["A"]["frames"]; print(f[0]["data"]["values"][1][0] if f else "")')"
[ "$ok" = 1 ] || fail "Grafana cannot read Prometheus"
dash="$(curl -s -u "admin:$gpass" http://127.0.0.1:9097/api/dashboards/uid/school-overview |
  python3 -c 'import json,sys; print(len(json.load(sys.stdin)["dashboard"]["panels"]))')"
[ "$dash" -ge 10 ] || fail "the operations dashboard is not provisioned"

echo "prod-smoke: encrypted backup, wipe, restore"
age-keygen -o "$work/backup.key" 2>/dev/null
age-keygen -y "$work/backup.key" >"$work/backup.pub"
BACKUP_AGE_RECIPIENTS="$work/backup.pub" scripts/backup.sh "$work/backup"
[ -s "$work/backup/backup.tar.age" ] || fail "the backup is not encrypted"
[ "$(find "$work/backup" -mindepth 1 -printf '%P\n' | sort | tr '\n' ' ')" = "SHA256SUMS backup.tar.age " ] ||
  fail "the encrypted backup left plaintext next to it"
"${dc[@]}" down -v >/dev/null 2>&1
"${dc[@]}" up -d --no-build >/dev/null 2>&1
wait_healthy
[ "$(login)" = 401 ] || fail "the wiped stack should not know the admin"
if scripts/restore.sh "$work/backup" --yes 2>/dev/null; then fail "restore without the key"; fi
BACKUP_AGE_IDENTITY="$work/backup.key" scripts/restore.sh "$work/backup" --yes
wait_healthy
[ "$(login)" = 200 ] || fail "login after restore"
"${dc[@]}" exec -T api python - <<'PY' || fail "files after restore"
from school_api.core.config import get_settings
from school_api.core.storage import get_store

store = get_store(get_settings())
assert b"".join(store.open("smoke/one.txt").body).decode() == "فایل آزمون"
assert b"".join(store.open("smoke/two.bin").body) == bytes(range(256)) * 1000
PY
echo "prod-smoke: deploy a new release, then roll it back"
api_now="${SCHOOL_API_IMAGE:-school-api:local}"
web_now="${SCHOOL_WEB_IMAGE:-school-web:local}"
docker tag "$api_now" school-api:smoke-next
docker tag "$web_now" school-web:smoke-next
running() { docker inspect -f '{{.Config.Image}}' "$("${dc[@]}" ps -q "$1")"; }
rm -rf .deploy.smoke && mkdir .deploy.smoke
deploy_dir() { (export DEPLOY_STATE=.deploy.smoke && "$@"); }
deploy_dir scripts/deploy.sh school-api:smoke-next school-web:smoke-next || fail "deploy"
[ "$(running api)" = school-api:smoke-next ] && [ "$(running web)" = school-web:smoke-next ] ||
  fail "deploy did not switch the release"
ls -d backups/pre-deploy-* >/dev/null 2>&1 || fail "deploy took no backup"
[ "$(login)" = 200 ] || fail "login after deploy"
deploy_dir scripts/rollback.sh --yes || fail "rollback"
[ "$(running api)" = "$api_now" ] && [ "$(running web)" = "$web_now" ] ||
  fail "rollback did not restore the previous release"
[ "$(login)" = 200 ] || fail "login after rollback"
rm -rf .deploy.smoke backups/pre-deploy-*
docker image rm school-api:smoke-next school-web:smoke-next >/dev/null

echo "prod-smoke: PASS"
