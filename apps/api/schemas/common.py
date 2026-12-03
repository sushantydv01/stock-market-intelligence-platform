"""Shared health, readiness, error schemas, and NaN/date serialization helpers."""

from __future__ import annotations

import math
from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel, Field


def clean_float(value: Any) -> float | None:
    """Convert numeric values to finite Python ``float``, returning ``None`` for NaN/Inf."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def clean_int(value: Any) -> int | None:
    """Convert scalar values to Python ``int``, returning ``None`` for null/NaN."""
    if value is None or pd.isna(value):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def clean_date_str(value: Any) -> str | None:
    """Normalize date-like values to ``YYYY-MM-DD`` ISO string or ``None``."""
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).date().isoformat()


class ErrorResponse(BaseModel):
    """Standardized API error payload."""

    error: str
    message: str
    timestamp: str
    path: str
    request_id: str | None = None
    details: list[dict[str, object]] | None = None


class HealthResponse(BaseModel):
    """Liveness health check response."""

    status: Literal["ok"] = "ok"
    app_name: str
    version: str
    environment: str
    timestamp: str


class ComponentReadiness(BaseModel):
    """Status of an individual backend data or artifact dependency."""

    available: bool
    required: bool
    detail: str
    record_count: int | None = None


class ReadinessResponse(BaseModel):
    """Readiness check distinguishing API process, DB, data, and ML artifacts."""

    status: Literal["ready", "degraded", "not_ready"]
    api_running: bool = True
    database_accessible: bool
    market_data_available: bool
    analytical_storage_available: bool
    features_available: bool
    forecasting_artifacts_available: bool
    serialized_model_artifacts_available: bool
    timestamp: str
    components: dict[str, ComponentReadiness] = Field(default_factory=dict)
