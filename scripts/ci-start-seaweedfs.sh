#!/bin/sh
# Start a throwaway SeaweedFS (S3 API on :8333) for CI, with the CI-only keys from the
# environment. Not for production: see deploy/ and docs/operations for real deployments.
set -eu
dir=$(mktemp -d)
# The image runs as a non-root user: it must be able to enter the folder and read the file.
chmod 755 "$dir"
printf '{"identities":[{"name":"school","credentials":[{"accessKey":"%s","secretKey":"%s"}],"actions":["Admin","Read","Write","List","Tagging"]}]}' \
  "$SCHOOL_STORAGE_ACCESS_KEY" "$SCHOOL_STORAGE_SECRET_KEY" > "$dir/s3.json"
chmod 644 "$dir/s3.json"
docker run -d --name seaweedfs -p 8333:8333 -v "$dir:/etc/seaweedfs-s3:ro" "$SEAWEEDFS_IMAGE" \
  server -s3 -s3.port=8333 -s3.config=/etc/seaweedfs-s3/s3.json
for _ in $(seq 1 60); do
  # Any HTTP answer (403 for an anonymous request) means the S3 API is up.
  if curl -s -o /dev/null -w '%{http_code}' http://localhost:8333/ | grep -q '^[1-5]'; then
    exit 0
  fi
  sleep 1
done
docker logs seaweedfs
exit 1
