#!/usr/bin/env bash
# One command that reproduces the whole delivery on a clean checkout (Linux/macOS/WSL/Git Bash).
# Phases are independent: the frontend build writes static files only, the migration/seeding only touch
# the database. The only ordering requirement is that the build finishes before pytest runs, because
# the suite asserts that frontend/dist/index.html exists (and refuses to run otherwise).
set -euo pipefail
cd "$(dirname "$0")/.."

PY=${PYTHON:-python3}

# SKIP_INSTALL=1 reuses an environment that already has the dependencies (useful offline).
if [ "${SKIP_INSTALL:-0}" = "1" ]; then
  echo "== [1/5] python deps == skipped (SKIP_INSTALL=1)"
else
  echo "== [1/5] python deps =="
  "$PY" -m pip install -r requirements.txt
  "$PY" -m playwright install chromium
fi

echo "== [2/5] frontend build (must precede pytest) =="
(cd frontend && npm ci && npm run typecheck && npm run build)

echo "== [3/5] schema migration (PostgreSQL when DATABASE_URL is set) =="
"$PY" tools/migrate.py

echo "== [4/5] deterministic seed data =="
PYTHONPATH=backend "$PY" -m app.cli seed

echo "== [5/5] full suite (TEST_DB_URL points the suite at PostgreSQL; unset = scratch SQLite) =="
"$PY" -m pytest -v
