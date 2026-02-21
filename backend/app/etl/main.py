#!/usr/bin/env python3
"""defi subgraph etl pipeline cli entry point."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time
from pathlib import Path

from .client import SubgraphClient
from .config import PipelineSettings
from .checkpoint import CheckpointStore
from .exporter import ParquetExporter
from .extractors import extract_aave, extract_uniswap
from .processor import BatchProcessor


def _configure_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s"
    logging.basicConfig(level=level, format=fmt, stream=sys.stderr)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="defi-etl",
        description="DeFi Subgraph ETL – ingest Uniswap V3 & Aave V3 events",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Scrape only 1 pool and 2 pages per event (connectivity test).",
    )
    p.add_argument(
        "-v", "--verbose",
        action="store_true",
        default=False,
        help="Enable DEBUG-level logging.",
    )
    p.add_argument(
        "--uniswap-only",
        action="store_true",
        default=False,
        help="Skip Aave V3 extraction.",
    )
    p.add_argument(
        "--aave-only",
        action="store_true",
        default=False,
        help="Skip Uniswap V3 extraction.",
    )
    p.add_argument(
        "--no-resume",
        action="store_true",
        default=False,
        help="Ignore existing checkpoint and start fresh (existing parquet kept).",
    )
    return p.parse_args()


async def run_pipeline(settings: PipelineSettings, args: argparse.Namespace) -> dict:
    """execute full etl pipeline, return manifest summary."""
    log = logging.getLogger("defi_etl.pipeline")

    exporter = ParquetExporter(settings=settings)
    processor = BatchProcessor(settings=settings, exporter=exporter)

    checkpoint: CheckpointStore | None = None
    if not args.no_resume:
        checkpoint = CheckpointStore(path=settings.output_dir / "checkpoint.json")
        checkpoint.load()
        existing = exporter.scan_existing_chunks()
        if existing:
            log.info("resume mode: %d existing chunks detected", existing)

    t0 = time.perf_counter()

    async with SubgraphClient(settings) as client:
        tasks: dict[str, asyncio.Task] = {}

        if not args.aave_only:
            tasks["uniswap"] = asyncio.create_task(
                extract_uniswap(client, settings, processor, checkpoint=checkpoint),
                name="extract_uniswap",
            )
        if not args.uniswap_only:
            tasks["aave"] = asyncio.create_task(
                extract_aave(client, settings, processor, checkpoint=checkpoint),
                name="extract_aave",
            )

        results: dict[str, dict[str, int]] = {}
        for protocol, task in tasks.items():
            try:
                results[protocol] = await task
            except Exception:
                log.exception("Extraction failed for %s", protocol)
                results[protocol] = {}

    processor.flush_remaining()

    elapsed = time.perf_counter() - t0
    summary = exporter.summary()
    summary["elapsed_seconds"] = round(elapsed, 2)
    summary["event_counts"] = results

    return summary


def main() -> None:
    """parse args, load config, run pipeline, print summary."""
    args = _parse_args()
    _configure_logging(verbose=args.verbose)
    log = logging.getLogger("defi_etl")

    overrides: dict = {}
    if args.dry_run:
        overrides["dry_run"] = True

    try:
        settings = PipelineSettings(**overrides)  # type: ignore[arg-type]
    except Exception as exc:
        log.error("Configuration error: %s", exc)
        log.error(
            "Ensure THEGRAPH_API_KEY is set in backend/.env or as an env var."
        )
        sys.exit(1)

    log.info("=" * 72)
    log.info("DeFi Subgraph ETL Pipeline")
    log.info("=" * 72)
    log.info("Mode        : %s", "DRY RUN" if settings.dry_run else "FULL")
    log.info("Resume      : %s", "OFF" if args.no_resume else "ON")
    log.info("Concurrency : %d", settings.max_concurrency)
    log.info("Lookback    : %d days", settings.lookback_days)
    log.info("Chunk rows  : %s", f"{settings.chunk_rows:,}")
    log.info("Output dir  : %s", settings.output_dir)
    log.info("=" * 72)

    summary = asyncio.run(run_pipeline(settings, args))

    log.info("=" * 72)
    log.info("PIPELINE COMPLETE")
    log.info("=" * 72)
    log.info("Elapsed     : %.1fs", summary["elapsed_seconds"])
    log.info("Total chunks: %d", summary["total_chunks"])
    log.info("Total rows  : %s", f"{summary['total_rows']:,}")
    log.info("Total size  : %.2f MB", summary["total_mb"])
    log.info("-" * 72)

    for protocol, counts in summary.get("event_counts", {}).items():
        for evt, n in counts.items():
            log.info("  %s / %-15s : %s records", protocol, evt, f"{n:,}")

    manifest_path = settings.output_dir / "manifest.json"
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(summary, indent=2))
    log.info("Manifest written to %s", manifest_path)


if __name__ == "__main__":
    main()
