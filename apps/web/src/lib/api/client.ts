import type {
  AnomaliesResponse,
  AnomalySummaryResponse,
  ApiErrorPayload,
  BenchmarkMetricsResponse,
  CorporateActionsResponse,
  CorrelationMatrixResponse,
  DrawdownResponse,
  ForecastComparisonResponse,
  ForecastEvaluationResponse,
  HealthResponse,
  LatestForecastResponse,
  MarketHistoryResponse,
  MarketOverviewResponse,
  PerformanceMetricsResponse,
  PortfolioAnalyzeRequest,
  PortfolioAnalyzeResponse,
  PortfolioCompareRequest,
  PortfolioCompareResponse,
  PortfolioValidationResponse,
  ReadinessResponse,
  RegimeHistoryResponse,
  RegimeSummaryResponse,
  RiskMetricsResponse,
  TickerListResponse,
} from "@/types/api";

const DEFAULT_API_BASE = "http://127.0.0.1:8000/api/v1";

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  return (configured || DEFAULT_API_BASE).replace(/\/+$/, "");
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly requestId: string | null;
  readonly isStorageUnavailable: boolean;
  readonly isNetworkError: boolean;

  constructor(options: {
    message: string;
    status: number;
    errorCode: string;
    requestId?: string | null;
    isNetworkError?: boolean;
  }) {
    super(options.message);
    this.name = "ApiClientError";
    this.status = options.status;
    this.errorCode = options.errorCode;
    this.requestId = options.requestId ?? null;
    this.isStorageUnavailable = options.status === 503 || options.errorCode === "storage_unavailable";
    this.isNetworkError = Boolean(options.isNetworkError);
  }
}

interface CacheEntry {
  expiresAt: number;
  data: unknown;
}

const DEFAULT_CLIENT_TTL_MS = 15_000;
const responseCache = new Map<string, CacheEntry>();

export function clearApiClientCache(): void {
  responseCache.clear();
}

export interface RequestOptions {
  signal?: AbortSignal;
  bypassCache?: boolean;
}

export interface DateRangeParams {
  startDate?: string;
  endDate?: string;
}

function buildUrl(
  path: string,
  params?: Record<string, string | number | undefined | null>,
): string {
  const url = new URL(`${getApiBaseUrl()}${path}`);
  if (params) {
    for (const [key, val] of Object.entries(params)) {
      if (val !== undefined && val !== null && val !== "") {
        url.searchParams.set(key, String(val));
      }
    }
  }
  return url.toString();
}

async function executeRequest<T>(
  cacheKey: string,
  init: RequestInit,
  url: string,
  options: RequestOptions = {},
): Promise<T> {
  const { signal, bypassCache = false } = options;
  const now = Date.now();
  if (!bypassCache) {
    const cached = responseCache.get(cacheKey);
    if (cached && cached.expiresAt > now) {
      return cached.data as T;
    }
  }

  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiClientError({
      message:
        "Unable to reach the FastAPI backend. Ensure Uvicorn is running and reachable at the configured API URL.",
      status: 0,
      errorCode: "network_unreachable",
      isNetworkError: true,
    });
  }

  if (!response.ok) {
    let payload: ApiErrorPayload | null = null;
    try {
      payload = (await response.json()) as ApiErrorPayload;
    } catch {
      payload = null;
    }
    throw new ApiClientError({
      message: payload?.message || `Backend request failed (HTTP ${response.status}).`,
      status: response.status,
      errorCode: payload?.error || `http_${response.status}`,
      requestId: payload?.request_id ?? response.headers.get("X-Request-ID"),
    });
  }

  const data = (await response.json()) as T;
  responseCache.set(cacheKey, { data, expiresAt: now + DEFAULT_CLIENT_TTL_MS });
  return data;
}

async function apiGet<T>(url: string, options: RequestOptions = {}): Promise<T> {
  return executeRequest<T>(url, { method: "GET" }, url, options);
}

async function apiPost<T>(url: string, body: unknown, options: RequestOptions = {}): Promise<T> {
  const serialized = JSON.stringify(body);
  return executeRequest<T>(`POST:${url}:${serialized}`, { method: "POST", body: serialized }, url, options);
}

export function fetchHealth(options?: RequestOptions): Promise<HealthResponse> {
  return apiGet<HealthResponse>(buildUrl("/health"), { ...options, bypassCache: true });
}

export function fetchReadiness(options?: RequestOptions): Promise<ReadinessResponse> {
  return apiGet<ReadinessResponse>(buildUrl("/health/readiness"), {
    ...options,
    bypassCache: true,
  });
}

export function fetchTickers(options?: RequestOptions): Promise<TickerListResponse> {
  return apiGet<TickerListResponse>(buildUrl("/market/tickers"), options);
}

export function fetchMarketOverview(options?: RequestOptions): Promise<MarketOverviewResponse> {
  return apiGet<MarketOverviewResponse>(buildUrl("/market/overview"), options);
}

export function fetchMarketHistory(
  ticker: string,
  params: DateRangeParams & { limit?: number; offset?: number } = {},
  options?: RequestOptions,
): Promise<MarketHistoryResponse> {
  const url = buildUrl(`/market/${encodeURIComponent(ticker)}/history`, {
    start_date: params.startDate,
    end_date: params.endDate,
    limit: params.limit ?? 500,
    offset: params.offset ?? 0,
  });
  return apiGet<MarketHistoryResponse>(url, options);
}

export function fetchCorporateActions(
  ticker: string,
  params: DateRangeParams = {},
  options?: RequestOptions,
): Promise<CorporateActionsResponse> {
  const url = buildUrl(`/market/${encodeURIComponent(ticker)}/corporate-actions`, {
    start_date: params.startDate,
    end_date: params.endDate,
  });
  return apiGet<CorporateActionsResponse>(url, options);
}

export function fetchPerformance(
  ticker: string,
  params: DateRangeParams = {},
  options?: RequestOptions,
): Promise<PerformanceMetricsResponse> {
  const url = buildUrl(`/analytics/${encodeURIComponent(ticker)}/performance`, {
    start_date: params.startDate,
    end_date: params.endDate,
  });
  return apiGet<PerformanceMetricsResponse>(url, options);
}

export function fetchRisk(
  ticker: string,
  params: DateRangeParams = {},
  options?: RequestOptions,
): Promise<RiskMetricsResponse> {
  const url = buildUrl(`/analytics/${encodeURIComponent(ticker)}/risk`, {
    start_date: params.startDate,
    end_date: params.endDate,
  });
  return apiGet<RiskMetricsResponse>(url, options);
}

export function fetchBenchmark(
  ticker: string,
  params: DateRangeParams & { benchmark?: string } = {},
  options?: RequestOptions,
): Promise<BenchmarkMetricsResponse> {
  const url = buildUrl(`/analytics/${encodeURIComponent(ticker)}/benchmark`, {
    benchmark: params.benchmark ?? "SPY",
    start_date: params.startDate,
    end_date: params.endDate,
  });
  return apiGet<BenchmarkMetricsResponse>(url, options);
}

export function fetchCorrelation(
  params: DateRangeParams & { tickers?: string[]; rollingWindow?: number } = {},
  options?: RequestOptions,
): Promise<CorrelationMatrixResponse> {
  const url = buildUrl("/analytics/correlation", {
    tickers: params.tickers && params.tickers.length > 0 ? params.tickers.join(",") : undefined,
    start_date: params.startDate,
    end_date: params.endDate,
    rolling_window: params.rollingWindow,
  });
  return apiGet<CorrelationMatrixResponse>(url, options);
}

export function fetchDrawdown(
  ticker: string,
  params: DateRangeParams & { maxPoints?: number } = {},
  options?: RequestOptions,
): Promise<DrawdownResponse> {
  const url = buildUrl(`/analytics/${encodeURIComponent(ticker)}/drawdown`, {
    start_date: params.startDate,
    end_date: params.endDate,
    max_points: params.maxPoints ?? 500,
  });
  return apiGet<DrawdownResponse>(url, options);
}

export function fetchLatestForecast(
  ticker: string,
  options?: RequestOptions,
): Promise<LatestForecastResponse> {
  return apiGet<LatestForecastResponse>(
    buildUrl(`/forecasting/${encodeURIComponent(ticker)}/latest`),
    options,
  );
}

export function fetchForecastEvaluation(
  ticker: string,
  options?: RequestOptions,
): Promise<ForecastEvaluationResponse> {
  return apiGet<ForecastEvaluationResponse>(
    buildUrl(`/forecasting/${encodeURIComponent(ticker)}/evaluation`),
    options,
  );
}

export function fetchForecastComparison(
  tickers?: string[],
  options?: RequestOptions,
): Promise<ForecastComparisonResponse> {
  const url = buildUrl("/forecasting/comparison", {
    tickers: tickers && tickers.length > 0 ? tickers.join(",") : undefined,
  });
  return apiGet<ForecastComparisonResponse>(url, options);
}

export function fetchAnomalies(
  params: DateRangeParams & {
    ticker?: string;
    anomalyType?: string;
    minSeverity?: number;
    limit?: number;
    offset?: number;
  } = {},
  options?: RequestOptions,
): Promise<AnomaliesResponse> {
  const url = buildUrl("/anomalies", {
    ticker: params.ticker,
    start_date: params.startDate,
    end_date: params.endDate,
    anomaly_type: params.anomalyType,
    min_severity: params.minSeverity,
    limit: params.limit ?? 100,
    offset: params.offset ?? 0,
  });
  return apiGet<AnomaliesResponse>(url, options);
}

export function fetchAnomalySummary(options?: RequestOptions): Promise<AnomalySummaryResponse> {
  return apiGet<AnomalySummaryResponse>(buildUrl("/anomalies/summary"), options);
}

export function fetchRegimeHistory(
  ticker: string,
  params: DateRangeParams & { limit?: number; offset?: number } = {},
  options?: RequestOptions,
): Promise<RegimeHistoryResponse> {
  const url = buildUrl(`/regimes/${encodeURIComponent(ticker)}/history`, {
    start_date: params.startDate,
    end_date: params.endDate,
    limit: params.limit ?? 500,
    offset: params.offset ?? 0,
  });
  return apiGet<RegimeHistoryResponse>(url, options);
}

export function fetchRegimeSummary(
  ticker: string,
  options?: RequestOptions,
): Promise<RegimeSummaryResponse> {
  return apiGet<RegimeSummaryResponse>(
    buildUrl(`/regimes/${encodeURIComponent(ticker)}/summary`),
    options,
  );
}

export function validatePortfolio(
  payload: PortfolioAnalyzeRequest,
  options?: RequestOptions,
): Promise<PortfolioValidationResponse> {
  return apiPost<PortfolioValidationResponse>(
    buildUrl("/portfolios/validate"),
    payload,
    { ...options, bypassCache: true },
  );
}

export function analyzePortfolio(
  payload: PortfolioAnalyzeRequest,
  options?: RequestOptions,
): Promise<PortfolioAnalyzeResponse> {
  return apiPost<PortfolioAnalyzeResponse>(buildUrl("/portfolios/analyze"), payload, options);
}

export function comparePortfolios(
  payload: PortfolioCompareRequest,
  options?: RequestOptions,
): Promise<PortfolioCompareResponse> {
  return apiPost<PortfolioCompareResponse>(buildUrl("/portfolios/compare"), payload, options);
}
