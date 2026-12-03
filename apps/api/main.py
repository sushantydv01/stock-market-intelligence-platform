"""FastAPI application factory and ASGI entrypoint for Milestone 5."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from apps.api.cache import TTLCache
from apps.api.config import APISettings, get_settings
from apps.api.dependencies import ReadOnlyDuckDBProvider
from apps.api.exceptions import register_exception_handlers
from apps.api.middleware import RequestLoggingMiddleware
from apps.api.routers import (
    analytics_router,
    anomalies_router,
    forecasting_router,
    health_router,
    market_router,
    portfolios_router,
    regimes_router,
)
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


def _configure_logging(level_name: str) -> None:
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


def create_app(settings: APISettings | None = None) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    resolved = settings or get_settings()
    _configure_logging(resolved.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = resolved
        application.state.cache = TTLCache(
            ttl_seconds=resolved.cache_ttl_seconds,
            max_entries=resolved.cache_max_entries,
        )
        application.state.db_provider = ReadOnlyDuckDBProvider(db_path=resolved.duckdb_path)
        yield
        application.state.cache.clear()

    application = FastAPI(
        title=resolved.app_name,
        version=resolved.app_version,
        description=(
            "Versioned research-only REST API exposing curated historical market data, "
            "Milestone 3 quantitative analytics, and Milestone 4 forecasting evaluation, "
            "causal anomaly detection, and volatility regime analysis."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url=f"{resolved.api_prefix}/openapi.json",
        lifespan=lifespan,
    )

    # Initialize state eagerly so TestClient works even without explicit lifespan context if needed.
    application.state.settings = resolved
    application.state.cache = TTLCache(
        ttl_seconds=resolved.cache_ttl_seconds,
        max_entries=resolved.cache_max_entries,
    )
    application.state.db_provider = ReadOnlyDuckDBProvider(db_path=resolved.duckdb_path)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=resolved.cors_allow_credentials,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    application.add_middleware(RequestLoggingMiddleware)
    register_exception_handlers(application)

    for sub_router in (
        health_router,
        market_router,
        analytics_router,
        forecasting_router,
        anomalies_router,
        regimes_router,
        portfolios_router,
    ):
        application.include_router(sub_router, prefix=resolved.api_prefix)

    return application


app = create_app()
