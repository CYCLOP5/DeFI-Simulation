#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  Rust-eze — Start both backend + frontend in parallel
#  Ctrl-C kills both processes.
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cleanup() {
  # prevent re-entrant cleanup
  trap - EXIT INT TERM
  echo ""
  echo "[dev] Shutting down…"
  # kill child processes individually, not the whole group
  kill "$BACKEND_PID" 2>/dev/null || true
  kill "$FRONTEND_PID" 2>/dev/null || true
  wait "$BACKEND_PID" 2>/dev/null || true
  wait "$FRONTEND_PID" 2>/dev/null || true
  echo "[dev] Stopped."
  exit 0
}
trap cleanup EXIT INT TERM

# Backend
"$ROOT/scripts/run-backend.sh" &
BACKEND_PID=$!

# Give backend a moment to start before frontend
sleep 2

# Frontend
"$ROOT/scripts/run-frontend.sh" &
FRONTEND_PID=$!

echo "[dev] Backend PID=$BACKEND_PID  |  Frontend PID=$FRONTEND_PID"
echo "[dev] Press Ctrl-C to stop both."

wait
