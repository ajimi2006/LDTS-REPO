#!/usr/bin/env bash
# Runs the browser E2E suite against a throw-away, freshly seeded database and the Python server (port 4100).
set -euo pipefail
cd "$(dirname "$0")/.."
PGURL_BASE="${PG_ADMIN_URL:-postgresql://postgres:postgres@localhost:5432}"
DB=ldts_e2e
psql "$PGURL_BASE/postgres" -qc "DROP DATABASE IF EXISTS $DB" -c "CREATE DATABASE $DB"
export DATABASE_URL="$PGURL_BASE/$DB" UPLOAD_DIR="$(mktemp -d)" RATE_LIMIT_ENABLED=false WEB_DIST_DIR="$PWD/web/dist" APP_ENV=development
PY="${PYTHON:-backend/.venv/bin/python}"
(cd backend && "$OLDPWD/$PY" -m app.seed)
(cd backend && "$OLDPWD/$PY" -m uvicorn app.main:app --port 4100 > /tmp/ldts-e2e-server.log 2>&1 & echo $! > /tmp/ldts-e2e.pid)
trap 'kill $(cat /tmp/ldts-e2e.pid) 2>/dev/null || true' EXIT
for i in $(seq 1 30); do curl -sf localhost:4100/api/health >/dev/null && break; sleep 1; done
BASE_URL=http://localhost:4100 node e2e/e2e.mjs
