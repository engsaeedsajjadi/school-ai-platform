#!/bin/sh
# Start a throwaway LiveKit server (signal on :7880) for CI and local integration tests.
# Keys come from the environment (CI generates fresh random ones per run); nothing here is a
# production setting: see docs/operations/LIVE_CLASSROOM.md for real deployments.
#   LIVEKIT_API_KEY, LIVEKIT_API_SECRET  required (secret: 32+ characters)
#   LIVEKIT_WEBHOOK_URL                  optional, where the server posts room events
#   LIVEKIT_IMAGE                        optional, defaults to the pinned server image
#   LIVEKIT_NODE_IP                      optional, the address media is offered on
#   LIVEKIT_REDIS_ADDRESS                optional host:port; needed when Egress (recording)
#                                        runs beside it (scripts/ci-start-livekit-egress.sh)
#   LIVEKIT_REDIS_DB                     optional, defaults to 12
set -eu
: "${LIVEKIT_API_KEY:?set LIVEKIT_API_KEY}"
: "${LIVEKIT_API_SECRET:?set LIVEKIT_API_SECRET}"
image=${LIVEKIT_IMAGE:-livekit/livekit-server:v1.14.0}
# WebRTC clients do not gather loopback candidates, so media must use a real interface address.
node_ip=${LIVEKIT_NODE_IP:-$(hostname -I | awk '{print $1}')}
dir=$(mktemp -d)
chmod 755 "$dir"
{
  echo "port: 7880"
  echo "bind_addresses: [\"127.0.0.1\", \"$node_ip\"]"
  echo "rtc:"
  echo "  tcp_port: 7881"
  echo "  port_range_start: 50000"
  echo "  port_range_end: 50200"
  echo "  use_external_ip: false"
  echo "  node_ip: $node_ip"
  echo "keys:"
  echo "  $LIVEKIT_API_KEY: $LIVEKIT_API_SECRET"
  echo "room:"
  echo "  auto_create: false"
  if [ -n "${LIVEKIT_REDIS_ADDRESS:-}" ]; then
    echo "redis:"
    echo "  address: $LIVEKIT_REDIS_ADDRESS"
    echo "  db: ${LIVEKIT_REDIS_DB:-12}"
  fi
  if [ -n "${LIVEKIT_WEBHOOK_URL:-}" ]; then
    echo "webhook:"
    echo "  api_key: $LIVEKIT_API_KEY"
    echo "  urls: [\"$LIVEKIT_WEBHOOK_URL\"]"
  fi
} > "$dir/livekit.yaml"
chmod 644 "$dir/livekit.yaml"
docker rm -f livekit >/dev/null 2>&1 || true
docker run -d --name livekit --network host -v "$dir:/etc/livekit:ro" "$image" \
  --config /etc/livekit/livekit.yaml
for _ in $(seq 1 60); do
  if curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:7880/ | grep -q '^2'; then
    rm -rf "$dir"
    exit 0
  fi
  sleep 1
done
docker logs livekit
exit 1
