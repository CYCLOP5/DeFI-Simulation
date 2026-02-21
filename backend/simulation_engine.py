"""
dual-layered defi simulation engine.

orchestrates polars parquet data, the compiled encs_rust amm core,
and the local foundry/anvil blockchain to stress-test contagion
scenarios via slippage-triggered liquidations.

layer 1 (wind tunnel): replays historical uniswap swap events through
the rust-native execute_swap() at nanosecond throughput, detecting
slippage breaches in parallel across multiprocessing workers.

layer 2 (crash test): when slippage exceeds the 15% threshold, fires
real web3 transactions against the anvil-hosted VulnerableLendingPool
to trigger on-chain liquidation and measure time-to-drain.

all runs are tracked via mlflow (parameters + metrics).
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import multiprocessing
import subprocess
import random
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import mlflow
import polars as pl

import web3_client
from credit_scoring import CreditScoringEngine
from fraud_detector import FraudDetector
from encs_rust import AMMPool
from scoring_engine import AnomalyDetectionEngine

# ── logging ───────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    stream=sys.stderr,
)
LOG = logging.getLogger("simulation_engine")

# ── constants ─────────────────────────────────────────────────────────

_BASE = Path(__file__).resolve().parent

DATA_DIR = _BASE / "data_output" / "uniswap" / "swaps"
ANVIL_URL = "http://127.0.0.1:8545"

SLIPPAGE_THRESHOLD = 15.0          # % — triggers layer 2
DEFAULT_ATTACK_VOLUME = 1_000_000.0
DEFAULT_ORACLE_LATENCY = 0.5       # seconds
DEFAULT_LIQUIDITY = 1e12           # fallback pool liquidity
NUM_WORKERS = multiprocessing.cpu_count() or 4

# ── memory safety caps ────────────────────────────────────────────────

DEFAULT_MAX_ROWS = None           # None = use entire dataset (polars streams efficiently)
MAX_LAYER2_BREACHES = 10           # cap on-chain liquidation attempts
BLOCK_ADVANCE_PER_BREACH = 200     # advance anvil blocks between breaches for interest accrual


# ── data loading ──────────────────────────────────────────────────────

def load_swap_events(data_dir: Path, max_rows: int | None = None) -> pl.DataFrame:
    """load swap parquet chunks, cast numeric columns, sort by time.

    uses polars lazy scan so the full dataset is never materialised in
    memory.  when *max_rows* is set, only that many rows are collected
    (streamed), keeping peak RAM well below the 1.9 GB on-disk total.
    """
    pattern = str(data_dir / "*.parquet")
    LOG.info("loading swap parquets from %s (max_rows=%s)",
             pattern, max_rows or "all")

    lf = (
        pl.scan_parquet(pattern)
        .with_columns(
            pl.col("sqrt_price_x96").cast(pl.Float64),
            pl.col("tick").cast(pl.Int32),
            pl.col("amount0").cast(pl.Float64),
            pl.col("amount1").cast(pl.Float64),
        )
        .sort("timestamp")
    )

    if max_rows:
        # deterministic slice from the sorted stream — no full materialise
        lf = lf.head(max_rows)

    df = lf.collect(streaming=True)

    LOG.info("loaded %d swap events across %d pools",
             df.height, df.select("pool_id").n_unique())
    return df


# ── agent archetypes ──────────────────────────────────────────────────

@dataclass
class AgentBehaviorParams:
    """configurable behavioral parameters for actors in the simulation."""
    risk_appetite: float = 0.5   # 0.0 (conservative) to 1.0 (aggressive)
    execution_speed: float = 1.0 # 0.0 (slow) to 1.0 (flashbots fast)


@dataclass
class RetailAgent:
    """retail trader: small, randomized, non-directional flow."""

    agent_id: str
    max_trade_size: float = 10_000.0
    behavior: AgentBehaviorParams = field(default_factory=AgentBehaviorParams)

    def generate_order(self, rng: random.Random) -> tuple[float, bool]:
        """return (amount_in, zero_for_one) with uniform random sizing."""
        # adjust size based on risk appetite
        adjusted_max = self.max_trade_size * (0.5 + self.behavior.risk_appetite)
        amount = rng.uniform(1.0, adjusted_max)
        zero_for_one = rng.choice([True, False])
        return amount, zero_for_one


@dataclass
class PredatoryLiquidator:
    """predatory agent: large directional swaps designed to move price
    past a liquidation threshold, then seize collateral on-chain.
    """

    agent_id: str
    target_address: str = ""
    attack_volume: float = DEFAULT_ATTACK_VOLUME
    behavior: AgentBehaviorParams = field(default_factory=AgentBehaviorParams)

    def generate_attack(self) -> tuple[float, bool]:
        """return a large directional swap (always zero_for_one to crash price)."""
        # aggressive agents might double the attack size
        actual_volume = self.attack_volume * (1.0 + self.behavior.risk_appetite)
        return actual_volume, True

    def should_liquidate(self, slippage: float) -> bool:
        """true when observed slippage breaches the threshold."""
        return slippage >= SLIPPAGE_THRESHOLD


@dataclass
class ArbitrageBot:
    """arbitrage bot: strictly neutral, exploits price divergences
    between the AMM pool and a reference continuous price.
    """
    
    agent_id: str
    target_profit_bps: float = 10.0 # 0.1% minimum profit
    behavior: AgentBehaviorParams = field(default_factory=AgentBehaviorParams)
    
    def generate_arb(self, current_pool_price: float, reference_price: float) -> tuple[float, bool] | None:
        """decide purely based on price divergence. returns order or None."""
        divergence = abs(current_pool_price - reference_price) / reference_price
        target_div = (self.target_profit_bps / 10000.0) * (1.5 - self.behavior.risk_appetite)
        
        if divergence >= target_div:
            # simple mock arb size proportional to divergence
            amount = 10_000.0 * (divergence * 100) * self.behavior.execution_speed
            zero_for_one = current_pool_price > reference_price
            return amount, zero_for_one
        return None


@dataclass
class MEVActor:
    """mev actor: sophisticated searcher capable of front-running
    and sandwiching unconfirmed mempool transactions.
    supports mev-share mode where profits are shared with the victim.
    """
    
    agent_id: str
    behavior: AgentBehaviorParams = field(default_factory=AgentBehaviorParams)
    mev_share_enabled: bool = False
    fee_share_pct: float = 0.9  # 90% to searcher, 10% rebate to user
    
    def generate_sandwich(self, victim_amount: float, victim_zfo: bool) -> tuple[float, float, bool]:
        """returns (frontrun_amt, backrun_amt, zero_for_one).
        only attacks large enough victims based on risk appetite.
        """
        # MEV requires high execution speed to guarantee ordering
        if self.behavior.execution_speed < 0.8:
            return 0.0, 0.0, False
            
        # size of attack scales with victim size and risk appetite
        frontrun_amt = victim_amount * self.behavior.risk_appetite
        backrun_amt = frontrun_amt * 0.99  # slightly less to account for fees
        
        return frontrun_amt, backrun_amt, victim_zfo

    def generate_backrun_bid(
        self, victim_amount: float, victim_zfo: bool,
    ) -> tuple[float, float]:
        """mev-share backrun-only: returns (backrun_amt, bid_amount).
        no frontrun — only captures leftover price impact.
        bid = expected profit * (1 - fee_share_pct) so user gets rebate.
        """
        backrun_amt = victim_amount * self.behavior.risk_appetite * 0.3
        estimated_profit = backrun_amt * 0.005  # ~50 bps capture
        bid = estimated_profit * (1.0 - self.fee_share_pct)
        return backrun_amt, bid


@dataclass
class JITLiquidityProvider:
    """just-in-time liquidity agent: injects concentrated liquidity
    right before large swaps to capture fees, then withdraws immediately after.
    models the JIT LP behavior observed on uniswap v3 since 2021.
    """

    agent_id: str
    liquidity_budget: float = 1e10
    tick_width: int = 10  # concentrated around current tick
    threshold: float = 100_000.0  # min swap size to JIT
    behavior: AgentBehaviorParams = field(default_factory=AgentBehaviorParams)

    def should_jit(self, amount_in: float) -> bool:
        """decide whether an incoming swap is large enough to JIT."""
        return amount_in >= self.threshold * (1.5 - self.behavior.risk_appetite)

    def inject_liquidity(self, pool: "AMMPool", amount_in: float) -> dict[str, Any]:
        """add concentrated liquidity around current tick.
        returns metadata about the injection.
        """
        inject_amount = min(
            self.liquidity_budget * self.behavior.risk_appetite,
            amount_in * 2.0,
        )
        pool.liquidity += inject_amount
        return {
            "injected": inject_amount,
            "tick_center": pool.tick,
            "tick_width": self.tick_width,
        }

    def extract_liquidity(
        self, pool: "AMMPool", injection: dict[str, Any],
        pre_price: float,
    ) -> dict[str, Any]:
        """remove the JIT liquidity and compute fees earned.
        fee = fraction of swap captured ≈ Δprice × injected / total_liquidity.
        """
        injected = injection["injected"]
        pool.liquidity = max(0.0, pool.liquidity - injected)
        post_price = pool.price()
        price_delta = abs(post_price - pre_price) / pre_price if pre_price > 0 else 0
        # fees earned are proportional to the liquidity share × price impact
        fee_rate = 0.003  # 30 bps fee tier
        fees_earned = injected * price_delta * fee_rate
        return {
            "extracted": injected,
            "fees_earned": fees_earned,
            "price_impact": price_delta,
        }


# ── layer 1:  wind tunnel (multiprocessing worker) ────────────────────

def _run_wind_tunnel_chunk(
    chunk_df: pl.DataFrame,
    pool_params: dict[str, Any],
    attack_volume: float,
    contagion_edges: list[tuple[str, str, float]] | None = None,
) -> list[dict[str, Any]]:
    """replay a chunk of historical swaps through the rust amm core.

    this function runs inside a multiprocessing worker.  it instantiates
    its own AMMPool (no shared mutable state) and iterates every row to
    compute slippage at native speed.

    *chunk_df* is a polars DataFrame slice.  polars serialises via Arrow
    IPC when pickled for multiprocessing, keeping inter-process transfer
    efficient (~3-5× smaller and faster than pickling python dicts).
    we call to_dicts() locally inside the worker so only the chunk's
    worth of python dicts exists in memory at any point.

    synthetic agent orders are injected between historical events to
    simulate retail noise and predatory pressure.
    """
    rows: list[dict[str, Any]] = chunk_df.to_dicts()
    del chunk_df  # free the Arrow buffer now that we have dicts

    pool = AMMPool(
        pool_params["sqrt_price_x96"],
        pool_params["tick"],
        pool_params["liquidity"],
    )

    rng = random.Random(hash(multiprocessing.current_process().name))
    retail = RetailAgent(agent_id="retail-bg", max_trade_size=5_000.0)
    predator = PredatoryLiquidator(
        agent_id="predator",
        attack_volume=attack_volume,
    )
    arb_bot = ArbitrageBot(agent_id="arb-bot")
    mev_actor = MEVActor(agent_id="mev-searcher")
    jit_lp = JITLiquidityProvider(agent_id="jit-lp")
    
    # secondary contagion pool (if edges provided)
    contagion_pool: AMMPool | None = None
    contagion_weight = 0.0
    if contagion_edges:
        # use the strongest edge's weight for shock propagation
        _, _, contagion_weight = max(contagion_edges, key=lambda e: e[2])
        contagion_pool = AMMPool(
            pool_params["sqrt_price_x96"],
            pool_params["tick"],
            pool_params["liquidity"] * 0.5,  # secondary pool has less liquidity
        )

    reference_price = pool.price()

    results: list[dict[str, Any]] = []

    for row in rows:
        # ── historical swap replay ────────────────────────────────────
        amount0 = float(row["amount0"])
        amount1 = float(row["amount1"])
        zero_for_one = amount0 > 0
        amount_in = abs(amount0) if zero_for_one else abs(amount1)

        if amount_in <= 0:
            continue

        # ── MEV sandwich frontrun ─────────────────────────────────────
        f_amt, b_amt, f_zfo = 0.0, 0.0, False
        mev_share_rebate = 0.0
        if amount_in > 50_000.0:
            if mev_actor.mev_share_enabled:
                # MEV-Share: backrun only, no frontrun sandwich
                br_amt, bid = mev_actor.generate_backrun_bid(amount_in, zero_for_one)
                if br_amt > 0:
                    b_amt = br_amt
                    mev_share_rebate = bid
            else:
                f_amt, b_amt, f_zfo = mev_actor.generate_sandwich(amount_in, zero_for_one)
            if f_amt > 0:
                f_out, f_ep, f_slip = pool.execute_swap(f_amt, f_zfo)
                results.append({
                    "timestamp":        row.get("timestamp", ""),
                    "source":           "mev-frontrun",
                    "amount_in":        f_amt,
                    "zero_for_one":     f_zfo,
                    "amount_out":       f_out,
                    "exec_price":       f_ep,
                    "slippage_pct":     f_slip,
                    "pool_price_after": pool.price(),
                    "breach":           f_slip >= SLIPPAGE_THRESHOLD,
                })

        # ── JIT liquidity injection (before large swaps) ──────────────
        jit_injection: dict[str, Any] | None = None
        jit_pre_price = pool.price()
        if jit_lp.should_jit(amount_in):
            jit_injection = jit_lp.inject_liquidity(pool, amount_in)

        amount_out, exec_price, slippage_pct = pool.execute_swap(
            amount_in, zero_for_one,
        )

        record: dict[str, Any] = {
            "timestamp":        row.get("timestamp", ""),
            "source":           "historical",
            "amount_in":        amount_in,
            "zero_for_one":     zero_for_one,
            "amount_out":       amount_out,
            "exec_price":       exec_price,
            "slippage_pct":     slippage_pct,
            "pool_price_after": pool.price(),
            "breach":           slippage_pct >= SLIPPAGE_THRESHOLD,
        }
        results.append(record)

        # ── JIT liquidity extraction (right after swap) ───────────────
        if jit_injection is not None:
            jit_result = jit_lp.extract_liquidity(pool, jit_injection, jit_pre_price)
            results.append({
                "timestamp":        row.get("timestamp", ""),
                "source":           "jit-extract",
                "amount_in":        0.0,
                "zero_for_one":     False,
                "amount_out":       jit_result["fees_earned"],
                "exec_price":       0.0,
                "slippage_pct":     0.0,
                "pool_price_after": pool.price(),
                "breach":           False,
                "jit_fees":         jit_result["fees_earned"],
                "jit_injected":     jit_injection["injected"],
            })

        # ── MEV sandwich backrun / MEV-Share backrun ──────────────────
        if b_amt > 0:
            backrun_zfo = not f_zfo if f_amt > 0 else not zero_for_one
            b_out, b_ep, b_slip = pool.execute_swap(b_amt, backrun_zfo)
            source = "mev-share-backrun" if mev_actor.mev_share_enabled else "mev-backrun"
            results.append({
                "timestamp":        row.get("timestamp", ""),
                "source":           source,
                "amount_in":        b_amt,
                "zero_for_one":     backrun_zfo,
                "amount_out":       b_out,
                "exec_price":       b_ep,
                "slippage_pct":     b_slip,
                "pool_price_after": pool.price(),
                "breach":           b_slip >= SLIPPAGE_THRESHOLD,
                "mev_share_rebate": mev_share_rebate,
            })

        # ── retail background noise (inject every 5th event) ──────────
        if len(results) % 5 == 0:
            r_amt, r_zfo = retail.generate_order(rng)
            r_out, r_ep, r_slip = pool.execute_swap(r_amt, r_zfo)
            results.append({
                "timestamp":        row.get("timestamp", ""),
                "source":           "retail",
                "amount_in":        r_amt,
                "zero_for_one":     r_zfo,
                "amount_out":       r_out,
                "exec_price":       r_ep,
                "slippage_pct":     r_slip,
                "pool_price_after": pool.price(),
                "breach":           r_slip >= SLIPPAGE_THRESHOLD,
            })

        # ── predatory pressure (inject after every breach) ────────────
        if slippage_pct >= SLIPPAGE_THRESHOLD * 0.5:
            p_amt, p_zfo = predator.generate_attack()
            p_out, p_ep, p_slip = pool.execute_swap(p_amt, p_zfo)
            results.append({
                "timestamp":        row.get("timestamp", ""),
                "source":           "predator",
                "amount_in":        p_amt,
                "zero_for_one":     p_zfo,
                "amount_out":       p_out,
                "exec_price":       p_ep,
                "slippage_pct":     p_slip,
                "pool_price_after": pool.price(),
                "breach":           p_slip >= SLIPPAGE_THRESHOLD,
            })

            # ── cross-protocol contagion cascade ──────────────────────
            if contagion_pool is not None and contagion_weight > 0:
                # shock propagates: slippage × edge_weight → secondary pool
                contagion_amount = p_amt * contagion_weight
                if contagion_amount > 100:
                    c_out, c_ep, c_slip = contagion_pool.execute_swap(
                        contagion_amount, p_zfo,
                    )
                    results.append({
                        "timestamp":        row.get("timestamp", ""),
                        "source":           "contagion-cascade",
                        "amount_in":        contagion_amount,
                        "zero_for_one":     p_zfo,
                        "amount_out":       c_out,
                        "exec_price":       c_ep,
                        "slippage_pct":     c_slip,
                        "pool_price_after": contagion_pool.price(),
                        "breach":           c_slip >= SLIPPAGE_THRESHOLD,
                        "contagion_weight": contagion_weight,
                    })

        # ── arbitrage bot ─────────────────────────────────────────────
        # EMA of reference price to represent external market consensus
        reference_price = reference_price * 0.99 + pool.price() * 0.01
        
        arb_order = arb_bot.generate_arb(pool.price(), reference_price)
        if arb_order:
            a_amt, a_zfo = arb_order
            a_out, a_ep, a_slip = pool.execute_swap(a_amt, a_zfo)
            results.append({
                "timestamp":        row.get("timestamp", ""),
                "source":           "arb-bot",
                "amount_in":        a_amt,
                "zero_for_one":     a_zfo,
                "amount_out":       a_out,
                "exec_price":       a_ep,
                "slippage_pct":     a_slip,
                "pool_price_after": pool.price(),
                "breach":           a_slip >= SLIPPAGE_THRESHOLD,
            })

    return results


# ── layer 2:  crash test (parallel ephemeral anvil forks) ─────────────

_ANVIL_BASE_PORT = 18545   # ephemeral anvils start from this port
INITIAL_ORACLE = 10**18    # must match deploy_full_stack default (unit price)
COLLATERAL_FACTOR_SCALED = 150 * 10**16  # 1.5e18 — contract uses 150%


def _run_crash_batch(
    breaches_batch: list[dict[str, Any]],
    batch_idx: int,
    port: int,
    oracle_latency: float,
) -> dict[str, Any]:
    """process a batch of breaches against an ephemeral Anvil on *port*.

    lifecycle: spawn anvil → deploy stack → process breaches → kill anvil.
    each batch is fully isolated — no shared Web3 provider state.

    returns dict with keys:
      - results: list of per-breach result dicts
      - credit_summary: credit scoring summary for this batch
      - oracle_updates: list of oracle prices for fraud detection
      - interest_snapshots: interest rate / utilization snapshots
    """
    proc = None
    try:
        proc = web3_client.spawn_anvil(port)
        stack = web3_client.deploy_full_stack_on_port(port)
        w3 = stack["w3"]
        pool_contract = stack["pool"]
        registry = stack["registry"]
        admin_key = stack["admin_key"]
        credit_contract = stack.get("credit_scoring")

        victim_key = web3_client.ANVIL_ACCOUNTS[1]
        liquidator_key = web3_client.ANVIL_ACCOUNTS[2]
        victim_addr = w3.eth.account.from_key(victim_key).address
        liquidator_addr = w3.eth.account.from_key(liquidator_key).address

        # ── credit scoring engine (off-chain, fast) ───────────────────
        credit_engine = CreditScoringEngine()
        credit_engine.set_role(victim_addr, "borrower")
        credit_engine.set_role(liquidator_addr, "liquidator")

        base_deposit_amt = w3.to_wei(10, "ether")
        base_collateral_amt = w3.to_wei(5, "ether")
        base_borrow_amt = w3.to_wei(3, "ether")

        # initial amounts (may be adjusted by credit multipliers)
        deposit_amt = base_deposit_amt
        collateral_amt = base_collateral_amt
        borrow_amt = base_borrow_amt

        # grant KYC roles — RETAIL is required before deposit
        web3_client.assign_kyc_role(
            w3, registry, admin_key,
            victim_addr, "RETAIL", f"sim-victim-{batch_idx}",
        )
        web3_client.assign_kyc_role(
            w3, registry, admin_key,
            liquidator_addr, "LIQUIDATOR", f"sim-liquidator-{batch_idx}",
        )

        web3_client.deposit(w3, pool_contract, victim_key, deposit_amt)
        web3_client.post_collateral(w3, pool_contract, victim_key, collateral_amt)
        web3_client.borrow(w3, pool_contract, victim_key, borrow_amt)

        # ── record initial credit events ──────────────────────────────
        ts = breaches_batch[0].get("timestamp", "") if breaches_batch else ""
        credit_engine.record_collateral_change(victim_addr, float(collateral_amt), is_deposit=True, timestamp=ts)
        credit_engine.record_borrow(victim_addr, float(borrow_amt), timestamp=ts)

        # record on-chain credit events if contract is deployed
        if credit_contract:
            try:
                web3_client.record_credit_event(
                    w3, credit_contract, admin_key, "collateral",
                    victim_addr, collateral_amt, is_deposit=True,
                )
                web3_client.record_credit_event(
                    w3, credit_contract, admin_key, "borrow",
                    victim_addr, borrow_amt,
                )
            except Exception:
                pass  # on-chain credit recording is best-effort

        # advance blocks so interest accrues meaningfully
        web3_client.advance_blocks(w3, BLOCK_ADVANCE_PER_BREACH)

        results: list[dict[str, Any]] = []
        oracle_updates: list[dict[str, Any]] = []
        interest_snapshots: list[dict[str, Any]] = []

        for idx, breach in enumerate(breaches_batch):
            crash_factor = max(0.01, 1.0 - breach["slippage_pct"] / 100.0)
            new_oracle_price = int(INITIAL_ORACLE * crash_factor)

            t0 = time.perf_counter()

            web3_client.update_oracle_price(
                w3, pool_contract, admin_key, new_oracle_price,
            )

            # track oracle updates for fraud detection
            oracle_updates.append({
                "price": new_oracle_price,
                "timestamp": breach.get("timestamp", ""),
                "breach_idx": idx,
            })

            if oracle_latency > 0:
                time.sleep(oracle_latency)

            try:
                health = web3_client.get_health_factor(
                    w3, pool_contract, victim_addr,
                )
            except Exception:
                health = 0

            # capture interest rate and utilization before liquidation
            try:
                util_rate = web3_client.get_utilization_rate(w3, pool_contract)
                interest_rate = web3_client.get_interest_rate(w3, pool_contract)
            except Exception:
                util_rate = 0
                interest_rate = 0

            tx_hash = ""
            gas_used = 0
            liquidated = False

            if health < COLLATERAL_FACTOR_SCALED:
                try:
                    receipt = web3_client.liquidate(
                        w3, pool_contract, liquidator_key, victim_addr,
                    )
                    tx_hash = receipt["transactionHash"].hex()
                    gas_used = receipt["gasUsed"]
                    liquidated = True
                except Exception as exc:
                    LOG.warning("layer 2 [batch %d]: liquidation tx failed — %s",
                                batch_idx, exc)

            time_to_drain = time.perf_counter() - t0

            # ── credit scoring: record liquidation ────────────────────
            if liquidated:
                credit_engine.record_liquidation(
                    victim_addr,
                    timestamp=breach.get("timestamp", ""),
                )
                if credit_contract:
                    try:
                        web3_client.record_credit_event(
                            w3, credit_contract, admin_key, "liquidation",
                            victim_addr,
                        )
                    except Exception:
                        pass

            # get current victim credit profile
            victim_profile = credit_engine.get_profile(victim_addr)

            results.append({
                "breach_idx":       idx,
                "timestamp":        breach.get("timestamp", ""),
                "slippage_pct":     breach["slippage_pct"],
                "oracle_price":     new_oracle_price,
                "health_factor":    health,
                "liquidated":       liquidated,
                "tx_hash":          tx_hash,
                "gas_used":         gas_used,
                "time_to_drain":    time_to_drain,
                "credit_score":     victim_profile["score"],
                "credit_tier":      victim_profile["tier"],
                "utilization_rate": util_rate,
                "interest_rate":    interest_rate,
            })

            interest_snapshots.append({
                "breach_idx": idx,
                "utilization_rate": util_rate,
                "interest_rate": interest_rate,
            })

            if liquidated:
                try:
                    # restore oracle to unit price FIRST — otherwise the
                    # borrow() call evaluates maxBorrow with the crashed
                    # oracle and reverts "undercollateralized", leaving the
                    # victim with 0 debt (healthFactor = uint256.max) for
                    # every subsequent breach.
                    web3_client.update_oracle_price(
                        w3, pool_contract, admin_key, INITIAL_ORACLE,
                    )

                    # dynamically adjust borrow/collateral based on credit score
                    profile = credit_engine._get_or_create(victim_addr)
                    adjusted_borrow = int(base_borrow_amt * profile.borrow_multiplier)
                    adjusted_collateral = int(base_collateral_amt * profile.collateral_multiplier)

                    web3_client.deposit(w3, pool_contract, victim_key, deposit_amt)
                    web3_client.post_collateral(w3, pool_contract, victim_key, adjusted_collateral)
                    web3_client.borrow(w3, pool_contract, victim_key, adjusted_borrow)

                    # record credit events for the re-establishment
                    re_ts = breach.get("timestamp", "")
                    credit_engine.record_collateral_change(
                        victim_addr, float(adjusted_collateral),
                        is_deposit=True, timestamp=re_ts,
                    )
                    credit_engine.record_borrow(
                        victim_addr, float(adjusted_borrow), timestamp=re_ts,
                    )

                    if credit_contract:
                        try:
                            web3_client.record_credit_event(
                                w3, credit_contract, admin_key, "collateral",
                                victim_addr, adjusted_collateral, is_deposit=True,
                            )
                            web3_client.record_credit_event(
                                w3, credit_contract, admin_key, "borrow",
                                victim_addr, adjusted_borrow,
                            )
                        except Exception:
                            pass

                    # advance blocks for interest accrual between breaches
                    web3_client.advance_blocks(w3, BLOCK_ADVANCE_PER_BREACH)

                except Exception as exc:
                    LOG.warning("layer 2 [batch %d]: failed to reset victim — %s",
                                batch_idx, exc)
                    break

        return {
            "results": results,
            "credit_summary": credit_engine.get_summary(),
            "oracle_updates": oracle_updates,
            "interest_snapshots": interest_snapshots,
        }

    finally:
        web3_client.kill_anvil(proc)


def run_crash_test(
    breaches: list[dict[str, Any]],
    oracle_latency: float,
    max_workers: int = 4,
) -> dict[str, Any]:
    """fire real web3 transactions for every slippage breach.

    spawns parallel ephemeral Anvil instances — one per batch — so each
    worker has its own isolated blockchain state.  eliminates the old
    single-process bottleneck entirely.

    returns dict with:
      - on_chain_results: flat list of per-breach dicts
      - credit_summaries: list of per-batch credit summaries
      - oracle_updates: all oracle price changes (for fraud detection)
      - interest_snapshots: utilization / interest rate snapshots
    """
    if not breaches:
        LOG.info("layer 2: no breaches to process")
        return {
            "on_chain_results": [],
            "credit_summaries": [],
            "oracle_updates": [],
            "interest_snapshots": [],
        }

    from concurrent.futures import ThreadPoolExecutor, as_completed

    n_batches = min(max_workers, len(breaches))
    batch_size = math.ceil(len(breaches) / n_batches)
    batches = [
        breaches[i : i + batch_size]
        for i in range(0, len(breaches), batch_size)
    ]

    LOG.info("layer 2: launching %d parallel Anvil forks for %d breaches …",
             len(batches), len(breaches))

    all_results: list[dict[str, Any]] = []
    all_credit_summaries: list[dict[str, Any]] = []
    all_oracle_updates: list[dict[str, Any]] = []
    all_interest_snapshots: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=n_batches) as executor:
        futures = {
            executor.submit(
                _run_crash_batch,
                batch,
                batch_idx,
                _ANVIL_BASE_PORT + batch_idx,
                oracle_latency,
            ): batch_idx
            for batch_idx, batch in enumerate(batches)
        }

        for future in as_completed(futures):
            batch_idx = futures[future]
            try:
                batch_output = future.result()
                batch_results = batch_output["results"]
                all_results.extend(batch_results)
                all_credit_summaries.append(batch_output["credit_summary"])
                all_oracle_updates.extend(batch_output["oracle_updates"])
                all_interest_snapshots.extend(batch_output["interest_snapshots"])
                LOG.info("layer 2: batch %d completed (%d events, %d liquidated)",
                         batch_idx, len(batch_results),
                         sum(1 for r in batch_results if r["liquidated"]))
            except Exception as exc:
                LOG.error("layer 2: batch %d failed — %s", batch_idx, exc)

    LOG.info("layer 2: completed %d on-chain events (%d liquidated)",
             len(all_results),
             sum(1 for r in all_results if r["liquidated"]))
    return {
        "on_chain_results": all_results,
        "credit_summaries": all_credit_summaries,
        "oracle_updates": all_oracle_updates,
        "interest_snapshots": all_interest_snapshots,
    }


# ── orchestrator ──────────────────────────────────────────────────────

def run_simulation(
    attack_volume: float = DEFAULT_ATTACK_VOLUME,
    oracle_latency: float = DEFAULT_ORACLE_LATENCY,
    num_workers: int = NUM_WORKERS,
    crash_workers: int = 4,
    data_dir: Path = DATA_DIR,
    max_rows: int | None = None,
    pool_liquidity: float | None = None,
) -> dict[str, Any]:
    """full simulation: load data → layer 1 (parallel) → layer 2 (on-chain).

    returns aggregated metrics dict suitable for mlflow logging.
    when max_rows is set, the dataset is sampled down to that size
    before processing to keep memory usage bounded.
    """
    LOG.info("═══ simulation start ═══  workers=%d  attack_volume=%.0f  "
             "oracle_latency=%.2fs  max_rows=%s",
             num_workers, attack_volume, oracle_latency,
             max_rows or "all")

    # ── load data (already capped via lazy scan when max_rows set) ────
    df = load_swap_events(data_dir, max_rows=max_rows)

    # extract initial pool state from the first row
    first = df.row(0, named=True)
    pool_params: dict[str, Any] = {
        "sqrt_price_x96": float(first["sqrt_price_x96"]),
        "tick":           int(first["tick"]),
        "liquidity":      pool_liquidity
                          or float(first.get("liquidity") or DEFAULT_LIQUIDITY),
    }
    LOG.info("pool seed — sqrt_price_x96=%.2f  tick=%d  liquidity=%.0f",
             pool_params["sqrt_price_x96"],
             pool_params["tick"],
             pool_params["liquidity"])

    # ── load contagion graph (if available) ─────────────────────────
    contagion_edges: list[tuple[str, str, float]] = []
    network_map_path = data_dir.parent.parent / "data" / "output" / "network_map.json"
    if not network_map_path.exists():
        network_map_path = _BASE / "data" / "output" / "network_map.json"
    if network_map_path.exists():
        try:
            nmap = json.loads(network_map_path.read_text())
            for edge in nmap.get("edges", []):
                src = edge.get("source", "")
                tgt = edge.get("target", "")
                w = float(edge.get("contagion_potential", edge.get("weight", 0)))
                if w > 0:
                    contagion_edges.append((src, tgt, w))
            LOG.info("loaded %d contagion edges from network map", len(contagion_edges))
        except Exception as e:
            LOG.warning("failed to load contagion graph: %s", e)

    # ── partition into chunks for multiprocessing ─────────────────────
    # polars DataFrames pickle via Arrow IPC — far more compact than
    # pickling 23 M python dicts.  each worker converts only its own
    # slice to dicts locally, so peak RAM is proportional to one chunk
    # instead of the entire dataset.
    total_rows = df.height
    chunk_size = math.ceil(total_rows / num_workers)

    chunks: list[pl.DataFrame] = [
        df.slice(i, min(chunk_size, total_rows - i))
        for i in range(0, total_rows, chunk_size)
    ]
    # free the full df — workers only need their own slice
    del df
    LOG.info("partitioned %d rows into %d chunks (≈%d rows each)",
             total_rows, len(chunks), chunk_size)

    # ── layer 1:  wind tunnel (parallel replay) ──────────────────────
    LOG.info("layer 1: launching %d workers …", num_workers)
    t_start = time.perf_counter()

    args = [(chunk, pool_params, attack_volume, contagion_edges or None) for chunk in chunks]

    with multiprocessing.Pool(processes=num_workers) as mp_pool:
        chunk_results = mp_pool.starmap(_run_wind_tunnel_chunk, args)

    all_results: list[dict[str, Any]] = []
    for cr in chunk_results:
        all_results.extend(cr)

    t_layer1 = time.perf_counter() - t_start
    LOG.info("layer 1: processed %d events in %.3fs (%.0f events/s)",
             len(all_results), t_layer1,
             len(all_results) / t_layer1 if t_layer1 > 0 else 0)

    # ── extract breach events (capped for layer 2) ────────────────────
    breaches = [r for r in all_results if r.get("breach")]
    if len(breaches) > MAX_LAYER2_BREACHES:
        LOG.info("capping layer 2 breaches %d → %d", len(breaches), MAX_LAYER2_BREACHES)
        breaches = breaches[:MAX_LAYER2_BREACHES]
    slippages = [r["slippage_pct"] for r in all_results if r["slippage_pct"] > 0]

    max_slippage = max(slippages) if slippages else 0.0
    mean_slippage = sum(slippages) / len(slippages) if slippages else 0.0
    total_breaches = len(breaches)

    LOG.info("layer 1: max_slippage=%.4f%%  mean_slippage=%.4f%%  "
             "breaches=%d/%d",
             max_slippage, mean_slippage,
             total_breaches, len(all_results))

    # ── layer 2:  crash test (on-chain liquidations) ──────────────────
    t_start_l2 = time.perf_counter()
    crash_output = run_crash_test(breaches, oracle_latency, max_workers=crash_workers)
    t_layer2 = time.perf_counter() - t_start_l2

    on_chain = crash_output["on_chain_results"]
    credit_summaries = crash_output["credit_summaries"]
    oracle_updates = crash_output["oracle_updates"]
    interest_snapshots = crash_output["interest_snapshots"]

    ttd_values = [r["time_to_drain"] for r in on_chain if r["liquidated"]]
    median_ttd = _median(ttd_values) if ttd_values else 0.0
    total_liquidated = sum(1 for r in on_chain if r["liquidated"])
    total_gas = sum(r["gas_used"] for r in on_chain)

    LOG.info("layer 2: %d liquidated in %.3fs  median_ttd=%.4fs  "
             "total_gas=%d",
             total_liquidated, t_layer2, median_ttd, total_gas)

    # ── fraud detection (post-hoc on aggregated data) ─────────────────
    LOG.info("fraud detection: analyzing %d swap events + %d oracle updates …",
             len(all_results), len(oracle_updates))

    fraud = FraudDetector()

    # ingest layer 1 swap events
    for event in all_results:
        fraud.ingest_swap_event(event)

    # ingest layer 2 oracle price manipulations
    for ou in oracle_updates:
        fraud.ingest_oracle_update(
            price=float(ou["price"]),
            timestamp=ou.get("timestamp", ""),
        )

    # ingest LP events from historical data if available
    _ingest_lp_events(fraud, data_dir)

    fraud_summary = fraud.get_summary()
    LOG.info("fraud detection: %d alerts (%d critical, %d high)",
             fraud_summary["total_alerts"],
             fraud_summary["critical_count"],
             fraud_summary["high_count"])

    # ── aggregate credit scoring across batches ───────────────────────
    merged_credit = _merge_credit_summaries(credit_summaries)

    # ── generate ZK privacy proofs for credit scores ──────────────────
    zk_proofs: list[dict[str, Any]] = []
    try:
        from zk_prover import generate_credit_proof
        for profile in merged_credit.get("profiles", [])[:20]:  # top 20
            proof = generate_credit_proof(
                score=profile["score"],
                tier=profile.get("tier", "C"),
            )
            zk_proofs.append({
                "address": profile["address"],
                "tier": proof["tier"],
                "verified": proof.get("verified", False),
                "commitment": proof.get("commitment", ""),
            })
    except Exception as e:
        LOG.debug("ZK proof generation skipped: %s", e)

    # ── anomaly detection & impermanent loss ──────────────────────────
    anomaly_engine = AnomalyDetectionEngine()
    anomalies = []

    for res in all_results:
        event = {
            "type": "swap",
            "user": "retail-historical" if res["source"] == "historical" else res["source"],
            "amount": res["amount_in"],
            "zero_for_one": res["zero_for_one"],
            "timestamp_ms": int(time.time() * 1000),
        }
        anomaly = anomaly_engine.process_event(event)
        if anomaly:
            anomalies.append(anomaly)

    for res in on_chain:
        if res["liquidated"]:
            event = {
                "type": "liquidation",
                "user": "sim-victim",
                "liquidator": "sim-liquidator",
                "amount": res["health_factor"],
            }
            anomaly = anomaly_engine.process_event(event)
            if anomaly:
                anomalies.append(anomaly)

    il_pct = 0.0
    if all_results:
        # use the rust engine's V3 concentrated-liquidity IL formula
        # (falls back to V2 when tick range is full)
        try:
            il_pool = encs_rust.AMMPool(
                pool_params["sqrt_price_x96"],
                pool_params["tick"],
                pool_params["liquidity"],
            )
            final_sqrt_p = all_results[-1].get("pool_sqrt_price_x96")
            if final_sqrt_p:
                il_pool.sqrt_price_x96 = float(final_sqrt_p)
            else:
                final_price = all_results[-1].get("pool_price_after", 1.0)
                il_pool.sqrt_price_x96 = math.sqrt(final_price) * (2**96)
            il_pct = il_pool.impermanent_loss()
        except Exception:
            # fallback to V2 formula
            initial_price = all_results[0].get("pool_price_after", 1.0)
            final_price = all_results[-1].get("pool_price_after", 1.0)
            price_ratio = final_price / initial_price if initial_price > 0 else 1.0
            il_pct = (1.0 - (2 * math.sqrt(price_ratio) / (1 + price_ratio))) * 100.0

    LOG.info("layer 3: detected %d anomalies. il=%.4f%%",
             len(anomalies), il_pct)

    metrics = {
        "max_slippage":      max_slippage,
        "mean_slippage":     mean_slippage,
        "total_breaches":    float(total_breaches),
        "total_events":      float(len(all_results)),
        "total_liquidated":  float(total_liquidated),
        "time_to_drain":     median_ttd,
        "total_gas":         float(total_gas),
        "layer1_seconds":    t_layer1,
        "layer2_seconds":    t_layer2,
        "fraud_summary":     fraud_summary,
        "credit_scores":     merged_credit,
        "interest_snapshots": interest_snapshots,
        "anomalies_count":   len(anomalies),
        "anomalies":         anomalies,
        "impermanent_loss_pct": il_pct,
        "zk_credit_proofs":  zk_proofs,
        "contagion_cascades": sum(1 for r in all_results if r.get("source") == "contagion-cascade"),
        "jit_events":        sum(1 for r in all_results if r.get("source") == "jit-extract"),
        "jit_fees_total":    sum(r.get("jit_fees", 0) for r in all_results if r.get("source") == "jit-extract"),
        "mev_share_rebates": sum(r.get("mev_share_rebate", 0) for r in all_results),
    }

    LOG.info("═══ simulation complete ═══")
    return metrics


# ── helpers ───────────────────────────────────────────────────────────

def _ingest_lp_events(fraud: FraudDetector, data_dir: Path) -> None:
    """load mint/burn parquets and feed them to the fraud detector."""
    base = data_dir.parent  # e.g. data_output/uniswap
    for event_type, subdir in [("mint", "mints"), ("burn", "burns")]:
        lp_dir = base / subdir
        if not lp_dir.exists():
            continue
        try:
            lp_df = pl.scan_parquet(str(lp_dir / "*.parquet")).head(5000).collect(streaming=True)
            for row in lp_df.iter_rows(named=True):
                fraud.ingest_lp_event(
                    actor=row.get("sender", row.get("owner", "unknown")),
                    event_type=event_type,
                    amount=abs(float(row.get("amount0", 0))),
                    timestamp=row.get("timestamp", ""),
                )
        except Exception:
            pass  # LP data is optional


def _merge_credit_summaries(summaries: list[dict[str, Any]]) -> dict[str, Any]:
    """merge per-batch credit summaries into a single aggregate."""
    if not summaries:
        return {"total_participants": 0, "profiles": [], "tiers": {}}

    all_profiles: list[dict[str, Any]] = []
    merged_tiers: dict[str, int] = {}
    all_scores: list[float] = []

    for s in summaries:
        all_profiles.extend(s.get("profiles", []))
        for tier, count in s.get("tiers", {}).items():
            merged_tiers[tier] = merged_tiers.get(tier, 0) + count
        for p in s.get("profiles", []):
            all_scores.append(p["score"])

    return {
        "total_participants": len(all_profiles),
        "avg_score": round(sum(all_scores) / len(all_scores), 2) if all_scores else 500.0,
        "min_score": round(min(all_scores), 2) if all_scores else 500.0,
        "max_score": round(max(all_scores), 2) if all_scores else 500.0,
        "tiers": merged_tiers,
        "profiles": sorted(all_profiles, key=lambda x: x["score"], reverse=True),
    }

def _median(values: list[float]) -> float:
    """compute median without numpy dependency."""
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    if n % 2 == 1:
        return s[n // 2]
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


# ── cli entry point ──────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="dual-layered defi simulation engine",
    )
    parser.add_argument(
        "--attack-volume", type=float, default=DEFAULT_ATTACK_VOLUME,
        help="notional size of predatory swap (default: %(default)s)",
    )
    parser.add_argument(
        "--oracle-latency", type=float, default=DEFAULT_ORACLE_LATENCY,
        help="simulated oracle update delay in seconds (default: %(default)s)",
    )
    parser.add_argument(
        "--workers", type=int, default=NUM_WORKERS,
        help="multiprocessing workers for layer 1 (default: %(default)s)",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=DATA_DIR,
        help="path to uniswap/swaps parquet directory",
    )
    parser.add_argument(
        "--crash-workers", type=int, default=4,
        help="parallel anvil forks for layer 2 crash testing (default: %(default)s)",
    )
    parser.add_argument(
        "--pool-liquidity", type=float, default=None,
        help="override pool liquidity (default: read from data, fallback 1e12)",
    )
    parser.add_argument(
        "--max-rows", type=int, default=None,
        help="max swap events to process (default: all)",
    )

    args = parser.parse_args()

    # ── mlflow tracking ───────────────────────────────────────────────
    mlflow.set_experiment("defi-contagion-simulation")

    with mlflow.start_run(run_name="sim-engine"):
        mlflow.log_params({
            "attack_volume":    args.attack_volume,
            "oracle_latency":   args.oracle_latency,
            "num_workers":      args.workers,
            "crash_workers":    args.crash_workers,
            "pool_liquidity":   args.pool_liquidity or "auto",
            "slippage_threshold": SLIPPAGE_THRESHOLD,
            "data_dir":         str(args.data_dir),
        })

        metrics = run_simulation(
            attack_volume=args.attack_volume,
            oracle_latency=args.oracle_latency,
            num_workers=args.workers,
            crash_workers=args.crash_workers,
            data_dir=args.data_dir,
            max_rows=args.max_rows,
            pool_liquidity=args.pool_liquidity,
        )

        mlflow.log_metrics(metrics)

        LOG.info("mlflow run logged — params + %d metrics", len(metrics))

        # print summary table
        print("\n┌─────────────────────────────────────┐")
        print("│     simulation results              │")
        print("├─────────────────────┬───────────────┤")
        for key, val in metrics.items():
            print(f"│ {key:<19s} │ {val:>13.4f} │")
        print("└─────────────────────┴───────────────┘")


if __name__ == "__main__":
    main()
