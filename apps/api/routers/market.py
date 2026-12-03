"""Market overview, ticker coverage, OHLCV history, and corporate actions endpoints."""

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
from apps.api.schemas.market import (
    CorporateActionsResponse,
    MarketHistoryResponse,
    MarketOverviewResponse,
    TickerListResponse,
)
from apps.api.services.market_service import MarketService
from fastapi import APIRouter, Depends, Path, Query

router = APIRouter(
    prefix="/market",
    tags=["Market Data"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid ticker or date filter"},
        404: {"model": ErrorResponse, "description": "Ticker not found"},
        503: {"model": ErrorResponse, "description": "Database unavailable"},
    },
)


def _get_service(
    settings: Annotated[APISettings, Depends(get_api_settings)],
    db_provider: Annotated[ReadOnlyDuckDBProvider, Depends(get_db_provider)],
    cache: Annotated[TTLCache, Depends(get_api_cache)],
) -> MarketService:
    return MarketService(settings=settings, db_provider=db_provider, cache=cache)


@router.get(
    "/overview",
    response_model=MarketOverviewResponse,
    summary="Latest snapshot across all curated instruments",
    description=(
        "Returns latest Adjusted Close and unadjusted raw Close metrics per instrument, "
        "alongside coverage dates and daily volume."
    ),
)
def market_overview(
    service: Annotated[MarketService, Depends(_get_service)],
) -> MarketOverviewResponse:
    return service.get_overview()


@router.get(
    "/tickers",
    response_model=TickerListResponse,
    summary="List curated tickers",
    description="Returns curated instruments, trading-day row counts, and earliest/latest dates.",
)
def list_tickers(
    service: Annotated[MarketService, Depends(_get_service)],
) -> TickerListResponse:
    return service.list_tickers()


@router.get(
    "/{ticker}/history",
    response_model=MarketHistoryResponse,
    summary="Historical daily OHLCV and Adjusted Close prices",
    description="Returns paginated chronological daily bars filtered by optional date bounds.",
)
def ticker_history(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. AAPL.")],
    service: Annotated[MarketService, Depends(_get_service)],
    start_date: Annotated[
        date | None, Query(description="Inclusive YYYY-MM-DD start date.")
    ] = None,
    end_date: Annotated[date | None, Query(description="Inclusive YYYY-MM-DD end date.")] = None,
    limit: Annotated[int, Query(ge=1, le=5000, description="Page size (1-5000).")] = 500,
    offset: Annotated[int, Query(ge=0, description="Row offset for pagination.")] = 0,
) -> MarketHistoryResponse:
    return service.get_history(
        ticker, start_date=start_date, end_date=end_date, limit=limit, offset=offset
    )


@router.get(
    "/{ticker}/corporate-actions",
    response_model=CorporateActionsResponse,
    summary="Dividends and stock splits",
    description="Returns chronological dividend and split corporate actions for the instrument.",
)
def ticker_corporate_actions(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. AAPL.")],
    service: Annotated[MarketService, Depends(_get_service)],
    start_date: Annotated[
        date | None, Query(description="Inclusive YYYY-MM-DD start date.")
    ] = None,
    end_date: Annotated[date | None, Query(description="Inclusive YYYY-MM-DD end date.")] = None,
) -> CorporateActionsResponse:
    return service.get_corporate_actions(ticker, start_date=start_date, end_date=end_date)
