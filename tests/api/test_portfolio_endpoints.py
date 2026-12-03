"""FastAPI tests for Milestone 7 /api/v1/portfolios/* endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def test_portfolio_validate_accepts_valid_and_reports_invalid(api_client: TestClient) -> None:
    ok_resp = api_client.post(
        "/api/v1/portfolios/validate",
        json={
            "allocations": [
                {"ticker": "AAPL", "weight": 0.40},
                {"ticker": "MSFT", "weight": 0.35},
                {"ticker": "SPY", "weight": 0.25},
            ],
            "initial_capital": 10000,
            "rebalancing_strategy": "buy_and_hold",
            "benchmark": "SPY",
        },
    )
    assert ok_resp.status_code == 200
    ok_data = ok_resp.json()
    assert ok_data["valid"] is True
    assert ok_data["common_trading_days"] == 160
    assert ok_data["benchmark_available"] is True

    # Invalid weight sum -> valid=False cleanly on /validate
    bad_resp = api_client.post(
        "/api/v1/portfolios/validate",
        json={
            "allocations": [
                {"ticker": "AAPL", "weight": 0.40},
                {"ticker": "SPY", "weight": 0.40},
            ],
        },
    )
    assert bad_resp.status_code == 200
    assert bad_resp.json()["valid"] is False
    assert any("100.00%" in err for err in bad_resp.json()["errors"])


def test_portfolio_analyze_single_asset_matches_analytics_and_reconciles(
    api_client: TestClient,
) -> None:
    perf_resp = api_client.get("/api/v1/analytics/AAPL/performance")
    assert perf_resp.status_code == 200
    aapl_perf = perf_resp.json()

    port_resp = api_client.post(
        "/api/v1/portfolios/analyze",
        json={
            "name": "100% AAPL Check",
            "allocations": [{"ticker": "AAPL", "weight": 1.0}],
            "initial_capital": 10000,
            "rebalancing_strategy": "buy_and_hold",
            "benchmark": "SPY",
        },
    )
    assert port_resp.status_code == 200
    data = port_resp.json()
    assert data["performance"]["cumulative_return"] == pytest.approx(
        aapl_perf["cumulative_total_return"], abs=1e-9
    )
    assert data["performance"]["cagr"] == pytest.approx(aapl_perf["cagr"], abs=1e-9)
    assert data["methodology"]["reconciliation_dollar_diff"] < 1e-8
    assert data["methodology"]["reconciliation_return_diff"] < 1e-11
    assert data["risk"]["risk_free_source"] == "fred:DGS3MO"


def test_portfolio_analyze_buy_and_hold_vs_monthly_and_errors(api_client: TestClient) -> None:
    payload = {
        "name": "Balanced 3-Asset",
        "allocations": [
            {"ticker": "AAPL", "weight": 0.40},
            {"ticker": "MSFT", "weight": 0.35},
            {"ticker": "SPY", "weight": 0.25},
        ],
        "initial_capital": 10000,
        "rebalancing_strategy": "buy_and_hold",
        "benchmark": "SPY",
        "max_points": 50,
    }
    bh = api_client.post("/api/v1/portfolios/analyze", json=payload).json()
    assert len(bh["series"]) <= 50
    assert bh["methodology"]["rebalance_count"] == 0
    # Weight drift must occur naturally in buy-and-hold
    assert any(abs(a["weight_drift"]) > 1e-6 for a in bh["allocations"])

    payload_mo = {**payload, "rebalancing_strategy": "monthly"}
    mo = api_client.post("/api/v1/portfolios/analyze", json=payload_mo).json()
    assert mo["methodology"]["rebalance_count"] >= 5
    assert mo["methodology"]["total_turnover"] > 0.0
    assert mo["methodology"]["reconciliation_dollar_diff"] < 1e-8

    # Invalid weights on /analyze -> HTTP 400
    bad_w = api_client.post(
        "/api/v1/portfolios/analyze",
        json={"allocations": [{"ticker": "AAPL", "weight": 0.6}, {"ticker": "SPY", "weight": 0.6}]},
    )
    assert bad_w.status_code == 400

    # Unknown ticker on /analyze -> HTTP 404
    missing_t = api_client.post(
        "/api/v1/portfolios/analyze",
        json={"allocations": [{"ticker": "ZZZZ", "weight": 1.0}]},
    )
    assert missing_t.status_code == 404


def test_portfolio_compare_and_cors_post_preflight(api_client: TestClient) -> None:
    preflight = api_client.options(
        "/api/v1/portfolios/analyze",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code == 200
    assert "POST" in preflight.headers.get("access-control-allow-methods", "")

    comp_resp = api_client.post(
        "/api/v1/portfolios/compare",
        json={
            "portfolios": [
                {
                    "name": "Growth Tilt",
                    "allocations": [
                        {"ticker": "AAPL", "weight": 0.40},
                        {"ticker": "MSFT", "weight": 0.35},
                        {"ticker": "SPY", "weight": 0.25},
                    ],
                },
                {
                    "name": "Core Equity",
                    "allocations": [
                        {"ticker": "AAPL", "weight": 0.20},
                        {"ticker": "MSFT", "weight": 0.20},
                        {"ticker": "SPY", "weight": 0.60},
                    ],
                },
            ],
            "initial_capital": 10000,
            "rebalancing_strategy": "buy_and_hold",
            "benchmark": "SPY",
        },
    )
    assert comp_resp.status_code == 200
    body = comp_resp.json()
    assert len(body["portfolios"]) == 2
    assert body["common_trading_days"] == 160
    assert body["portfolios"][0]["name"] == "Growth Tilt"
    assert len(body["portfolios"][0]["value_series"]) == len(body["portfolios"][1]["value_series"])
