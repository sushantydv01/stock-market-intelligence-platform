"""Health and readiness API endpoints."""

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
from apps.api.schemas.common import HealthResponse, ReadinessResponse
from apps.api.services.market_service import MarketService
from fastapi import APIRouter, Depends

router = APIRouter(prefix="/health", tags=["Health & Readiness"])


def _get_service(
    settings: Annotated[APISettings, Depends(get_api_settings)],
    db_provider: Annotated[ReadOnlyDuckDBProvider, Depends(get_db_provider)],
    cache: Annotated[TTLCache, Depends(get_api_cache)],
) -> MarketService:
    return MarketService(settings=settings, db_provider=db_provider, cache=cache)


@router.get(
    "",
    response_model=HealthResponse,
    summary="API liveness probe",
    description="Verify that the FastAPI process is responsive.",
)
def health_check(service: Annotated[MarketService, Depends(_get_service)]) -> HealthResponse:
    return service.get_health()


@router.get(
    "/readiness",
    response_model=ReadinessResponse,
    summary="Backend dependency readiness",
    description=(
        "Inspect read-only DuckDB access, curated market data, reference risk-free yields, "
        "engineered features, and optional ML artifacts."
    ),
)
def readiness_check(
    service: Annotated[MarketService, Depends(_get_service)],
) -> ReadinessResponse:
    return service.get_readiness()
