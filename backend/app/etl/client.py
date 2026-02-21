"""rate-limited async graphql client with exponential backoff."""

from __future__ import annotations

import asyncio
import logging
import random
from types import TracebackType
from typing import Any

import aiohttp

from .config import PipelineSettings

log = logging.getLogger(__name__)


class RateLimitExhausted(Exception):
    """all retry attempts consumed."""


class SubgraphQueryError(Exception):
    """permanent graphql error from subgraph."""


class SubgraphClient:
    """async graphql client for the graph gateway."""

    def __init__(self, settings: PipelineSettings) -> None:
        self._settings = settings
        self._semaphore = asyncio.Semaphore(settings.max_concurrency)
        self._session: aiohttp.ClientSession | None = None

    async def __aenter__(self) -> "SubgraphClient":
        timeout = aiohttp.ClientTimeout(total=60, connect=10)
        self._session = aiohttp.ClientSession(
            timeout=timeout,
            headers={"Content-Type": "application/json"},
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    async def query(
        self,
        url: str,
        gql: str,
        variables: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """execute graphql query with retry + backoff."""
        assert self._session is not None, "Client not entered as context manager"

        payload: dict[str, Any] = {"query": gql}
        if variables:
            payload["variables"] = variables

        last_exc: Exception | None = None

        for attempt in range(1, self._settings.max_retries + 1):
            async with self._semaphore:
                try:
                    async with self._session.post(url, json=payload) as resp:
                        if resp.status == 429 or resp.status >= 500:
                            delay = self._backoff(attempt, resp)
                            log.warning(
                                "HTTP %s on attempt %d/%d – retrying in %.1fs",
                                resp.status,
                                attempt,
                                self._settings.max_retries,
                                delay,
                            )
                            await asyncio.sleep(delay)
                            continue

                        resp.raise_for_status()
                        body: dict[str, Any] = await resp.json()

                except (
                    aiohttp.ClientError,
                    asyncio.TimeoutError,
                ) as exc:
                    last_exc = exc
                    delay = self._backoff(attempt)
                    log.warning(
                        "Connection error on attempt %d/%d (%s) – retrying in %.1fs",
                        attempt,
                        self._settings.max_retries,
                        exc,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue

            if "errors" in body:
                errors = body["errors"]
                msg = "; ".join(e.get("message", str(e)) for e in errors)

                if any(
                    kw in msg.lower()
                    for kw in ("query too complex", "invalid", "parse error")
                ):
                    raise SubgraphQueryError(msg)

                delay = self._backoff(attempt)
                log.warning(
                    "GraphQL error on attempt %d/%d: %s – retrying in %.1fs",
                    attempt,
                    self._settings.max_retries,
                    msg,
                    delay,
                )
                await asyncio.sleep(delay)
                continue

            return body.get("data", {})

        raise RateLimitExhausted(
            f"Exhausted {self._settings.max_retries} retries. "
            f"Last error: {last_exc}"
        )

    def _backoff(
        self,
        attempt: int,
        resp: aiohttp.ClientResponse | None = None,
    ) -> float:
        """jittered exponential backoff delay."""
        if resp is not None:
            retry_after = resp.headers.get("Retry-After")
            if retry_after is not None:
                try:
                    return float(retry_after) + random.uniform(0, 0.5)
                except ValueError:
                    pass

        base_delay = self._settings.backoff_base ** attempt
        jitter = random.uniform(0, base_delay * 0.5)
        return base_delay + jitter
