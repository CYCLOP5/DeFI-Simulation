#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  Rust-eze — Start Vite dev server (frontend)
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cd "$ROOT/frontend"
echo "[frontend] Starting Vite on http://localhost:5173"
exec npm run dev
