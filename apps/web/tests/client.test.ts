import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiClientError,
  analyzePortfolio,
  clearApiClientCache,
  comparePortfolios,
  fetchAnomalies,
  fetchLatestForecast,
  fetchMarketOverview,
  validatePortfolio,
} from "@/lib/api/client";

describe("API client contract and error handling", () => {
  const origFetch = globalThis.fetch;

  afterEach(() => {
    clearApiClientCache();
    globalThis.fetch = origFetch;
    vi.restoreAllMocks();
  });

  it("deduplicates repeated cached GET requests until cache is bypassed", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ as_of_date: "2026-12-03", count: 1, instruments: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await fetchMarketOverview();
    await fetchMarketOverview();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    await fetchMarketOverview({ bypassCache: true });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("maps HTTP 503 responses cleanly to ApiClientError with isStorageUnavailable=true", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: "storage_unavailable",
          message: "Market database is unavailable.",
          timestamp: "2026-12-03T00:00:00Z",
          path: "/api/v1/market/overview",
          request_id: "req-123",
        }),
        { status: 503, headers: { "Content-Type": "application/json" } },
      ),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await expect(fetchMarketOverview()).rejects.toMatchObject({
      name: "ApiClientError",
      status: 503,
      errorCode: "storage_unavailable",
      isStorageUnavailable: true,
      requestId: "req-123",
    });
  });

  it("constructs expected query parameters for anomalies and passes through unavailable forecasts", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ total_count: 0, limit: 50, offset: 0, events: [], disclaimer: "" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ticker: "AAPL",
            available: false,
            status: "unavailable",
            forecast_horizon_sessions: 5,
            prediction_date: null,
            predicted_5d_return: null,
            model_name: null,
            model_metadata: {},
            evaluation_metrics: [],
            reason: "No serialized artifact",
            disclaimer: "Research only",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await fetchAnomalies({ ticker: "AAPL", anomalyType: "price_range_outlier", minSeverity: 4.0, limit: 50 });
    const firstUrl = String(fetchMock.mock.calls[0]?.[0]);
    expect(firstUrl).toContain("ticker=AAPL");
    expect(firstUrl).toContain("anomaly_type=price_range_outlier");
    expect(firstUrl).toContain("min_severity=4");

    const latest = await fetchLatestForecast("AAPL");
    expect(latest.available).toBe(false);
    expect(latest.status).toBe("unavailable");
  });

  it("maps rejected network fetch calls cleanly without crashing", async () => {
    globalThis.fetch = vi.fn().mockRejectedValue(new TypeError("Failed to fetch")) as unknown as typeof fetch;
    await expect(fetchMarketOverview()).rejects.toBeInstanceOf(ApiClientError);
    await expect(fetchMarketOverview()).rejects.toMatchObject({ isNetworkError: true });
  });

  it("sends POST JSON payloads for portfolio validate, analyze, and compare", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ valid: true, errors: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await validatePortfolio({ allocations: [{ ticker: "AAPL", weight: 1 }] });
    await analyzePortfolio({ allocations: [{ ticker: "AAPL", weight: 1 }], initial_capital: 10000 });
    await comparePortfolios({
      portfolios: [
        { name: "A", allocations: [{ ticker: "AAPL", weight: 1 }] },
        { name: "B", allocations: [{ ticker: "SPY", weight: 1 }] },
      ],
    });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain("/portfolios/validate");
    expect(fetchMock.mock.calls[1]?.[1]?.method).toBe("POST");
    expect(String(fetchMock.mock.calls[2]?.[0])).toContain("/portfolios/compare");
  });

  it("propagates AbortError cleanly without wrapping cancelled requests as errors", async () => {
    const controller = new AbortController();
    globalThis.fetch = vi.fn().mockImplementation((_url: string, init?: RequestInit) => {
      return new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          reject(new DOMException("Aborted", "AbortError"));
        });
      });
    }) as unknown as typeof fetch;

    const promise = fetchMarketOverview({ signal: controller.signal, bypassCache: true });
    controller.abort();
    await expect(promise).rejects.toMatchObject({ name: "AbortError" });
  });
});
