#!/usr/bin/env bash
# ── Run simulation from CLI (no API server needed) ────────────────────
# Usage:
#   ./run-simulation.sh
#   ./run-simulation.sh --attack-volume 10000000 --workers 8
set -euo pipefail
cd "$(dirname "$0")/../backend"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

echo "▸ Running simulation engine"
python simulation_engine.py "$@"
