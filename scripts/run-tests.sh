#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  Rust-eze — Run Foundry smart-contract tests
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if ! command -v forge &>/dev/null; then
  echo "[test] Foundry not installed. See https://book.getfoundry.sh/"
  exit 1
fi

cd "$ROOT/backend/blockchain"
echo "[test] Running Foundry tests…"
exec forge test -vv "$@"
