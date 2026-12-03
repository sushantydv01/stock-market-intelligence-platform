"""Tests for /api/v1/analytics/* endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_performance_metrics(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/analytics/AAPL/performance")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert body["price_basis"] == "adj_close"
    assert body["trading_days"] == 160
    assert body["return_observations"] == 159
    assert body["cagr"] is not None
    assert body["cumulative_total_return"] is not None
    assert "1m" in body["period_returns"]
    assert body["period_returns"]["1m"] is not None
    # 160 observations < 252 trading days -> 12m trailing return must cleanly serialize as null
    assert body["period_returns"]["12m"] is None


def test_risk_metrics_uses_risk_free_rate(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/analytics/AAPL/risk")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert body["risk_free_source"] == "fred:DGS3MO"
    assert body["risk_free_coverage_pct"] == 1.0
    assert body["sharpe_ratio"] is not None
    assert body["sortino_ratio"] is not None
    assert body["var_95"] < 0
    assert body["cvar_95"] <= body["var_95"]
    assert body["max_drawdown"] < 0


def test_benchmark_metrics(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/analytics/AAPL/benchmark?benchmark=SPY")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert body["benchmark"] == "SPY"
    assert body["aligned_observations"] == 159
    assert body["beta"] is not None
    assert body["jensens_alpha"] is not None
    assert body["downside_beta"] is not None
    assert body["upside_beta"] is not None

    # Unknown benchmark -> 404
    assert api_client.get("/api/v1/analytics/AAPL/benchmark?benchmark=NOPE").status_code == 404


def test_correlation_matrix_and_rolling(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/analytics/correlation?tickers=AAPL,MSFT,SPY&rolling_window=20")
    assert resp.status_code == 200
    body = resp.json()
    assert body["return_basis"] == "adj_close_daily_returns"
    assert body["tickers"] == ["AAPL", "MSFT", "SPY"]
    assert abs(body["pearson"]["AAPL"]["AAPL"] - 1.0) < 1e-9
    assert abs(body["spearman"]["SPY"]["SPY"] - 1.0) < 1e-9
    assert body["rolling_window_days"] == 20
    assert body["rolling_series"] is not None and len(body["rolling_series"]) > 50

    # Single ticker must fail cleanly with 400
    bad = api_client.get("/api/v1/analytics/correlation?tickers=AAPL")
    assert bad.status_code == 400


def test_drawdown_series_downsampling_and_episodes(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/analytics/AAPL/drawdown?max_points=40")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_observations"] == 159
    assert body["returned_points"] <= 40
    assert body["max_drawdown"] < 0
    assert len(body["episodes"]) >= 1
    # Verify max drawdown trough is preserved in downsampled curve
    min_point = min(p["drawdown"] for p in body["series"])
    assert abs(min_point - body["max_drawdown"]) < 1e-9
