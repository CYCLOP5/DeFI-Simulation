"""out-of-core polars transformer and batch accumulator."""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any

import polars as pl

from .config import PipelineSettings
from .exporter import ParquetExporter

log = logging.getLogger(__name__)


class BatchProcessor:
    """accumulate parsed records, flush to parquet at chunk_rows threshold."""

    def __init__(
        self,
        settings: PipelineSettings,
        exporter: ParquetExporter,
    ) -> None:
        self._settings = settings
        self._exporter = exporter
        self._buffers: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    def ingest(
        self,
        records: list[dict[str, Any]],
        protocol: str,
        event_type: str,
    ) -> None:
        """add records to buffer; auto-flush at threshold."""
        key = (protocol, event_type)
        self._buffers[key].extend(records)

        while len(self._buffers[key]) >= self._settings.chunk_rows:
            batch = self._buffers[key][: self._settings.chunk_rows]
            self._buffers[key] = self._buffers[key][self._settings.chunk_rows :]
            self._flush(batch, protocol, event_type)

    def flush_remaining(self) -> None:
        """write leftover records in all buffers as final chunks."""
        for (protocol, event_type), buf in self._buffers.items():
            if buf:
                self._flush(buf, protocol, event_type)
        self._buffers.clear()


    def _flush(
        self,
        records: list[dict[str, Any]],
        protocol: str,
        event_type: str,
    ) -> None:
        """convert records to polars DataFrame, transform, export."""
        if not records:
            return

        df = pl.DataFrame(records)

        if "timestamp" in df.columns:
            df = df.with_columns(
                pl.from_epoch(pl.col("timestamp"), time_unit="s")
                  .alias("datetime"),
            ).with_columns(
                pl.col("datetime").dt.date().alias("date"),
            )

        df = df.with_columns(
            pl.lit(protocol).alias("protocol"),
            pl.lit(event_type).alias("event_type"),
        )


        if protocol == "uniswap" and event_type == "swaps":
            df = df.with_columns(
                (
                    pl.col("amount1").abs() / pl.col("amount0").abs()
                )
                .fill_nan(None)
                .alias("price_1_per_0"),
            )

        log.debug(
            "Flushing %s/%s – %s rows",
            protocol,
            event_type,
            f"{len(df):,}",
        )
        self._exporter.write_chunk(df, protocol, event_type)
