#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NGROK_BIN="${HOME}/.local/bin/ngrok"
NGROK_DOMAIN="sacred-utter-self.ngrok-free.dev"

API_PID=""
NGROK_PID=""
WEB_PID=""

cleanup() {
  echo ""
  echo "Stopping SLAM Connect services..."
  for pid in "$WEB_PID" "$NGROK_PID" "$API_PID"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
    fi
  done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting SLAM Connect (FastAPI :8010 + ngrok + Next.js :3000)..."

# 1. Backend API (port 8010)
if ss -ltn 2>/dev/null | grep -q ':8010 '; then
  echo "  • Backend API already running on :8010"
else
  (
    cd "$ROOT/apps/api"
    exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8010 --reload
  ) &
  API_PID=$!
fi

# 2. Permanent ngrok tunnel -> :8010
if pgrep -f "ngrok.*$NGROK_DOMAIN" >/dev/null 2>&1; then
  echo "  • ngrok tunnel already running ($NGROK_DOMAIN)"
elif [[ -x "$NGROK_BIN" ]]; then
  "$NGROK_BIN" http --url="$NGROK_DOMAIN" 8010 --log stdout >/tmp/slam-ngrok.log 2>&1 &
  NGROK_PID=$!
else
  echo "  ! ngrok not found at $NGROK_BIN (skipping tunnel)"
fi

# 3. Frontend Next.js (port 3000)
if ss -ltn 2>/dev/null | grep -q ':3000 '; then
  echo "  • Frontend already running on :3000"
  echo ""
  echo "Frontend App:  http://localhost:3000"
  echo "Backend API:   http://127.0.0.1:8010/api/v1/health"
  echo "Exotel Tunnel: https://$NGROK_DOMAIN"
  echo "All services are already live. Press Ctrl+C to close this monitor."
  while true; do
    sleep 3600 &
    wait $!
  done
else
  echo ""
  echo "Frontend App:  http://localhost:3000"
  echo "Backend API:   http://127.0.0.1:8010/api/v1/health"
  echo "Exotel Tunnel: https://$NGROK_DOMAIN"
  echo "Press Ctrl+C to stop all services."
  echo ""
  cd "$ROOT/apps/web"
  exec npm run dev
fi
