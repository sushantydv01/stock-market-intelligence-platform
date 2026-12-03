"""Centralized environment-driven configuration for the FastAPI backend."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator


class APISettings(BaseModel):
    """Runtime settings for the Milestone 5 FastAPI backend."""

    app_name: str = "AI-Powered Stock Market Intelligence Platform API"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"
    api_env: str = "development"
    log_level: str = "INFO"
    data_dir: Path = Path("data")
    reports_dir: Path = Path("reports")
    models_dir: Path = Path("models")
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    cors_allow_credentials: bool = True
    cache_ttl_seconds: int = 60
    cache_max_entries: int = 128

    @property
    def duckdb_path(self) -> Path:
        """Default path to the DuckDB analytical database inside ``data_dir``."""
        return self.data_dir / "market_intelligence.duckdb"

    @property
    def model_eval_dir(self) -> Path:
        """Directory containing Milestone 4 evaluation CSV outputs."""
        return self.reports_dir / "model_evaluation"

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard_origins(cls, v: list[str]) -> list[str]:
        cleaned = [origin.strip() for origin in v if origin.strip()]
        if "*" in cleaned:
            raise ValueError("Wildcard '*' CORS origin is prohibited when credentials are enabled.")
        return cleaned


@lru_cache(maxsize=1)
def get_settings() -> APISettings:
    """Load and cache environment-backed API settings."""
    load_dotenv(override=False)
    raw_origins = os.getenv(
        "API_CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = [o.strip() for o in raw_origins.split(",") if o.strip()]
    return APISettings(
        api_env=os.getenv("API_ENV", "development"),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        data_dir=Path(os.getenv("DATA_DIR", "data")),
        reports_dir=Path(os.getenv("REPORTS_DIR", "reports")),
        models_dir=Path(os.getenv("MODELS_DIR", "models")),
        cors_origins=origins,
        cache_ttl_seconds=max(1, int(os.getenv("API_CACHE_TTL_SECONDS", "60"))),
    )
