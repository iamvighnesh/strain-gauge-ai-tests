#!/bin/bash
# Fetch EnterpriseSim at the tested commit, build the image, start PostgreSQL 16.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; . "$HERE/config.sh"
if [ ! -d "$ES_DIR" ]; then
  git clone https://github.com/EnterpriseSim/enterprisesim.git "$ES_DIR"
  git -C "$ES_DIR" checkout --quiet "$ES_COMMIT"
fi
[ "$(git -C "$ES_DIR" rev-parse HEAD)" = "$ES_COMMIT" ] || { echo "$ES_DIR is not at $ES_COMMIT" >&2; exit 1; }
docker image inspect "$IMAGE" >/dev/null 2>&1 || docker build -f "$HERE/docker/Dockerfile" -t "$IMAGE" "$ES_DIR"
docker network inspect "$NET" >/dev/null 2>&1 || docker network create "$NET" >/dev/null
docker container inspect "$PG" >/dev/null 2>&1 || \
  docker create --name "$PG" --network "$NET" -e POSTGRES_PASSWORD="$DB_PASSWORD" postgres:16 >/dev/null
docker start "$PG" >/dev/null
for _ in $(seq 60); do docker exec "$PG" pg_isready -q -h 127.0.0.1 -U postgres && { echo "Ready."; exit 0; }; sleep 1; done
echo "PostgreSQL did not start" >&2; exit 1
