"""shared fixtures for backend tests."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import polars as pl

# ensure backend package is importable
_BACKEND = Path(__file__).resolve().parent.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))


# ── swap data fixture ────────────────────────────────────────────────

@pytest.fixture
def sample_swap_rows() -> list[dict]:
    """minimal swap rows matching the parquet schema expected by simulation_engine."""
    return [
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
            "amount0": -100_000.0,
            "amount1": 50.0,
        },
        {
            "timestamp": "2024-01-01T00:02:00",
            "pool_id": "pool_a",
            "sqrt_price_x96": 1771845812700903892492222464.0,
            "tick": 200000,
            "amount0": 2_000_000.0,
            "amount1": -1000.0,
        },
    ]


@pytest.fixture
def sample_swap_df(sample_swap_rows) -> pl.DataFrame:
    """polars DataFrame of swap events."""
    return pl.DataFrame(sample_swap_rows)


@pytest.fixture
def pool_params() -> dict:
    """default AMMPool constructor arguments."""
    return {
        "sqrt_price_x96": 1771845812700903892492222464.0,
        "tick": 200000,
        "liquidity": 1e12,
    }


# ── web3 mock fixtures ──────────────────────────────────────────────

@pytest.fixture
def mock_web3_stack():
    """patches web3_client.deploy_full_stack to return mock objects."""
    mock_w3 = MagicMock()
    mock_w3.to_wei.return_value = 10 * 10**18
    mock_w3.eth.account.from_key.return_value = MagicMock(
        address="0x" + "ab" * 20,
    )

    mock_pool = MagicMock()
    mock_pool.functions.healthFactor.return_value.call.return_value = 5 * 10**17

    mock_registry = MagicMock()

    mock_credit = MagicMock()

    stack = {
        "w3": mock_w3,
        "pool": mock_pool,
        "registry": mock_registry,
        "credit_scoring": mock_credit,
        "exploit": MagicMock(),
        "admin_key": "0x" + "00" * 32,
        "addresses": {
            "registry": "0x" + "11" * 20,
            "pool": "0x" + "22" * 20,
            "exploit": "0x" + "33" * 20,
        },
    }

    with patch("web3_client.deploy_full_stack", return_value=stack):
        yield stack
