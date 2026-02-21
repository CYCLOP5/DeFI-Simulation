#!/usr/bin/env bash
# ── Run all test suites: Rust, Solidity, Python ───────────────────────
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

eval "$(conda shell.bash hook)"
conda activate rust_eze_sim

FAIL=0

echo "═══════════════════════════════════════════════════"
echo "  ENCS — Full Test Suite"
echo "═══════════════════════════════════════════════════"

# ── Rust ─────────────────────────────────────────────────────────────
echo ""
echo "▸ Rust unit tests"
cd "$ROOT/backend/encs_rust"
if cargo test 2>&1; then
    echo "  ✓ Rust: PASSED"
else
    echo "  ✗ Rust: FAILED"
    FAIL=1
fi

# ── Solidity ─────────────────────────────────────────────────────────
echo ""
echo "▸ Foundry / Solidity tests"
cd "$ROOT/backend/blockchain"
if command -v forge &>/dev/null; then
    if forge test -vv 2>&1; then
        echo "  ✓ Solidity: PASSED"
    else
        echo "  ✗ Solidity: FAILED"
        FAIL=1
    fi
else
    echo "  ⚠  forge not found — skipping"
fi

# ── Python ───────────────────────────────────────────────────────────
echo ""
echo "▸ Python tests"
cd "$ROOT/backend"
if python -m pytest tests/ -v --tb=short 2>&1; then
    echo "  ✓ Python: PASSED"
else
    echo "  ✗ Python: FAILED"
    FAIL=1
fi

# ── Summary ──────────────────────────────────────────────────────────
echo ""
echo "═══════════════════════════════════════════════════"
if [ "$FAIL" -eq 0 ]; then
    echo "  ✓ All test suites passed"
else
    echo "  ✗ Some tests failed — check output above"
fi
echo "═══════════════════════════════════════════════════"

exit $FAIL
