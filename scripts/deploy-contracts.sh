#!/usr/bin/env bash
# ── Build + deploy Solidity contracts ─────────────────────────────────
# Usage:
#   ./deploy-contracts.sh              # build only
#   ./deploy-contracts.sh --deploy     # build + deploy to local Anvil
set -euo pipefail
cd "$(dirname "$0")/../backend/blockchain"

echo "▸ Building Solidity contracts"
forge build

echo "▸ Running Foundry tests"
forge test -vv

if [[ "${1:-}" == "--deploy" ]]; then
    echo ""
    echo "▸ Deploying to local Anvil (localhost:8545)"
    # Start Anvil if not running
    if ! lsof -i :8545 &>/dev/null; then
        echo "  Starting Anvil..."
        anvil --silent &
        ANVIL_PID=$!
        sleep 2
        trap "kill $ANVIL_PID 2>/dev/null" EXIT
    fi
    forge script script/Deploy.s.sol --rpc-url http://localhost:8545 --broadcast
    echo "  ✓ Contracts deployed"
else
    echo ""
    echo "  ✓ Contracts built and tested (use --deploy to deploy to Anvil)"
fi
