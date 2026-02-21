#!/usr/bin/env bash
# ── Production build of the frontend ──────────────────────────────────
set -euo pipefail
cd "$(dirname "$0")/../frontend"

echo "▸ Building frontend for production"
npm run build

echo "▸ Output in frontend/dist/"
du -sh dist/
echo "  ✓ Frontend build complete"
