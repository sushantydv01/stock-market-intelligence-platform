"""Pydantic schemas for Milestone 4 descriptive market regime endpoints."""

from __future__ import annotations

from pydantic import BaseModel


class RegimeHistoryPoint(BaseModel):
    """Single trading-day volatility regime classification."""

    date: str
    split: str
    vol_20d: float | None = None
    ret_1d: float | None = None
    regime: str | None = None


class RegimeHistoryResponse(BaseModel):
    """Chronological descriptive volatility regime history."""

    ticker: str
    total_rows: int
    limit: int
    offset: int
    low_vol_threshold: float
    high_vol_threshold: float
    records: list[RegimeHistoryPoint]
    disclaimer: str = (
        "Descriptive trailing 20-day volatility tertile regimes calibrated on the development "
        "period; not a predictive market forecast."
    )


class RegimeStatsItem(BaseModel):
    """Per-regime duration, return, and volatility summary."""

    regime: str
    days: int
    pct_of_sample: float
    mean_daily_return: float | None = None
    annualized_return_approx: float | None = None
    realized_annualized_vol: float | None = None
    avg_spell_days: float
    max_spell_days: int
    self_transition_prob: float


class RegimeSummaryResponse(BaseModel):
    """Full volatility regime summary and transition probabilities for a ticker."""

    ticker: str
    low_vol_threshold: float
    high_vol_threshold: float
    regimes: list[RegimeStatsItem]
    transition_matrix: dict[str, dict[str, float]]
    disclaimer: str = (
        "Descriptive historical volatility regimes only; does not predict future price direction."
    )
