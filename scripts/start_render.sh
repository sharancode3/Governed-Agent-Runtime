#!/usr/bin/env bash
set -euo pipefail

# Start local OPA 1.4.2 inside the container on loopback 8181
opa run --server --addr=127.0.0.1:8181 /app/policies/gar &
OPA_PID=$!

cleanup() {
  kill "$OPA_PID" >/dev/null 2>&1 || true
}
trap cleanup EXIT

for _ in $(seq 1 30); do
  if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8181/health', timeout=1)" >/dev/null 2>&1; then
    break
  fi
  sleep 0.3
done

# Apply migrations and seed synthetic baseline if database is unseeded (or reset when requested)
if [ "${GAR_DEMO_RESET_ON_BOOT:-true}" = "true" ]; then
  python -m app.demo reset
else
  python -m app.demo migrate
  python -m app.demo seed
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --timeout-graceful-shutdown 10
