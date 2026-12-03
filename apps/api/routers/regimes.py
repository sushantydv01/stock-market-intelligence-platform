"""Milestone 4 descriptive volatility regime endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from apps.api.cache import TTLCache
from apps.api.config import APISettings
from apps.api.dependencies import (
    ReadOnlyDuckDBProvider,
    get_api_cache,
    get_api_settings,
    get_db_provider,
)
from apps.api.schemas.common import ErrorResponse
from apps.api.schemas.regimes import RegimeHistoryResponse, RegimeSummaryResponse
from apps.api.services.regime_service import RegimeService
from fastapi import APIRouter, Depends, Path, Query

router = APIRouter(
    prefix="/regimes",
    tags=["Volatility Regimes"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid parameter or insufficient data"},
        404: {"model": ErrorResponse, "description": "Ticker not found"},
        503: {"model": ErrorResponse, "description": "Database unavailable"},
    },
)


def _get_service(
    settings: Annotated[APISettings, Depends(get_api_settings)],
    db_provider: Annotated[ReadOnlyDuckDBProvider, Depends(get_db_provider)],
    cache: Annotated[TTLCache, Depends(get_api_cache)],
) -> RegimeService:
    return RegimeService(settings=settings, db_provider=db_provider, cache=cache)


@router.get(
    "/{ticker}/history",
    response_model=RegimeHistoryResponse,
    summary="Chronological descriptive volatility regime history",
    description=(
        "Returns trailing 20-day volatility regime classifications calibrated on the "
        "development split, filtered by optional date bounds and paginated."
    ),
)
def regime_history(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. SPY.")],
    service: Annotated[RegimeService, Depends(_get_service)],
    start_date: Annotated[
        date | None, Query(description="Inclusive YYYY-MM-DD start date.")
    ] = None,
    end_date: Annotated[date | None, Query(description="Inclusive YYYY-MM-DD end date.")] = None,
    limit: Annotated[int, Query(ge=1, le=5000, description="Page size (1-5000).")] = 500,
    offset: Annotated[int, Query(ge=0, description="Row offset for pagination.")] = 0,
) -> RegimeHistoryResponse:
    return service.get_history(
        ticker, start_date=start_date, end_date=end_date, limit=limit, offset=offset
    )


@router.get(
    "/{ticker}/summary",
    response_model=RegimeSummaryResponse,
    summary="Volatility regime statistics and transition matrix",
    description=(
        "Returns per-regime frequency, duration, realized return/volatility stats, and "
        "row-normalized transition probabilities."
    ),
)
def regime_summary(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. SPY.")],
    service: Annotated[RegimeService, Depends(_get_service)],
) -> RegimeSummaryResponse:
    return service.get_summary(ticker)
