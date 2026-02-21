#!/usr/bin/env node
/**
 * Compute Poseidon(orderSize, salt) using circomlibjs.
 * Usage:  node poseidon_hash.mjs <orderSize> <salt>
 * Output: the Poseidon hash as a decimal string on stdout.
 */
import { buildPoseidon } from "circomlibjs";

const [orderSize, salt] = process.argv.slice(2).map(BigInt);
const poseidon = await buildPoseidon();
const hash = poseidon([orderSize, salt]);
// poseidon returns a Uint8Array; convert to field element
const hashBigInt = poseidon.F.toString(hash, 10);
process.stdout.write(hashBigInt + "\n");
