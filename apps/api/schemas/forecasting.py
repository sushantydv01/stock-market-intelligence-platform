"""Pydantic schemas for Milestone 4 forecasting and model evaluation endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

FORECAST_DISCLAIMER = (
    "Research-only output. Five-trading-day equity return models have demonstrated weak "
    "out-of-sample predictive power (near-zero or negative R^2). Do not use as a trading signal."
)


class ForecastEvaluationMetricItem(BaseModel):
    """Held-out evaluation metrics for a single model on a ticker."""

    ticker: str
    model: str
    split: str = "final_test"
    train_obs: int
    test_obs: int
    purge_gap_sessions: int
    train_end_date: str
    test_start_date: str
    test_end_date: str
    mae: float | None = None
    rmse: float | None = None
    r2_oos: float | None = None
    directional_accuracy: float | None = None
    mean_prediction: float | None = None
    mean_realized: float | None = None
    prediction_bias: float | None = None
    selected_ridge_alpha: float | None = None
    selected_rf_max_depth: float | None = None


class BaselineComparisonItem(BaseModel):
    """Comparison of a model against Zero-Return and Historical-Mean baselines."""

    model: str
    rmse: float
    mae: float
    r2_oos: float
    directional_accuracy: float
    rmse_vs_zero_diff: float
    rmse_vs_hist_mean_diff: float
    beats_zero_rmse: bool
    beats_hist_mean_rmse: bool


class LatestForecastResponse(BaseModel):
    """Latest live forecast response — honestly reports unavailability when unserialized."""

    ticker: str
    available: bool
    status: Literal["available", "unavailable"]
    forecast_horizon_sessions: int = 5
    prediction_date: str | None = None
    predicted_5d_return: float | None = None
    model_name: str | None = None
    model_metadata: dict[str, object] = Field(default_factory=dict)
    evaluation_metrics: list[ForecastEvaluationMetricItem] = Field(default_factory=list)
    reason: str | None = None
    disclaimer: str = FORECAST_DISCLAIMER


class ForecastEvaluationResponse(BaseModel):
    """Complete Milestone 4 held-out evaluation and baseline comparison for a ticker."""

    ticker: str
    forecast_horizon_sessions: int = 5
    test_sample_size: int
    evaluation_start_date: str
    evaluation_end_date: str
    purge_gap_sessions: int
    models: list[ForecastEvaluationMetricItem]
    baseline_comparisons: list[BaselineComparisonItem]
    disclaimer: str = FORECAST_DISCLAIMER


class ForecastComparisonResponse(BaseModel):
    """Multi-ticker held-out comparison across all evaluated models."""

    tickers: list[str]
    forecast_horizon_sessions: int = 5
    results: list[ForecastEvaluationMetricItem]
    disclaimer: str = FORECAST_DISCLAIMER
