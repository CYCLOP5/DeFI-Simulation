"""json-backed checkpoint store for resumable etl runs."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


@dataclass
class PoolCheckpoint:
    """per-pool per-event cursor state."""

    cursor: str = ""
    records: int = 0
    complete: bool = False


@dataclass
class CheckpointStore:
    """read/write checkpoint.json for pipeline resume."""

    path: Path
    _state: dict[str, dict[str, Any]] = field(
        default_factory=dict,
        init=False,
        repr=False,
    )

    def _key(self, protocol: str, event_type: str, entity_id: str) -> str:
        """composite key for a scraping unit."""
        return f"{protocol}/{event_type}/{entity_id}"

    def load(self) -> None:
        """load existing checkpoint from disk if present."""
        if not self.path.exists():
            log.info("no checkpoint file found, starting fresh")
            self._state = {}
            return

        raw = json.loads(self.path.read_text())
        self._state = raw
        total_keys = len(self._state)
        done = sum(1 for v in self._state.values() if v.get("complete"))
        log.info(
            "loaded checkpoint: %d entries (%d complete, %d in-progress)",
            total_keys,
            done,
            total_keys - done,
        )

    def save(self) -> None:
        """flush checkpoint state to disk."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._state, indent=2))

    def get(
        self,
        protocol: str,
        event_type: str,
        entity_id: str,
    ) -> PoolCheckpoint:
        """return checkpoint for a scraping unit, or defaults."""
        k = self._key(protocol, event_type, entity_id)
        entry = self._state.get(k)
        if entry is None:
            return PoolCheckpoint()
        return PoolCheckpoint(
            cursor=entry.get("cursor", ""),
            records=entry.get("records", 0),
            complete=entry.get("complete", False),
        )

    def update(
        self,
        protocol: str,
        event_type: str,
        entity_id: str,
        cursor: str,
        records: int,
        complete: bool = False,
    ) -> None:
        """update checkpoint for a scraping unit and flush to disk."""
        k = self._key(protocol, event_type, entity_id)
        self._state[k] = {
            "cursor": cursor,
            "records": records,
            "complete": complete,
        }
        self.save()

    def is_complete(
        self,
        protocol: str,
        event_type: str,
        entity_id: str,
    ) -> bool:
        """check if a scraping unit was fully completed."""
        k = self._key(protocol, event_type, entity_id)
        entry = self._state.get(k)
        return entry is not None and entry.get("complete", False)

    def total_resumed_records(self) -> int:
        """sum of all records across all entries."""
        return sum(v.get("records", 0) for v in self._state.values())
