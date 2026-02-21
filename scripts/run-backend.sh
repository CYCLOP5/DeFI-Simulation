#!/usr/bin/env bash
# ── Start the FastAPI backend ─────────────────────────────────────────
set -euo pipefail
cd "$(dirname "$0")/../backend"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

echo "▸ Starting backend on http://localhost:8000"
python api.py
