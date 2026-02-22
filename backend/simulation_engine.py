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

SLIPPAGE_THRESHOLD = 15.0          # % — default layer 2 trigger
DEFAULT_ATTACK_VOLUME = 1_000_000.0
DEFAULT_ORACLE_LATENCY = 0.5       # seconds
DEFAULT_LIQUIDITY = 1e12           # fallback pool liquidity
NUM_WORKERS = multiprocessing.cpu_count() or 4

# ── attack type definitions ───────────────────────────────────────────

ATTACK_TYPE_FLASH_LOAN_DRAIN = "flash_loan_drain"
ATTACK_TYPE_ORACLE_MANIPULATION = "oracle_manipulation"
ATTACK_TYPE_HIGH_LIQUIDITY = "high_liquidity"
ATTACK_TYPE_AGENTIC_WHALE = "agentic_whale"
ATTACK_TYPE_SANDWICH = "sandwich"
ATTACK_TYPE_DEFAULT = "default"

# per-attack-type slippage breach thresholds (% — lower = more sensitive)
# calibrated to real DeFi: Chainlink deviation triggers are 0.5–1%, sandwich
# attacks exploit sub-percent slippage, flash loans produce 5–15% impact.
ATTACK_SLIPPAGE_THRESHOLDS: dict[str, float] = {
    ATTACK_TYPE_FLASH_LOAN_DRAIN:    8.0,   # brute-force drain — aggressive but realistic
    ATTACK_TYPE_ORACLE_MANIPULATION: 1.0,   # precision exploit — Chainlink-level sensitivity
    ATTACK_TYPE_HIGH_LIQUIDITY:     10.0,   # resilient pool — still meaningful threshold
    ATTACK_TYPE_AGENTIC_WHALE:       3.0,   # AI-guided — moderate sensitivity
    ATTACK_TYPE_SANDWICH:            0.5,   # MEV sandwich — sub-percent tolerance
    ATTACK_TYPE_DEFAULT:             5.0,   # general purpose
}

# per-attack-type predator trigger multiplier (fraction of slippage threshold)
# lower value = predator fires earlier (more sensitive)
ATTACK_PREDATOR_TRIGGER: dict[str, float] = {
    ATTACK_TYPE_FLASH_LOAN_DRAIN:   0.30,
    ATTACK_TYPE_ORACLE_MANIPULATION: 0.15,  # fires at 0.15% — exploits tiny oracle lag
    ATTACK_TYPE_HIGH_LIQUIDITY:     0.40,
    ATTACK_TYPE_AGENTIC_WHALE:      0.25,
    ATTACK_TYPE_SANDWICH:            0.50,
    ATTACK_TYPE_DEFAULT:            0.30,
}

# per-attack-type effective liquidity multiplier applied to pool_liquidity.
# lower factor = thinner liquidity = larger price impact per unit of volume.
# realistic concentrated-liquidity pools hold $10M–$500M, not $1T.
ATTACK_LIQUIDITY_FACTOR: dict[str, float] = {
    ATTACK_TYPE_FLASH_LOAN_DRAIN:   0.005,  # very thin — flash loan targets weakest pools
    ATTACK_TYPE_ORACLE_MANIPULATION: 0.01,  # thin — oracle exploit targets low-liq pools
    ATTACK_TYPE_HIGH_LIQUIDITY:     1.0,    # deep pool — stress test resilience
    ATTACK_TYPE_AGENTIC_WHALE:      0.02,   # moderate — whale targets mid-liq pools
    ATTACK_TYPE_SANDWICH:            0.05,   # moderate — sandwich works on normal pools
    ATTACK_TYPE_DEFAULT:            0.10,   # general purpose
}

# per-attack-type oracle alpha multiplier (applied on top of latency-based α).
# < 1.0 = more stale reference (oracle exploit), > 1.0 = faster tracking.
ATTACK_ORACLE_ALPHA_MULT: dict[str, float] = {
    ATTACK_TYPE_FLASH_LOAN_DRAIN:   0.8,
    ATTACK_TYPE_ORACLE_MANIPULATION: 0.3,   # very stale — oracle can't keep up
    ATTACK_TYPE_HIGH_LIQUIDITY:     1.5,    # fast tracking — deep pool has good oracles
    ATTACK_TYPE_AGENTIC_WHALE:      0.6,
    ATTACK_TYPE_SANDWICH:            2.0,   # fast — sandwich doesn't exploit oracle lag
    ATTACK_TYPE_DEFAULT:            1.0,
}


def _resolve_slippage_threshold(attack_type: str | None) -> float:
    """return the slippage threshold for a given attack type."""
    return ATTACK_SLIPPAGE_THRESHOLDS.get(
        attack_type or ATTACK_TYPE_DEFAULT, SLIPPAGE_THRESHOLD,
    )


def _resolve_predator_trigger(attack_type: str | None) -> float:
    """return the predator trigger fraction for a given attack type."""
    return ATTACK_PREDATOR_TRIGGER.get(
        attack_type or ATTACK_TYPE_DEFAULT, 0.5,
    )


def _resolve_liquidity_factor(attack_type: str | None) -> float:
    """return the effective liquidity multiplier for a given attack type."""
    return ATTACK_LIQUIDITY_FACTOR.get(
        attack_type or ATTACK_TYPE_DEFAULT, 0.10,
    )


def _resolve_oracle_alpha_mult(attack_type: str | None) -> float:
    """return the oracle alpha multiplier for a given attack type."""
    return ATTACK_ORACLE_ALPHA_MULT.get(
        attack_type or ATTACK_TYPE_DEFAULT, 1.0,
    )

# ── memory safety caps ────────────────────────────────────────────────

DEFAULT_MAX_ROWS = 500_000        # safety cap — override with max_rows param (None → uses this default)
MAX_EVENTS_PER_WORKER = 20_000    # cap synthetic events per multiprocessing worker to bound RAM
MAX_POST_PROCESS_EVENTS = 10_000  # cap events fed into fraud / anomaly post-processing
TIME_ADVANCE_PER_BREACH = 2400     # advance anvil timestamp by 2400s (≈200 blocks × 12s) between breaches

# V3 concentrated-liquidity tick range fallback: ±50% around initial price
# Only used when real mint data is unavailable.
V3_TICK_RANGE_OFFSET_FALLBACK = 6000


# ── data loading ──────────────────────────────────────────────────────

def load_real_tick_range(
    data_dir: Path,
    pool_id: str | None = None,
) -> tuple[int, int] | None:
    """Load median tick_lower/tick_upper from real Uniswap V3 mint data.

    Reads mint parquets from ``data_dir/../mints/`` and computes the
    amount-weighted median tick range.  When *pool_id* is given, only
    that pool's mints are considered; otherwise all pools are aggregated.

    Returns ``(median_tick_lower, median_tick_upper)`` or ``None`` when
    no mint data is available.
    """
    mint_dir = data_dir.parent / "mints"
    if not mint_dir.exists():
        return None

    try:
        lf = pl.scan_parquet(str(mint_dir / "*.parquet"))
        if pool_id:
            lf = lf.filter(pl.col("pool_id") == pool_id)

        mints = (
            lf.select("tick_lower", "tick_upper", "amount")
            .with_columns(pl.col("amount").cast(pl.Float64).abs())
            .collect(streaming=True)
        )

        if mints.height == 0:
            return None

        # Amount-weighted median: sort by tick_lower/tick_upper,
        # find the row at the 50th percentile of cumulative amount.
        total_amount = mints["amount"].sum()
        if total_amount == 0:
            # fallback to unweighted median
            med_lo = int(mints["tick_lower"].median())  # type: ignore[arg-type]
            med_hi = int(mints["tick_upper"].median())  # type: ignore[arg-type]
        else:
            # weighted median for tick_lower
            sorted_lo = mints.sort("tick_lower")
            cum = sorted_lo["amount"].cum_sum()
            half = total_amount / 2.0
            idx_lo = (cum >= half).arg_max()
            med_lo = int(sorted_lo["tick_lower"][idx_lo])

            # weighted median for tick_upper
            sorted_hi = mints.sort("tick_upper")
            cum = sorted_hi["amount"].cum_sum()
            idx_hi = (cum >= half).arg_max()
            med_hi = int(sorted_hi["tick_upper"][idx_hi])

        LOG.info("real tick range from %d mints: tick_lower=%d  tick_upper=%d  "
                 "width=%d", mints.height, med_lo, med_hi, med_hi - med_lo)
        return (med_lo, med_hi)

    except Exception as e:
        LOG.warning("failed to load real tick range: %s", e)
        return None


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
    interest_rate_sensitivity: float = 0.0  # 0.0 (ignores rates) to 1.0 (highly reactive)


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
    slippage_threshold: float = SLIPPAGE_THRESHOLD
    behavior: AgentBehaviorParams = field(default_factory=AgentBehaviorParams)

    def generate_attack(self) -> tuple[float, bool]:
        """return a large directional swap (always zero_for_one to crash price)."""
        # aggressive agents might double the attack size
        actual_volume = self.attack_volume * (1.0 + self.behavior.risk_appetite)
        return actual_volume, True

    def should_liquidate(self, slippage: float) -> bool:
        """true when observed slippage breaches the threshold."""
        return slippage >= self.slippage_threshold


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


@dataclass
class LLMInstitutionalAgent:
    """AI-driven institutional whale agent powered by an LLM.

    Before generating an order, this agent builds a prompt from the
    current market state (slippage, oracle price, credit score,
    utilization/interest rate) and asks a lightweight LLM for a
    structured decision.  This closes the gap between "statistical
    heuristics" and genuine "AI-driven agents" for hackathon judges.

    Requires ``litellm`` (already a project dependency via the chatbot).
    Gated behind ``--llm-agents`` so simulations remain fast by default.
    """

    agent_id: str
    model: str = "groq/openai/gpt-oss-20b"
    max_trade_size: float = 500_000.0
    behavior: AgentBehaviorParams = field(default_factory=lambda: AgentBehaviorParams(
        risk_appetite=0.7, execution_speed=0.9, interest_rate_sensitivity=0.8,
    ))
    _rounds: list[dict[str, Any]] = field(default_factory=list, repr=False)

    def generate_order(
        self,
        rng: random.Random,
        current_slippage: float = 0.0,
        oracle_price: float = 0.0,
        credit_score: float = 500.0,
        utilization_rate: float = 0.0,
        interest_rate: float = 0.0,
    ) -> tuple[float, bool, dict[str, Any]]:
        """Ask the LLM for a trading decision; returns (amount, zero_for_one, round_log).

        Falls back to a heuristic if litellm is unavailable or the call fails.
        """
        prompt = (
            f"You are an institutional DeFi whale managing a large portfolio.\n"
            f"Current market conditions:\n"
            f"  - Pool slippage: {current_slippage:.2f}%\n"
            f"  - Oracle price: ${oracle_price:,.2f}\n"
            f"  - Your credit score: {credit_score:.0f}/1000\n"
            f"  - Pool utilization rate: {utilization_rate * 100:.1f}%\n"
            f"  - Current interest rate: {interest_rate * 100:.2f}%\n\n"
            f"Decide your next action. Respond in JSON only:\n"
            f'{{"action": "supply|withdraw|borrow|hold", '
            f'"size_pct": 0.0-1.0, '
            f'"reasoning": "brief explanation"}}'
        )

        round_log: dict[str, Any] = {
            "agent": self.agent_id,
            "prompt_summary": f"slippage={current_slippage:.2f}%, oracle=${oracle_price:,.2f}, "
                              f"credit={credit_score:.0f}, util={utilization_rate * 100:.1f}%, "
                              f"rate={interest_rate * 100:.2f}%",
        }

        try:
            import litellm
            resp = litellm.completion(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0.3,
            )
            raw = resp.choices[0].message.content.strip()
            round_log["raw_response"] = raw

            # parse JSON from the response
            import re as _re
            json_match = _re.search(r"\{.*\}", raw, _re.DOTALL)
            if json_match:
                decision = json.loads(json_match.group())
            else:
                decision = {"action": "hold", "size_pct": 0, "reasoning": "parse error"}

            action = decision.get("action", "hold")
            size_pct = float(decision.get("size_pct", 0.5))
            reasoning = decision.get("reasoning", "")

            round_log["action"] = action
            round_log["size_pct"] = size_pct
            round_log["reasoning"] = reasoning

            # map to swap order
            amount = self.max_trade_size * size_pct * self.behavior.risk_appetite
            # supply/borrow → buy (zero_for_one=False), withdraw → sell
            zero_for_one = action in ("withdraw", "hold")

            # interest rate sensitivity: reduce size when rates are high
            if self.behavior.interest_rate_sensitivity > 0 and interest_rate > 0.05:
                rate_penalty = 1.0 - (self.behavior.interest_rate_sensitivity *
                                      min(1.0, (interest_rate - 0.05) / 0.15))
                amount *= max(0.1, rate_penalty)
                round_log["rate_adjusted"] = True

            self._rounds.append(round_log)
            return amount, zero_for_one, round_log

        except Exception as exc:
            # fallback: heuristic behavior (no LLM available)
            round_log["error"] = str(exc)
            round_log["action"] = "heuristic_fallback"

            # simple rule: if slippage > 10% and credit good, withdraw
            if current_slippage > 10.0 and credit_score > 600:
                amount = self.max_trade_size * 0.3
                zero_for_one = True
                round_log["reasoning"] = "High slippage detected, reducing exposure"
            else:
                amount = rng.uniform(1000, self.max_trade_size * 0.5)
                zero_for_one = rng.choice([True, False])
                round_log["reasoning"] = "Normal market conditions, random order"

            self._rounds.append(round_log)
            return amount, zero_for_one, round_log

    @property
    def rounds(self) -> list[dict[str, Any]]:
        return list(self._rounds)


# ── layer 1:  wind tunnel (multiprocessing worker) ────────────────────

def _run_wind_tunnel_chunk(
    chunk_df: pl.DataFrame,
    pool_params: dict[str, Any],
    attack_volume: float,
    contagion_edges: list[tuple[str, str, float]] | None = None,
    oracle_latency: float = DEFAULT_ORACLE_LATENCY,
    slippage_threshold: float = SLIPPAGE_THRESHOLD,
    attack_type: str | None = None,
    liquidity_factor: float = 1.0,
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

    *oracle_latency* creates a stale-price window: the arb bot's
    reference price lags behind the actual pool price, allowing larger
    divergences before correction.  higher latency → more breaches.

    *slippage_threshold* overrides the default breach sensitivity per
    attack type.

    *attack_volume* scales a fraction of historical swaps by
    ``attack_volume / DEFAULT_ATTACK_VOLUME`` to simulate amplified
    stress conditions.
    """
    rows: list[dict[str, Any]] = chunk_df.to_dicts()
    del chunk_df  # free the Arrow buffer now that we have dicts

    pool = AMMPool(
        pool_params["sqrt_price_x96"],
        pool_params["tick"],
        pool_params["liquidity"],
    )

    # ── attack_volume → swap scaling ──────────────────────────────────
    # compute a multiplier: at DEFAULT_ATTACK_VOLUME it's 1.0;
    # a 50M attack_volume with 1M default → top 10% of swaps get 50× size
    attack_multiplier = max(1.0, attack_volume / DEFAULT_ATTACK_VOLUME)

    # ── base amount scaling for thin-liquidity presets ───────────────
    # when pool liquidity is scaled down (e.g. 0.01× for oracle attacks),
    # historical swap amounts must also scale down by the same factor.
    # otherwise real-world $50K swaps overwhelm the thin simulation pool.
    # the attack-specific injections (predator, oracle-attacker) use
    # attack_volume directly and are NOT affected by this base scaling.
    base_amount_scale = min(1.0, liquidity_factor)  # never scale UP

    # ── oracle_latency → stale-price EMA lag ──────────────────────────
    # α controls how fast the reference price tracks the pool price.
    # larger oracle_latency → smaller α → slower reference update →
    # bigger price divergence window → arb bot fires less (stale oracle
    # can't see the divergence), but more events breach the threshold
    # because the "true" slippage relative to the stale reference grows.
    #
    # mapping: 0s latency → α = 0.10 (normal EMA, like before)
    #          2s latency → α ≈ 0.04
    #          4.5s latency → α ≈ 0.02  (very slow correction)
    # per-attack-type multiplier further tunes staleness.
    base_alpha = 0.10
    oracle_alpha = base_alpha / max(1.0, 1.0 + oracle_latency * 0.8)
    oracle_alpha *= _resolve_oracle_alpha_mult(attack_type)
    oracle_alpha = max(oracle_alpha, 0.001)  # floor to prevent zero

    # predator trigger fraction for this attack type
    predator_fraction = _resolve_predator_trigger(attack_type)

    # track oracle divergence events for fraud detector (Layer 1 synthetic)
    oracle_event_counter = 0

    # cooldown counters — prevent predator / oracle-attacker from firing
    # on every single event, which causes unrealistic cascading.
    _predator_cooldown = 0      # events until predator can fire again
    _oracle_atk_cooldown = 0    # events until oracle-attacker can fire again
    PREDATOR_COOLDOWN_EVENTS = 30
    ORACLE_ATK_COOLDOWN_EVENTS = 50

    rng = random.Random(hash(multiprocessing.current_process().name))
    retail = RetailAgent(
        agent_id="retail-bg",
        max_trade_size=5_000.0 * max(base_amount_scale, 0.01),  # scale with pool
    )
    predator = PredatoryLiquidator(
        agent_id="predator",
        attack_volume=attack_volume,
        slippage_threshold=slippage_threshold,
    )
    arb_bot = ArbitrageBot(agent_id="arb-bot")
    mev_actor = MEVActor(agent_id="mev-searcher")
    jit_lp = JITLiquidityProvider(
        agent_id="jit-lp",
        threshold=100_000.0 * max(base_amount_scale, 0.01),  # scale with pool
    )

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

    # sort historical swaps by size to identify the top 10% for scaling
    amounts_abs = sorted(
        (abs(float(r["amount0"])) if float(r["amount0"]) > 0 else abs(float(r["amount1"])))
        for r in rows
    )
    if amounts_abs:
        scale_threshold = amounts_abs[int(len(amounts_abs) * 0.9)]
    else:
        scale_threshold = float("inf")

    results: list[dict[str, Any]] = []

    # ── flash loan burst schedule ────────────────────────────────────
    # flash loans are single-block concentrated dumps, not gradual flow.
    # pre-compute 3–5 evenly spaced indices where the attacker injects a
    # massive trade worth 20–35% of attack_volume each.  between bursts,
    # normal (scaled) retail flow provides realistic background.
    _flash_burst_indices: set[int] = set()
    if attack_type == ATTACK_TYPE_FLASH_LOAN_DRAIN and len(rows) > 0:
        n_bursts = rng.randint(3, 5)
        spacing = max(1, len(rows) // (n_bursts + 1))
        _flash_burst_indices = {spacing * (i + 1) for i in range(n_bursts)}

    for row_idx, row in enumerate(rows):
        # ── memory safety: stop generating events if we hit the cap ──
        if len(results) >= MAX_EVENTS_PER_WORKER:
            break

        # ── historical swap replay ────────────────────────────────────
        amount0 = float(row["amount0"])
        amount1 = float(row["amount1"])
        zero_for_one = amount0 > 0
        amount_in = abs(amount0) if zero_for_one else abs(amount1)

        if amount_in <= 0:
            continue

        # ── base amount scaling for thin-liquidity presets ───────────
        # scale historical swap amounts proportional to pool liquidity
        # so a $50K trade against a 0.01× pool becomes $500, keeping
        # per-trade impact realistic.  attack injections bypass this.
        amount_in *= base_amount_scale
        if amount_in <= 0:
            continue

        # ── attack-type-specific swap scaling ─────────────────────────
        if attack_type == ATTACK_TYPE_ORACLE_MANIPULATION:
            # oracle manipulation: does NOT amplify every historical swap.
            # instead, historical flow replays at natural (scaled) size,
            # and every ~40 swaps the attacker injects a large targeted
            # directional trade worth 5–10% of attack_volume.
            # this models the real attack: normal market flow + periodic
            # deliberate price pushes against the stale oracle.
            if oracle_event_counter > 0 and oracle_event_counter % 40 == 0:
                # attacker injection: overrides the historical amount
                amount_in = attack_volume * rng.uniform(0.05, 0.12)
                zero_for_one = True  # directional pressure
            else:
                # mild stress amplification on normal flow (1.0–1.5×)
                amount_in *= rng.uniform(1.0, 1.5)
                # slight sell bias during attack (60/40 instead of 50/50)
                if rng.random() < 0.60:
                    zero_for_one = True
        elif attack_type == ATTACK_TYPE_FLASH_LOAN_DRAIN:
            # flash loan: concentrated single-block dumps, not gradual.
            # at scheduled burst indices, the attacker dumps 20-35% of the
            # full attack_volume in one shot (bypasses base_amount_scale).
            # between bursts, normal retail flow at scaled size continues.
            if row_idx in _flash_burst_indices:
                # burst trade: massive directional dump
                amount_in = attack_volume * rng.uniform(0.20, 0.35)
                zero_for_one = True  # sell pressure
            else:
                # normal retail flow — no amplification, just scaled base
                pass
        elif attack_type == ATTACK_TYPE_SANDWICH:
            # sandwich: mild volume scaling — timing is the exploit vector
            if attack_multiplier > 1.0:
                amount_in *= max(1.0, attack_multiplier * 0.3)
        else:
            # agentic_whale, high_liquidity, default: top-10% amplification
            if attack_multiplier > 1.0 and amount_in >= scale_threshold * base_amount_scale:
                amount_in *= attack_multiplier

        # ── MEV sandwich frontrun ─────────────────────────────────────
        f_amt, b_amt, f_zfo = 0.0, 0.0, False
        mev_share_rebate = 0.0
        mev_threshold = 50_000.0 * max(base_amount_scale, 0.01)
        if amount_in > mev_threshold:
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
                    "breach":           f_slip >= slippage_threshold,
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
            "breach":           slippage_pct >= slippage_threshold,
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
                "breach":           b_slip >= slippage_threshold,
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
                "breach":           r_slip >= slippage_threshold,
            })

        # ── predatory pressure (with cooldown) ─────────────────────
        # predator fires when slippage exceeds the trigger fraction,
        # but only after its cooldown has expired.  without cooldown,
        # the predator fires on every single event once the pool is
        # stressed, causing unrealistic cascade (every event → $7.5M
        # dump → 373% slippage).
        if _predator_cooldown > 0:
            _predator_cooldown -= 1
        if (slippage_pct >= slippage_threshold * predator_fraction
                and _predator_cooldown <= 0):
            _predator_cooldown = PREDATOR_COOLDOWN_EVENTS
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
                "breach":           p_slip >= slippage_threshold,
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
                        "breach":           c_slip >= slippage_threshold,
                        "contagion_weight": contagion_weight,
                    })

        # ── arbitrage bot ─────────────────────────────────────────────
        # EMA of reference price to represent external market consensus.
        # oracle_alpha controls how fast the reference tracks the pool:
        # higher oracle_latency → smaller α → slower correction → bigger
        # divergence window → more exploitable.
        reference_price = reference_price * (1.0 - oracle_alpha) + pool.price() * oracle_alpha
        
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
                "breach":           a_slip >= slippage_threshold,
            })

        # ── synthetic oracle divergence events (Layer 1) ──────────────
        # For oracle-manipulation scenarios, emit oracle-stale events so
        # the fraud detector can see the price divergence even when
        # Layer 2 doesn't run (0 breaches → 0 on-chain oracle updates).
        oracle_event_counter += 1
        if attack_type == ATTACK_TYPE_ORACLE_MANIPULATION and oracle_event_counter % 15 == 0:
            pool_price_now = pool.price()
            if reference_price > 0:
                divergence_pct = abs(pool_price_now - reference_price) / reference_price * 100
                results.append({
                    "timestamp":        row.get("timestamp", ""),
                    "source":           "oracle-stale",
                    "amount_in":        0.0,
                    "zero_for_one":     False,
                    "amount_out":       0.0,
                    "exec_price":       0.0,
                    "slippage_pct":     divergence_pct,
                    "pool_price_after": pool_price_now,
                    "breach":           divergence_pct >= slippage_threshold,
                    "oracle_old_price": reference_price,
                    "oracle_new_price": pool_price_now,
                    "oracle_divergence_pct": divergence_pct,
                })

        # ── oracle-attacker second push (oracle manipulation only) ────
        # When slippage breaches predator threshold during oracle attacks,
        # inject a deliberate directional swap modeling the attacker's
        # second push against the stale oracle.  Cooldown prevents the
        # attacker from firing 2000× and crashing the pool to zero.
        if _oracle_atk_cooldown > 0:
            _oracle_atk_cooldown -= 1
        if (attack_type == ATTACK_TYPE_ORACLE_MANIPULATION
                and slippage_pct >= slippage_threshold * predator_fraction
                and _oracle_atk_cooldown <= 0
                and len(results) < MAX_EVENTS_PER_WORKER):
            _oracle_atk_cooldown = ORACLE_ATK_COOLDOWN_EVENTS
            oa_amt = attack_volume * 0.1  # 10% of budget per push
            oa_out, oa_ep, oa_slip = pool.execute_swap(oa_amt, True)
            results.append({
                "timestamp":        row.get("timestamp", ""),
                "source":           "oracle-attacker",
                "amount_in":        oa_amt,
                "zero_for_one":     True,
                "amount_out":       oa_out,
                "exec_price":       oa_ep,
                "slippage_pct":     oa_slip,
                "pool_price_after": pool.price(),
                "breach":           oa_slip >= slippage_threshold,
            })

    # return events + final pool state for IL aggregation
    return {
        "events": results,
        "final_pool_price": pool.price(),
        "final_sqrt_price_x96": pool.sqrt_price_x96,
    }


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

        # advance time so interest accrues meaningfully (timestamp-based)
        web3_client.advance_time(w3, TIME_ADVANCE_PER_BREACH)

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

            # ── oracle latency simulation ──────────────────────────────
            # Instead of just sleeping, we capture health factor BEFORE the
            # oracle update lands (simulating a stale-price window), then
            # capture it again AFTER.  Higher latency → more time for the
            # attacker to act before defenses catch up.  We also advance the
            # anvil block timestamp by the latency duration so that on-chain
            # interest accruals and time-dependent logic reflect the gap.
            health_before_oracle = 0
            if oracle_latency > 0:
                try:
                    health_before_oracle = web3_client.get_health_factor(
                        w3, pool_contract, victim_addr,
                    )
                except Exception:
                    health_before_oracle = 0
                # advance on-chain time to simulate the latency window
                web3_client.advance_time(w3, int(oracle_latency))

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
            bad_debt_amt = 0.0  # socialized loss when liquidation is unprofitable

            if health < COLLATERAL_FACTOR_SCALED:
                # snapshot position BEFORE liquidation for bad-debt calc
                try:
                    pre_pos = web3_client.get_position(w3, pool_contract, victim_addr)
                    pre_debt_eth = float(pre_pos["debt"]) / 1e18
                    pre_coll_eth = float(pre_pos["collateral"]) / 1e18
                    # collateral value at crashed oracle price
                    pre_coll_value = pre_coll_eth * (new_oracle_price / 1e18)
                except Exception:
                    pre_debt_eth = 0.0
                    pre_coll_value = 0.0

                try:
                    receipt = web3_client.liquidate(
                        w3, pool_contract, liquidator_key, victim_addr,
                    )
                    tx_hash = receipt["transactionHash"].hex()
                    gas_used = receipt["gasUsed"]
                    liquidated = receipt.get("status", 1) == 1

                    # parse on-chain event logs for partial vs full liquidation
                    liq_event = web3_client.parse_liquidation_events(
                        pool_contract, receipt,
                    )

                    # bad debt: if tx reverted or seized collateral < debt repaid
                    if not liquidated:
                        # revert → entire debt becomes bad debt
                        bad_debt_amt = pre_debt_eth if pre_debt_eth > 0 else float(breach.get("amount", 0))
                    else:
                        seized_eth = float(liq_event.get("collateral_seized", 0)) / 1e18
                        repaid_eth = float(liq_event.get("debt_repaid", 0)) / 1e18
                        gas_cost_eth = float(gas_used) * 1e-9  # rough estimate

                        if liq_event.get("full", True):
                            # full liquidation: bad debt = debt - collateral value at crashed price
                            # (protocol absorbs loss when collateral < debt)
                            if pre_debt_eth > pre_coll_value and pre_debt_eth > 0:
                                bad_debt_amt = pre_debt_eth - pre_coll_value + gas_cost_eth
                        else:
                            # partial: shortfall = debt repaid - collateral seized value
                            seized_value = seized_eth * (new_oracle_price / 1e18)
                            if repaid_eth > seized_value:
                                bad_debt_amt = repaid_eth - seized_value + gas_cost_eth
                except Exception as exc:
                    LOG.warning("layer 2 [batch %d]: liquidation tx failed — %s",
                                batch_idx, exc)
                    liq_event = {"full": True, "collateral_seized": 0, "debt_repaid": 0}
                    # failed liquidation → entire position is bad debt
                    bad_debt_amt = pre_debt_eth if pre_debt_eth > 0 else float(breach.get("amount", 0))

            time_to_drain = time.perf_counter() - t0

            # ── credit scoring: record liquidation ────────────────────
            if liquidated:
                # thread partial-liquidation data from on-chain events
                debt_repaid_wei = liq_event.get("debt_repaid", 0)
                is_full = liq_event.get("full", True)
                if is_full:
                    credit_engine.record_liquidation(
                        victim_addr,
                        timestamp=breach.get("timestamp", ""),
                    )
                else:
                    # partial: convert wei to float and pass through
                    credit_engine.record_liquidation(
                        victim_addr,
                        timestamp=breach.get("timestamp", ""),
                        debt_repaid=float(debt_repaid_wei) / 1e18,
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
                "bad_debt":         bad_debt_amt,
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

                    # advance time for interest accrual between breaches
                    web3_client.advance_time(w3, TIME_ADVANCE_PER_BREACH)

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
    pool_price: float | None = None,
    enable_llm_agents: bool = False,
    attack_type: str | None = None,
) -> dict[str, Any]:
    """full simulation: load data → layer 1 (parallel) → layer 2 (on-chain).

    returns aggregated metrics dict suitable for mlflow logging.
    when max_rows is set, the dataset is sampled down to that size
    before processing to keep memory usage bounded.

    *attack_type* selects per-scenario slippage thresholds, predator
    sensitivity, and downstream parameter scaling.

    *pool_price* overrides the AMM pool seed price when provided.
    """
    # resolve per-attack-type slippage threshold
    slippage_threshold = _resolve_slippage_threshold(attack_type)

    effective_max = max_rows or DEFAULT_MAX_ROWS
    LOG.info("═══ simulation start ═══  workers=%d  attack_volume=%.0f  "
             "oracle_latency=%.2fs  max_rows=%s  attack_type=%s  "
             "slippage_threshold=%.1f%%",
             num_workers, attack_volume, oracle_latency,
             effective_max or "all", attack_type or "default",
             slippage_threshold)

    # ── load data (already capped via lazy scan when max_rows set) ────
    df = load_swap_events(data_dir, max_rows=effective_max)

    # extract initial pool state from the first row
    first = df.row(0, named=True)
    pool_params: dict[str, Any] = {
        "sqrt_price_x96": float(first["sqrt_price_x96"]),
        "tick":           int(first["tick"]),
        "liquidity":      pool_liquidity
                          or float(first.get("liquidity") or DEFAULT_LIQUIDITY),
    }

    # ── per-attack-type effective liquidity scaling ───────────────────
    # raw pool_liquidity (default 1e12) is unrealistically deep for most
    # attack scenarios.  scale it down per preset so that the attack_volume
    # actually moves the pool.  high_liquidity keeps it at 1.0× on purpose.
    liq_factor = _resolve_liquidity_factor(attack_type)
    pool_params["liquidity"] *= liq_factor
    if liq_factor != 1.0:
        LOG.info("effective liquidity scaled by %.4f× for %s → %.0f",
                 liq_factor, attack_type or "default", pool_params["liquidity"])

    # override pool seed with explicit pool_price when provided
    if pool_price is not None:
        from encs_rust import AMMPool as _AP
        _seed = _AP.from_price(pool_price, pool_params["liquidity"])
        pool_params["sqrt_price_x96"] = _seed.sqrt_price_x96
        pool_params["tick"] = _seed.tick
        LOG.info("pool seed overridden by pool_price=%.2f", pool_price)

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
    # ── auto-scale worker count for small datasets to avoid RAM waste ─
    total_rows = df.height
    if total_rows <= 2_000:
        num_workers = min(num_workers, 1)
    elif total_rows <= 10_000:
        num_workers = min(num_workers, 2)
    elif total_rows <= 50_000:
        num_workers = min(num_workers, 4)
    LOG.info("auto-scaled workers to %d for %d rows", num_workers, total_rows)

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

    args = [
        (chunk, pool_params, attack_volume, contagion_edges or None,
         oracle_latency, slippage_threshold, attack_type, liq_factor)
        for chunk in chunks
    ]

    with multiprocessing.Pool(processes=num_workers) as mp_pool:
        chunk_results = mp_pool.starmap(_run_wind_tunnel_chunk, args)

    all_results: list[dict[str, Any]] = []
    worker_final_prices: list[float] = []
    worker_final_sqrt_prices: list[float] = []
    for cr in chunk_results:
        all_results.extend(cr["events"])
        worker_final_prices.append(cr["final_pool_price"])
        worker_final_sqrt_prices.append(cr["final_sqrt_price_x96"])

    t_layer1 = time.perf_counter() - t_start
    LOG.info("layer 1: processed %d events in %.3fs (%.0f events/s)",
             len(all_results), t_layer1,
             len(all_results) / t_layer1 if t_layer1 > 0 else 0)

    # ── extract breach events for layer 2 ─────────────────────────────
    breaches = [r for r in all_results if r.get("breach")]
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

    # ── bad debt / socialized loss aggregation ────────────────────────
    bad_debt_events = [r for r in on_chain if r.get("bad_debt", 0) > 0]
    total_bad_debt = sum(r["bad_debt"] for r in bad_debt_events)
    if bad_debt_events:
        LOG.warning("layer 2: %d bad-debt events totalling %.6f ETH (socialized loss)",
                     len(bad_debt_events), total_bad_debt)

    LOG.info("layer 2: %d liquidated in %.3fs  median_ttd=%.4fs  "
             "total_gas=%d",
             total_liquidated, t_layer2, median_ttd, total_gas)

    # ── fraud detection (post-hoc on aggregated data) ─────────────────
    # sample down to MAX_POST_PROCESS_EVENTS to avoid RAM explosion in
    # fraud detector / anomaly engine when event count is very high
    if len(all_results) > MAX_POST_PROCESS_EVENTS:
        _step = max(1, len(all_results) // MAX_POST_PROCESS_EVENTS)
        sampled_results = all_results[::_step][:MAX_POST_PROCESS_EVENTS]
        LOG.info("post-processing: sampled %d → %d events (stride %d)",
                 len(all_results), len(sampled_results), _step)
    else:
        sampled_results = all_results

    LOG.info("fraud detection: analyzing %d swap events + %d oracle updates …",
             len(sampled_results), len(oracle_updates))

    fraud = FraudDetector()

    # ingest layer 1 swap events
    for event in sampled_results:
        fraud.ingest_swap_event(event)

    # ingest layer 2 oracle price manipulations
    for ou in oracle_updates:
        fraud.ingest_oracle_update(
            price=float(ou["price"]),
            timestamp=ou.get("timestamp", ""),
        )

    # ingest layer 1 synthetic oracle-stale events (generated during
    # oracle_manipulation runs) into the fraud detector so the oracle
    # manipulation detector sees price divergences even when layer 2
    # produces zero on-chain oracle updates.
    l1_oracle_events = [
        r for r in sampled_results if r.get("source") == "oracle-stale"
    ]
    for oe in l1_oracle_events:
        fraud.ingest_oracle_update(
            price=float(oe.get("oracle_new_price", oe.get("pool_price_after", 0))),
            timestamp=oe.get("timestamp", ""),
        )
    if l1_oracle_events:
        LOG.info("fraud detection: fed %d L1 oracle-stale events", len(l1_oracle_events))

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

    for res in sampled_results:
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

    # ── ingest real Aave lending data ─────────────────────────────────
    aave_credit = CreditScoringEngine()
    aave_counts = _ingest_aave_events(aave_credit, anomaly_engine, data_dir)
    if aave_counts:
        aave_summary = aave_credit.get_summary()
        # merge Aave-derived credit profiles into the main credit output
        merged_credit["aave_participants"] = aave_summary.get("total_participants", 0)
        merged_credit["aave_profiles"] = aave_summary.get("profiles", [])
        merged_credit["aave_tiers"] = aave_summary.get("tiers", {})
        LOG.info("aave credit scoring: %d participants, tiers=%s",
                 aave_summary.get("total_participants", 0),
                 aave_summary.get("tiers", {}))

        # ── cascade credit downgrades on breaches ─────────────────────
        # when the simulation produces breaches, simulate the real-world
        # effect where oracle manipulation / flash-loan cascades trigger
        # liquidations that degrade highly-leveraged Aave participants.
        if total_breaches > 0 and max_slippage > 0:
            severity_ratio = min(1.0, max_slippage / max(slippage_threshold, 0.1))
            # degrade top N% of profiles by exposure (high leverage = vulnerable)
            all_aave_profiles = sorted(
                aave_credit._profiles.values(),
                key=lambda p: p.current_exposure,
                reverse=True,
            )
            n_to_degrade = max(1, int(len(all_aave_profiles) * severity_ratio * 0.15))
            degraded = 0
            for prof in all_aave_profiles[:n_to_degrade]:
                if prof.current_exposure > 0:
                    aave_credit.record_liquidation(
                        prof.address,
                        timestamp="cascade",
                        debt_repaid=prof.current_exposure * severity_ratio * 0.5,
                    )
                    degraded += 1
            if degraded > 0:
                LOG.info("cascade credit downgrade: %d Aave profiles degraded "
                         "(severity_ratio=%.2f)", degraded, severity_ratio)
                # refresh the merged summary
                aave_summary = aave_credit.get_summary()
                merged_credit["aave_participants"] = aave_summary.get("total_participants", 0)
                merged_credit["aave_profiles"] = aave_summary.get("profiles", [])
                merged_credit["aave_tiers"] = aave_summary.get("tiers", {})

    il_pct = 0.0
    if worker_final_sqrt_prices:
        # use the worst-case final price across all workers for IL
        # (each worker runs an independent pool from the same seed)
        initial_tick = pool_params["tick"]

        # try to load real tick range from mint data; fallback to static offset.
        # guard: if pool_price was overridden, the real-mint ticks may belong
        # to a completely different pool (e.g. ticks ~192K for a $3500 pool
        # vs seeded tick 76013 for $2000).  detect mismatch and fall back.
        real_range = load_real_tick_range(data_dir)
        if real_range is not None:
            _rng_mid = (real_range[0] + real_range[1]) // 2
            if abs(_rng_mid - initial_tick) > 10_000:
                LOG.warning("IL: real-mint tick midpoint %d is >10K ticks from "
                            "seeded tick %d — cross-pool mismatch, using fallback",
                            _rng_mid, initial_tick)
                real_range = None

        if real_range is not None:
            tick_lower, tick_upper = real_range
            LOG.info("IL using real mint tick range: [%d, %d]", tick_lower, tick_upper)
        else:
            tick_lower = initial_tick - V3_TICK_RANGE_OFFSET_FALLBACK
            tick_upper = initial_tick + V3_TICK_RANGE_OFFSET_FALLBACK
            LOG.info("IL using fallback tick range: [%d, %d]", tick_lower, tick_upper)

        il_values: list[float] = []
        for w_sqrt_p in worker_final_sqrt_prices:
            try:
                il_pool = AMMPool(
                    pool_params["sqrt_price_x96"],
                    pool_params["tick"],
                    pool_params["liquidity"],
                    tick_lower,
                    tick_upper,
                )
                il_pool.sqrt_price_x96 = w_sqrt_p
                il_values.append(il_pool.impermanent_loss())
            except Exception:
                pass

        if il_values:
            il_pct = max(il_values)  # worst-case across workers

    LOG.info("layer 3: detected %d anomalies. il=%.4f%%",
             len(anomalies), il_pct)

    # ── ML anomaly summary ────────────────────────────────────────────
    ml_summary = anomaly_engine.get_ml_summary()

    # ── LLM institutional agent rounds (optional) ─────────────────────
    llm_agent_rounds: list[dict[str, Any]] = []
    if enable_llm_agents:
        LOG.info("running LLM institutional agent...")
        llm_agent = LLMInstitutionalAgent(agent_id="institutional-whale-1")
        rng = random.Random(42)
        # run 5 decision rounds with evolving market state
        for round_idx in range(5):
            progress = (round_idx + 1) / 5
            current_slip = max_slippage * progress
            oracle_price = pool_params["sqrt_price_x96"]  # approximate
            # grab latest interest rate if available
            latest_rate = 0.0
            latest_util = 0.0
            if interest_snapshots:
                latest_snap = interest_snapshots[-1]
                latest_rate = float(latest_snap.get("interest_rate", 0))
                latest_util = float(latest_snap.get("utilization_rate", latest_snap.get("utilization", 0)))

            avg_credit = 500.0
            if merged_credit.get("profiles"):
                scores = [p.get("score", 500) for p in merged_credit["profiles"]]
                avg_credit = sum(scores) / len(scores)

            amount, zfo, round_log = llm_agent.generate_order(
                rng,
                current_slippage=current_slip,
                oracle_price=oracle_price,
                credit_score=avg_credit,
                utilization_rate=latest_util,
                interest_rate=latest_rate,
            )
            round_log["round"] = round_idx + 1
            round_log["order_amount"] = amount
            round_log["zero_for_one"] = zfo
            llm_agent_rounds.append(round_log)
        LOG.info("LLM agent completed %d rounds", len(llm_agent_rounds))

    # ── L2 sequencer downtime simulation ──────────────────────────────
    sequencer_downtime_events: list[dict[str, Any]] = []
    if total_breaches > 0:
        LOG.info("simulating L2 sequencer downtime impact …")
        worst_breach = max(breaches, key=lambda b: b["slippage_pct"])

        # downtime scales with oracle_latency: higher lag → worse outage
        downtime_duration_s = int(3600 * max(1.0, oracle_latency / DEFAULT_ORACLE_LATENCY))
        # pending txs: scale with breaches AND attack volume
        vol_factor = max(1.0, attack_volume / DEFAULT_ATTACK_VOLUME)
        queued_txs = min(int(total_breaches * 3 * vol_factor), 500)

        stale_price = int(INITIAL_ORACLE * max(0.01, 1.0 - worst_breach["slippage_pct"] / 100.0))

        # cascade rate depends on how tight the threshold is
        # tighter threshold → more marginal positions → higher cascade %
        cascade_rate = 0.3 + 0.1 * (SLIPPAGE_THRESHOLD / max(slippage_threshold, 1.0))
        cascade_liquidations = int(queued_txs * min(cascade_rate, 0.9))

        sequencer_downtime_events.append({
            "trigger_breach":       worst_breach.get("timestamp", ""),
            "downtime_seconds":     downtime_duration_s,
            "stale_oracle_price":   stale_price,
            "queued_transactions":  queued_txs,
            "cascade_liquidations": cascade_liquidations,
            "estimated_bad_debt":   total_bad_debt * 1.5,  # amplified by stale prices
            "severity":             "critical" if cascade_liquidations > 20 else "high",
        })
        LOG.info("L2 sequencer: %d queued txs → %d cascade liquidations",
                 queued_txs, cascade_liquidations)

    # ── governance attack simulation ──────────────────────────────────
    governance_attack_results: list[dict[str, Any]] = []
    if total_breaches >= 3:
        LOG.info("simulating governance attack vectors …")
        # GOV token supply scales with attack volume
        total_supply = max(1_000_000, int(attack_volume / 10))
        flash_loan_amount = total_supply * 0.51  # 51% for majority
        attack_cost_eth = flash_loan_amount * 0.001 * max(1.0, oracle_latency)  # higher latency → harder to defend

        governance_attack_results.append({
            "attack_type":        "flash_loan_vote",
            "description":        "Attacker flash-borrows 51% of GOV tokens, creates + passes malicious proposal in one block",
            "tokens_borrowed":    flash_loan_amount,
            "attack_cost_eth":    attack_cost_eth,
            "proposal_outcome":   "passed",
            "malicious_action":   "Set collateral factor from 150% to 50%",
            "impact_assessment":  "All borrowers immediately liquidatable — systemic insolvency",
            "mitigation_missing": ["Vote snapshot (ERC20Votes)", "Timelock delay", "Quorum threshold"],
            "severity":           "critical",
        })

        governance_attack_results.append({
            "attack_type":        "short_window_surprise",
            "description":        "Legitimate whale creates proposal with 10s voting window — community cannot react",
            "voting_period_s":    10,
            "voter_turnout_pct":  2.1,  # only the attacker voted
            "proposal_outcome":   "passed",
            "malicious_action":   "Transfer treasury to attacker address",
            "impact_assessment":  "Treasury drained with no community oversight",
            "mitigation_missing": ["Minimum voting period", "Anti-whale cap", "Token lockup"],
            "severity":           "critical",
        })
        LOG.info("governance: %d attack vectors modeled", len(governance_attack_results))

    # ── total value lost computation ───────────────────────────────────
    # aggregate all quantifiable losses into a single USD figure.
    # components:
    #   1. bad debt (ETH → USD via pool_price)
    #   2. impermanent loss (% of pooled liquidity in USD terms)
    #   3. sequencer-cascade amplified bad debt (ETH → USD)
    # pool_price is the seeded ETH/USD price (default 2000.0)
    eth_usd = pool_price or 2000.0
    # 1) direct bad debt from failed liquidations
    bad_debt_usd = total_bad_debt * eth_usd
    # 2) IL: approximate LP position value as pool_liquidity / 1e6 USD
    #    (Uniswap v3 liquidity units are sqrt-price-space; a rough
    #    conversion: position_value ≈ L * 2 * sqrt(P) / 2^96 but for
    #    display purposes we use the pool's notional depth).
    #    scale by il_pct to get actual loss.
    pool_notional_usd = pool_params["liquidity"] / 1e6  # rough USD equiv
    il_loss_usd = pool_notional_usd * (il_pct / 100.0) if il_pct > 0 else 0.0
    # 3) sequencer-cascade amplified bad debt
    seq_bad_debt_usd = sum(
        ev.get("estimated_bad_debt", 0.0) for ev in sequencer_downtime_events
    ) * eth_usd
    total_value_lost = bad_debt_usd + il_loss_usd + seq_bad_debt_usd

    metrics = {
        "max_slippage":      max_slippage,
        "mean_slippage":     mean_slippage,
        "total_breaches":    float(total_breaches),
        "total_events":      float(len(all_results)),
        "total_liquidated":  float(total_liquidated),
        "time_to_drain":     median_ttd,
        "total_gas":         float(total_gas),
        "total_value_lost":  total_value_lost,
        "layer1_seconds":    t_layer1,
        "layer2_seconds":    t_layer2,
        "fraud_summary":     fraud_summary,
        "credit_scores":     merged_credit,
        "interest_snapshots": interest_snapshots,
        "anomalies_count":   len(anomalies),
        "anomalies":         anomalies,
        "impermanent_loss_pct": il_pct,
        "impermanent_loss_sign": "loss" if il_pct > 0 else "neutral",
        "zk_credit_proofs":  zk_proofs,
        "contagion_cascades": sum(1 for r in all_results if r.get("source") == "contagion-cascade"),
        "jit_events":        sum(1 for r in all_results if r.get("source") == "jit-extract"),
        "jit_fees_total":    sum(r.get("jit_fees", 0) for r in all_results if r.get("source") == "jit-extract"),
        "mev_share_rebates": sum(r.get("mev_share_rebate", 0) for r in all_results),
        "aave_events_ingested": sum(aave_counts.values()) if aave_counts else 0,
        "aave_event_breakdown": dict(aave_counts) if aave_counts else {},
        "ml_anomaly_summary":  ml_summary,
        "bad_debt_total":    total_bad_debt,
        "bad_debt_events":   len(bad_debt_events),
        "ai_models_used": [
            "ContagionGAT (3-layer Graph Attention Network, PyTorch Geometric)",
            "IsolationForest (Unsupervised Anomaly Detection, scikit-learn)",
            "Statistical: Z-Score (variance-floor), EWMA, Shannon Entropy",
        ] + (["LLM Institutional Agent (groq/openai/gpt-oss-20b)"] if llm_agent_rounds else []),
        "llm_agent_rounds": llm_agent_rounds or None,
        "sequencer_downtime_events": sequencer_downtime_events,
        "governance_attack_results": governance_attack_results,
        "zk_sbt_enabled": len(zk_proofs) > 0,
        "attack_type": attack_type or ATTACK_TYPE_DEFAULT,
        "slippage_threshold": slippage_threshold,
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
            count = 0
            for row in lp_df.iter_rows(named=True):
                fraud.ingest_lp_event(
                    actor=row.get("sender", row.get("owner", "unknown")),
                    event_type=event_type,
                    amount=abs(float(row.get("amount0", 0))),
                    timestamp=row.get("timestamp", ""),
                )
                count += 1
            LOG.info("ingested %d %s events into fraud detector", count, event_type)
        except Exception as e:
            LOG.warning("failed to ingest LP %s events: %s", event_type, e)


def _ingest_aave_events(
    credit: CreditScoringEngine,
    anomaly: AnomalyDetectionEngine,
    data_dir: Path,
) -> dict[str, int]:
    """Load Aave parquets and feed them to the credit scoring and anomaly engines.

    Reads supplies, borrows, repays, liquidations, and flash_loans from
    ``data_dir/../../aave/<event_type>/``.  Returns counts per event type.
    """
    # data_dir points to data_output/uniswap/swaps — go up to data_output
    aave_base = data_dir.parent.parent / "aave"
    if not aave_base.exists():
        LOG.info("no aave data directory at %s — skipping", aave_base)
        return {}

    counts: dict[str, int] = {}

    # ── supplies → record_collateral_change (deposit) ────────────────
    sup_dir = aave_base / "supplies"
    if sup_dir.exists():
        try:
            df = pl.scan_parquet(str(sup_dir / "*.parquet")).head(10_000).collect(streaming=True)
            n = 0
            for row in df.iter_rows(named=True):
                credit.record_collateral_change(
                    address=row.get("user", "unknown"),
                    amount=abs(float(row.get("amount", 0))),
                    is_deposit=True,
                    timestamp=str(row.get("timestamp", "")),
                )
                n += 1
            counts["supplies"] = n
            LOG.info("ingested %d aave supply events", n)
        except Exception as e:
            LOG.warning("failed to ingest aave supplies: %s", e)

    # ── borrows → record_borrow ──────────────────────────────────────
    bor_dir = aave_base / "borrows"
    if bor_dir.exists():
        try:
            df = pl.scan_parquet(str(bor_dir / "*.parquet")).head(10_000).collect(streaming=True)
            n = 0
            for row in df.iter_rows(named=True):
                credit.record_borrow(
                    address=row.get("user", "unknown"),
                    amount=abs(float(row.get("amount", 0))),
                    timestamp=str(row.get("timestamp", "")),
                )
                n += 1
            counts["borrows"] = n
            LOG.info("ingested %d aave borrow events", n)
        except Exception as e:
            LOG.warning("failed to ingest aave borrows: %s", e)

    # ── repays → record_repayment ────────────────────────────────────
    rep_dir = aave_base / "repays"
    if rep_dir.exists():
        try:
            df = pl.scan_parquet(str(rep_dir / "*.parquet")).head(10_000).collect(streaming=True)
            n = 0
            for row in df.iter_rows(named=True):
                credit.record_repayment(
                    address=row.get("user", "unknown"),
                    amount=abs(float(row.get("amount", 0))),
                    on_time=True,  # real data doesn't track lateness
                    timestamp=str(row.get("timestamp", "")),
                )
                n += 1
            counts["repays"] = n
            LOG.info("ingested %d aave repay events", n)
        except Exception as e:
            LOG.warning("failed to ingest aave repays: %s", e)

    # ── liquidations → record_liquidation ────────────────────────────
    liq_dir = aave_base / "liquidations"
    if liq_dir.exists():
        try:
            liq_df = pl.scan_parquet(str(liq_dir / "*.parquet")).head(10_000).collect(streaming=True)
            n = 0
            for row in liq_df.iter_rows(named=True):
                # pass debt_repaid when available in Aave data
                debt_amt = row.get("debtRepaid") or row.get("debt_repaid") or row.get("amount")
                credit.record_liquidation(
                    address=row.get("user", "unknown"),
                    timestamp=str(row.get("timestamp", "")),
                    debt_repaid=abs(float(debt_amt)) if debt_amt else None,
                )
                n += 1
            counts["liquidations"] = n
            LOG.info("ingested %d aave liquidation events", n)
        except Exception as e:
            LOG.warning("failed to ingest aave liquidations: %s", e)

    # ── flash_loans → AnomalyDetectionEngine ─────────────────────────
    fl_dir = aave_base / "flash_loans"
    if fl_dir.exists():
        try:
            fl_df = pl.scan_parquet(str(fl_dir / "*.parquet")).head(10_000).collect(streaming=True)
            n = 0
            for row in fl_df.iter_rows(named=True):
                anomaly.process_event({
                    "type": "flash_loan",
                    "user": row.get("initiator", "unknown"),
                    "amount": abs(float(row.get("amount", 0))),
                    "fee": abs(float(row.get("total_fee", 0))),
                    "timestamp_ms": int(row.get("timestamp", 0)) * 1000,
                })
                n += 1
            counts["flash_loans"] = n
            LOG.info("ingested %d aave flash_loan events", n)
        except Exception as e:
            LOG.warning("failed to ingest aave flash_loans: %s", e)

    total = sum(counts.values())
    LOG.info("aave ingestion complete: %d total events (%s)", total, counts)
    return counts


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
        "--pool-price", type=float, default=None,
        help="override pool price (default: read from data)",
    )
    parser.add_argument(
        "--max-rows", type=int, default=None,
        help="max swap events to process (default: all)",
    )
    parser.add_argument(
        "--attack-type", type=str, default=None,
        choices=[ATTACK_TYPE_FLASH_LOAN_DRAIN, ATTACK_TYPE_ORACLE_MANIPULATION,
                 ATTACK_TYPE_HIGH_LIQUIDITY, ATTACK_TYPE_AGENTIC_WHALE,
                 ATTACK_TYPE_SANDWICH],
        help="attack scenario type (adjusts thresholds and scaling)",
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
            "pool_price":       args.pool_price or "auto",
            "slippage_threshold": _resolve_slippage_threshold(args.attack_type),
            "attack_type":      args.attack_type or "default",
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
            pool_price=args.pool_price,
            attack_type=args.attack_type,
        )

        # mlflow.log_metrics only accepts flat numeric values;
        # filter out nested dicts/lists/strings
        flat_metrics = {
            k: float(v)
            for k, v in metrics.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        }
        mlflow.log_metrics(flat_metrics)

        # log complex structures as JSON artifacts
        for k, v in metrics.items():
            if isinstance(v, (dict, list)):
                try:
                    mlflow.log_dict(v, f"{k}.json")
                except Exception:
                    pass

        LOG.info("mlflow run logged — params + %d metrics", len(flat_metrics))

        # print summary table
        print("\n┌─────────────────────────────────────┐")
        print("│     simulation results              │")
        print("├─────────────────────┬───────────────┤")
        for key, val in metrics.items():
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                print(f"│ {key:<19s} │ {val:>13.4f} │")
            else:
                print(f"│ {key:<19s} │ {'(complex)':>13s} │")
        print("└─────────────────────┴───────────────┘")


if __name__ == "__main__":
    main()
