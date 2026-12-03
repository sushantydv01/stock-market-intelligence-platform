"""Versioned FastAPI v1 routers."""

from apps.api.routers.analytics import router as analytics_router
from apps.api.routers.anomalies import router as anomalies_router
from apps.api.routers.forecasting import router as forecasting_router
from apps.api.routers.health import router as health_router
from apps.api.routers.market import router as market_router
from apps.api.routers.portfolios import router as portfolios_router
from apps.api.routers.regimes import router as regimes_router

__all__ = [
    "analytics_router",
    "anomalies_router",
    "forecasting_router",
    "health_router",
    "market_router",
    "portfolios_router",
    "regimes_router",
]
