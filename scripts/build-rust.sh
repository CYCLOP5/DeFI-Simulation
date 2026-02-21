#!/usr/bin/env bash
# ── Build and install the Rust AMM engine wheel ──────────────────────
set -euo pipefail
cd "$(dirname "$0")/../backend/encs_rust"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

echo "▸ Building Rust wheel (maturin develop --release)"
maturin develop --release

echo "▸ Running Rust tests"
cargo test

echo "  ✓ Rust engine built and tested"
