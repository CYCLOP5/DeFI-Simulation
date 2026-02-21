"""pydantic-settings config loaded from .env."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
_DEFAULT_OUTPUT = _BACKEND_DIR / "data_output"
_UNISWAP_V3_SUBGRAPH_ID = "5zvR82QoaXYFyDEKLZ9t6v9adgnptxYpKpSbxtgVENFV"
_AAVE_V3_SUBGRAPH_ID = "Cd2gEDVeqnjBn1hSeqFMitw8Q1iiyV9FYUZkLNRcL87g"


class PipelineSettings(BaseSettings):
    """etl pipeline settings."""

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    thegraph_api_key: str = Field(
        ...,
        description="API key for The Graph's decentralised network gateway.",
    )

    uniswap_v3_subgraph_id: str = Field(
        default=_UNISWAP_V3_SUBGRAPH_ID,
        description="Deployment ID for the Uniswap V3 subgraph.",
    )
    aave_v3_subgraph_id: str = Field(
        default=_AAVE_V3_SUBGRAPH_ID,
        description="Deployment ID for the Aave V3 subgraph.",
    )

    max_concurrency: int = Field(
        default=5,
        ge=1,
        le=50,
        description="Max simultaneous outbound requests (semaphore width).",
    )
    max_retries: int = Field(
        default=6,
        ge=1,
        description="Max retry attempts per request before raising.",
    )
    backoff_base: float = Field(
        default=1.5,
        gt=1.0,
        description="Base for exponential back-off (seconds).",
    )

    page_size: int = Field(
        default=1000,
        ge=100,
        le=1000,
        description="Records per GraphQL page (The Graph caps at 1 000).",
    )
    top_pools: int = Field(
        default=50,
        ge=1,
        description="Number of top pools/reserves to scrape (by TVL).",
    )
    lookback_days: int = Field(
        default=365,
        ge=1,
        description="How many calendar days into the past to scrape.",
    )

    chunk_rows: int = Field(
        default=500_000,
        ge=10_000,
        description="Rows per Parquet chunk (controls peak RAM).",
    )
    output_dir: Path = Field(
        default=_DEFAULT_OUTPUT,
        description="Root directory for Parquet output.",
    )

    dry_run: bool = Field(
        default=False,
        description="When True, scrape only 1 pool and 2 pages per event.",
    )

    @computed_field
    @property
    def uniswap_v3_url(self) -> str:
        """gateway url for uniswap v3 subgraph."""
        return (
            f"https://gateway.thegraph.com/api/{self.thegraph_api_key}"
            f"/subgraphs/id/{self.uniswap_v3_subgraph_id}"
        )

    @computed_field
    @property
    def aave_v3_url(self) -> str:
        """gateway url for aave v3 subgraph."""
        return (
            f"https://gateway.thegraph.com/api/{self.thegraph_api_key}"
            f"/subgraphs/id/{self.aave_v3_subgraph_id}"
        )
