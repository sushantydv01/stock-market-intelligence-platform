"""Tests for health, readiness, CORS, caching headers, and error sanitization."""

from __future__ import annotations

from pathlib import Path

import pytest
from apps.api.config import APISettings
from apps.api.main import create_app
from fastapi.testclient import TestClient
from tests.api.conftest import SyntheticWorkspace, build_synthetic_workspace


def test_health_and_request_headers(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "timestamp" in body
    assert "X-Request-ID" in resp.headers
    assert "X-Process-Time-Ms" in resp.headers


def test_readiness_ready_and_degraded_modes(tmp_path: Path) -> None:
    ws = build_synthetic_workspace(tmp_path, include_eval_csvs=True)
    with TestClient(create_app(ws.settings)) as client:
        resp = client.get("/api/v1/health/readiness")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ready"
        assert data["database_accessible"] is True
        assert data["market_data_available"] is True
        assert data["forecasting_artifacts_available"] is True
        assert data["serialized_model_artifacts_available"] is False

    # Removing optional evaluation CSV switches status cleanly to degraded without crashing
    (ws.reports_dir / "model_evaluation" / "forecast_metrics.csv").unlink()
    with TestClient(create_app(ws.settings)) as client:
        resp = client.get("/api/v1/health/readiness")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "degraded"
        assert data["forecasting_artifacts_available"] is False


def test_missing_duckdb_returns_503_without_path_leaks(tmp_path: Path) -> None:
    secret_sub = tmp_path / "private_secret_dir"
    secret_sub.mkdir()
    settings = APISettings(
        data_dir=secret_sub,
        reports_dir=tmp_path / "reports",
        models_dir=tmp_path / "models",
    )
    with TestClient(create_app(settings)) as client:
        ready_resp = client.get("/api/v1/health/readiness")
        assert ready_resp.status_code == 200
        assert ready_resp.json()["status"] == "not_ready"
        assert ready_resp.json()["database_accessible"] is False

        mkt_resp = client.get("/api/v1/market/overview")
        assert mkt_resp.status_code == 503
        payload = mkt_resp.json()
        assert payload["error"] == "storage_unavailable"
        assert "private_secret_dir" not in mkt_resp.text

        port_resp = client.post(
            "/api/v1/portfolios/analyze",
            json={"allocations": [{"ticker": "AAPL", "weight": 1.0}]},
        )
        assert port_resp.status_code == 503
        assert port_resp.json()["error"] == "storage_unavailable"
        assert "private_secret_dir" not in port_resp.text


def test_unexpected_exception_sanitized_as_500(workspace: SyntheticWorkspace) -> None:
    app = create_app(workspace.settings)

    @app.get("/api/v1/_boom")
    def _boom() -> None:
        raise RuntimeError("/Users/sensitive/secret/traceback_detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        resp = client.get("/api/v1/_boom")
        assert resp.status_code == 500
        body = resp.json()
        assert body["error"] == "internal_server_error"
        assert "traceback_detail" not in resp.text
        assert "Traceback" not in resp.text


def test_cors_allowed_origin_and_wildcard_rejection() -> None:
    with pytest.raises(ValueError, match="Wildcard"):
        APISettings(cors_origins=["*"])


def test_cors_preflight_allows_configured_frontend(api_client: TestClient) -> None:
    resp = api_client.options(
        "/api/v1/market/overview",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"
