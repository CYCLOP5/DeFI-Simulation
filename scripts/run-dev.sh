#!/usr/bin/env bash
# ── Start backend + frontend in parallel ──────────────────────────────
# Backend auto-starts Anvil, deploys contracts, then launches FastAPI.
# Frontend starts Vite dev server.  Ctrl+C kills everything.
set -euo pipefail
SCRIPT_DIR="$(dirname "$0")"

trap 'kill 0; exit 0' SIGINT SIGTERM

echo "═══════════════════════════════════════════════════"
echo "  ENCS — Development Mode"
echo "═══════════════════════════════════════════════════"
echo ""

# Backend handles Anvil + contract deploy + API
bash "$SCRIPT_DIR/run-backend.sh" &
BACKEND_PID=$!

# Wait for API to be responsive before starting frontend
echo "▸ Waiting for backend API..."
for i in $(seq 1 60); do
  if curl -sf http://localhost:8000/api/health &>/dev/null; then
    echo "  ✓ Backend API ready"
    break
  fi
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo "  ✗ Backend process died"
    exit 1
  fi
  sleep 1
done

bash "$SCRIPT_DIR/run-frontend.sh" &
FRONTEND_PID=$!

echo ""
echo "  Backend  → http://localhost:8000/api"
echo "  Anvil    → http://localhost:8545"
echo "  Frontend → http://localhost:5173"
echo "  Press Ctrl+C to stop all"
echo ""

wait
