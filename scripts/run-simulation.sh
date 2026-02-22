#!/usr/bin/env bash
# ── Run simulation from CLI (no API server needed) ────────────────────
# Starts Anvil, builds artifacts, deploys contracts, then runs the
# simulation engine directly.
#
# Usage:
#   ./run-simulation.sh
#   ./run-simulation.sh --attack-volume 10000000 --workers 8
set -euo pipefail
SCRIPT_DIR="$(dirname "$0")"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

# ── Build Rust wheel ─────────────────────────────────────────────────
echo "▸ Building Rust AMM engine"
cd "$ROOT/backend/encs_rust"
maturin develop --release 2>&1 | tail -3
cd "$ROOT"

# ── Build Foundry artifacts ──────────────────────────────────────────
if command -v forge &>/dev/null; then
  echo "▸ Building Solidity contracts"
  cd "$ROOT/backend/blockchain"
  forge build --silent
  cd "$ROOT"
fi

# ── Start Anvil if not already running ───────────────────────────────
ANVIL_PID=""
if lsof -i :8545 &>/dev/null 2>&1; then
  echo "▸ Anvil already running on :8545"
else
  if command -v anvil &>/dev/null; then
    echo "▸ Starting Anvil on :8545"
    anvil --silent &
    ANVIL_PID=$!
    for i in $(seq 1 30); do
      if curl -sf http://127.0.0.1:8545 -X POST -H 'Content-Type: application/json' \
           -d '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}' &>/dev/null; then
        echo "  ✓ Anvil ready (pid $ANVIL_PID)"
        break
      fi
      sleep 0.2
    done
  else
    echo "  ⚠  anvil not found — Layer 2 crash tests will spawn their own instances"
  fi
fi

cleanup() {
  if [[ -n "$ANVIL_PID" ]]; then
    echo "▸ Stopping Anvil (pid $ANVIL_PID)"
    kill "$ANVIL_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT SIGINT SIGTERM

# ── Run simulation ───────────────────────────────────────────────────
echo ""
cd "$ROOT/backend"
python simulation_engine.py "$@"
