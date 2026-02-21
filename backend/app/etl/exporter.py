"""chunked zstd-compressed parquet writer."""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import polars as pl

from .config import PipelineSettings

log = logging.getLogger(__name__)


@dataclass
class ChunkManifest:
    """single parquet chunk metadata."""

    path: str
    rows: int
    bytes: int


@dataclass
class ParquetExporter:
    """writes polars DataFrames to chunked zstd parquet files."""

    settings: PipelineSettings
    _counters: dict[tuple[str, str], int] = field(
        default_factory=lambda: defaultdict(int),
        init=False,
        repr=False,
    )
    _manifests: list[ChunkManifest] = field(
        default_factory=list,
        init=False,
        repr=False,
    )

    def scan_existing_chunks(self) -> int:
        """detect existing parquet chunks and set counters to resume after them."""
        output = self.settings.output_dir
        if not output.exists():
            return 0

        total_existing = 0
        for proto_dir in sorted(output.iterdir()):
            if not proto_dir.is_dir():
                continue
            for evt_dir in sorted(proto_dir.iterdir()):
                if not evt_dir.is_dir():
                    continue
                chunks = sorted(evt_dir.glob("chunk_*.parquet"))
                if not chunks:
                    continue
                key = (proto_dir.name, evt_dir.name)
                self._counters[key] = len(chunks)
                total_existing += len(chunks)
                log.info(
                    "resume: found %d existing chunks for %s/%s",
                    len(chunks),
                    proto_dir.name,
                    evt_dir.name,
                )

        return total_existing

    def write_chunk(
        self,
        df: pl.DataFrame,
        protocol: str,
        event_type: str,
    ) -> ChunkManifest:
        """write df to next numbered parquet chunk."""
        key = (protocol, event_type)
        chunk_idx = self._counters[key]
        self._counters[key] += 1

        out_dir = self.settings.output_dir / protocol / event_type
        out_dir.mkdir(parents=True, exist_ok=True)

        file_name = f"chunk_{chunk_idx:05d}.parquet"
        file_path = out_dir / file_name

        df.write_parquet(
            file_path,
            compression="zstd",
            compression_level=3,
            statistics=True,
            row_group_size=100_000,
        )

        manifest = ChunkManifest(
            path=str(file_path),
            rows=len(df),
            bytes=file_path.stat().st_size,
        )
        self._manifests.append(manifest)

        log.info(
            "Wrote %s (%s rows, %.1f MB)",
            file_path.name,
            f"{manifest.rows:,}",
            manifest.bytes / 1_048_576,
        )
        return manifest

    @property
    def manifests(self) -> list[ChunkManifest]:
        """read-only copy of all manifests."""
        return list(self._manifests)

    def summary(self) -> dict[str, Any]:
        """aggregate stats across all chunks."""
        total_rows = sum(m.rows for m in self._manifests)
        total_bytes = sum(m.bytes for m in self._manifests)
        return {
            "total_chunks": len(self._manifests),
            "total_rows": total_rows,
            "total_bytes": total_bytes,
            "total_mb": round(total_bytes / 1_048_576, 2),
            "chunks": [
                {"path": m.path, "rows": m.rows, "bytes": m.bytes}
                for m in self._manifests
            ],
        }
