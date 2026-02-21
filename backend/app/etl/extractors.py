"""paginated async extractors for uniswap v3 and aave v3 subgraphs."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from .checkpoint import CheckpointStore
from .client import SubgraphClient
from .config import PipelineSettings
from .parsers import PARSER_REGISTRY
from .processor import BatchProcessor
from .queries import (
    AAVE_EVENT_QUERIES,
    AAVE_TOP_RESERVES,
    UNISWAP_EVENT_QUERIES,
    UNISWAP_TOP_POOLS,
)

log = logging.getLogger(__name__)


def _timestamp_floor(lookback_days: int) -> int:
    """unix timestamp for now minus lookback_days."""
    return int(time.time()) - lookback_days * 86_400


async def _fetch_uniswap_pools(
    client: SubgraphClient,
    settings: PipelineSettings,
) -> list[dict[str, Any]]:
    """fetch top pools by TVL desc."""
    n = 1 if settings.dry_run else settings.top_pools
    data = await client.query(
        settings.uniswap_v3_url,
        UNISWAP_TOP_POOLS,
        {"first": n},
    )
    pools = data.get("pools", [])
    log.info("Fetched %d Uniswap V3 pools", len(pools))
    return pools


def _pool_meta(pool: dict[str, Any]) -> dict[str, Any]:
    """flat metadata dict from pool entity."""
    t0 = pool.get("token0", {})
    t1 = pool.get("token1", {})
    return {
        "pool_id": pool["id"],
        "token0_symbol": t0.get("symbol", ""),
        "token1_symbol": t1.get("symbol", ""),
        "token0_decimals": int(t0.get("decimals", 18)),
        "token1_decimals": int(t1.get("decimals", 18)),
        "fee_tier": int(pool.get("feeTier", 0)),
        "tvl_usd": float(pool.get("totalValueLockedUSD", 0)),
    }


async def _paginate_uniswap_event(
    client: SubgraphClient,
    settings: PipelineSettings,
    pool: dict[str, Any],
    event_type: str,
    query_tpl: str,
    response_key: str,
    timestamp_gte: int,
    processor: BatchProcessor,
    checkpoint: CheckpointStore | None = None,
) -> int:
    """paginate one event type for one pool, returns total records."""
    pool_id = pool["id"]

    if checkpoint and checkpoint.is_complete("uniswap", event_type, pool_id):
        prev = checkpoint.get("uniswap", event_type, pool_id)
        log.info(
            "  skip uniswap %s/%s – already complete (%s records)",
            pool_id[:10],
            event_type,
            f"{prev.records:,}",
        )
        return prev.records

    meta = _pool_meta(pool)
    parser_fn = PARSER_REGISTRY[("uniswap", event_type)]

    cursor = ""
    resumed = 0
    if checkpoint:
        prev = checkpoint.get("uniswap", event_type, pool_id)
        if prev.cursor:
            cursor = prev.cursor
            resumed = prev.records
            log.info(
                "  resume uniswap %s/%s from cursor %s (%s prior records)",
                pool_id[:10],
                event_type,
                cursor[:16],
                f"{resumed:,}",
            )

    total = resumed
    page_limit = 2 if settings.dry_run else None

    page_num = 0
    while True:
        variables = {
            "pool": pool_id,
            "cursor": cursor,
            "timestamp_gte": str(timestamp_gte),
            "first": settings.page_size,
        }
        data = await client.query(settings.uniswap_v3_url, query_tpl, variables)
        records = data.get(response_key, [])

        if records:
            parsed = [parser_fn(r, meta) for r in records]
            processor.ingest(parsed, "uniswap", event_type)
            total += len(parsed)
            cursor = records[-1]["id"]

            if checkpoint and page_num % 10 == 0:
                checkpoint.update(
                    "uniswap", event_type, pool_id,
                    cursor=cursor, records=total,
                )

        page_num += 1

        if len(records) < settings.page_size:
            break
        if page_limit is not None and page_num >= page_limit:
            break

    if checkpoint:
        checkpoint.update(
            "uniswap", event_type, pool_id,
            cursor=cursor, records=total, complete=True,
        )

    return total


async def _scrape_uniswap_pool(
    client: SubgraphClient,
    settings: PipelineSettings,
    pool: dict[str, Any],
    timestamp_gte: int,
    processor: BatchProcessor,
    checkpoint: CheckpointStore | None = None,
) -> dict[str, int]:
    """scrape all event types for one pool, returns per-event counts."""
    meta = _pool_meta(pool)
    counts: dict[str, int] = {}

    for event_type, (query_tpl, resp_key) in UNISWAP_EVENT_QUERIES.items():
        n = await _paginate_uniswap_event(
            client, settings, pool, event_type,
            query_tpl, resp_key, timestamp_gte, processor,
            checkpoint=checkpoint,
        )
        counts[event_type] = n
        log.info(
            "  Uniswap pool %s (%s/%s) – %s: %s records",
            pool["id"][:10],
            meta["token0_symbol"],
            meta["token1_symbol"],
            event_type,
            f"{n:,}",
        )

    return counts


async def extract_uniswap(
    client: SubgraphClient,
    settings: PipelineSettings,
    processor: BatchProcessor,
    checkpoint: CheckpointStore | None = None,
) -> dict[str, int]:
    """top-level uniswap v3 extractor, scrapes pools concurrently."""
    pools = await _fetch_uniswap_pools(client, settings)
    timestamp_gte = _timestamp_floor(settings.lookback_days)

    tasks = [
        _scrape_uniswap_pool(
            client, settings, pool, timestamp_gte, processor,
            checkpoint=checkpoint,
        )
        for pool in pools
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    totals: dict[str, int] = {}
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            log.error("Pool %s failed: %s", pools[i]["id"][:10], result)
            continue
        for evt, count in result.items():
            totals[evt] = totals.get(evt, 0) + count

    log.info("Uniswap V3 extraction complete: %s", totals)
    return totals


async def _fetch_aave_reserves(
    client: SubgraphClient,
    settings: PipelineSettings,
) -> list[dict[str, Any]]:
    """fetch top reserves by totalLiquidity desc."""
    n = 1 if settings.dry_run else settings.top_pools
    data = await client.query(
        settings.aave_v3_url,
        AAVE_TOP_RESERVES,
        {"first": n},
    )
    reserves = data.get("reserves", [])
    log.info("Fetched %d Aave V3 reserves", len(reserves))
    return reserves


def _reserve_meta(reserve: dict[str, Any]) -> dict[str, Any]:
    """flat metadata dict from reserve entity."""
    return {
        "reserve_id": reserve["id"],
        "symbol": reserve.get("symbol", ""),
        "decimals": int(reserve.get("decimals", 18)),
        "total_liquidity": float(reserve.get("totalLiquidity", 0)),
    }


async def _paginate_aave_event(
    client: SubgraphClient,
    settings: PipelineSettings,
    reserve: dict[str, Any],
    event_type: str,
    query_tpl: str,
    response_key: str,
    timestamp_gte: int,
    processor: BatchProcessor,
    checkpoint: CheckpointStore | None = None,
) -> int:
    """paginate one event type for one reserve, returns total records."""
    reserve_id = reserve["id"]

    if checkpoint and checkpoint.is_complete("aave", event_type, reserve_id):
        prev = checkpoint.get("aave", event_type, reserve_id)
        log.info(
            "  skip aave %s/%s – already complete (%s records)",
            reserve_id[:10],
            event_type,
            f"{prev.records:,}",
        )
        return prev.records

    meta = _reserve_meta(reserve)
    parser_fn = PARSER_REGISTRY[("aave", event_type)]

    cursor = ""
    resumed = 0
    if checkpoint:
        prev = checkpoint.get("aave", event_type, reserve_id)
        if prev.cursor:
            cursor = prev.cursor
            resumed = prev.records
            log.info(
                "  resume aave %s/%s from cursor %s (%s prior records)",
                reserve_id[:10],
                event_type,
                cursor[:16],
                f"{resumed:,}",
            )

    total = resumed
    page_limit = 2 if settings.dry_run else None

    page_num = 0
    while True:
        variables = {
            "reserve": reserve_id,
            "cursor": cursor,
            "timestamp_gte": timestamp_gte,
            "first": settings.page_size,
        }
        data = await client.query(settings.aave_v3_url, query_tpl, variables)
        records = data.get(response_key, [])

        if records:
            parsed = [parser_fn(r, meta) for r in records]
            processor.ingest(parsed, "aave", event_type)
            total += len(parsed)
            cursor = records[-1]["id"]

            if checkpoint and page_num % 10 == 0:
                checkpoint.update(
                    "aave", event_type, reserve_id,
                    cursor=cursor, records=total,
                )

        page_num += 1

        if len(records) < settings.page_size:
            break
        if page_limit is not None and page_num >= page_limit:
            break

    if checkpoint:
        checkpoint.update(
            "aave", event_type, reserve_id,
            cursor=cursor, records=total, complete=True,
        )

    return total


async def _scrape_aave_reserve(
    client: SubgraphClient,
    settings: PipelineSettings,
    reserve: dict[str, Any],
    timestamp_gte: int,
    processor: BatchProcessor,
    checkpoint: CheckpointStore | None = None,
) -> dict[str, int]:
    """scrape all event types for one reserve, returns per-event counts."""
    meta = _reserve_meta(reserve)
    counts: dict[str, int] = {}

    for event_type, (query_tpl, resp_key) in AAVE_EVENT_QUERIES.items():
        n = await _paginate_aave_event(
            client, settings, reserve, event_type,
            query_tpl, resp_key, timestamp_gte, processor,
            checkpoint=checkpoint,
        )
        counts[event_type] = n
        log.info(
            "  Aave reserve %s (%s) – %s: %s records",
            reserve["id"][:10],
            meta["symbol"],
            event_type,
            f"{n:,}",
        )

    return counts


async def extract_aave(
    client: SubgraphClient,
    settings: PipelineSettings,
    processor: BatchProcessor,
    checkpoint: CheckpointStore | None = None,
) -> dict[str, int]:
    """top-level aave v3 extractor, scrapes reserves concurrently."""
    reserves = await _fetch_aave_reserves(client, settings)
    timestamp_gte = _timestamp_floor(settings.lookback_days)

    tasks = [
        _scrape_aave_reserve(
            client, settings, reserve, timestamp_gte, processor,
            checkpoint=checkpoint,
        )
        for reserve in reserves
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    totals: dict[str, int] = {}
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            log.error("Reserve %s failed: %s", reserves[i]["id"][:10], result)
            continue
        for evt, count in result.items():
            totals[evt] = totals.get(evt, 0) + count

    log.info("Aave V3 extraction complete: %s", totals)
    return totals
