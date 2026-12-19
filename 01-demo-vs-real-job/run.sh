#!/bin/bash
# Run a script in the container: ./run.sh patch_timing.py
# Paid model runs need a key: ./run.sh --key-file ~/my.env run_episodes.py --budget-usd 5 ...
# The key file holds one line, ANTHROPIC_API_KEY=... Keep it outside this repo.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; . "$HERE/config.sh"
KEY=()
if [ "${1:-}" = "--key-file" ]; then KEY=(--env-file "$2"); shift 2; fi
[ $# -gt 0 ] || { echo "Usage: $0 [--key-file FILE] <script.py> [args]" >&2; exit 2; }
DB="postgresql+asyncpg://postgres:$DB_PASSWORD@$PG:5432"
mkdir -p "$HERE/output"
exec docker run --rm --network "$NET" ${KEY[@]+"${KEY[@]}"} \
  -e ENTERPRISESIM_DATABASE_URL="$DB/enterprisesim" \
  -e ENTERPRISESIM_TEST_DATABASE_URL="$DB/enterprisesim_test" \
  -e ENTERPRISESIM_ADMIN_DATABASE_URL="$DB/postgres" \
  -v "$HERE/scripts:/work/scripts:ro" -v "$HERE/output:/work/output" \
  "$IMAGE" python "/work/scripts/$1" "${@:2}"
