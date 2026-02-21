#!/usr/bin/env bash
# ── Train the Contagion GAT model ─────────────────────────────────────
set -euo pipefail
cd "$(dirname "$0")/../backend"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

echo "▸ Training Contagion GAT model"
python ml_pipeline.py "$@"
echo "  ✓ Model saved to data/output/"
