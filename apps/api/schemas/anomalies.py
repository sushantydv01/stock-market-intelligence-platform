"""Pydantic schemas for Milestone 4 causal anomaly detection endpoints."""

from __future__ import annotations

from pydantic import BaseModel


class AnomalyEventItem(BaseModel):
    """Single interpretable statistical market anomaly event."""

    ticker: str
    date: str
    anomaly_type: str
    observed_metric: float
    historical_comparison: float
    severity_score: float
    explanation: str


class AnomaliesResponse(BaseModel):
    """Filtered, paginated causal anomaly events."""

    total_count: int
    limit: int
    offset: int
    events: list[AnomalyEventItem]
    disclaimer: str = (
        "Descriptive statistical outliers detected against trailing 60-day robust MAD baselines. "
        "Anomalies do not represent guaranteed crashes or trading signals."
    )


class AnomalyTickerSummaryItem(BaseModel):
    """Anomaly counts grouped by ticker and anomaly type."""

    ticker: str
    total_anomalies: int
    counts_by_type: dict[str, int]


class AnomalySummaryResponse(BaseModel):
    """Aggregate anomaly counts across tickers and categories."""

    total_anomalies: int
    tickers: list[AnomalyTickerSummaryItem]
    disclaimer: str = (
        "Descriptive statistical anomaly counts only; not predictive or advisory signals."
    )
