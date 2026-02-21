#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  Rust-eze — Train the GNN contagion model
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

cd "$ROOT"
echo "[ml] Training GNN contagion model…"
exec python backend/ml_pipeline.py "$@"
