#!/bin/sh
# Start LiveKit Egress (class recording) next to the server from scripts/ci-start-livekit.sh,
# which must have been started with LIVEKIT_REDIS_ADDRESS set to the same Valkey/Redis.
# For CI and local integration tests only: see docs/operations/LIVE_CLASSROOM.md for real
# deployments. Egress records with a headless Chrome and uploads the MP4 straight to the
# object storage named in each request.
#   LIVEKIT_API_KEY, LIVEKIT_API_SECRET  required, the server's keys
#   LIVEKIT_REDIS_ADDRESS                required host:port, the server's Redis
#   LIVEKIT_REDIS_DB                     optional, defaults to 12 (as the server)
#   LIVEKIT_EGRESS_IMAGE                 optional, defaults to the pinned Egress image
#   LIVEKIT_EGRESS_ROOM_CPU_COST         optional, cores one room recording reserves (1)
#   LIVEKIT_EGRESS_LOG_LEVEL             optional, defaults to info
set -eu
: "${LIVEKIT_API_KEY:?set LIVEKIT_API_KEY}"
: "${LIVEKIT_API_SECRET:?set LIVEKIT_API_SECRET}"
: "${LIVEKIT_REDIS_ADDRESS:?set LIVEKIT_REDIS_ADDRESS}"
image=${LIVEKIT_EGRESS_IMAGE:-livekit/egress:v1.12.0}
config=$(cat <<YAML
api_key: $LIVEKIT_API_KEY
api_secret: $LIVEKIT_API_SECRET
ws_url: ws://127.0.0.1:7880
redis:
  address: $LIVEKIT_REDIS_ADDRESS
  db: ${LIVEKIT_REDIS_DB:-12}
health_port: 9091
# CI runners have 2 to 4 cores; Egress refuses a room recording below its default cost of 3.
cpu_cost:
  room_composite_cpu_cost: ${LIVEKIT_EGRESS_ROOM_CPU_COST:-1}
template_port: 7980
log_level: ${LIVEKIT_EGRESS_LOG_LEVEL:-info}
YAML
)
docker rm -f livekit-egress >/dev/null 2>&1 || true
# The config travels in the environment, not a file, so the keys never touch the disk.
EGRESS_CONFIG_BODY="$config" docker run -d --name livekit-egress --network host \
  --cap-add SYS_ADMIN -e EGRESS_CONFIG_BODY "$image" >/dev/null
for _ in $(seq 1 90); do
  if curl -sf http://127.0.0.1:9091/ >/dev/null 2>&1; then
    exit 0
  fi
  sleep 1
done
docker logs --tail 100 livekit-egress
exit 1
