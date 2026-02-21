pragma circom 2.1.0;

include "../node_modules/circomlib/circuits/poseidon.circom";
include "../node_modules/circomlib/circuits/comparators.circom";

/// @title OrderCommitment
/// @notice Proves that an order size is within bounds without revealing
///         the actual size.  The prover demonstrates:
///           1. commitment == Poseidon(orderSize, salt)
///           2. orderSize <= maxAllowed
///
/// Public inputs:  commitment, maxAllowed
/// Private inputs: orderSize, salt
template OrderCommitment() {
    // ── Private inputs ───────────────────────────────────────────────
    signal input orderSize;
    signal input salt;

    // ── Public inputs ────────────────────────────────────────────────
    signal input commitment;
    signal input maxAllowed;

    // ── 1. Commitment check: Poseidon(orderSize, salt) == commitment ─
    component hasher = Poseidon(2);
    hasher.inputs[0] <== orderSize;
    hasher.inputs[1] <== salt;
    commitment === hasher.out;

    // ── 2. Range check: orderSize <= maxAllowed ──────────────────────
    //    LessEqThan(252) handles up to 2^252 bit numbers
    component leq = LessEqThan(252);
    leq.in[0] <== orderSize;
    leq.in[1] <== maxAllowed;
    leq.out === 1;
}

component main {public [commitment, maxAllowed]} = OrderCommitment();
