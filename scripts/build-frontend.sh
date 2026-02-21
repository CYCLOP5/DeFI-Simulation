#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  Rust-eze — Build frontend for production
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cd "$ROOT/frontend"
echo "[build] Building frontend for production…"
npm run build
echo "[build] Output in frontend/dist/"
echo "[build] Preview with: npm run preview"
