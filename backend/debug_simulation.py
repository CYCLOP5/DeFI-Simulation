#!/usr/bin/env env python3
"""
Rust-eze Simulation Debug Script
=================================
Runs the simulation pipeline stage-by-stage while monitoring memory.
Use this to identify exactly which stage causes the OOM crash.

Usage:
    conda activate astro
    cd backend/
    python debug_simulation.py
"""

import os
import sys
import gc
import time
import psutil

def mem_mb():
    """Current process RSS in MB."""
    return psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)

def system_mem():
    """System memory stats."""
    m = psutil.virtual_memory()
    return f"used={m.used/1e9:.1f}GB / total={m.total/1e9:.1f}GB ({m.percent}%)"

def checkpoint(label):
    print(f"\n{'='*60}")
    print(f"  CHECKPOINT: {label}")
    print(f"  Process RSS:  {mem_mb():.0f} MB")
    print(f"  System mem:   {system_mem()}")
    print(f"{'='*60}\n")

# ── Stage 0: Baseline ──────────────────────────────────────────────
checkpoint("BASELINE (before imports)")

import polars as pl
checkpoint("After importing polars")

import simulation_engine
checkpoint("After importing simulation_engine (loads torch, etc.)")

# ── Stage 1: Data Loading ──────────────────────────────────────────
MAX_ROWS = 5_000  # start tiny

print(f"\n>>> Loading {MAX_ROWS} rows from parquet...")
t0 = time.perf_counter()
df = simulation_engine.load_swap_events(
    simulation_engine.DATA_DIR, max_rows=MAX_ROWS
)
t1 = time.perf_counter()
print(f"    Loaded {df.height} rows in {t1-t0:.2f}s")
checkpoint("After loading parquet data")

# ── Stage 2: Convert to dicts ─────────────────────────────────────
print(f"\n>>> Converting {df.height} rows to Python dicts...")
t0 = time.perf_counter()
rows = df.to_dicts()
t1 = time.perf_counter()
print(f"    Converted in {t1-t0:.2f}s")
checkpoint("After to_dicts() conversion")

del rows
gc.collect()

# ── Stage 3: Multiprocessing fork test ─────────────────────────────
print(f"\n>>> Testing multiprocessing.Pool(2) with small chunk...")
import multiprocessing

first = df.row(0, named=True)
pool_params = {
    "sqrt_price_x96": float(first["sqrt_price_x96"]),
    "tick": int(first["tick"]),
    "liquidity": simulation_engine.DEFAULT_LIQUIDITY,
}

small_chunk = df.head(100)
del df
gc.collect()

t0 = time.perf_counter()
try:
    with multiprocessing.Pool(processes=2) as mp_pool:
        results = mp_pool.starmap(
            simulation_engine._run_wind_tunnel_chunk,
            [(small_chunk, pool_params, 100_000.0)]
        )
    t1 = time.perf_counter()
    n_events = sum(len(r) for r in results)
    print(f"    Layer 1 OK: {n_events} events in {t1-t0:.2f}s")
    checkpoint("After multiprocessing Layer 1 (small)")
except Exception as e:
    print(f"    Layer 1 FAILED: {e}")
    checkpoint("After Layer 1 failure")

# ── Stage 4: Full run_simulation with safe params ──────────────────
print(f"\n>>> Running full simulation with max_rows={MAX_ROWS}, workers=2...")
gc.collect()

t0 = time.perf_counter()
try:
    metrics = simulation_engine.run_simulation(
        attack_volume=500_000.0,
        oracle_latency=0.0,  # skip delays
        num_workers=2,
        crash_workers=1,
        max_rows=MAX_ROWS,
    )
    t1 = time.perf_counter()
    print(f"\n    ✅ SIMULATION COMPLETED in {t1-t0:.2f}s")
    print(f"    max_slippage:    {metrics.get('max_slippage', 0):.4f}%")
    print(f"    total_breaches:  {metrics.get('total_breaches', 0)}")
    print(f"    total_events:    {metrics.get('total_events', 0)}")
    print(f"    anomalies:       {metrics.get('anomalies_count', 0)}")
    checkpoint("After full simulation SUCCESS")
except Exception as e:
    import traceback
    print(f"\n    ❌ SIMULATION FAILED: {e}")
    traceback.print_exc()
    checkpoint("After simulation FAILURE")

print("\n" + "="*60)
print("  DEBUG COMPLETE — if you got here, the simulation is safe.")
print("="*60)
