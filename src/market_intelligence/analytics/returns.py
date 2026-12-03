"""Multi-horizon return and performance analytics engine.

Conventions:
- Return calculations default to ``adj_close`` (total-return proxy) unless explicitly
  overridden for sensitivity comparisons.
- Clearly distinguishes:
  - Arithmetic average return: simple mean of periodic returns (annualized as mean * 252).
  - Geometric average return: ``prod(1 + r_t)**(1 / N) - 1`` per period.
  - CAGR (annualized geometric return): ``(P_end / P_start)**(252 / N_returns) - 1``.
  - Cumulative total return: ``(P_end / P_start) - 1``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from market_intelligence.validation.market_data_validation import normalize_date_series

TRADING_DAYS_PER_YEAR = 252


def prepare_price_series(
    df: pd.DataFrame,
    *,
    ticker: str | None = None,
    price_col: str = "adj_close",
) -> pd.Series:
    """Extract a clean, date-indexed, chronologically sorted float64 price series."""
    if df.empty:
        return pd.Series(dtype="float64", name=price_col)

    work = df
    if ticker is not None and "ticker" in work.columns:
        work = work[work["ticker"] == ticker]
    if work.empty:
        return pd.Series(dtype="float64", name=price_col)

    dates = pd.to_datetime(normalize_date_series(work["date"]), errors="coerce")
    prices = pd.to_numeric(work[price_col], errors="coerce").astype("float64")
    series = pd.Series(prices.values, index=dates.values, name=price_col)
    series = series[series.index.notna()].sort_index()
    series = series[~series.index.duplicated(keep="last")]
    return series


def compute_simple_returns(prices: pd.Series) -> pd.Series:
    """Compute simple periodic returns ``P_t / P_{t-1} - 1``, guarding non-positive prices."""
    if prices.empty or len(prices) < 2:
        return pd.Series(dtype="float64", name="simple_return")
    clean = prices.astype("float64").where(prices > 0.0)
    rets = clean.pct_change(fill_method=None)
    rets = rets.replace([np.inf, -np.inf], np.nan).dropna()
    rets.name = "simple_return"
    return rets


def compute_log_returns(prices: pd.Series) -> pd.Series:
    """Compute log returns ``ln(P_t / P_{t-1})``, guarding non-positive prices."""
    if prices.empty or len(prices) < 2:
        return pd.Series(dtype="float64", name="log_return")
    clean = prices.astype("float64").where(prices > 0.0)
    ratio = clean / clean.shift(1)
    log_rets = np.log(ratio.where(ratio > 0.0))
    log_rets = log_rets.replace([np.inf, -np.inf], np.nan).dropna()
    log_rets.name = "log_return"
    return log_rets


def compute_cumulative_returns(returns: pd.Series) -> pd.Series:
    """Compute cumulative return series ``prod(1 + r) - 1`` from periodic simple returns."""
    if returns.empty:
        return pd.Series(dtype="float64", name="cumulative_return")
    clean = returns.dropna().astype("float64")
    if clean.empty:
        return pd.Series(dtype="float64", name="cumulative_return")
    cum = (1.0 + clean).cumprod() - 1.0
    cum.name = "cumulative_return"
    return cum


def compute_periodic_returns(prices: pd.Series, freq: str) -> pd.Series:
    """Resample daily prices to period-end (W-FRI, ME, QE, YE) and compute returns."""
    if prices.empty:
        return pd.Series(dtype="float64")
    clean = prices.dropna().astype("float64").where(lambda s: s > 0.0).dropna()
    if clean.empty:
        return pd.Series(dtype="float64")
    period_end = clean.resample(freq).last().dropna()
    if len(period_end) < 2:
        return pd.Series(dtype="float64")
    return period_end.pct_change(fill_method=None).dropna()


def compute_rolling_returns(
    prices: pd.Series,
    windows: dict[str, int] | None = None,
) -> pd.DataFrame:
    """Compute trailing rolling cumulative returns ``P_t / P_{t-w} - 1`` (no look-ahead)."""
    win_map = windows or {"1m": 21, "3m": 63, "6m": 126, "12m": 252}
    if prices.empty:
        return pd.DataFrame(columns=[f"rolling_return_{k}" for k in win_map])
    clean = prices.astype("float64").where(prices > 0.0)
    out = pd.DataFrame(index=clean.index)
    for label, w in win_map.items():
        if w <= 0:
            raise ValueError(f"Window for '{label}' must be positive.")
        out[f"rolling_return_{label}"] = clean / clean.shift(w) - 1.0
    return out


def compute_calendar_year_performance(prices: pd.Series) -> pd.DataFrame:
    """Compute calendar-year total returns using prior-year last close as base when available."""
    cols = ["year", "trading_days", "start_date", "end_date", "annual_return", "is_ytd"]
    if prices.empty:
        return pd.DataFrame(columns=cols)
    clean = prices.dropna().astype("float64").where(lambda s: s > 0.0).dropna()
    if clean.empty:
        return pd.DataFrame(columns=cols)

    years = sorted(clean.index.year.unique())
    latest_year = years[-1]
    rows: list[dict[str, object]] = []
    prev_year_end_price: float | None = None

    for yr in years:
        sub = clean[clean.index.year == yr]
        end_price = float(sub.iloc[-1])
        if prev_year_end_price is not None and prev_year_end_price > 0.0:
            base_price = prev_year_end_price
            ret = end_price / base_price - 1.0
        elif len(sub) >= 2 and sub.iloc[0] > 0.0:
            ret = end_price / float(sub.iloc[0]) - 1.0
        else:
            ret = float("nan")

        rows.append(
            {
                "year": int(yr),
                "trading_days": int(len(sub)),
                "start_date": sub.index[0].date(),
                "end_date": sub.index[-1].date(),
                "annual_return": float(ret),
                "is_ytd": bool(yr == latest_year),
            }
        )
        prev_year_end_price = end_price

    return pd.DataFrame(rows, columns=cols)


def compute_ytd_return(prices: pd.Series) -> float:
    """Compute latest-year YTD return from prior year-end close (or first close of year)."""
    cal = compute_calendar_year_performance(prices)
    if cal.empty:
        return float("nan")
    return float(cal["annual_return"].iloc[-1])


def summarize_returns(
    prices: pd.Series,
    *,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> dict[str, object]:
    """Compute comprehensive return & consistency metrics from a price series."""
    daily_rets = compute_simple_returns(prices)
    clean_prices = prices.dropna().astype("float64").where(lambda s: s > 0.0).dropna()

    if daily_rets.empty or len(clean_prices) < 2:
        return {
            "trading_days": int(len(clean_prices)),
            "return_observations": 0,
            "cumulative_total_return": float("nan"),
            "cagr": float("nan"),
            "arithmetic_mean_daily_return": float("nan"),
            "annualized_arithmetic_return": float("nan"),
            "geometric_mean_daily_return": float("nan"),
            "ytd_return": float("nan"),
            "best_day_date": None,
            "best_day_return": float("nan"),
            "worst_day_date": None,
            "worst_day_return": float("nan"),
            "best_month_date": None,
            "best_month_return": float("nan"),
            "worst_month_date": None,
            "worst_month_return": float("nan"),
            "best_quarter_date": None,
            "best_quarter_return": float("nan"),
            "worst_quarter_date": None,
            "worst_quarter_return": float("nan"),
            "positive_day_pct": float("nan"),
            "average_gain": float("nan"),
            "average_loss": float("nan"),
            "gain_loss_ratio": float("nan"),
            "positive_month_pct": float("nan"),
            "positive_quarter_pct": float("nan"),
            "positive_year_pct": float("nan"),
            "positive_rolling_12m_pct": float("nan"),
        }

    n_ret = len(daily_rets)
    p_start = float(clean_prices.iloc[0])
    p_end = float(clean_prices.iloc[-1])
    total_cum = p_end / p_start - 1.0
    geom_daily = float((1.0 + total_cum) ** (1.0 / n_ret) - 1.0)
    cagr = float((1.0 + total_cum) ** (trading_days / n_ret) - 1.0)
    arith_daily = float(daily_rets.mean())
    ann_arith = float(arith_daily * trading_days)

    gains = daily_rets[daily_rets > 0.0]
    losses = daily_rets[daily_rets < 0.0]
    avg_gain = float(gains.mean()) if not gains.empty else float("nan")
    avg_loss = float(losses.mean()) if not losses.empty else float("nan")
    if np.isfinite(avg_gain) and np.isfinite(avg_loss) and avg_loss != 0.0:
        gain_loss_ratio = float(avg_gain / abs(avg_loss))
    else:
        gain_loss_ratio = float("nan")

    monthly_rets = compute_periodic_returns(clean_prices, "ME")
    quarterly_rets = compute_periodic_returns(clean_prices, "QE")
    cal_years = compute_calendar_year_performance(clean_prices)
    rolling = compute_rolling_returns(clean_prices)
    roll_12m = rolling["rolling_return_12m"].dropna()

    return {
        "trading_days": int(len(clean_prices)),
        "return_observations": int(n_ret),
        "cumulative_total_return": float(total_cum),
        "cagr": cagr,
        "arithmetic_mean_daily_return": arith_daily,
        "annualized_arithmetic_return": ann_arith,
        "geometric_mean_daily_return": geom_daily,
        "ytd_return": compute_ytd_return(clean_prices),
        "best_day_date": daily_rets.idxmax().date(),
        "best_day_return": float(daily_rets.max()),
        "worst_day_date": daily_rets.idxmin().date(),
        "worst_day_return": float(daily_rets.min()),
        "best_month_date": monthly_rets.idxmax().date() if not monthly_rets.empty else None,
        "best_month_return": float(monthly_rets.max()) if not monthly_rets.empty else float("nan"),
        "worst_month_date": monthly_rets.idxmin().date() if not monthly_rets.empty else None,
        "worst_month_return": float(monthly_rets.min()) if not monthly_rets.empty else float("nan"),
        "best_quarter_date": (quarterly_rets.idxmax().date() if not quarterly_rets.empty else None),
        "best_quarter_return": (
            float(quarterly_rets.max()) if not quarterly_rets.empty else float("nan")
        ),
        "worst_quarter_date": (
            quarterly_rets.idxmin().date() if not quarterly_rets.empty else None
        ),
        "worst_quarter_return": (
            float(quarterly_rets.min()) if not quarterly_rets.empty else float("nan")
        ),
        "positive_day_pct": float((daily_rets > 0.0).mean()),
        "average_gain": avg_gain,
        "average_loss": avg_loss,
        "gain_loss_ratio": gain_loss_ratio,
        "positive_month_pct": (
            float((monthly_rets > 0.0).mean()) if not monthly_rets.empty else float("nan")
        ),
        "positive_quarter_pct": (
            float((quarterly_rets > 0.0).mean()) if not quarterly_rets.empty else float("nan")
        ),
        "positive_year_pct": (
            float((cal_years["annual_return"].dropna() > 0.0).mean())
            if not cal_years["annual_return"].dropna().empty
            else float("nan")
        ),
        "positive_rolling_12m_pct": (
            float((roll_12m > 0.0).mean()) if not roll_12m.empty else float("nan")
        ),
    }
