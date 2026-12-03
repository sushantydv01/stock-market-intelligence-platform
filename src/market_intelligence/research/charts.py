"""Reproducible Matplotlib chart generation for Milestone 3 EDA deliverables."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PALETTE = {
    "AAPL": "#1f4e78",
    "MSFT": "#2e7d32",
    "SPY": "#b7410e",
}


def _color(ticker: str) -> str:
    return PALETTE.get(ticker, "#333333")


def _save_fig(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def generate_all_eda_charts(
    *,
    charts_dir: Path,
    prices_wide: pd.DataFrame,
    returns_wide: pd.DataFrame,
    cum_returns_wide: pd.DataFrame,
    rolling_vol_df: pd.DataFrame,
    drawdown_long_df: pd.DataFrame,
    ticker_summary_df: pd.DataFrame,
    pearson_corr: pd.DataFrame,
    rolling_corr_df: pd.DataFrame,
    monthly_chron_df: pd.DataFrame,
    annual_perf_df: pd.DataFrame,
    weekday_df: pd.DataFrame,
    volume_long_df: pd.DataFrame,
    rf_note: str,
) -> list[Path]:
    """Generate all 12 required EDA charts deterministically into ``charts_dir``."""
    charts_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    tickers = list(prices_wide.columns)

    # 1. adjusted_price_history.png
    fig, ax = plt.subplots(figsize=(11, 5))
    for t in tickers:
        s = prices_wide[t].dropna()
        ax.plot(s.index, s.values, label=t, color=_color(t), linewidth=1.6)
    ax.set_title("Adjusted Close Price History (Dividends & Splits Adjusted)")
    ax.set_xlabel("Trading Date")
    ax.set_ylabel("Adjusted Close Price (USD)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    saved.append(_save_fig(fig, charts_dir / "adjusted_price_history.png"))

    # 2. cumulative_returns.png
    fig, ax = plt.subplots(figsize=(11, 5))
    for t in tickers:
        s = cum_returns_wide[t].dropna() * 100.0
        ax.plot(s.index, s.values, label=t, color=_color(t), linewidth=1.6)
    ax.axhline(0.0, color="#666666", linewidth=0.8, linestyle="--")
    ax.set_title("Cumulative Total Return (Adjusted Close Basis)")
    ax.set_xlabel("Trading Date")
    ax.set_ylabel("Cumulative Return (%)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    saved.append(_save_fig(fig, charts_dir / "cumulative_returns.png"))

    # 3. daily_return_distribution.png
    fig, axes = plt.subplots(1, len(tickers), figsize=(4.5 * len(tickers), 4.2), sharey=True)
    if len(tickers) == 1:
        axes = [axes]
    for ax, t in zip(axes, tickers, strict=True):
        r = returns_wide[t].dropna() * 100.0
        ax.hist(r.values, bins=50, density=True, alpha=0.7, color=_color(t), edgecolor="white")
        mu, sd = float(r.mean()), float(r.std(ddof=1))
        if np.isfinite(sd) and sd > 0:
            xs = np.linspace(float(r.min()), float(r.max()), 200)
            pdf = (1.0 / (sd * np.sqrt(2 * np.pi))) * np.exp(-0.5 * ((xs - mu) / sd) ** 2)
            ax.plot(xs, pdf, color="#111111", linewidth=1.2, linestyle="--", label="Normal ref")
        ax.set_title(f"{t} Daily Returns")
        ax.set_xlabel("Daily Return (%)")
        ax.grid(True, alpha=0.25)
    axes[0].set_ylabel("Density")
    fig.suptitle("Daily Return Distributions vs. Normal Reference (Adjusted Close)", y=1.02)
    saved.append(_save_fig(fig, charts_dir / "daily_return_distribution.png"))

    # 4. rolling_volatility.png
    fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    for t in tickers:
        col20 = f"{t}_rolling_vol_20d"
        col60 = f"{t}_rolling_vol_60d"
        if col20 in rolling_vol_df.columns:
            s20 = rolling_vol_df[col20].dropna() * 100.0
            axes[0].plot(s20.index, s20.values, label=t, color=_color(t), linewidth=1.2)
        if col60 in rolling_vol_df.columns:
            s60 = rolling_vol_df[col60].dropna() * 100.0
            axes[1].plot(s60.index, s60.values, label=t, color=_color(t), linewidth=1.3)
    axes[0].set_title("20-Day Rolling Annualized Volatility")
    axes[0].set_ylabel("Annualized Vol (%)")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()
    axes[1].set_title("60-Day Rolling Annualized Volatility")
    axes[1].set_xlabel("Trading Date")
    axes[1].set_ylabel("Annualized Vol (%)")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()
    saved.append(_save_fig(fig, charts_dir / "rolling_volatility.png"))

    # 5. drawdown_curves.png
    fig, ax = plt.subplots(figsize=(11, 5))
    for t in tickers:
        sub = drawdown_long_df[drawdown_long_df["ticker"] == t]
        if not sub.empty:
            dates = pd.to_datetime(sub["date"])
            ax.plot(dates, sub["drawdown"].values * 100.0, label=t, color=_color(t), linewidth=1.3)
    ax.axhline(0.0, color="#444444", linewidth=0.8)
    ax.set_title("Historical Drawdown Curves (Peak-to-Trough %)")
    ax.set_xlabel("Trading Date")
    ax.set_ylabel("Drawdown (%)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    saved.append(_save_fig(fig, charts_dir / "drawdown_curves.png"))

    # 6. risk_return_scatter.png
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    x_vals = ticker_summary_df["annualized_volatility"].astype("float64") * 100.0
    y_vals = ticker_summary_df["cagr"].astype("float64") * 100.0
    x_pad = max(1.5, (float(x_vals.max()) - float(x_vals.min())) * 0.22)
    y_pad = max(1.5, (float(y_vals.max()) - float(y_vals.min())) * 0.22)
    ax.set_xlim(float(x_vals.min()) - x_pad * 0.5, float(x_vals.max()) + x_pad)
    ax.set_ylim(float(y_vals.min()) - y_pad * 0.5, float(y_vals.max()) + y_pad)

    for _, row in ticker_summary_df.iterrows():
        t = str(row["ticker"])
        x_vol = float(row["annualized_volatility"]) * 100.0
        y_ret = float(row["cagr"]) * 100.0
        ax.scatter(x_vol, y_ret, s=140, color=_color(t), label=t, zorder=3)
        x_off = -78 if x_vol >= float(x_vals.max()) - 0.5 else 8
        y_off = -12 if y_ret >= float(y_vals.max()) - 0.5 else 6
        ax.annotate(
            f"{t}\n(Sharpe {row['sharpe_ratio']:.2f})",
            (x_vol, y_ret),
            textcoords="offset points",
            xytext=(x_off, y_off),
            fontsize=9,
        )
    ax.set_title("Historical Risk-Return Profile (Descriptive Only — Not Investment Advice)")
    ax.set_xlabel("Annualized Volatility (% per year)")
    ax.set_ylabel("Annualized Geometric Return / CAGR (% per year)")
    ax.grid(True, alpha=0.3)
    ax.legend(title="Instrument")
    clean_rf_note = rf_note.replace("`", "").rstrip(".")
    fig.text(
        0.5,
        -0.02,
        f"Assumptions: Adjusted Close total returns, 252 trading days/yr. "
        f"Risk-free rate: {clean_rf_note}.",
        ha="center",
        fontsize=8,
        color="#444444",
    )
    saved.append(_save_fig(fig, charts_dir / "risk_return_scatter.png"))

    # 7. return_correlation_heatmap.png
    fig, ax = plt.subplots(figsize=(6, 5))
    mat = pearson_corr.to_numpy(dtype="float64")
    im = ax.imshow(mat, cmap="coolwarm", vmin=-1.0, vmax=1.0)
    labels = list(pearson_corr.columns)
    ax.set_xticks(range(len(labels)), labels=labels)
    ax.set_yticks(range(len(labels)), labels=labels)
    for i in range(len(labels)):
        for j in range(len(labels)):
            ax.text(j, i, f"{mat[i, j]:.3f}", ha="center", va="center", color="#111111")
    fig.colorbar(im, ax=ax, label="Pearson Correlation")
    ax.set_title("Daily Return Pearson Correlation Matrix (Adjusted Close)")
    saved.append(_save_fig(fig, charts_dir / "return_correlation_heatmap.png"))

    # 8. rolling_correlation.png
    fig, ax = plt.subplots(figsize=(11, 5))
    cols_60 = [c for c in rolling_corr_df.columns if c.endswith("_60d")]
    for c in cols_60:
        s = rolling_corr_df[c].dropna()
        label = c.replace("corr_", "").replace("_60d", "").replace("_", "-")
        ax.plot(s.index, s.values, label=f"{label} (60d)", linewidth=1.3)
    ax.axhline(0.0, color="#666666", linewidth=0.8, linestyle="--")
    ax.set_ylim(-1.05, 1.05)
    ax.set_title("60-Day Rolling Pairwise Daily Return Correlations")
    ax.set_xlabel("Trading Date")
    ax.set_ylabel("Pearson Correlation")
    ax.grid(True, alpha=0.3)
    ax.legend()
    saved.append(_save_fig(fig, charts_dir / "rolling_correlation.png"))

    # 9. monthly_returns_heatmap.png
    fig, axes = plt.subplots(1, len(tickers), figsize=(5.5 * len(tickers), 5), sharey=True)
    if len(tickers) == 1:
        axes = [axes]
    for idx, (ax, t) in enumerate(zip(axes, tickers, strict=True)):
        sub = monthly_chron_df[monthly_chron_df["ticker"] == t]
        piv = sub.pivot(index="year", columns="month", values="monthly_return") * 100.0
        piv = piv.reindex(columns=range(1, 13))
        arr = piv.to_numpy(dtype="float64")
        im = ax.imshow(arr, cmap="RdYlGn", vmin=-18.0, vmax=18.0, aspect="auto")
        ax.set_title(f"{t} Monthly Returns (%)")
        ax.set_xticks(range(12), labels=[str(m) for m in range(1, 13)])
        ax.set_xlabel("Month")
        if idx == 0:
            ax.set_yticks(range(len(piv.index)), labels=[str(y) for y in piv.index])
            ax.set_ylabel("Year")
    fig.colorbar(im, ax=axes, label="Monthly Return (%)", shrink=0.85)
    fig.suptitle("Calendar Year-Month Total Returns (%)", y=1.02)
    saved.append(_save_fig(fig, charts_dir / "monthly_returns_heatmap.png"))

    # 10. annual_performance.png
    fig, ax = plt.subplots(figsize=(11, 5))
    years = sorted(annual_perf_df["year"].unique())
    x = np.arange(len(years))
    width = 0.8 / max(1, len(tickers))
    for i, t in enumerate(tickers):
        sub = annual_perf_df[annual_perf_df["ticker"] == t].set_index("year")
        vals = [
            float(sub.loc[y, "annual_return"]) * 100.0 if y in sub.index else 0.0 for y in years
        ]
        offset = (i - (len(tickers) - 1) / 2.0) * width
        ax.bar(x + offset, vals, width=width, label=t, color=_color(t))
    ax.axhline(0.0, color="#444444", linewidth=0.8)
    ax.set_xticks(x, labels=[str(y) for y in years])
    ax.set_title("Calendar-Year Total Returns (Includes Partial First/YTD Years)")
    ax.set_xlabel("Calendar Year")
    ax.set_ylabel("Return (%)")
    ax.grid(True, axis="y", alpha=0.3)
    ax.legend()
    saved.append(_save_fig(fig, charts_dir / "annual_performance.png"))

    # 11. weekday_returns.png
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    xw = np.arange(len(weekdays))
    width = 0.8 / max(1, len(tickers))
    for i, t in enumerate(tickers):
        sub = weekday_df[weekday_df["ticker"] == t].set_index("weekday")
        vals = [float(sub.loc[w, "mean"]) * 100.0 if w in sub.index else 0.0 for w in weekdays]
        offset = (i - (len(tickers) - 1) / 2.0) * width
        ax.bar(xw + offset, vals, width=width, label=t, color=_color(t))
    ax.axhline(0.0, color="#444444", linewidth=0.8)
    ax.set_xticks(xw, labels=weekdays)
    ax.set_title("Descriptive Average Daily Return by Weekday (Not Inferential Seasonality)")
    ax.set_xlabel("Weekday")
    ax.set_ylabel("Mean Daily Return (%)")
    ax.grid(True, axis="y", alpha=0.3)
    ax.legend()
    saved.append(_save_fig(fig, charts_dir / "weekday_returns.png"))

    # 12. volume_analysis.png
    fig, axes = plt.subplots(2, 1, figsize=(11, 7))
    for t in tickers:
        sub = volume_long_df[volume_long_df["ticker"] == t].copy()
        if not sub.empty:
            dates = pd.to_datetime(sub["date"])
            axes[0].plot(
                dates,
                sub["rolling_20d_avg_volume"] / 1e6,
                label=t,
                color=_color(t),
                linewidth=1.3,
            )
            valid = sub[["raw_close_return", "volume"]].dropna()
            axes[1].scatter(
                valid["volume"] / 1e6,
                valid["raw_close_return"].abs() * 100.0,
                alpha=0.25,
                s=12,
                color=_color(t),
                label=t,
            )
    axes[0].set_title("20-Day Rolling Average Trading Volume (Raw OHLCV)")
    axes[0].set_ylabel("Volume (Millions of Shares)")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()
    axes[1].set_title("Absolute Daily Price Return vs. Trading Volume (Descriptive Only)")
    axes[1].set_xlabel("Daily Volume (Millions of Shares)")
    axes[1].set_ylabel("|Raw Close Return| (%)")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()
    saved.append(_save_fig(fig, charts_dir / "volume_analysis.png"))

    return saved
