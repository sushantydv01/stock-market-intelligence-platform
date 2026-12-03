"""Tests for /api/v1/forecasting/*, /api/v1/anomalies/*, and /api/v1/regimes/*."""

from __future__ import annotations

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from market_intelligence.models.forecasting import forecasters


def test_forecasting_latest_honest_unavailability_and_no_retrain(
    api_client: TestClient,
    monkeypatch: MonkeyPatch,
) -> None:
    def _forbid_retrain(*args: object, **kwargs: object) -> object:
        raise AssertionError("GET endpoint must never retrain ML models on the fly!")

    monkeypatch.setattr(forecasters, "evaluate_ticker_forecasters", _forbid_retrain)

    resp = api_client.get("/api/v1/forecasting/AAPL/latest")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert body["available"] is False
    assert body["status"] == "unavailable"
    assert body["predicted_5d_return"] is None
    assert body["model_metadata"]["retraining_on_get"] is False
    assert "Do not use as a trading signal" in body["disclaimer"]
    assert len(body["evaluation_metrics"]) == 4


def test_forecasting_evaluation_and_comparison(api_client: TestClient) -> None:
    eval_resp = api_client.get("/api/v1/forecasting/AAPL/evaluation")
    assert eval_resp.status_code == 200
    eval_body = eval_resp.json()
    assert eval_body["ticker"] == "AAPL"
    assert eval_body["purge_gap_sessions"] == 5
    assert len(eval_body["models"]) == 4
    assert len(eval_body["baseline_comparisons"]) == 4

    comp_resp = api_client.get("/api/v1/forecasting/comparison?tickers=AAPL,SPY")
    assert comp_resp.status_code == 200
    comp_body = comp_resp.json()
    assert comp_body["tickers"] == ["AAPL", "SPY"]
    assert len(comp_body["results"]) == 8

    assert api_client.get("/api/v1/forecasting/UNKNOWN/evaluation").status_code == 404


def test_anomalies_detection_filters_and_summary(api_client: TestClient) -> None:
    resp = api_client.get(
        "/api/v1/anomalies?ticker=AAPL&anomaly_type=volume_spike&min_severity=3.5&limit=20"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_count"] >= 1
    assert all(e["ticker"] == "AAPL" for e in body["events"])
    assert all(e["anomaly_type"] == "volume_spike" for e in body["events"])
    assert all(e["severity_score"] >= 3.5 for e in body["events"])
    assert "not represent guaranteed crashes" in body["disclaimer"]

    sum_resp = api_client.get("/api/v1/anomalies/summary")
    assert sum_resp.status_code == 200
    sum_body = sum_resp.json()
    assert sum_body["total_anomalies"] >= body["total_count"]
    assert len(sum_body["tickers"]) >= 1

    # Invalid anomaly_type -> 400
    assert api_client.get("/api/v1/anomalies?anomaly_type=magic").status_code == 400


def test_regimes_history_and_summary(api_client: TestClient) -> None:
    hist_resp = api_client.get("/api/v1/regimes/SPY/history?limit=50&offset=0")
    assert hist_resp.status_code == 200
    hist = hist_resp.json()
    assert hist["ticker"] == "SPY"
    assert hist["total_rows"] == 160
    assert len(hist["records"]) == 50
    assert hist["low_vol_threshold"] < hist["high_vol_threshold"]
    assert "not a predictive market forecast" in hist["disclaimer"]

    sum_resp = api_client.get("/api/v1/regimes/SPY/summary")
    assert sum_resp.status_code == 200
    summary = sum_resp.json()
    assert summary["ticker"] == "SPY"
    assert len(summary["regimes"]) == 3
    for _, probs in summary["transition_matrix"].items():
        row_sum = sum(probs.values())
        assert abs(row_sum - 1.0) < 1e-6 or row_sum == 0.0
