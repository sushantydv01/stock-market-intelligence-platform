"""Reproducible Matplotlib charts for Milestone 4 model evaluation, anomalies, and regimes."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

MODEL_COLORS = {
    "zero_return_baseline": "#777777",
    "historical_mean_baseline": "#9c6644",
    "ridge_regression": "#1f4e78",
    "random_forest": "#2e7d32",
}

MODEL_LABELS = {
    "zero_return_baseline": "Zero Baseline",
    "historical_mean_baseline": "Hist Mean",
    "ridge_regression": "Ridge",
    "random_forest": "Random Forest",
}


def _save_fig(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def generate_model_evaluation_charts(
    *,
    charts_dir: Path,
    forecast_metrics_df: pd.DataFrame,
    walk_forward_df: pd.DataFrame,
    predictions_df: pd.DataFrame,
    feature_importance_df: pd.DataFrame,
    anomalies_df: pd.DataFrame,
    regime_series_df: pd.DataFrame,
    regime_summary_df: pd.DataFrame,
    regime_transitions_df: pd.DataFrame,
) -> list[Path]:
    """Generate all 8 required Milestone 4 charts deterministically."""
    charts_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    tickers = sorted(forecast_metrics_df["ticker"].unique().tolist())

    # 1. predicted_vs_realized_5d.png (Held-out test set scatter & time-series for ML models)
    fig, axes = plt.subplots(1, len(tickers), figsize=(5.0 * len(tickers), 4.5))
    if len(tickers) == 1:
        axes = [axes]
    for ax, t in zip(axes, tickers, strict=True):
        sub_r = predictions_df[
            (predictions_df["ticker"] == t) & (predictions_df["model"] == "ridge_regression")
        ]
        sub_rf = predictions_df[
            (predictions_df["ticker"] == t) & (predictions_df["model"] == "random_forest")
        ]
        ax.scatter(
            sub_r["realized_fwd_5d_return"] * 100.0,
            sub_r["predicted_fwd_5d_return"] * 100.0,
            alpha=0.45,
            s=14,
            color=MODEL_COLORS["ridge_regression"],
            label="Ridge",
        )
        ax.scatter(
            sub_rf["realized_fwd_5d_return"] * 100.0,
            sub_rf["predicted_fwd_5d_return"] * 100.0,
            alpha=0.45,
            s=14,
            color=MODEL_COLORS["random_forest"],
            label="Random Forest",
        )
        lims = [
            float(sub_r["realized_fwd_5d_return"].min() * 100.0),
            float(sub_r["realized_fwd_5d_return"].max() * 100.0),
        ]
        ax.plot(lims, lims, color="#222222", linestyle="--", linewidth=0.9, label="Perfect y=x")
        ax.axhline(0.0, color="#999999", linewidth=0.6)
        ax.set_title(f"{t}: Test Set (5d Return %)")
        ax.set_xlabel("Realized 5d Return (%)")
        ax.grid(True, alpha=0.25)
    axes[0].set_ylabel("Predicted 5d Return (%)")
    axes[0].legend(fontsize=8)
    fig.suptitle("Held-Out Test: Predicted vs. Realized 5-Day Forward Returns", y=1.02)
    saved.append(_save_fig(fig, charts_dir / "predicted_vs_realized_5d.png"))

    # 2. model_error_distributions.png
    fig, axes = plt.subplots(1, len(tickers), figsize=(5.0 * len(tickers), 4.2), sharey=True)
    if len(tickers) == 1:
        axes = [axes]
    for ax, t in zip(axes, tickers, strict=True):
        for model_key in ("zero_return_baseline", "ridge_regression", "random_forest"):
            sub = predictions_df[
                (predictions_df["ticker"] == t) & (predictions_df["model"] == model_key)
            ]
            errs = sub["error"].dropna() * 100.0
            ax.hist(
                errs.values,
                bins=35,
                density=True,
                histtype="step",
                linewidth=1.5,
                color=MODEL_COLORS[model_key],
                label=MODEL_LABELS[model_key],
            )
        ax.axvline(0.0, color="#333333", linestyle="--", linewidth=0.8)
        ax.set_title(f"{t} Forecast Error (%)")
        ax.set_xlabel("Realized - Predicted (%)")
        ax.grid(True, alpha=0.25)
    axes[0].set_ylabel("Density")
    axes[0].legend(fontsize=8)
    fig.suptitle("Held-Out Test Prediction Error Distributions", y=1.02)
    saved.append(_save_fig(fig, charts_dir / "model_error_distributions.png"))

    # 3. walk_forward_performance.png (RMSE across expanding folds)
    fig, axes = plt.subplots(1, len(tickers), figsize=(5.0 * len(tickers), 4.2), sharey=True)
    if len(tickers) == 1:
        axes = [axes]
    for ax, t in zip(axes, tickers, strict=True):
        sub = walk_forward_df[walk_forward_df["ticker"] == t]
        for model_key, color in MODEL_COLORS.items():
            ms = sub[sub["model"] == model_key].sort_values("fold_id")
            ax.plot(
                ms["fold_id"],
                ms["rmse"] * 100.0,
                marker="o",
                color=color,
                label=MODEL_LABELS[model_key],
            )
        ax.set_title(f"{t} Walk-Forward RMSE")
        ax.set_xlabel("Expanding Fold")
        ax.set_xticks(sorted(sub["fold_id"].unique()))
        ax.grid(True, alpha=0.3)
    axes[0].set_ylabel("Validation RMSE (%)")
    axes[0].legend(fontsize=8)
    fig.suptitle("Purged Walk-Forward Validation RMSE Across Folds", y=1.02)
    saved.append(_save_fig(fig, charts_dir / "walk_forward_performance.png"))

    # 4. baseline_comparison.png (Test RMSE & OOS R^2)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    models = list(MODEL_COLORS.keys())
    x = np.arange(len(tickers))
    width = 0.8 / len(models)
    for i, m in enumerate(models):
        sub = forecast_metrics_df[forecast_metrics_df["model"] == m].set_index("ticker")
        rmses = [float(sub.loc[t, "rmse"]) * 100.0 for t in tickers]
        r2s = [float(sub.loc[t, "r2_oos"]) for t in tickers]
        offset = (i - (len(models) - 1) / 2.0) * width
        axes[0].bar(x + offset, rmses, width=width, color=MODEL_COLORS[m], label=MODEL_LABELS[m])
        axes[1].bar(x + offset, r2s, width=width, color=MODEL_COLORS[m], label=MODEL_LABELS[m])
    axes[0].set_xticks(x, labels=tickers)
    axes[0].set_title("Held-Out Test RMSE (%) — Lower is Better")
    axes[0].set_ylabel("RMSE (%)")
    axes[0].grid(True, axis="y", alpha=0.3)
    axes[0].legend(fontsize=8)

    axes[1].axhline(0.0, color="#222222", linewidth=0.9)
    axes[1].set_xticks(x, labels=tickers)
    axes[1].set_title("Held-Out Test Out-of-Sample R^2")
    axes[1].set_ylabel("OOS R^2")
    axes[1].grid(True, axis="y", alpha=0.3)
    saved.append(_save_fig(fig, charts_dir / "baseline_comparison.png"))

    # 5. feature_importance.png (Top 12 features by average RF permutation/impurity importance)
    top_feats = (
        feature_importance_df.groupby("feature")["rf_impurity_importance"]
        .mean()
        .sort_values(ascending=False)
        .head(12)
        .index.tolist()
    )
    piv_imp = (
        feature_importance_df[feature_importance_df["feature"].isin(top_feats)]
        .pivot(index="feature", columns="ticker", values="rf_impurity_importance")
        .reindex(top_feats[::-1])
    )
    fig, ax = plt.subplots(figsize=(9.5, 6))
    y_pos = np.arange(len(piv_imp))
    bar_h = 0.8 / max(1, len(tickers))
    for i, t in enumerate(tickers):
        vals = piv_imp[t].to_numpy(dtype="float64")
        offset = (i - (len(tickers) - 1) / 2.0) * bar_h
        ax.barh(y_pos + offset, vals, height=bar_h, label=t)
    ax.set_yticks(y_pos, labels=list(piv_imp.index))
    ax.set_xlabel("Random Forest Impurity Importance (Train Set; Descriptive Only)")
    ax.set_title("Top 12 Features by Average Random Forest Importance")
    ax.grid(True, axis="x", alpha=0.3)
    ax.legend()
    saved.append(_save_fig(fig, charts_dir / "feature_importance.png"))

    # 6. anomaly_timeline.png
    fig, axes = plt.subplots(len(tickers), 1, figsize=(11, 3.0 * len(tickers)), sharex=True)
    if len(tickers) == 1:
        axes = [axes]
    anom_colors = {
        "return_outlier": "#d62728",
        "volatility_spike": "#ff7f0e",
        "volume_spike": "#1f77b4",
        "price_range_outlier": "#9467bd",
    }
    for ax, t in zip(axes, tickers, strict=True):
        reg_sub = regime_series_df[regime_series_df["ticker"] == t].copy()
        reg_dates = pd.to_datetime(reg_sub["date"])
        ax.plot(
            reg_dates,
            reg_sub["ret_1d"] * 100.0,
            color="#bbbbbb",
            linewidth=0.7,
            label="Daily Return (%)",
        )
        a_sub = anomalies_df[anomalies_df["ticker"] == t]
        for atype, col in anom_colors.items():
            asub_t = a_sub[a_sub["anomaly_type"] == atype]
            if not asub_t.empty:
                adates = pd.to_datetime(asub_t["date"])
                merged_ret = (
                    reg_sub.set_index("date")["ret_1d"].reindex(asub_t["date"]).to_numpy() * 100.0
                )
                ax.scatter(adates, merged_ret, s=20, color=col, label=atype, zorder=4)
        ax.set_title(f"{t} Detected Statistical Anomalies (|Robust Z| >= 3.5)")
        ax.set_ylabel("Daily Return (%)")
        ax.grid(True, alpha=0.25)
    axes[0].legend(ncol=5, fontsize=8, loc="upper left")
    axes[-1].set_xlabel("Trading Date")
    saved.append(_save_fig(fig, charts_dir / "anomaly_timeline.png"))

    # 7. volatility_regimes.png
    fig, axes = plt.subplots(len(tickers), 1, figsize=(11, 3.2 * len(tickers)), sharex=True)
    if len(tickers) == 1:
        axes = [axes]
    reg_palette = {
        "Low Volatility": "#2ca02c",
        "Normal Volatility": "#1f77b4",
        "High Volatility": "#d62728",
    }
    for ax, t in zip(axes, tickers, strict=True):
        sub = regime_series_df[regime_series_df["ticker"] == t].dropna(subset=["vol_20d"])
        dates = pd.to_datetime(sub["date"])
        ax.plot(dates, sub["vol_20d"] * 100.0, color="#333333", linewidth=0.9)
        for rname, col in reg_palette.items():
            mask = sub["regime"] == rname
            if mask.any():
                ax.scatter(
                    dates[mask],
                    sub.loc[mask, "vol_20d"] * 100.0,
                    s=6,
                    color=col,
                    label=rname,
                )
        ax.set_title(f"{t} 20-Day Rolling Volatility & Descriptive Regimes")
        ax.set_ylabel("Ann. Vol (%)")
        ax.grid(True, alpha=0.25)
    axes[0].legend(ncol=3, fontsize=8, loc="upper left")
    axes[-1].set_xlabel("Trading Date")
    saved.append(_save_fig(fig, charts_dir / "volatility_regimes.png"))

    # 8. regime_duration_transitions.png
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    reg_order = ["Low Volatility", "Normal Volatility", "High Volatility"]
    xr = np.arange(len(reg_order))
    w_r = 0.8 / max(1, len(tickers))
    for i, t in enumerate(tickers):
        sub = regime_summary_df[regime_summary_df["ticker"] == t].set_index("regime")
        vals = [float(sub.loc[r, "avg_spell_days"]) if r in sub.index else 0.0 for r in reg_order]
        offset = (i - (len(tickers) - 1) / 2.0) * w_r
        axes[0].bar(xr + offset, vals, width=w_r, label=t)
    axes[0].set_xticks(xr, labels=reg_order)
    axes[0].set_title("Average Regime Spell Duration (Trading Days)")
    axes[0].set_ylabel("Mean Consecutive Days")
    axes[0].grid(True, axis="y", alpha=0.3)
    axes[0].legend()

    # Right panel: average transition probability matrix across tickers
    avg_trans = regime_transitions_df.groupby("from_regime")[reg_order].mean().reindex(reg_order)
    mat = avg_trans.to_numpy(dtype="float64")
    im = axes[1].imshow(mat, cmap="Blues", vmin=0.0, vmax=1.0)
    axes[1].set_xticks(range(3), labels=["Low", "Normal", "High"])
    axes[1].set_yticks(range(3), labels=["Low", "Normal", "High"])
    axes[1].set_xlabel("To Regime (t+1)")
    axes[1].set_ylabel("From Regime (t)")
    axes[1].set_title("Mean Regime Transition Probability Matrix")
    for r_idx in range(3):
        for c_idx in range(3):
            axes[1].text(
                c_idx,
                r_idx,
                f"{mat[r_idx, c_idx]:.3f}",
                ha="center",
                va="center",
                color="white" if mat[r_idx, c_idx] > 0.5 else "black",
            )
    fig.colorbar(im, ax=axes[1], shrink=0.85)
    saved.append(_save_fig(fig, charts_dir / "regime_duration_transitions.png"))

    return saved
