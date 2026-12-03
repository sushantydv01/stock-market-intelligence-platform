"""Milestone 7 hypothetical portfolio validation, analysis, and comparison endpoints."""

from __future__ import annotations

from typing import Annotated

from apps.api.cache import TTLCache
from apps.api.dependencies import ReadOnlyDuckDBProvider, get_api_cache, get_db_provider
from apps.api.schemas.common import ErrorResponse
from apps.api.schemas.portfolios import (
    PortfolioAnalyzeRequest,
    PortfolioAnalyzeResponse,
    PortfolioCompareRequest,
    PortfolioCompareResponse,
    PortfolioValidationResponse,
)
from apps.api.services.portfolio_service import PortfolioService
from fastapi import APIRouter, Depends

router = APIRouter(
    prefix="/portfolios",
    tags=["Portfolio Analytics"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid portfolio weights, dates, or inputs"},
        404: {"model": ErrorResponse, "description": "Requested ticker not found in curated data"},
        503: {"model": ErrorResponse, "description": "Database unavailable"},
    },
)


def _get_service(
    db_provider: Annotated[ReadOnlyDuckDBProvider, Depends(get_db_provider)],
    cache: Annotated[TTLCache, Depends(get_api_cache)],
) -> PortfolioService:
    return PortfolioService(db_provider=db_provider, cache=cache)


@router.post(
    "/validate",
    response_model=PortfolioValidationResponse,
    summary="Validate portfolio allocations and date coverage",
    description=(
        "Checks constituent weights (no silent normalization), duplicate tickers, date bounds, "
        "common trading calendar overlap, and benchmark availability."
    ),
)
def validate_portfolio(
    payload: PortfolioAnalyzeRequest,
    service: Annotated[PortfolioService, Depends(_get_service)],
) -> PortfolioValidationResponse:
    return service.validate(payload)


@router.post(
    "/analyze",
    response_model=PortfolioAnalyzeResponse,
    summary="Run historical portfolio simulation, attribution, and risk analytics",
    description=(
        "Executes a hypothetical long-only historical simulation using Adjusted Close prices "
        "under Buy-and-Hold or periodic rebalancing (excluding commissions, taxes, and slippage)."
    ),
)
def analyze_portfolio(
    payload: PortfolioAnalyzeRequest,
    service: Annotated[PortfolioService, Depends(_get_service)],
) -> PortfolioAnalyzeResponse:
    return service.analyze(payload)


@router.post(
    "/compare",
    response_model=PortfolioCompareResponse,
    summary="Compare multiple hypothetical portfolio allocations on an aligned window",
    description=(
        "Evaluates 2 to 6 allocation configurations using identical starting capital, common "
        "aligned trading dates, benchmark, and rebalancing rules."
    ),
)
def compare_portfolios(
    payload: PortfolioCompareRequest,
    service: Annotated[PortfolioService, Depends(_get_service)],
) -> PortfolioCompareResponse:
    return service.compare(payload)
