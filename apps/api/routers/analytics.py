"""Milestone 3 quantitative analytics endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from apps.api.cache import TTLCache
from apps.api.dependencies import ReadOnlyDuckDBProvider, get_api_cache, get_db_provider
from apps.api.schemas.analytics import (
    BenchmarkMetricsResponse,
    CorrelationMatrixResponse,
    DrawdownResponse,
    PerformanceMetricsResponse,
    RiskMetricsResponse,
)
from apps.api.schemas.common import ErrorResponse
from apps.api.services.analytics_service import AnalyticsService
from fastapi import APIRouter, Depends, Path, Query

router = APIRouter(
    prefix="/analytics",
    tags=["Quantitative Analytics"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid parameters or insufficient rows"},
        404: {"model": ErrorResponse, "description": "Ticker not found"},
        503: {"model": ErrorResponse, "description": "Database unavailable"},
    },
)


def _get_service(
    db_provider: Annotated[ReadOnlyDuckDBProvider, Depends(get_db_provider)],
    cache: Annotated[TTLCache, Depends(get_api_cache)],
) -> AnalyticsService:
    return AnalyticsService(db_provider=db_provider, cache=cache)


def _split_csv_tickers(tickers: list[str] | None) -> list[str] | None:
    if not tickers:
        return None
    out: list[str] = []
    for item in tickers:
        for part in item.split(","):
            cleaned = part.strip()
            if cleaned:
                out.append(cleaned)
    return out or None


@router.get(
    "/correlation",
    response_model=CorrelationMatrixResponse,
    summary="Multi-asset daily return correlations",
    description=(
        "Computes Pearson and Spearman correlation matrices strictly on aligned daily "
        "Adjusted Close returns (never nominal prices), with optional rolling window."
    ),
)
def return_correlation(
    service: Annotated[AnalyticsService, Depends(_get_service)],
    tickers: Annotated[
        list[str] | None,
        Query(
            description="Repeatable or comma-separated tickers (defaults to all curated assets)."
        ),
    ] = None,
    start_date: Annotated[
        date | None, Query(description="Inclusive YYYY-MM-DD start date.")
    ] = None,
    end_date: Annotated[date | None, Query(description="Inclusive YYYY-MM-DD end date.")] = None,
    rolling_window: Annotated[
        int | None, Query(ge=5, le=252, description="Optional rolling correlation window (5-252).")
    ] = None,
) -> CorrelationMatrixResponse:
    return service.get_correlation(
        tickers=_split_csv_tickers(tickers),
        start_date=start_date,
        end_date=end_date,
        rolling_window=rolling_window,
    )


@router.get(
    "/{ticker}/performance",
    response_model=PerformanceMetricsResponse,
    summary="Return and consistency metrics",
    description=(
        "Computes cumulative total return, CAGR, annualized arithmetic return, YTD, "
        "trailing horizon returns, and win/loss ratios using Adjusted Close."
    ),
)
def ticker_performance(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. AAPL.")],
    service: Annotated[AnalyticsService, Depends(_get_service)],
    start_date: Annotated[
        date | None, Query(description="Inclusive YYYY-MM-DD start date.")
    ] = None,
    end_date: Annotated[date | None, Query(description="Inclusive YYYY-MM-DD end date.")] = None,
) -> PerformanceMetricsResponse:
    return service.get_performance(ticker, start_date=start_date, end_date=end_date)


@router.get(
    "/{ticker}/risk",
    response_model=RiskMetricsResponse,
    summary="Risk, tail-risk, and efficiency ratios",
    description=(
        "Computes volatility, downside/upside volatility, historical VaR/CVaR, drawdowns, "
        "and Sharpe/Sortino/Calmar ratios aligned with FRED DGS3MO risk-free yields."
    ),
)
def ticker_risk(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. AAPL.")],
    service: Annotated[AnalyticsService, Depends(_get_service)],
    start_date: Annotated[
        date | None, Query(description="Inclusive YYYY-MM-DD start date.")
    ] = None,
    end_date: Annotated[date | None, Query(description="Inclusive YYYY-MM-DD end date.")] = None,
) -> RiskMetricsResponse:
    return service.get_risk(ticker, start_date=start_date, end_date=end_date)


@router.get(
    "/{ticker}/benchmark",
    response_model=BenchmarkMetricsResponse,
    summary="Benchmark-relative CAPM exposure",
    description=(
        "Computes CAPM beta, Jensen's alpha, tracking error, information ratio, and "
        "upside/downside conditional beta against a benchmark ticker (default SPY)."
    ),
)
def ticker_benchmark(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. AAPL.")],
    service: Annotated[AnalyticsService, Depends(_get_service)],
    benchmark: Annotated[str, Query(description="Benchmark ticker symbol.")] = "SPY",
    start_date: Annotated[
        date | None, Query(description="Inclusive YYYY-MM-DD start date.")
    ] = None,
    end_date: Annotated[date | None, Query(description="Inclusive YYYY-MM-DD end date.")] = None,
) -> BenchmarkMetricsResponse:
    return service.get_benchmark(
        ticker, benchmark=benchmark, start_date=start_date, end_date=end_date
    )


@router.get(
    "/{ticker}/drawdown",
    response_model=DrawdownResponse,
    summary="Drawdown time series and episodes",
    description=(
        "Returns downsampled drawdown curve points and peak-to-trough-to-recovery episodes "
        "preserving the maximum drawdown trough point."
    ),
)
def ticker_drawdown(
    ticker: Annotated[str, Path(description="Stock or ETF ticker symbol, e.g. AAPL.")],
    service: Annotated[AnalyticsService, Depends(_get_service)],
    start_date: Annotated[
        date | None, Query(description="Inclusive YYYY-MM-DD start date.")
    ] = None,
    end_date: Annotated[date | None, Query(description="Inclusive YYYY-MM-DD end date.")] = None,
    max_points: Annotated[
        int, Query(ge=20, le=5000, description="Max curve points returned.")
    ] = 500,
) -> DrawdownResponse:
    return service.get_drawdown(
        ticker, start_date=start_date, end_date=end_date, max_points=max_points
    )
