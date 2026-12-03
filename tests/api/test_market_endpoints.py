"""Tests for /api/v1/market/* endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_tickers(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/market/tickers")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 3
    tickers = [item["ticker"] for item in body["tickers"]]
    assert tickers == ["AAPL", "MSFT", "SPY"]
    assert all(item["row_count"] == 160 for item in body["tickers"])


def test_market_overview_distinguishes_adj_and_raw_close(api_client: TestClient) -> None:
    resp1 = api_client.get("/api/v1/market/overview")
    resp2 = api_client.get("/api/v1/market/overview")
    assert resp1.status_code == 200
    assert resp2.status_code == 200
    assert resp1.json() == resp2.json()

    body = resp1.json()
    assert body["count"] == 3
    aapl = next(i for i in body["instruments"] if i["ticker"] == "AAPL")
    assert aapl["latest_adj_close"] != aapl["latest_raw_close"]
    assert aapl["daily_adj_close_pct_change"] is not None
    assert aapl["daily_raw_close_pct_change"] is not None


def test_market_history_pagination_and_validation(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/market/aapl/history?limit=15&offset=10")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ticker"] == "AAPL"
    assert data["total_rows"] == 160
    assert len(data["records"]) == 15
    assert data["records"][0]["date"] < data["records"][-1]["date"]

    # Date filter validation (start > end -> 400)
    bad_range = api_client.get(
        "/api/v1/market/AAPL/history?start_date=2025-06-01&end_date=2025-01-01"
    )
    assert bad_range.status_code == 400

    # FastAPI query bound validation (limit=-1 -> 422)
    bad_limit = api_client.get("/api/v1/market/AAPL/history?limit=-1")
    assert bad_limit.status_code == 422

    # Unknown ticker -> 404; invalid ticker syntax -> 400
    assert api_client.get("/api/v1/market/NONEXIST/history").status_code == 404
    assert api_client.get("/api/v1/market/BAD$!/history").status_code == 400


def test_corporate_actions_endpoint(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/market/AAPL/corporate-actions")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert body["count"] == 1
    assert body["events"][0]["dividend_amount"] == 0.25
    assert body["events"][0]["stock_split_ratio"] is None

    spy_resp = api_client.get("/api/v1/market/SPY/corporate-actions")
    assert spy_resp.status_code == 200
    assert spy_resp.json()["count"] == 0
