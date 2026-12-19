#!/bin/bash
# Remove the test database and network. Keeps the image and the checkout.
HERE="$(cd "$(dirname "$0")" && pwd)"; . "$HERE/config.sh"
docker rm -f -v "$PG"; docker network rm "$NET"
