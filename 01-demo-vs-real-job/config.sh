# Shared settings. Override any of these from your shell.
ES_COMMIT=2579f41c075626892da6a27b3a687f92c20c3794
ES_DIR="${ES_DIR:-$HERE/enterprisesim}"
IMAGE="${IMAGE:-sg-ai-tests:2579f41}"
NET="${NET:-sg-ai-tests}"
PG="${PG:-sg-ai-tests-pg}"
DB_PASSWORD="${DB_PASSWORD:-local-only}"   # throwaway local database, not published on any port
