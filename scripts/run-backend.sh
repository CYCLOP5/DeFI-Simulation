#!/usr/bin/env bash
# ── Start the FastAPI backend ─────────────────────────────────────────
# Ensures Rust wheel, Foundry artifacts, and Anvil are all ready before
# launching the API server.
#
# Flags:
#   --skip-build    skip Rust + Foundry rebuild (use cached artifacts)
#   --no-anvil      don't start Anvil (e.g. running externally)
set -euo pipefail
SCRIPT_DIR="$(dirname "$0")"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

SKIP_BUILD=false
NO_ANVIL=false
for arg in "$@"; do
  case "$arg" in
    --skip-build) SKIP_BUILD=true ;;
    --no-anvil)   NO_ANVIL=true ;;
  esac
done

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

# ── 1. Build Rust AMM wheel (if needed) ──────────────────────────────
if [[ "$SKIP_BUILD" == false ]]; then
  echo "▸ Building Rust AMM engine"
  cd "$ROOT/backend/encs_rust"
  maturin develop --release 2>&1 | tail -3
  cd "$ROOT"
fi

# ── 2. Build Foundry contracts (ABIs required by web3_client) ─────────
if [[ "$SKIP_BUILD" == false ]] && command -v forge &>/dev/null; then
  echo "▸ Building Solidity contracts"
  cd "$ROOT/backend/blockchain"
  forge build --silent
  cd "$ROOT"
elif [[ ! -d "$ROOT/backend/blockchain/out" ]]; then
  echo "  ⚠  Foundry out/ not found and forge unavailable — web3 layer will fail"
fi

# ── 3. Start Anvil (local devnet) ────────────────────────────────────
ANVIL_PID=""
if [[ "$NO_ANVIL" == false ]]; then
  if lsof -i :8545 &>/dev/null 2>&1; then
    echo "▸ Anvil already running on :8545"
  else
    if command -v anvil &>/dev/null; then
      echo "▸ Starting Anvil on :8545"
      anvil --silent &
      ANVIL_PID=$!
      # wait until responsive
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
fi

# ── 4. Deploy contracts to Anvil (if running) ────────────────────────
if [[ "$NO_ANVIL" == false ]] && lsof -i :8545 &>/dev/null 2>&1; then
  echo "▸ Deploying contract stack to Anvil"
  cd "$ROOT/backend"
  python -c "
import web3_client
stack = web3_client.deploy_full_stack()
for name, addr in stack['addresses'].items():
    print(f'  {name:25s} {addr}')
" 2>&1 || echo "  ⚠  Deploy failed (non-fatal — Layer 2 uses ephemeral forks)"
  cd "$ROOT"
fi

# ── cleanup on exit ──────────────────────────────────────────────────
cleanup() {
  if [[ -n "$ANVIL_PID" ]]; then
    echo ""
    echo "▸ Stopping Anvil (pid $ANVIL_PID)"
    kill "$ANVIL_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT SIGINT SIGTERM

# ── 5. Start the API server ──────────────────────────────────────────
echo ""
echo "═══════════════════════════════════════════════════"
echo "  Backend ready — http://localhost:8000/api"
echo "  Anvil devnet — http://localhost:8545"
echo "═══════════════════════════════════════════════════"
echo ""
cd "$ROOT/backend"
python api.py
