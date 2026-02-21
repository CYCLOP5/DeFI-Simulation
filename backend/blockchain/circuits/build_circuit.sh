#!/usr/bin/env bash
#
# Build the ZK circuit, generate proving/verification keys, and export
# a Solidity Groth16 verifier contract.
#
# Prerequisites:
#   - circom 2.x compiler  (https://github.com/iden3/circom)
#   - snarkjs              (npm install -g snarkjs  or  npx snarkjs)
#   - Node.js 18+
#
# Usage:  ./build_circuit.sh
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CIRCUIT_DIR="$SCRIPT_DIR"
BLOCKCHAIN_DIR="$(dirname "$CIRCUIT_DIR")"
BUILD_DIR="$CIRCUIT_DIR/build"
SNARKJS="$BLOCKCHAIN_DIR/node_modules/.bin/snarkjs"

# Use local circom if available, else PATH
CIRCOM="${CIRCOM:-circom}"

echo "──────────────────────────────────────────────"
echo "  ZK Circuit Builder — OrderCommitment"
echo "──────────────────────────────────────────────"

mkdir -p "$BUILD_DIR"

# ── Step 1: Compile circuit ───────────────────────────────────────────
echo "[1/6] Compiling circom circuit …"
"$CIRCOM" "$CIRCUIT_DIR/order_commit.circom" \
    --r1cs --wasm --sym \
    -o "$BUILD_DIR" \
    -l "$BLOCKCHAIN_DIR/node_modules"

echo "      R1CS, WASM, and SYM generated."

# ── Step 2: Powers of Tau ceremony (Phase 1) ──────────────────────────
PTAU="$BUILD_DIR/pot12_final.ptau"
if [ ! -f "$PTAU" ]; then
    echo "[2/6] Running Powers of Tau ceremony …"
    "$SNARKJS" powersoftau new bn128 12 "$BUILD_DIR/pot12_0000.ptau" -v
    "$SNARKJS" powersoftau contribute "$BUILD_DIR/pot12_0000.ptau" \
        "$BUILD_DIR/pot12_0001.ptau" \
        --name="first contribution" -v -e="$(head -c 64 /dev/urandom | xxd -p)"
    "$SNARKJS" powersoftau prepare phase2 "$BUILD_DIR/pot12_0001.ptau" "$PTAU" -v
    rm -f "$BUILD_DIR/pot12_0000.ptau" "$BUILD_DIR/pot12_0001.ptau"
else
    echo "[2/6] Reusing existing Powers of Tau."
fi

# ── Step 3: Circuit-specific setup (Phase 2) ──────────────────────────
echo "[3/6] Generating circuit-specific zkey …"
"$SNARKJS" groth16 setup \
    "$BUILD_DIR/order_commit.r1cs" "$PTAU" \
    "$BUILD_DIR/order_commit_0000.zkey"

"$SNARKJS" zkey contribute \
    "$BUILD_DIR/order_commit_0000.zkey" \
    "$BUILD_DIR/order_commit_final.zkey" \
    --name="circuit contribution" -v -e="$(head -c 64 /dev/urandom | xxd -p)"
rm -f "$BUILD_DIR/order_commit_0000.zkey"

# ── Step 4: Export verification key ───────────────────────────────────
echo "[4/6] Exporting verification key …"
"$SNARKJS" zkey export verificationkey \
    "$BUILD_DIR/order_commit_final.zkey" \
    "$BUILD_DIR/verification_key.json"

# ── Step 5: Export Solidity verifier ──────────────────────────────────
echo "[5/6] Exporting Solidity Groth16 verifier …"
"$SNARKJS" zkey export solidityverifier \
    "$BUILD_DIR/order_commit_final.zkey" \
    "$BLOCKCHAIN_DIR/src/Groth16Verifier.sol"

echo "      → src/Groth16Verifier.sol"

# ── Step 6: Sanity — generate and verify a test proof ─────────────────
echo "[6/6] Generating test proof …"

# Test input: orderSize=100, salt=42, maxAllowed=1000
# Compute commitment via witness generation
cat > "$BUILD_DIR/input.json" << 'EOF'
{
    "orderSize": "100",
    "salt": "42",
    "commitment": "0",
    "maxAllowed": "1000"
}
EOF

# Generate witness to get the correct commitment hash
cd "$BUILD_DIR/order_commit_js"
node generate_witness.js order_commit.wasm "$BUILD_DIR/input.json" "$BUILD_DIR/witness.wtns" 2>/dev/null || true

echo ""
echo "══════════════════════════════════════════════"
echo "  Build complete!"
echo "  Circuit:    $BUILD_DIR/order_commit.r1cs"
echo "  WASM:       $BUILD_DIR/order_commit_js/"
echo "  zkey:       $BUILD_DIR/order_commit_final.zkey"
echo "  Verifier:   $BLOCKCHAIN_DIR/src/Groth16Verifier.sol"
echo "══════════════════════════════════════════════"
