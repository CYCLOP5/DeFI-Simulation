"""subgraph json to flat dict parsers."""

from __future__ import annotations

from typing import Any


def _safe_float(value: Any) -> float:
    """cast to float, default 0.0."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _safe_int(value: Any) -> int:
    """cast to int, default 0."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _nested_id(obj: Any) -> str:
    """extract id from nested obj."""
    if isinstance(obj, dict):
        return str(obj.get("id", ""))
    return str(obj) if obj else ""


def _nested_symbol(obj: Any) -> str:
    """extract symbol from nested obj."""
    if isinstance(obj, dict):
        return str(obj.get("symbol", ""))
    return ""


def parse_uniswap_swap(
    record: dict[str, Any],
    pool_meta: dict[str, Any],
) -> dict[str, Any]:
    """flatten uniswap v3 Swap event."""
    return {
        "id": record["id"],
        "timestamp": _safe_int(record.get("timestamp")),
        "pool_id": _nested_id(record.get("pool")),
        "token0_symbol": pool_meta.get("token0_symbol", ""),
        "token1_symbol": pool_meta.get("token1_symbol", ""),
        "token0_decimals": pool_meta.get("token0_decimals", 18),
        "token1_decimals": pool_meta.get("token1_decimals", 18),
        "sender": record.get("sender", ""),
        "recipient": record.get("recipient", ""),
        "amount0": _safe_float(record.get("amount0")),
        "amount1": _safe_float(record.get("amount1")),
        "sqrt_price_x96": _safe_float(record.get("sqrtPriceX96")),
        "tick": _safe_int(record.get("tick")),
        "liquidity": _safe_float(record.get("liquidity")),
        "log_index": _safe_int(record.get("logIndex")),
    }


def parse_uniswap_mint(
    record: dict[str, Any],
    pool_meta: dict[str, Any],
) -> dict[str, Any]:
    """flatten uniswap v3 Mint event."""
    return {
        "id": record["id"],
        "timestamp": _safe_int(record.get("timestamp")),
        "pool_id": _nested_id(record.get("pool")),
        "token0_symbol": pool_meta.get("token0_symbol", ""),
        "token1_symbol": pool_meta.get("token1_symbol", ""),
        "owner": record.get("owner", ""),
        "sender": record.get("sender", ""),
        "tick_lower": _safe_int(record.get("tickLower")),
        "tick_upper": _safe_int(record.get("tickUpper")),
        "amount": _safe_float(record.get("amount")),
        "amount0": _safe_float(record.get("amount0")),
        "amount1": _safe_float(record.get("amount1")),
        "log_index": _safe_int(record.get("logIndex")),
    }


def parse_uniswap_burn(
    record: dict[str, Any],
    pool_meta: dict[str, Any],
) -> dict[str, Any]:
    """flatten uniswap v3 Burn event."""
    return {
        "id": record["id"],
        "timestamp": _safe_int(record.get("timestamp")),
        "pool_id": _nested_id(record.get("pool")),
        "token0_symbol": pool_meta.get("token0_symbol", ""),
        "token1_symbol": pool_meta.get("token1_symbol", ""),
        "owner": record.get("owner", ""),
        "tick_lower": _safe_int(record.get("tickLower")),
        "tick_upper": _safe_int(record.get("tickUpper")),
        "amount": _safe_float(record.get("amount")),
        "amount0": _safe_float(record.get("amount0")),
        "amount1": _safe_float(record.get("amount1")),
        "log_index": _safe_int(record.get("logIndex")),
    }


def parse_uniswap_flash(
    record: dict[str, Any],
    pool_meta: dict[str, Any],
) -> dict[str, Any]:
    """flatten uniswap v3 Flash event."""
    return {
        "id": record["id"],
        "timestamp": _safe_int(record.get("timestamp")),
        "pool_id": _nested_id(record.get("pool")),
        "token0_symbol": pool_meta.get("token0_symbol", ""),
        "token1_symbol": pool_meta.get("token1_symbol", ""),
        "sender": record.get("sender", ""),
        "recipient": record.get("recipient", ""),
        "amount0": _safe_float(record.get("amount0")),
        "amount1": _safe_float(record.get("amount1")),
        "amount_usd": _safe_float(record.get("amountUSD")),
        "log_index": _safe_int(record.get("logIndex")),
    }


def parse_aave_supply(
    record: dict[str, Any],
    reserve_meta: dict[str, Any],
) -> dict[str, Any]:
    """flatten aave v3 Supply event."""
    return {
        "id": record["id"],
        "timestamp": _safe_int(record.get("timestamp")),
        "reserve_id": _nested_id(record.get("reserve")),
        "reserve_symbol": _nested_symbol(record.get("reserve"))
            or reserve_meta.get("symbol", ""),
        "reserve_decimals": reserve_meta.get("decimals", 18),
        "user": _nested_id(record.get("user")),
        "caller": _nested_id(record.get("caller")),
        "amount": _safe_float(record.get("amount")),
    }


def parse_aave_borrow(
    record: dict[str, Any],
    reserve_meta: dict[str, Any],
) -> dict[str, Any]:
    """flatten aave v3 Borrow event."""
    return {
        "id": record["id"],
        "timestamp": _safe_int(record.get("timestamp")),
        "reserve_id": _nested_id(record.get("reserve")),
        "reserve_symbol": _nested_symbol(record.get("reserve"))
            or reserve_meta.get("symbol", ""),
        "reserve_decimals": reserve_meta.get("decimals", 18),
        "user": _nested_id(record.get("user")),
        "caller": _nested_id(record.get("caller")),
        "amount": _safe_float(record.get("amount")),
        "borrow_rate": _safe_float(record.get("borrowRate")),
        "borrow_rate_mode": record.get("borrowRateMode", ""),
    }


def parse_aave_repay(
    record: dict[str, Any],
    reserve_meta: dict[str, Any],
) -> dict[str, Any]:
    """flatten aave v3 Repay event."""
    return {
        "id": record["id"],
        "timestamp": _safe_int(record.get("timestamp")),
        "reserve_id": _nested_id(record.get("reserve")),
        "reserve_symbol": _nested_symbol(record.get("reserve"))
            or reserve_meta.get("symbol", ""),
        "reserve_decimals": reserve_meta.get("decimals", 18),
        "user": _nested_id(record.get("user")),
        "repayer": _nested_id(record.get("repayer")),
        "amount": _safe_float(record.get("amount")),
        "use_a_tokens": bool(record.get("useATokens", False)),
    }


def parse_aave_flash_loan(
    record: dict[str, Any],
    reserve_meta: dict[str, Any],
) -> dict[str, Any]:
    """flatten aave v3 FlashLoan event."""
    return {
        "id": record["id"],
        "timestamp": _safe_int(record.get("timestamp")),
        "reserve_id": _nested_id(record.get("reserve")),
        "reserve_symbol": _nested_symbol(record.get("reserve"))
            or reserve_meta.get("symbol", ""),
        "reserve_decimals": reserve_meta.get("decimals", 18),
        "initiator": _nested_id(record.get("initiator")),
        "target": _nested_id(record.get("target")),
        "amount": _safe_float(record.get("amount")),
        "total_fee": _safe_float(record.get("totalFee")),
    }


def parse_aave_liquidation(
    record: dict[str, Any],
    reserve_meta: dict[str, Any],
) -> dict[str, Any]:
    """flatten aave v3 LiquidationCall event."""
    return {
        "id": record["id"],
        "timestamp": _safe_int(record.get("timestamp")),
        "collateral_reserve_id": _nested_id(record.get("collateralReserve")),
        "collateral_reserve_symbol": _nested_symbol(
            record.get("collateralReserve")
        ) or reserve_meta.get("symbol", ""),
        "principal_reserve_id": _nested_id(record.get("principalReserve")),
        "principal_reserve_symbol": _nested_symbol(
            record.get("principalReserve")
        ),
        "user": _nested_id(record.get("user")),
        "liquidator": _nested_id(record.get("liquidator")),
        "collateral_amount": _safe_float(record.get("collateralAmount")),
        "principal_amount": _safe_float(record.get("principalAmount")),
    }


PARSER_REGISTRY: dict[tuple[str, str], Any] = {
    ("uniswap", "swaps"):         parse_uniswap_swap,
    ("uniswap", "mints"):         parse_uniswap_mint,
    ("uniswap", "burns"):         parse_uniswap_burn,
    ("uniswap", "flashes"):       parse_uniswap_flash,
    ("aave", "supplies"):         parse_aave_supply,
    ("aave", "borrows"):          parse_aave_borrow,
    ("aave", "repays"):           parse_aave_repay,
    ("aave", "flash_loans"):      parse_aave_flash_loan,
    ("aave", "liquidations"):     parse_aave_liquidation,
}
