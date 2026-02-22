#!/usr/bin/env bash
# ── Run the ETL pipeline (extract on-chain data → Parquet) ────────────
set -euo pipefail
cd "$(dirname "$0")/../backend"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

echo "▸ Running ETL pipeline"
python -m app.etl.main "$@"
echo "  ✓ ETL complete — data in data_output/"
