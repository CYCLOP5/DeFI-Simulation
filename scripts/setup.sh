#!/usr/bin/env bash
# ── Full project setup ────────────────────────────────────────────────
# Installs all dependencies: conda env, pip packages, npm, Rust wheel,
# Foundry contracts, and ZK circuit artifacts.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

echo "═══════════════════════════════════════════════════"
echo "  ENCS — Full Project Setup"
echo "═══════════════════════════════════════════════════"

# ── 1. Conda environment ─────────────────────────────────────────────
ENV_NAME="rust_eze_sim"
if ! conda info --envs | grep -q "$ENV_NAME"; then
    echo "▸ Creating conda environment: $ENV_NAME"
    conda env create -f backend/environment.yml -n "$ENV_NAME" -y
else
    echo "▸ Conda env '$ENV_NAME' already exists — updating"
    conda env update -f backend/environment.yml -n "$ENV_NAME" --prune
fi

echo "▸ Activating $ENV_NAME"
eval "$(conda shell.bash hook)"
conda activate "$ENV_NAME"

# ── 2. Pip extras ────────────────────────────────────────────────────
echo "▸ Installing pip dev dependencies"
pip install -r backend/requirements-dev.txt -q

# ── 3. Rust / Maturin wheel ─────────────────────────────────────────
echo "▸ Building Rust AMM engine (maturin)"
cd "$ROOT/backend/encs_rust"
maturin develop --release
cd "$ROOT"

# ── 4. Foundry contracts ────────────────────────────────────────────
echo "▸ Installing Foundry dependencies"
cd "$ROOT/backend/blockchain"
if command -v forge &>/dev/null; then
    forge install --no-commit 2>/dev/null || true
    forge build
else
    echo "  ⚠  forge not found — skipping Solidity build"
    echo "     Install: curl -L https://foundry.paradigm.xyz | bash && foundryup"
fi
cd "$ROOT"

# ── 5. ZK circuit artifacts ─────────────────────────────────────────
CIRCUIT_DIR="$ROOT/backend/blockchain/circuits"
if [ -f "$CIRCUIT_DIR/build_circuit.sh" ] && command -v circom &>/dev/null; then
    echo "▸ Building ZK circuit artifacts"
    cd "$CIRCUIT_DIR" && bash build_circuit.sh
    cd "$ROOT"
else
    echo "  ⚠  circom not found or no build script — skipping ZK build"
fi

# ── 6. Frontend ─────────────────────────────────────────────────────
echo "▸ Installing frontend dependencies"
cd "$ROOT/frontend"
npm install
cd "$ROOT"

echo ""
echo "═══════════════════════════════════════════════════"
echo "  ✓ Setup complete"
echo "  Run:  scripts/run-dev.sh   (starts backend + frontend)"
echo "═══════════════════════════════════════════════════"
