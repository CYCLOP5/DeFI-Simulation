#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  Rust-eze — Run the ETL pipeline (Uniswap + Aave subgraph ingest)
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

cd "$ROOT"
echo "[etl] Starting ETL pipeline…"
exec python -m backend.app.etl.main "$@"
