"""Pydantic schemas for market overview, tickers, price history, and corporate actions."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TickerAvailabilityItem(BaseModel):
    """Availability summary for a single curated instrument."""

    ticker: str
    row_count: int
    earliest_date: str
    latest_date: str


class TickerListResponse(BaseModel):
    """List of available instruments and their date coverage."""

    count: int
    tickers: list[TickerAvailabilityItem]


class MarketOverviewItem(BaseModel):
    """Latest snapshot per ticker clearly distinguishing adjusted vs. raw close."""

    ticker: str
    latest_date: str
    latest_adj_close: float
    latest_raw_close: float
    daily_adj_close_change: float | None = Field(
        default=None,
        description="1-day dollar change on Adjusted Close.",
    )
    daily_adj_close_pct_change: float | None = Field(
        default=None,
        description="1-day decimal return on Adjusted Close.",
    )
    daily_raw_close_change: float | None = Field(
        default=None,
        description="1-day dollar change on unadjusted raw Close.",
    )
    daily_raw_close_pct_change: float | None = Field(
        default=None,
        description="1-day decimal return on unadjusted raw Close.",
    )
    volume: int
    coverage_start_date: str
    coverage_end_date: str
    trading_days: int


class MarketOverviewResponse(BaseModel):
    """Market overview across all curated instruments."""

    as_of_date: str | None = None
    count: int
    instruments: list[MarketOverviewItem]


class OHLCVBar(BaseModel):
    """Single daily OHLCV + adjusted close observation."""

    date: str
    open: float
    high: float
    low: float
    close: float
    adj_close: float
    volume: int


class MarketHistoryResponse(BaseModel):
    """Paginated chronological historical price series."""

    ticker: str
    interval: str = "1d"
    total_rows: int
    limit: int
    offset: int
    start_date: str | None = None
    end_date: str | None = None
    records: list[OHLCVBar]


class CorporateActionItem(BaseModel):
    """First-class dividend or stock split record."""

    ticker: str
    effective_date: str
    dividend_amount: float | None = Field(
        default=None,
        description="Cash dividend per share; null if no dividend occurred on this date.",
    )
    stock_split_ratio: float | None = Field(
        default=None,
        description="Split factor (e.g. 4.0 for 4:1); null if no split occurred on this date.",
    )
    source: str


class CorporateActionsResponse(BaseModel):
    """Chronological corporate-action events for an instrument."""

    ticker: str
    count: int
    events: list[CorporateActionItem]
