"""Milestone 4 causal anomaly detection endpoints."""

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
from apps.api.schemas.anomalies import AnomaliesResponse, AnomalySummaryResponse
from apps.api.schemas.common import ErrorResponse
from apps.api.services.anomaly_service import AnomalyService
from fastapi import APIRouter, Depends, Query

router = APIRouter(
    prefix="/anomalies",
    tags=["Anomaly Detection"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid filter parameter"},
        404: {"model": ErrorResponse, "description": "Ticker not found"},
        503: {"model": ErrorResponse, "description": "Database unavailable"},
    },
)


def _get_service(
    settings: Annotated[APISettings, Depends(get_api_settings)],
    db_provider: Annotated[ReadOnlyDuckDBProvider, Depends(get_db_provider)],
    cache: Annotated[TTLCache, Depends(get_api_cache)],
) -> AnomalyService:
    return AnomalyService(settings=settings, db_provider=db_provider, cache=cache)


@router.get(
    "",
    response_model=AnomaliesResponse,
    summary="Filtered causal statistical market anomalies",
    description=(
        "Returns trailing 60-day robust MAD outlier events (return_outlier, volume_spike, "
        "volatility_spike) ordered from most recent to oldest."
    ),
)
def list_anomalies(
    service: Annotated[AnomalyService, Depends(_get_service)],
    ticker: Annotated[str | None, Query(description="Optional ticker filter, e.g. AAPL.")] = None,
    start_date: Annotated[
        date | None, Query(description="Inclusive YYYY-MM-DD start date.")
    ] = None,
    end_date: Annotated[date | None, Query(description="Inclusive YYYY-MM-DD end date.")] = None,
    anomaly_type: Annotated[
        str | None,
        Query(
            description=(
                "Filter by return_outlier, volume_spike, volatility_spike, or price_range_outlier."
            )
        ),
    ] = None,
    min_severity: Annotated[
        float | None, Query(ge=0.0, description="Minimum robust MAD z-score severity.")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=1000, description="Page size (1-1000).")] = 100,
    offset: Annotated[int, Query(ge=0, description="Row offset for pagination.")] = 0,
) -> AnomaliesResponse:
    return service.get_anomalies(
        ticker=ticker,
        start_date=start_date,
        end_date=end_date,
        anomaly_type=anomaly_type,
        min_severity=min_severity,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/summary",
    response_model=AnomalySummaryResponse,
    summary="Aggregate anomaly counts by ticker and category",
    description="Returns descriptive counts grouped by ticker and anomaly category.",
)
def anomaly_summary(
    service: Annotated[AnomalyService, Depends(_get_service)],
) -> AnomalySummaryResponse:
    return service.get_summary()
