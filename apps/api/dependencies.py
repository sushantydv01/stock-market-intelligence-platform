"""FastAPI dependency providers for settings, caching, DuckDB access, and services."""

from __future__ import annotations

import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Annotated

import duckdb
from apps.api.cache import TTLCache
from apps.api.config import APISettings, get_settings
from apps.api.exceptions import StorageUnavailableError
from fastapi import Depends, Request

from market_intelligence.storage.duckdb_store import DuckDBMarketStore


class ReadOnlyDuckDBProvider:
    """Thread-safe read-only DuckDB query runner for FastAPI services.

    Acquires an in-process re-entrant lock around short-lived read-only
    ``DuckDBMarketStore`` connections so DuckDB views are queried safely
    without holding lingering file locks or mutating database state.
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()

    def run[T](self, fn: Callable[[DuckDBMarketStore], T]) -> T:
        """Execute ``fn(store)`` against a read-only DuckDB store."""
        if not self.db_path.exists():
            raise StorageUnavailableError("Market database is unavailable.")
        with self._lock:
            try:
                with DuckDBMarketStore(db_path=self.db_path, read_only=True) as store:
                    return fn(store)
            except StorageUnavailableError:
                raise
            except (duckdb.Error, OSError) as exc:
                raise StorageUnavailableError(
                    "Unable to query the market database.",
                ) from exc

    def is_available(self) -> tuple[bool, str]:
        """Check whether DuckDB opens and curated views are queryable."""
        if not self.db_path.exists():
            return False, "Database file is not present."
        try:

            def _probe(store: DuckDBMarketStore) -> int:
                df = store.get_data_availability()
                return int(len(df))

            ticker_count = self.run(_probe)
            return True, f"Read-only DuckDB reachable ({ticker_count} curated tickers)."
        except StorageUnavailableError as exc:
            return False, exc.message


def get_api_settings(request: Request) -> APISettings:
    """Return active ``APISettings`` from ``app.state`` or environment defaults."""
    state_settings = getattr(request.app.state, "settings", None)
    if isinstance(state_settings, APISettings):
        return state_settings
    return get_settings()


def get_api_cache(
    request: Request,
    settings: Annotated[APISettings, Depends(get_api_settings)],
) -> TTLCache:
    """Return shared ``TTLCache`` attached to ``app.state``."""
    cache = getattr(request.app.state, "cache", None)
    if isinstance(cache, TTLCache):
        return cache
    cache = TTLCache(
        ttl_seconds=settings.cache_ttl_seconds,
        max_entries=settings.cache_max_entries,
    )
    request.app.state.cache = cache
    return cache


def get_db_provider(
    request: Request,
    settings: Annotated[APISettings, Depends(get_api_settings)],
) -> ReadOnlyDuckDBProvider:
    """Return shared ``ReadOnlyDuckDBProvider`` for the configured DuckDB path."""
    provider = getattr(request.app.state, "db_provider", None)
    if isinstance(provider, ReadOnlyDuckDBProvider):
        return provider
    provider = ReadOnlyDuckDBProvider(db_path=settings.duckdb_path)
    request.app.state.db_provider = provider
    return provider


def make_cached_key(prefix: str, *parts: object) -> str:
    """Build deterministic cache key segments."""
    rendered = ":".join("" if p is None else str(p) for p in parts)
    return f"{prefix}:{rendered}" if rendered else prefix


def cache_get_or_compute[T](cache: TTLCache, key: str, fn: Callable[..., T], *args: object) -> T:
    """Lookup ``key`` in ``cache``, computing via ``fn(*args)`` on cache miss."""
    cached = cache.get(key)
    if cached is not None:
        return cached  # type: ignore[return-value]
    value = partial(fn, *args)()
    cache.set(key, value)
    return value
