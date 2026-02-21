#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  Rust-eze DeFi Risk Engine — Full Setup
#  Installs backend (conda + Rust + Foundry) and frontend (npm).
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'; NC='\033[0m'
info()  { echo -e "${CYAN}[setup]${NC} $*"; }
ok()    { echo -e "${GREEN}[  ok ]${NC} $*"; }
fail()  { echo -e "${RED}[fail]${NC} $*"; exit 1; }

# ── 1. Conda environment ─────────────────────────────────────────
info "Creating / updating conda environment 'rust_eze_sim' …"
if command -v mamba &>/dev/null; then
  mamba env update -f "$ROOT/backend/environment.yml" --prune
elif command -v conda &>/dev/null; then
  conda env update -f "$ROOT/backend/environment.yml" --prune
else
  fail "conda (or mamba) not found. Install Miniforge: https://github.com/conda-forge/miniforge"
fi
ok "Conda environment ready."

# ── 2. Copy .env template ────────────────────────────────────────
if [ ! -f "$ROOT/backend/.env" ]; then
  cp "$ROOT/backend/.env.example" "$ROOT/backend/.env"
  info "Created backend/.env from template. Fill in your API keys:"
  info "  THEGRAPH_API_KEY  — https://thegraph.com/studio/"
  info "  GROQ_API_KEY      — https://console.groq.com/"
fi

# ── 3. Rust AMM extension (maturin) ──────────────────────────────
info "Building Rust PyO3 extension (encs_rust) …"
if ! command -v rustc &>/dev/null; then
  fail "Rust toolchain not found. Install via: curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh"
fi

# Activate conda env for maturin
eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

pushd "$ROOT/backend/encs_rust" > /dev/null
maturin develop --release
popd > /dev/null
ok "Rust extension built."

# ── 4. Foundry dependencies ──────────────────────────────────────
info "Installing Foundry smart-contract dependencies …"
if ! command -v forge &>/dev/null; then
  info "Foundry not found — skipping. Install: https://book.getfoundry.sh/getting-started/installation"
else
  pushd "$ROOT/backend/blockchain" > /dev/null
  forge install --no-commit 2>/dev/null || true
  popd > /dev/null
  ok "Foundry deps installed."
fi

# ── 5. Frontend (npm) ────────────────────────────────────────────
info "Installing frontend dependencies …"
if ! command -v node &>/dev/null; then
  fail "Node.js not found. Install v18+: https://nodejs.org/"
fi
pushd "$ROOT/frontend" > /dev/null
npm install
popd > /dev/null
ok "Frontend dependencies installed."

# ── Done ──────────────────────────────────────────────────────────
echo ""
ok "Setup complete! Next steps:"
echo "  1. Edit backend/.env with your API keys"
echo "  2. Run:  ./scripts/run-backend.sh"
echo "  3. Run:  ./scripts/run-frontend.sh"
echo ""
