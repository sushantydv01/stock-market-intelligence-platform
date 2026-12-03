export interface ApiErrorPayload {
  error: string;
  message: string;
  timestamp: string;
  path: string;
  request_id?: string | null;
  details?: Array<Record<string, unknown>> | null;
}

export interface HealthResponse {
  status: "ok";
  app_name: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface ComponentReadiness {
  available: boolean;
  required: boolean;
  detail: string;
  record_count?: number | null;
}

export interface ReadinessResponse {
  status: "ready" | "degraded" | "not_ready";
  api_running: boolean;
  database_accessible: boolean;
  market_data_available: boolean;
  analytical_storage_available: boolean;
  features_available: boolean;
  forecasting_artifacts_available: boolean;
  serialized_model_artifacts_available: boolean;
  timestamp: string;
  components: Record<string, ComponentReadiness>;
}

export interface TickerAvailabilityItem {
  ticker: string;
  row_count: number;
  earliest_date: string;
  latest_date: string;
}

export interface TickerListResponse {
  count: number;
  tickers: TickerAvailabilityItem[];
}

export interface MarketOverviewItem {
  ticker: string;
  latest_date: string;
  latest_adj_close: number;
  latest_raw_close: number;
  daily_adj_close_change: number | null;
  daily_adj_close_pct_change: number | null;
  daily_raw_close_change: number | null;
  daily_raw_close_pct_change: number | null;
  volume: number;
  coverage_start_date: string;
  coverage_end_date: string;
  trading_days: number;
}

export interface MarketOverviewResponse {
  as_of_date: string | null;
  count: number;
  instruments: MarketOverviewItem[];
}

export interface OHLCVBar {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  adj_close: number;
  volume: number;
}

export interface MarketHistoryResponse {
  ticker: string;
  interval: string;
  total_rows: number;
  limit: number;
  offset: number;
  start_date: string | null;
  end_date: string | null;
  records: OHLCVBar[];
}

export interface CorporateActionItem {
  ticker: string;
  effective_date: string;
  dividend_amount: number | null;
  stock_split_ratio: number | null;
  source: string;
}

export interface CorporateActionsResponse {
  ticker: string;
  count: number;
  events: CorporateActionItem[];
}

export interface PerformanceMetricsResponse {
  ticker: string;
  price_basis: string;
  start_date: string;
  end_date: string;
  trading_days: number;
  return_observations: number;
  cumulative_total_return: number | null;
  cagr: number | null;
  annualized_volatility: number | null;
  mean_daily_return: number | null;
  median_daily_return: number | null;
  annualized_arithmetic_return: number | null;
  geometric_mean_daily_return: number | null;
  ytd_return: number | null;
  best_day_date: string | null;
  best_day_return: number | null;
  worst_day_date: string | null;
  worst_day_return: number | null;
  positive_day_pct: number | null;
  average_gain: number | null;
  average_loss: number | null;
  gain_loss_ratio: number | null;
  period_returns: Record<string, number | null>;
}

export interface RiskMetricsResponse {
  ticker: string;
  price_basis: string;
  risk_free_source: string | null;
  risk_free_coverage_pct: number;
  start_date: string;
  end_date: string;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  calmar_ratio: number | null;
  annualized_volatility: number | null;
  downside_volatility: number | null;
  upside_volatility: number | null;
  max_drawdown: number | null;
  max_drawdown_date: string | null;
  average_drawdown: number | null;
  average_underwater_drawdown: number | null;
  longest_drawdown_days: number;
  max_recovery_days: number | null;
  pct_time_underwater: number | null;
  var_90: number | null;
  var_95: number | null;
  var_99: number | null;
  cvar_90: number | null;
  cvar_95: number | null;
  cvar_99: number | null;
  worst_5d_return: number | null;
  worst_20d_return: number | null;
  current_vol_percentile: number | null;
}

export interface BenchmarkMetricsResponse {
  ticker: string;
  benchmark: string;
  risk_free_source: string | null;
  start_date: string;
  end_date: string;
  aligned_observations: number;
  beta: number | null;
  jensens_alpha: number | null;
  correlation: number | null;
  tracking_error: number | null;
  information_ratio: number | null;
  relative_cumulative_return: number | null;
  annualized_excess_return_vs_benchmark: number | null;
  downside_beta: number | null;
  upside_beta: number | null;
  downside_correlation: number | null;
  upside_correlation: number | null;
}

export interface RollingCorrelationPoint {
  date: string;
  values: Record<string, number | null>;
}

export interface CorrelationMatrixResponse {
  tickers: string[];
  return_basis: string;
  start_date: string;
  end_date: string;
  aligned_observations: number;
  pearson: Record<string, Record<string, number | null>>;
  spearman: Record<string, Record<string, number | null>>;
  rolling_window_days: number | null;
  rolling_series: RollingCorrelationPoint[] | null;
  note: string;
}

export interface DrawdownPoint {
  date: string;
  drawdown: number;
  wealth_index: number;
  is_underwater: boolean;
  drawdown_duration_days: number;
}

export interface DrawdownEpisodeItem {
  episode_id: number;
  peak_date: string;
  trough_date: string;
  recovery_date: string | null;
  max_drawdown: number;
  peak_to_trough_days: number;
  recovery_days: number | null;
  total_duration_days: number;
  recovered: boolean;
}

export interface DrawdownResponse {
  ticker: string;
  start_date: string;
  end_date: string;
  total_observations: number;
  returned_points: number;
  max_drawdown: number | null;
  max_drawdown_date: string | null;
  average_drawdown: number | null;
  longest_drawdown_days: number;
  max_recovery_days: number | null;
  pct_time_underwater: number | null;
  episodes: DrawdownEpisodeItem[];
  series: DrawdownPoint[];
}

export interface ForecastEvaluationMetricItem {
  ticker: string;
  model: string;
  split: string;
  train_obs: number;
  test_obs: number;
  purge_gap_sessions: number;
  train_end_date: string;
  test_start_date: string;
  test_end_date: string;
  mae: number | null;
  rmse: number | null;
  r2_oos: number | null;
  directional_accuracy: number | null;
  mean_prediction: number | null;
  mean_realized: number | null;
  prediction_bias: number | null;
  selected_ridge_alpha: number | null;
  selected_rf_max_depth: number | null;
}

export interface BaselineComparisonItem {
  model: string;
  rmse: number;
  mae: number;
  r2_oos: number;
  directional_accuracy: number;
  rmse_vs_zero_diff: number;
  rmse_vs_hist_mean_diff: number;
  beats_zero_rmse: boolean;
  beats_hist_mean_rmse: boolean;
}

export interface LatestForecastResponse {
  ticker: string;
  available: boolean;
  status: "available" | "unavailable";
  forecast_horizon_sessions: number;
  prediction_date: string | null;
  predicted_5d_return: number | null;
  model_name: string | null;
  model_metadata: Record<string, unknown>;
  evaluation_metrics: ForecastEvaluationMetricItem[];
  reason: string | null;
  disclaimer: string;
}

export interface ForecastEvaluationResponse {
  ticker: string;
  forecast_horizon_sessions: number;
  test_sample_size: number;
  evaluation_start_date: string;
  evaluation_end_date: string;
  purge_gap_sessions: number;
  models: ForecastEvaluationMetricItem[];
  baseline_comparisons: BaselineComparisonItem[];
  disclaimer: string;
}

export interface ForecastComparisonResponse {
  tickers: string[];
  forecast_horizon_sessions: number;
  results: ForecastEvaluationMetricItem[];
  disclaimer: string;
}

export type AnomalyCategory =
  | "return_outlier"
  | "volume_spike"
  | "volatility_spike"
  | "price_range_outlier";

export interface AnomalyEventItem {
  ticker: string;
  date: string;
  anomaly_type: string;
  observed_metric: number;
  historical_comparison: number;
  severity_score: number;
  explanation: string;
}

export interface AnomaliesResponse {
  total_count: number;
  limit: number;
  offset: number;
  events: AnomalyEventItem[];
  disclaimer: string;
}

export interface AnomalyTickerSummaryItem {
  ticker: string;
  total_anomalies: number;
  counts_by_type: Record<string, number>;
}

export interface AnomalySummaryResponse {
  total_anomalies: number;
  tickers: AnomalyTickerSummaryItem[];
  disclaimer: string;
}

export interface RegimeHistoryPoint {
  date: string;
  split: string;
  vol_20d: number | null;
  ret_1d: number | null;
  regime: string | null;
}

export interface RegimeHistoryResponse {
  ticker: string;
  total_rows: number;
  limit: number;
  offset: number;
  low_vol_threshold: number;
  high_vol_threshold: number;
  records: RegimeHistoryPoint[];
  disclaimer: string;
}

export interface RegimeStatsItem {
  regime: string;
  days: number;
  pct_of_sample: number;
  mean_daily_return: number | null;
  annualized_return_approx: number | null;
  realized_annualized_vol: number | null;
  avg_spell_days: number;
  max_spell_days: number;
  self_transition_prob: number;
}

export interface RegimeSummaryResponse {
  ticker: string;
  low_vol_threshold: number;
  high_vol_threshold: number;
  regimes: RegimeStatsItem[];
  transition_matrix: Record<string, Record<string, number>>;
  disclaimer: string;
}

export type RebalancingStrategy = "buy_and_hold" | "monthly" | "quarterly" | "annual";

export interface PortfolioAllocationInput {
  ticker: string;
  weight: number;
}

export interface PortfolioAnalyzeRequest {
  name?: string;
  allocations: PortfolioAllocationInput[];
  start_date?: string;
  end_date?: string;
  initial_capital?: number;
  rebalancing_strategy?: RebalancingStrategy;
  benchmark?: string;
  max_points?: number;
}

export interface PortfolioCompareItemRequest {
  name: string;
  allocations: PortfolioAllocationInput[];
}

export interface PortfolioCompareRequest {
  portfolios: PortfolioCompareItemRequest[];
  start_date?: string;
  end_date?: string;
  initial_capital?: number;
  rebalancing_strategy?: RebalancingStrategy;
  benchmark?: string;
  max_points?: number;
}

export interface TickerCoverageItem {
  ticker: string;
  available: boolean;
  earliest_date: string | null;
  latest_date: string | null;
  rows_in_window: number;
  missing_dates_in_union: number;
}

export interface PortfolioValidationResponse {
  valid: boolean;
  errors: string[];
  warnings: string[];
  tickers: string[];
  total_weight: number;
  requested_start_date: string | null;
  requested_end_date: string | null;
  effective_start_date: string | null;
  effective_end_date: string | null;
  common_trading_days: number;
  union_trading_days: number;
  excluded_dates_count: number;
  excluded_dates_sample: string[];
  benchmark: string;
  benchmark_available: boolean;
  ticker_coverage: TickerCoverageItem[];
}

export interface PortfolioPerformanceSummary {
  initial_value: number;
  latest_value: number;
  absolute_gain_loss: number;
  cumulative_return: number;
  cagr: number | null;
  annualized_arithmetic_return: number | null;
  annualized_volatility: number | null;
  best_day_date: string | null;
  best_day_return: number | null;
  worst_day_date: string | null;
  worst_day_return: number | null;
  positive_day_pct: number | null;
  max_drawdown: number | null;
  max_drawdown_date: string | null;
  max_recovery_days: number | null;
  longest_drawdown_days: number;
}

export interface PortfolioRiskSummary {
  risk_free_source: string | null;
  risk_free_coverage_pct: number;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  calmar_ratio: number | null;
  treynor_ratio: number | null;
  annualized_volatility: number | null;
  downside_volatility: number | null;
  upside_volatility: number | null;
  var_90: number | null;
  var_95: number | null;
  var_99: number | null;
  cvar_90: number | null;
  cvar_95: number | null;
  cvar_99: number | null;
  worst_5d_return: number | null;
  worst_20d_return: number | null;
  max_drawdown: number | null;
  average_drawdown: number | null;
  pct_time_underwater: number | null;
  current_vol_percentile: number | null;
}

export interface PortfolioBenchmarkSummary {
  benchmark: string;
  available: boolean;
  latest_value: number | null;
  cumulative_return: number | null;
  cagr: number | null;
  annualized_volatility: number | null;
  max_drawdown: number | null;
  relative_cumulative_return: number | null;
  annualized_excess_return_vs_benchmark: number | null;
  beta: number | null;
  jensens_alpha: number | null;
  correlation: number | null;
  tracking_error: number | null;
  information_ratio: number | null;
  note: string;
}

export interface AssetAllocationBreakdownItem {
  ticker: string;
  target_weight: number;
  current_weight: number;
  weight_drift: number;
  initial_units: number;
  latest_units: number;
  initial_value: number;
  latest_value: number;
  asset_cumulative_return: number;
  contribution_dollar: number;
  contribution_return: number;
  contribution_share_of_gain: number | null;
}

export interface PortfolioSeriesPoint {
  date: string;
  portfolio_value: number;
  benchmark_value: number | null;
  portfolio_index: number;
  benchmark_index: number | null;
  drawdown: number;
  rolling_vol_20d: number | null;
  rolling_corr_60d: number | null;
}

export interface PortfolioMethodologyMetadata {
  price_basis: string;
  rebalancing_strategy: RebalancingStrategy;
  rebalancing_convention: string;
  rebalance_count: number;
  rebalance_dates_sample: string[];
  total_turnover: number;
  reconciliation_dollar_diff: number;
  reconciliation_return_diff: number;
  excludes_transaction_costs: boolean;
  excludes_taxes_and_slippage: boolean;
  disclaimer: string;
}

export interface DrawdownEpisodeItemPortfolio {
  episode_id: number;
  peak_date: string;
  trough_date: string;
  recovery_date: string | null;
  max_drawdown: number;
  peak_to_trough_days: number;
  recovery_days: number | null;
  total_duration_days: number;
  recovered: boolean;
}

export interface PortfolioAnalyzeResponse {
  portfolio_name: string;
  initial_capital: number;
  effective_start_date: string;
  effective_end_date: string;
  common_trading_days: number;
  excluded_dates_count: number;
  validation: PortfolioValidationResponse;
  performance: PortfolioPerformanceSummary;
  risk: PortfolioRiskSummary;
  benchmark: PortfolioBenchmarkSummary;
  allocations: AssetAllocationBreakdownItem[];
  episodes: DrawdownEpisodeItemPortfolio[];
  series: PortfolioSeriesPoint[];
  methodology: PortfolioMethodologyMetadata;
}

export interface PortfolioComparisonItem {
  name: string;
  allocations: AssetAllocationBreakdownItem[];
  performance: PortfolioPerformanceSummary;
  risk: PortfolioRiskSummary;
  benchmark_relative_return: number | null;
  value_series: Array<{ date: string; value: number; index: number }>;
}

export interface PortfolioCompareResponse {
  initial_capital: number;
  rebalancing_strategy: RebalancingStrategy;
  benchmark: string;
  effective_start_date: string;
  effective_end_date: string;
  common_trading_days: number;
  excluded_dates_count: number;
  benchmark_summary: PortfolioBenchmarkSummary;
  portfolios: PortfolioComparisonItem[];
  disclaimer: string;
}
