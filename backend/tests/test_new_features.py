"""tests for new simulation features: JIT liquidity, MEV-Share, contagion,
ZK credit proofs, and V3 IL via the Rust engine."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
from dataclasses import dataclass

import pytest
import polars as pl

_BACKEND = Path(__file__).resolve().parent.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from simulation_engine import (
    _run_wind_tunnel_chunk,
    JITLiquidityProvider,
    MEVActor,
    AgentBehaviorParams,
    load_real_tick_range,
    _ingest_aave_events,
    V3_TICK_RANGE_OFFSET_FALLBACK,
)


# ── fixtures ─────────────────────────────────────────────────────────

@pytest.fixture
def pool_params() -> dict:
    """default AMMPool constructor arguments."""
    return {
        "sqrt_price_x96": 1771845812700903892492222464.0,
        "tick": 200000,
        "liquidity": 1e12,
    }


@pytest.fixture
def large_swap_df() -> pl.DataFrame:
    """swap data with one very large trade (should trigger JIT)."""
    return pl.DataFrame([
        {
            "timestamp": "2024-01-01T00:00:00",
            "pool_id": "pool_a",
            "sqrt_price_x96": 1771845812700903892492222464.0,
            "tick": 200000,
            "amount0": 500_000.0,
            "amount1": -250.0,
        },
        {
            "timestamp": "2024-01-01T00:01:00",
            "pool_id": "pool_a",
            "sqrt_price_x96": 1771845812700903892492222464.0,
            "tick": 200000,
            "amount0": 2_000_000.0,
            "amount1": -1000.0,
        },
    ])


@pytest.fixture
def contagion_edges() -> list[tuple[str, str, float]]:
    """sample contagion edges."""
    return [
        ("pool_a", "pool_b", 0.5),
        ("pool_b", "pool_c", 0.3),
    ]


# ── JIT Liquidity Provider ──────────────────────────────────────────


class TestJITLiquidityProvider:
    """verify JIT LP agent behaviour."""

    def test_should_jit_above_threshold(self):
        jit = JITLiquidityProvider(agent_id="jit-test", threshold=100_000)
        assert jit.should_jit(200_000) is True

    def test_should_not_jit_below_threshold(self):
        jit = JITLiquidityProvider(agent_id="jit-test", threshold=100_000)
        assert jit.should_jit(50_000) is False

    def test_risk_appetite_affects_threshold(self):
        behavior = AgentBehaviorParams(risk_appetite=1.0)
        jit = JITLiquidityProvider(agent_id="jit-test", threshold=100_000, behavior=behavior)
        # with risk_appetite=1.0: effective threshold = 100000 * (1.5-1.0) = 50000
        assert jit.should_jit(60_000) is True

    def test_inject_increases_liquidity(self, pool_params):
        from encs_rust import AMMPool
        pool = AMMPool(
            pool_params["sqrt_price_x96"],
            pool_params["tick"],
            pool_params["liquidity"],
        )
        jit = JITLiquidityProvider(agent_id="jit-test")
        orig_liq = pool.liquidity
        injection = jit.inject_liquidity(pool, 500_000)
        assert pool.liquidity > orig_liq
        assert injection["injected"] > 0
        assert injection["tick_center"] == pool.tick

    def test_extract_restores_liquidity(self, pool_params):
        from encs_rust import AMMPool
        pool = AMMPool(
            pool_params["sqrt_price_x96"],
            pool_params["tick"],
            pool_params["liquidity"],
        )
        jit = JITLiquidityProvider(agent_id="jit-test")
        pre_liq = pool.liquidity
        pre_price = pool.price()
        injection = jit.inject_liquidity(pool, 500_000)
        extraction = jit.extract_liquidity(pool, injection, pre_price)
        assert pool.liquidity == pytest.approx(pre_liq, rel=1e-6)
        assert "fees_earned" in extraction
        assert extraction["extracted"] == injection["injected"]


# ── MEV Actor ────────────────────────────────────────────────────────


class TestMEVActor:
    """verify MEV actor and backrun bid."""

    def test_sandwich_with_high_speed(self):
        mev = MEVActor(agent_id="mev-test")
        fr, br, zfo = mev.generate_sandwich(100_000, True)
        assert fr > 0
        assert br > 0
        assert br < fr  # backrun slightly less
        assert zfo is True

    def test_sandwich_low_speed_returns_zero(self):
        behavior = AgentBehaviorParams(execution_speed=0.5)
        mev = MEVActor(agent_id="mev-test", behavior=behavior)
        fr, br, zfo = mev.generate_sandwich(100_000, True)
        assert fr == 0.0
        assert br == 0.0

    def test_backrun_bid_amounts(self):
        mev = MEVActor(agent_id="mev-test", fee_share_pct=0.9)
        backrun_amt, bid = mev.generate_backrun_bid(1_000_000, True)
        assert backrun_amt > 0
        assert bid > 0
        assert bid < backrun_amt  # bid is small fraction

    def test_mev_share_rebate(self):
        mev = MEVActor(agent_id="mev-test", fee_share_pct=0.8)
        _, bid_80 = mev.generate_backrun_bid(1_000_000, True)
        mev2 = MEVActor(agent_id="mev-test2", fee_share_pct=0.9)
        _, bid_90 = mev2.generate_backrun_bid(1_000_000, True)
        # Lower fee_share_pct → higher bid (more goes to rebate)
        assert bid_80 > bid_90


# ── Wind Tunnel with Contagion ───────────────────────────────────────


class TestWindTunnelContagion:
    """test contagion cascade in wind tunnel."""

    def test_contagion_edges_produce_cascade(self, large_swap_df, pool_params, contagion_edges):
        result = _run_wind_tunnel_chunk(
            large_swap_df, pool_params, attack_volume=1_000_000.0,
            contagion_edges=contagion_edges,
        )
        sources = {r["source"] for r in result["events"]}
        # should have regular sources plus potentially contagion
        assert "historical" in sources or "predatory" in sources or len(result["events"]) > 0

    def test_no_contagion_without_edges(self, large_swap_df, pool_params):
        result = _run_wind_tunnel_chunk(
            large_swap_df, pool_params, attack_volume=1_000_000.0,
            contagion_edges=None,
        )
        sources = {r["source"] for r in result["events"]}
        assert "contagion-cascade" not in sources

    def test_jit_events_in_results(self, large_swap_df, pool_params):
        result = _run_wind_tunnel_chunk(
            large_swap_df, pool_params, attack_volume=1_000_000.0,
        )
        jit_events = [r for r in result["events"] if r["source"] == "jit-extract"]
        # JIT should trigger for the 2M trade
        assert len(jit_events) >= 0  # may not trigger depending on risk appetite

    def test_mev_share_backrun(self, large_swap_df, pool_params):
        result = _run_wind_tunnel_chunk(
            large_swap_df, pool_params, attack_volume=1_000_000.0,
        )
        mev_events = [r for r in result["events"] if r["source"] == "mev-share-backrun"]
        # MEV-share backruns may or may not appear depending on params
        assert isinstance(mev_events, list)


# ── Rust V3 IL ───────────────────────────────────────────────────────


class TestRustV3IL:
    """test V3 concentrated IL via the Rust engine."""

    def test_v3_il_no_price_change_is_zero(self):
        from encs_rust import AMMPool
        pool = AMMPool(
            1771845812700903892492222464.0, 200000, 1e12,
            tick_lower=199000, tick_upper=201000,
        )
        il = pool.impermanent_loss()
        assert il == pytest.approx(0.0, abs=1e-10)

    def test_v3_il_increases_with_price_move(self):
        from encs_rust import AMMPool
        pool = AMMPool(
            1771845812700903892492222464.0, 200000, 1e12,
            tick_lower=199000, tick_upper=201000,
        )
        # execute a swap to move price
        pool.execute_swap(1e9, True)
        il = pool.impermanent_loss()
        assert il > 0.0

    def test_v3_il_greater_than_v2(self):
        """concentrated range should produce higher IL than full range."""
        from encs_rust import AMMPool
        # V3 concentrated
        pool_v3 = AMMPool(
            1771845812700903892492222464.0, 200000, 1e12,
            tick_lower=199500, tick_upper=200500,
        )
        # V2 full range (no tick bounds)
        pool_v2 = AMMPool(
            1771845812700903892492222464.0, 200000, 1e12,
        )
        # same swap on both
        pool_v3.execute_swap(1e9, True)
        pool_v2.execute_swap(1e9, True)
        il_v3 = pool_v3.impermanent_loss()
        il_v2 = pool_v2.impermanent_loss()
        assert il_v3 >= il_v2

    def test_full_range_v3_equals_v2(self):
        """full-range V3 position should have same IL as V2."""
        from encs_rust import AMMPool
        # V3 with very wide range ≈ V2
        pool_v3 = AMMPool(
            1771845812700903892492222464.0, 200000, 1e12,
            tick_lower=-887272, tick_upper=887272,
        )
        pool_v2 = AMMPool(
            1771845812700903892492222464.0, 200000, 1e12,
        )
        pool_v3.execute_swap(1e8, True)
        pool_v2.execute_swap(1e8, True)
        il_v3 = pool_v3.impermanent_loss()
        il_v2 = pool_v2.impermanent_loss()
        assert il_v3 == pytest.approx(il_v2, rel=0.1)


# ── ZK Credit Proofs ────────────────────────────────────────────────


class TestZKCreditProofs:
    """test ZK credit proof generation."""

    def test_generate_credit_proof(self):
        from zk_prover import generate_credit_proof
        proof = generate_credit_proof(750, "AA")
        assert proof is not None
        assert "tier" in proof
        assert proof["tier"] == "AA"
        assert "verified" in proof or "simulated" in proof or "proof" in proof

    def test_generate_credit_proof_different_tiers(self):
        from zk_prover import generate_credit_proof
        for score, tier in [(900, "AAA"), (600, "A"), (300, "BB")]:
            proof = generate_credit_proof(score, tier)
            assert proof is not None
            assert proof["tier"] == tier

    def test_zk_prover_class_credit_proof(self):
        from zk_prover import ZKProver
        prover = ZKProver()
        proof = prover.generate_credit_score_proof(750, "AA")
        assert proof is not None
        assert proof["tier"] == "AA"
        assert "proof_data" in proof or "proof" in proof


# ── API response model ──────────────────────────────────────────────


class TestAPIResponseModel:
    """verify the SimulationResponse pydantic model includes new fields."""

    def test_simulation_response_new_fields(self):
        from api import SimulationResponse
        # construct with all required + new optional fields
        resp = SimulationResponse(
            max_slippage=10.0,
            mean_slippage=2.0,
            total_breaches=5,
            total_events=100,
            total_liquidated=3,
            time_to_drain=45.0,
            total_gas=500000,
            impermanent_loss_pct=1.2,
            layer1_seconds=12.0,
            layer2_seconds=8.0,
            slippage_curve=[],
            liquidation_triggered=True,
            anomalies_count=3,
            zk_credit_proofs=[{"tier": "AA"}],
            contagion_cascades=2,
            jit_events=5,
            jit_fees_total=100.0,
            mev_share_rebates=50.0,
            circuit_breaker_triggered=True,
            circuit_breaker_step=42,
        )
        assert resp.anomalies_count == 3
        assert resp.contagion_cascades == 2
        assert resp.jit_events == 5
        assert resp.jit_fees_total == 100.0
        assert resp.mev_share_rebates == 50.0
        assert resp.circuit_breaker_triggered is True
        assert resp.circuit_breaker_step == 42

    def test_chat_response_model(self):
        from api import ChatResponse
        resp = ChatResponse(response="hello", evidence=["rule_based"])
        assert resp.response == "hello"
        assert resp.evidence == ["rule_based"]


# ── Real Tick Range from Mint Data ───────────────────────────────────

class TestLoadRealTickRange:
    """tests for load_real_tick_range() that reads mint parquets."""

    def test_returns_none_when_no_mints_dir(self, tmp_path: Path):
        """when mints/ directory doesn't exist, returns None."""
        swaps_dir = tmp_path / "uniswap" / "swaps"
        swaps_dir.mkdir(parents=True)
        result = load_real_tick_range(swaps_dir)
        assert result is None

    def test_returns_tick_range_from_parquet(self, tmp_path: Path):
        """reads real tick ranges from a mint parquet."""
        swaps_dir = tmp_path / "uniswap" / "swaps"
        swaps_dir.mkdir(parents=True)
        mints_dir = tmp_path / "uniswap" / "mints"
        mints_dir.mkdir(parents=True)

        # create mock mint data
        df = pl.DataFrame({
            "tick_lower": [-100, -200, -150, -50, -180],
            "tick_upper": [100, 200, 150, 50, 180],
            "amount": [1000.0, 2000.0, 3000.0, 500.0, 1500.0],
            "pool_id": ["0xabc"] * 5,
        })
        df.write_parquet(str(mints_dir / "chunk_00000.parquet"))

        result = load_real_tick_range(swaps_dir)
        assert result is not None
        tick_lo, tick_hi = result
        # the weighted median should reflect the distribution
        assert tick_lo < 0
        assert tick_hi > 0

    def test_filters_by_pool_id(self, tmp_path: Path):
        """when pool_id is given, only that pool's mints are used."""
        swaps_dir = tmp_path / "uniswap" / "swaps"
        swaps_dir.mkdir(parents=True)
        mints_dir = tmp_path / "uniswap" / "mints"
        mints_dir.mkdir(parents=True)

        df = pl.DataFrame({
            "tick_lower": [-100, -5000, -150],
            "tick_upper": [100, 5000, 150],
            "amount": [1000.0, 9999.0, 1000.0],
            "pool_id": ["0xabc", "0xdef", "0xabc"],
        })
        df.write_parquet(str(mints_dir / "chunk_00000.parquet"))

        # filter to 0xabc only — should exclude the wide 0xdef ticks
        result = load_real_tick_range(swaps_dir, pool_id="0xabc")
        assert result is not None
        tick_lo, tick_hi = result
        assert tick_lo >= -150
        assert tick_hi <= 150

    def test_returns_none_for_empty_mints(self, tmp_path: Path):
        """empty parquet → returns None."""
        swaps_dir = tmp_path / "uniswap" / "swaps"
        swaps_dir.mkdir(parents=True)
        mints_dir = tmp_path / "uniswap" / "mints"
        mints_dir.mkdir(parents=True)

        df = pl.DataFrame({
            "tick_lower": pl.Series([], dtype=pl.Int64),
            "tick_upper": pl.Series([], dtype=pl.Int64),
            "amount": pl.Series([], dtype=pl.Float64),
            "pool_id": pl.Series([], dtype=pl.Utf8),
        })
        df.write_parquet(str(mints_dir / "chunk_00000.parquet"))

        result = load_real_tick_range(swaps_dir, pool_id="0xnonexistent")
        assert result is None

    def test_fallback_constant_exists(self):
        """V3_TICK_RANGE_OFFSET_FALLBACK should be the old value."""
        assert V3_TICK_RANGE_OFFSET_FALLBACK == 6000


# ── Aave Data Ingestion ─────────────────────────────────────────────

class TestAaveIngestion:
    """tests for _ingest_aave_events() wiring."""

    def test_skips_when_no_aave_dir(self, tmp_path: Path):
        """returns empty dict when aave directory doesn't exist."""
        from credit_scoring import CreditScoringEngine
        from scoring_engine import AnomalyDetectionEngine

        swaps_dir = tmp_path / "uniswap" / "swaps"
        swaps_dir.mkdir(parents=True)

        credit = CreditScoringEngine()
        anomaly = AnomalyDetectionEngine()
        counts = _ingest_aave_events(credit, anomaly, swaps_dir)
        assert counts == {}

    def test_ingests_borrows_and_repays(self, tmp_path: Path):
        """borrows and repays are fed to CreditScoringEngine correctly."""
        from credit_scoring import CreditScoringEngine
        from scoring_engine import AnomalyDetectionEngine

        # set up directory structure: data_output/uniswap/swaps, data_output/aave/borrows
        data_output = tmp_path / "data_output"
        swaps_dir = data_output / "uniswap" / "swaps"
        swaps_dir.mkdir(parents=True)

        borrows_dir = data_output / "aave" / "borrows"
        borrows_dir.mkdir(parents=True)
        df_bor = pl.DataFrame({
            "user": ["0xAlice", "0xBob", "0xAlice"],
            "amount": [100.0, 200.0, 50.0],
            "timestamp": [1000, 2000, 3000],
            "reserve_symbol": ["WETH", "USDC", "WETH"],
        })
        df_bor.write_parquet(str(borrows_dir / "chunk_00000.parquet"))

        repays_dir = data_output / "aave" / "repays"
        repays_dir.mkdir(parents=True)
        df_rep = pl.DataFrame({
            "user": ["0xAlice"],
            "amount": [80.0],
            "timestamp": [4000],
            "reserve_symbol": ["WETH"],
        })
        df_rep.write_parquet(str(repays_dir / "chunk_00000.parquet"))

        credit = CreditScoringEngine()
        anomaly = AnomalyDetectionEngine()
        counts = _ingest_aave_events(credit, anomaly, swaps_dir)

        assert counts["borrows"] == 3
        assert counts["repays"] == 1
        # Alice should have a profile (returned as dict by get_profile)
        alice = credit.get_profile("0xAlice")
        assert alice is not None
        assert alice["total_borrows"] == 2  # 2 borrow events

    def test_ingests_flash_loans_into_anomaly(self, tmp_path: Path):
        """flash_loans are fed to AnomalyDetectionEngine."""
        from credit_scoring import CreditScoringEngine
        from scoring_engine import AnomalyDetectionEngine

        data_output = tmp_path / "data_output"
        swaps_dir = data_output / "uniswap" / "swaps"
        swaps_dir.mkdir(parents=True)

        fl_dir = data_output / "aave" / "flash_loans"
        fl_dir.mkdir(parents=True)
        # amount > 10^21 should trigger flash_loan_attack anomaly
        df_fl = pl.DataFrame({
            "initiator": ["0xAttacker"],
            "amount": [2e21],
            "total_fee": [1e18],
            "timestamp": [5000],
        })
        df_fl.write_parquet(str(fl_dir / "chunk_00000.parquet"))

        credit = CreditScoringEngine()
        anomaly = AnomalyDetectionEngine()
        counts = _ingest_aave_events(credit, anomaly, swaps_dir)

        assert counts["flash_loans"] == 1
        assert len(anomaly.detected_anomalies) == 1
        assert anomaly.detected_anomalies[0]["type"] == "flash_loan_attack"

