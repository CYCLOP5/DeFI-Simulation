#!/usr/bin/env bash
# ── Start backend + frontend in parallel ──────────────────────────────
# Ctrl+C kills both processes.
set -euo pipefail
SCRIPT_DIR="$(dirname "$0")"

trap 'kill 0; exit 0' SIGINT SIGTERM

echo "═══════════════════════════════════════════════════"
echo "  ENCS — Development Mode"
echo "═══════════════════════════════════════════════════"

bash "$SCRIPT_DIR/run-backend.sh" &
BACKEND_PID=$!
sleep 2

bash "$SCRIPT_DIR/run-frontend.sh" &
FRONTEND_PID=$!

echo ""
echo "  Backend  → http://localhost:8000"
echo "  Frontend → http://localhost:5173"
echo "  Press Ctrl+C to stop both"
echo ""

wait
