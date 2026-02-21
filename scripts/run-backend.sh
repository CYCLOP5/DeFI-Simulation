#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  Rust-eze — Start Anvil + FastAPI backend (uvicorn)
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

# ── start anvil (local ethereum node) in the background ───────────
ANVIL_PORT=8545

# kill any leftover anvil from a previous run
if lsof -ti :"$ANVIL_PORT" &>/dev/null; then
  echo "[backend] Killing existing process on port $ANVIL_PORT"
  kill "$(lsof -ti :"$ANVIL_PORT")" 2>/dev/null || true
  sleep 1
fi

echo "[backend] Starting Anvil on http://127.0.0.1:$ANVIL_PORT"
anvil --host 127.0.0.1 --port "$ANVIL_PORT" --silent &
ANVIL_PID=$!

# ensure anvil is cleaned up on exit
cleanup() {
  echo "[backend] Shutting down Anvil (pid $ANVIL_PID)"
  kill "$ANVIL_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# wait for anvil to be ready (up to 10 s)
for i in $(seq 1 20); do
  if curl -sf http://127.0.0.1:"$ANVIL_PORT" -X POST \
       -H "Content-Type: application/json" \
       -d '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}' \
       &>/dev/null; then
    echo "[backend] Anvil ready"
    break
  fi
  sleep 0.5
done

# ── start fastapi ─────────────────────────────────────────────────
cd "$ROOT/backend"
echo "[backend] Starting FastAPI on http://localhost:8000"
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
