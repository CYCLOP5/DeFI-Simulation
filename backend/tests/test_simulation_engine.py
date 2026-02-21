"""unit tests for simulation_engine module."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

_BACKEND = Path(__file__).resolve().parent.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from simulation_engine import (
    _run_wind_tunnel_chunk,
    _median,
    RetailAgent,
    PredatoryLiquidator,
    run_crash_test,
    SLIPPAGE_THRESHOLD,
)


# ── _median tests ────────────────────────────────────────────────────


class TestMedian:
    """edge-case coverage for the helper function."""

    def test_empty(self):
        assert _median([]) == 0.0

    def test_single_value(self):
        assert _median([7.0]) == 7.0

    def test_odd_count(self):
        assert _median([1.0, 3.0, 5.0]) == 3.0

    def test_even_count(self):
        assert _median([1.0, 3.0, 5.0, 7.0]) == 4.0

    def test_unsorted_input(self):
        assert _median([5.0, 1.0, 3.0]) == 3.0

    def test_identical_values(self):
        assert _median([2.0, 2.0, 2.0, 2.0]) == 2.0


# ── agent archetype tests ───────────────────────────────────────────


class TestRetailAgent:
    """verify retail agent produces valid orders."""

    def test_order_bounds(self):
        import random
        rng = random.Random(42)
        agent = RetailAgent(agent_id="test-retail", max_trade_size=1000.0)
        for _ in range(100):
            amount, zfo = agent.generate_order(rng)
            assert 1.0 <= amount <= 1000.0
            assert isinstance(zfo, bool)


class TestPredatoryLiquidator:
    """verify predatory agent behaviour."""

    def test_attack_always_zero_for_one(self):
        pred = PredatoryLiquidator(agent_id="test-pred", attack_volume=5e5)
        amount, zfo = pred.generate_attack()
        assert amount == 750000.0
        assert zfo is True

    def test_should_liquidate_threshold(self):
        pred = PredatoryLiquidator(agent_id="test-pred")
        assert pred.should_liquidate(SLIPPAGE_THRESHOLD) is True
        assert pred.should_liquidate(SLIPPAGE_THRESHOLD - 0.01) is False
        assert pred.should_liquidate(0.0) is False


# ── wind tunnel chunk tests ──────────────────────────────────────────


class TestWindTunnelChunk:
    """test the core multiprocessing worker function."""

    def test_returns_dict_with_events(self, sample_swap_df, pool_params):
        result = _run_wind_tunnel_chunk(
            sample_swap_df, pool_params, attack_volume=1_000_000.0,
        )
        assert isinstance(result, dict)
        assert "events" in result
        assert "final_pool_price" in result
        assert "final_sqrt_price_x96" in result
        assert len(result["events"]) > 0

    def test_breach_field_present(self, sample_swap_df, pool_params):
        result = _run_wind_tunnel_chunk(
            sample_swap_df, pool_params, attack_volume=1_000_000.0,
        )
        for r in result["events"]:
            assert "breach" in r
            assert "slippage_pct" in r
            assert "source" in r

    def test_sources_are_labeled(self, sample_swap_df, pool_params):
        result = _run_wind_tunnel_chunk(
            sample_swap_df, pool_params, attack_volume=1_000_000.0,
        )
        sources = {r["source"] for r in result["events"]}
        assert "historical" in sources  # at least some historical events

    def test_skips_zero_amount(self, pool_params):
        import polars as pl
        df = pl.DataFrame([
            {
                "timestamp": "2024-01-01T00:00:00",
                "pool_id": "pool_a",
                "sqrt_price_x96": 1771845812700903892492222464.0,
                "tick": 200000,
                "amount0": 0.0,
                "amount1": 0.0,
            },
        ])
        result = _run_wind_tunnel_chunk(df, pool_params, attack_volume=1e6)
        # zero amount is skipped, so no historical results
        historical = [r for r in result["events"] if r["source"] == "historical"]
        assert len(historical) == 0


# ── run_crash_test tests (mocked web3) ───────────────────────────────


class TestRunCrashTest:
    """test layer 2 crash test logic with mocked web3 calls."""

    def test_no_breaches(self):
        results = run_crash_test([], oracle_latency=0.0)
        assert isinstance(results, dict)
        assert results["on_chain_results"] == []
        assert results["credit_summaries"] == []
        assert results["oracle_updates"] == []
        assert results["interest_snapshots"] == []

    def test_with_breaches_mocked(self, mock_web3_stack):
        mock_w3 = mock_web3_stack["w3"]
        mock_pool = mock_web3_stack["pool"]

        # mock liquidation receipt
        mock_receipt = {
            "transactionHash": b"\x00" * 32,
            "gasUsed": 21000,
        }

        # patch web3_client functions used inside run_crash_test
        with (
            patch("web3_client.spawn_anvil", return_value=MagicMock()),
            patch("web3_client.deploy_full_stack_on_port", return_value=mock_web3_stack),
            patch("web3_client.kill_anvil"),
            patch("web3_client.deposit"),
            patch("web3_client.post_collateral"),
            patch("web3_client.borrow"),
            patch("web3_client.assign_kyc_role"),
            patch("web3_client.update_oracle_price"),
            patch("web3_client.liquidate", return_value=mock_receipt),
            patch("web3_client.get_health_factor", return_value=5 * 10**17),
            patch("web3_client.advance_blocks"),
            patch("web3_client.record_credit_event"),
            patch("web3_client.get_utilization_rate", return_value=50),
            patch("web3_client.get_interest_rate", return_value=5),
            patch("web3_client.ANVIL_ACCOUNTS", ["0x" + "00" * 32] * 5),
        ):
            breaches = [
                {"slippage_pct": 20.0, "timestamp": "2024-01-01"},
                {"slippage_pct": 25.0, "timestamp": "2024-01-02"},
            ]
            results = run_crash_test(breaches, oracle_latency=0.0)

            assert isinstance(results, dict)
            on_chain = results["on_chain_results"]
            assert len(on_chain) == 2
            for r in on_chain:
                assert "liquidated" in r
                assert "time_to_drain" in r
                assert "gas_used" in r
            # verify credit and interest data collected
            assert len(results["oracle_updates"]) == 2
            assert isinstance(results["credit_summaries"], list)
            assert isinstance(results["interest_snapshots"], list)
