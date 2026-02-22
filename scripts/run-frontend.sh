#!/usr/bin/env bash
# ── Start the Vite dev server ─────────────────────────────────────────
set -euo pipefail
cd "$(dirname "$0")/../frontend"

echo "▸ Starting frontend on http://localhost:5173"
npm run dev
