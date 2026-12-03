"""Milestone 4 forecasting availability, held-out evaluation, and comparison endpoints."""

from __future__ import annotations

from typing import Annotated

from apps.api.cache import TTLCache
from apps.api.config import APISettings
from apps.api.dependencies import (
    ReadOnlyDuckDBProvider,
    get_api_cache,
    get_api_settings,
    get_db_provider,
)
from apps.api.routers.analytics import _split_csv_tickers
from apps.api.schemas.common import ErrorResponse
from apps.api.schemas.forecasting import (
    ForecastComparisonResponse,
    ForecastEvaluationResponse,
    LatestForecastResponse,
)
from apps.api.services.forecasting_service import ForecastingService
from fastapi import APIRouter, Depends, Path, Query

router = APIRouter(
    prefix="/forecasting",
    tags=["Forecasting & Evaluation"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid ticker parameter"},
        404: {"model": ErrorResponse, "description": "Ticker or evaluation artifact not found"},
        503: {"model": ErrorResponse, "description": "Database unavailable"},
    },
)


def _get_service(
    settings: Annotated[APISettings, Depends(get_api_settings)],
    db_provider: Annotated[ReadOnlyDuckDBProvider, Depends(get_db_provider)],
    cache: Annotated[TTLCache, Depends(get_api_cache)],
) -> ForecastingService:
    return ForecastingService(settings=settings, db_provider=db_provider, cache=cache)


@router.get(
    "/comparison",
    response_model=ForecastComparisonResponse,
    summary="Cross-ticker model evaluation comparison",
    description=(
        "Returns Milestone 4 held-out five-trading-day return evaluation metrics across all "
        "models and baselines for research comparison."
    ),
)
def forecast_comparison(
    service: Annotated[ForecastingService, Depends(_get_service)],
    tickers: Annotated[
        list[str] | None,
        Query(description="Repeatable or comma-separated ticker filter."),
    ] = None,
) -> ForecastComparisonResponse:
    return service.get_comparison(tickers=_split_csv_tickers(tickers))


@router.get(
    "/{ticker}/latest",
    response_model=LatestForecastResponse,
    summary="Latest five-day return forecast status",
    description=(
        "Checks for serialized live inference artifacts without retraining on GET. "
        "Explicitly returns status='unavailable' when only evaluation artifacts exist."
    ),
)
def latest_forecast(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. AAPL.")],
    service: Annotated[ForecastingService, Depends(_get_service)],
) -> LatestForecastResponse:
    return service.get_latest_forecast(ticker)


@router.get(
    "/{ticker}/evaluation",
    response_model=ForecastEvaluationResponse,
    summary="Held-out forecasting evaluation and baseline comparisons",
    description=(
        "Returns chronological held-out test metrics and Zero-Return / Historical-Mean "
        "baseline comparisons for a ticker."
    ),
)
def forecast_evaluation(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. AAPL.")],
    service: Annotated[ForecastingService, Depends(_get_service)],
) -> ForecastEvaluationResponse:
    return service.get_evaluation(ticker)
