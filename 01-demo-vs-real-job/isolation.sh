#!/bin/bash
# Repeat the scripted test at each PostgreSQL isolation level, then restore the default.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; . "$HERE/config.sh"
sql() { docker exec "$PG" psql -U postgres -qc "$1"; }
trap 'sql "ALTER ROLE postgres RESET default_transaction_isolation"' EXIT
for level in "read committed" "repeatable read" "serializable"; do
  sql "ALTER ROLE postgres SET default_transaction_isolation = '$level'"
  "$HERE/run.sh" isolation_levels.py "$level"
done
