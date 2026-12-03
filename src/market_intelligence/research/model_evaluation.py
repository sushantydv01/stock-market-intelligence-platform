"""End-to-end Milestone 4 pipeline: features, forecasting, anomalies, regimes, and reports."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from market_intelligence.features.feature_pipeline import generate_and_store_features
from market_intelligence.models.anomaly.detector import detect_market_anomalies
from market_intelligence.models.forecasting.explainability import compute_explainability_table
from market_intelligence.models.forecasting.forecasters import evaluate_ticker_forecasters
from market_intelligence.models.forecasting.splits import build_chronological_splits
from market_intelligence.models.regimes.detector import classify_volatility_regimes
from market_intelligence.research.model_charts import generate_model_evaluation_charts
from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.storage.parquet_store import ParquetMarketStore
from market_intelligence.validation.market_data_validation import normalize_date_series


def _build_feature_inventory(feature_cols: list[str], feature_df: pd.DataFrame) -> pd.DataFrame:
    group_map = {
        "ret_": "returns",
        "vol_": "volatility",
        "downside_vol": "volatility",
        "price_to_sma": "technical",
        "sma_ratio": "technical",
        "momentum_": "technical",
        "rsi_": "technical",
        "drawdown_": "technical",
        "dist_from_": "technical",
        "volume_": "volume",
        "relative_volume": "volume",
        "abs_ret_volume": "volume",
        "intraday_range": "volume",
        "spy_": "benchmark",
        "rel_": "benchmark",
        "rolling_beta": "benchmark",
        "rolling_corr": "benchmark",
    }
    rows: list[dict[str, object]] = []
    for col in feature_cols:
        cat = "other"
        for prefix, cname in group_map.items():
            if col.startswith(prefix):
                cat = cname
                break
        s = pd.to_numeric(feature_df[col], errors="coerce")
        rows.append(
            {
                "feature": col,
                "category": cat,
                "causal_guarantee": "Uses only observations <= t",
                "non_null_count": int(s.notna().sum()),
                "null_count": int(s.isna().sum()),
                "mean": float(s.mean()) if s.notna().any() else float("nan"),
                "std": float(s.std(ddof=1)) if s.notna().sum() >= 2 else float("nan"),
            }
        )
    return pd.DataFrame(rows)


def _build_baseline_comparison(forecast_metrics_df: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for ticker, grp in forecast_metrics_df.groupby("ticker", sort=True):
        by_m = grp.set_index("model")
        zero_rmse = float(by_m.loc["zero_return_baseline", "rmse"])
        zero_mae = float(by_m.loc["zero_return_baseline", "mae"])
        mean_rmse = float(by_m.loc["historical_mean_baseline", "rmse"])
        mean_mae = float(by_m.loc["historical_mean_baseline", "mae"])

        for _, r in grp.iterrows():
            rmse = float(r["rmse"])
            mae = float(r["mae"])
            rows.append(
                {
                    "ticker": ticker,
                    "model": r["model"],
                    "rmse": rmse,
                    "mae": mae,
                    "r2_oos": float(r["r2_oos"]),
                    "directional_accuracy": float(r["directional_accuracy"]),
                    "rmse_vs_zero_diff": rmse - zero_rmse,
                    "rmse_vs_hist_mean_diff": rmse - mean_rmse,
                    "mae_vs_zero_diff": mae - zero_mae,
                    "mae_vs_hist_mean_diff": mae - mean_mae,
                    "beats_zero_rmse": bool(rmse < zero_rmse),
                    "beats_hist_mean_rmse": bool(rmse < mean_rmse),
                }
            )
    return pd.DataFrame(rows)


def _render_methodology_md(
    *,
    run_ts: str,
    tickers: list[str],
    feature_cols: list[str],
    purge_days: int,
    n_folds: int,
    test_fraction: float,
) -> str:
    return "\n".join(
        [
            "# Milestone 4 — Feature Engineering, Forecasting, Anomaly & Regime Methodology",
            "",
            f"- **Run Timestamp (UTC):** {run_ts}",
            f"- **Instruments Evaluated:** {', '.join(tickers)}",
            f"- **Causal Features Engineered:** {len(feature_cols)} features",
            "",
            "> **Research Disclaimer:** All forecasting, anomaly, and regime outputs are strictly "
            "for quantitative research and model evaluation. Nothing in this document guarantees "
            "profitable trading or constitutes buy/sell advice.",
            "",
            "## 1. Forecast Target Definition",
            "",
            "- **Target:** Five-trading-session forward adjusted-close return:",
            "  $$Y_t = \\frac{P_{t+5}}{P_t} - 1$$",
            "- Computed strictly per ticker after chronological sorting so target windows never "
            "cross ticker boundaries. Trailing 5 trading sessions without a complete future "
            "horizon are excluded from supervised splits.",
            "",
            "## 2. Leakage-Safe Chronological Evaluation",
            "",
            f"- **Development Walk-Forward Folds:** {n_folds} expanding-window chronological folds "
            "across the initial ~80% development period.",
            f"- **Untouched Held-Out Test Set:** Final ~{int(test_fraction * 100)}% of "
            "supervised observations, kept untouched during hyperparameter selection (`Ridge` "
            "`alpha` and `RandomForest` `max_depth`).",
            f"- **Purge / Embargo Gap:** **{purge_days} trading sessions** between every training "
            "end and validation/test start so overlapping 5-session forward labels cannot leak.",
            "- **Train-Only Preprocessing:** Median `SimpleImputer` and `StandardScaler` are fit "
            "exclusively on each training fold.",
            "",
            "## 3. Models & Baselines",
            "",
            "1. **Zero-Return Baseline:** Predicts `0.0`.",
            "2. **Historical Mean Baseline:** Predicts the training-fold mean 5-day return.",
            "3. **Ridge Regression:** L2-regularized linear model with train-only scaling.",
            "4. **Random Forest Regressor:** Shallow depth-constrained ensemble "
            "(`min_samples_leaf=20`, `n_jobs=1`) sized conservatively for 8 GB unified memory.",
            "",
            "## 4. Anomaly & Regime Methodology",
            "",
            "- **Anomaly Detection:** Strictly causal 60-day trailing robust MAD z-scores "
            "(`shift(1)` baseline, threshold `|z| >= 3.5`) across daily return outliers, 20d "
            "volatility jumps, volume spikes, and intraday price-range outliers.",
            "- **Market Regimes:** Transparent 20-day rolling volatility tertile classification "
            "(`Low Volatility`, `Normal Volatility`, `High Volatility`) using 33rd/67th percentile "
            "thresholds calibrated exclusively on the chronological development window.",
            "",
        ]
    )


def _render_executive_summary_md(
    *,
    run_ts: str,
    baseline_comp_df: pd.DataFrame,
    feature_importance_df: pd.DataFrame,
    anomalies_df: pd.DataFrame,
    regime_summary_df: pd.DataFrame,
) -> str:
    lines = [
        "# Milestone 4 — ML Forecasting, Anomaly & Regime Evaluation Summary",
        "",
        f"- **Generated At (UTC):** {run_ts}",
        (
            "- **Primary Target:** Five-trading-session forward adjusted-close return "
            "($P_{t+5}/P_t - 1$)"
        ),
        "- **Hardware Profile:** CPU-only lightweight scikit-learn execution (8 GB RAM safe)",
        "",
        "> **Honesty & Non-Advisory Note:** Five-day equity return forecasting has low "
        "signal-to-noise ratio. Negative out-of-sample $R^2$ values are reported explicitly "
        "whenever models fail to outperform simple baselines.",
        "",
        "## 1. Held-Out Test Set Performance vs. Baselines",
        "",
        (
            "| Ticker | Model | RMSE (%) | MAE (%) | OOS R^2 | Dir. Acc | "
            "Beats Zero RMSE | Beats Mean RMSE |"
        ),
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for _, r in baseline_comp_df.iterrows():
        lines.append(
            f"| {r['ticker']} | {r['model']} | {r['rmse'] * 100:.3f}% | "
            f"{r['mae'] * 100:.3f}% | {r['r2_oos']:.4f} | "
            f"{r['directional_accuracy'] * 100:.2f}% | {r['beats_zero_rmse']} | "
            f"{r['beats_hist_mean_rmse']} |"
        )

    lines.extend(["", "## 2. Top Features by Held-Out Random Forest Permutation Importance", ""])
    for t, grp in feature_importance_df.groupby("ticker", sort=True):
        top3 = grp.sort_values("rf_perm_importance_mean", ascending=False).head(3)
        feat_str = ", ".join(
            f"`{r['feature']}` ({r['rf_perm_importance_mean']:.5f})" for _, r in top3.iterrows()
        )
        lines.append(f"- **{t}:** {feat_str}")
    lines.append(
        "- *Note:* Feature importance reflects model sensitivity only, not causal drivers, and "
        "held-out permutation importances near/below zero indicate noisy predictors."
    )

    lines.extend(["", "## 3. Anomaly Detection Summary", ""])
    anom_counts = anomalies_df.groupby(["ticker", "anomaly_type"]).size().unstack(fill_value=0)
    lines.extend(["```text", anom_counts.to_string(), "```", ""])

    lines.extend(
        [
            "## 4. Volatility Regime Summary",
            "",
            (
                "| Ticker | Regime | Days | Share | Ann. Return (Approx) | Realized Ann. Vol | "
                "Avg Spell (d) | Self-Trans Prob |"
            ),
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _, r in regime_summary_df.iterrows():
        lines.append(
            f"| {r['ticker']} | {r['regime']} | {int(r['days'])} | "
            f"{r['pct_of_sample'] * 100:.1f}% | "
            f"{r['annualized_return_approx'] * 100:.2f}% | "
            f"{r['realized_annualized_vol'] * 100:.2f}% | {r['avg_spell_days']:.1f} | "
            f"{r['self_transition_prob']:.3f} |"
        )
    lines.append("")
    return "\n".join(lines)


def run_model_evaluation_pipeline(
    *,
    data_dir: Path = Path("data"),
    reports_dir: Path = Path("reports/model_evaluation"),
    tickers: list[str] | None = None,
    benchmark_ticker: str = "SPY",
    n_folds: int = 4,
    test_fraction: float = 0.20,
    purge_days: int = 5,
) -> dict[str, object]:
    """Run complete Milestone 4 feature, forecasting, anomaly, regime, and reporting flow."""
    data_dir = Path(data_dir)
    reports_dir = Path(reports_dir)
    charts_dir = reports_dir / "charts"
    reports_dir.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)

    run_ts = datetime.now(tz=UTC).isoformat()

    # 1. Generate and store features + 5d forward return target
    feature_df, feature_cols = generate_and_store_features(
        data_dir=data_dir,
        tickers=tickers,
        benchmark_ticker=benchmark_ticker,
        horizon=5,
    )

    parquet_store = ParquetMarketStore(data_dir=data_dir)
    with DuckDBMarketStore(
        db_path=data_dir / "market_intelligence.duckdb",
        parquet_store=parquet_store,
    ) as db:
        db.register_views()
        raw_prices_df = db.get_market_prices(tickers=tickers)

    raw_prices_df["date"] = normalize_date_series(raw_prices_df["date"])
    active_tickers = sorted(feature_df["ticker"].unique().tolist())

    # 2. Walk-forward & held-out evaluation per ticker
    wf_frames: list[pd.DataFrame] = []
    test_frames: list[pd.DataFrame] = []
    pred_frames: list[pd.DataFrame] = []
    imp_frames: list[pd.DataFrame] = []
    regime_series_frames: list[pd.DataFrame] = []
    regime_summary_frames: list[pd.DataFrame] = []
    regime_trans_frames: list[pd.DataFrame] = []

    for ticker in active_tickers:
        t_feat = feature_df[feature_df["ticker"] == ticker].copy()
        # Exclude observations lacking a complete 5-trading-session future target or warm-up NaNs
        t_supervised = (
            t_feat.dropna(subset=["target_fwd_5d_return"])
            .sort_values("date", kind="mergesort")
            .reset_index(drop=True)
        )
        split = build_chronological_splits(
            t_supervised["date"],
            n_folds=n_folds,
            test_fraction=test_fraction,
            purge_days=purge_days,
            min_train_size=min(252, max(60, len(t_supervised) // 3)),
        )
        bundle = evaluate_ticker_forecasters(
            ticker,
            t_supervised,
            feature_cols,
            split,
        )
        wf_frames.append(bundle.walk_forward_df)
        test_frames.append(bundle.test_metrics_df)
        pred_frames.append(bundle.test_predictions_df)
        imp_frames.append(compute_explainability_table(bundle, t_supervised, split.final_test_idx))

        # Market regimes on raw curated ticker prices
        t_raw = raw_prices_df[raw_prices_df["ticker"] == ticker].copy()
        reg_res = classify_volatility_regimes(
            t_raw,
            ticker=ticker,
            train_fraction=1.0 - test_fraction,
            vol_window=20,
        )
        regime_series_frames.append(reg_res.regime_series_df)
        regime_summary_frames.append(reg_res.regime_summary_df)
        regime_trans_frames.append(reg_res.transition_matrix_df)

    walk_forward_df = pd.concat(wf_frames, ignore_index=True)
    forecast_metrics_df = pd.concat(test_frames, ignore_index=True)
    predictions_df = pd.concat(pred_frames, ignore_index=True)
    feature_importance_df = pd.concat(imp_frames, ignore_index=True)
    baseline_comp_df = _build_baseline_comparison(forecast_metrics_df)
    feature_inventory_df = _build_feature_inventory(feature_cols, feature_df)

    # 3. Anomaly detection across curated prices
    anomalies_df = detect_market_anomalies(raw_prices_df)

    regime_series_df = pd.concat(regime_series_frames, ignore_index=True)
    regime_summary_df = pd.concat(regime_summary_frames, ignore_index=True)
    regime_transitions_df = pd.concat(regime_trans_frames, ignore_index=True)

    # 4. Save all CSV deliverables
    feature_inventory_df.to_csv(reports_dir / "feature_inventory.csv", index=False)
    forecast_metrics_df.to_csv(reports_dir / "forecast_metrics.csv", index=False)
    walk_forward_df.to_csv(reports_dir / "walk_forward_results.csv", index=False)
    baseline_comp_df.to_csv(reports_dir / "baseline_comparison.csv", index=False)
    feature_importance_df.to_csv(reports_dir / "feature_importance.csv", index=False)
    predictions_df.to_csv(reports_dir / "prediction_errors.csv", index=False)
    anomalies_df.to_csv(reports_dir / "anomaly_events.csv", index=False)
    regime_summary_df.to_csv(reports_dir / "regime_summary.csv", index=False)
    regime_transitions_df.to_csv(reports_dir / "regime_transitions.csv", index=False)

    # 5. Generate charts and Markdown summaries
    chart_paths = generate_model_evaluation_charts(
        charts_dir=charts_dir,
        forecast_metrics_df=forecast_metrics_df,
        walk_forward_df=walk_forward_df,
        predictions_df=predictions_df,
        feature_importance_df=feature_importance_df,
        anomalies_df=anomalies_df,
        regime_series_df=regime_series_df,
        regime_summary_df=regime_summary_df,
        regime_transitions_df=regime_transitions_df,
    )

    methodology_md = _render_methodology_md(
        run_ts=run_ts,
        tickers=active_tickers,
        feature_cols=feature_cols,
        purge_days=purge_days,
        n_folds=n_folds,
        test_fraction=test_fraction,
    )
    exec_md = _render_executive_summary_md(
        run_ts=run_ts,
        baseline_comp_df=baseline_comp_df,
        feature_importance_df=feature_importance_df,
        anomalies_df=anomalies_df,
        regime_summary_df=regime_summary_df,
    )
    (reports_dir / "methodology.md").write_text(methodology_md, encoding="utf-8")
    (reports_dir / "executive_summary.md").write_text(exec_md, encoding="utf-8")

    return {
        "run_timestamp": run_ts,
        "tickers": active_tickers,
        "feature_count": int(len(feature_cols)),
        "feature_rows": int(len(feature_df)),
        "anomalies_detected": int(len(anomalies_df)),
        "charts_generated": int(len(chart_paths)),
        "reports_dir": str(reports_dir),
    }
