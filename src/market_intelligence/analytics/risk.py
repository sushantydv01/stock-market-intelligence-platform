"""Risk, drawdown time-series, downside/upside volatility, and historical VaR/CVaR engine.

Conventions:
- Annualized volatility: ``std(r, ddof=1) * sqrt(252)``.
- Downside / upside volatility: semi-deviation around MAR = 0.0,
  ``sqrt(mean(min(r, 0)**2)) * sqrt(252)`` and ``sqrt(mean(max(r, 0)**2)) * sqrt(252)``.
- Historical VaR at confidence level ``c`` (90%, 95%, 99%): ``quantile(r, 1 - c)``
  expressed as a negative return threshold (e.g., ``-0.032`` represents a 3.2% daily loss).
- Historical CVaR (Expected Shortfall): mean of returns ``<= VaR_c``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def compute_drawdown_series(returns: pd.Series) -> pd.DataFrame:
    """Build complete drawdown time series from periodic simple returns."""
    cols = [
        "date",
        "wealth_index",
        "running_peak",
        "drawdown",
        "is_underwater",
        "drawdown_duration_days",
        "episode_id",
    ]
    if returns.empty:
        return pd.DataFrame(columns=cols)

    clean = returns.dropna().astype("float64").sort_index()
    if clean.empty:
        return pd.DataFrame(columns=cols)

    wealth = (1.0 + clean).cumprod()
    # Initial capital before first return is 1.0 so day-1 losses count toward drawdown.
    peak = wealth.cummax().clip(lower=1.0)
    drawdown = wealth / peak - 1.0
    is_underwater = drawdown < -1e-12

    durations: list[int] = []
    episodes: list[int] = []
    cur_dur = 0
    cur_ep = 0
    in_ep = False

    for underwater in is_underwater.values:
        if underwater:
            if not in_ep:
                cur_ep += 1
                in_ep = True
            cur_dur += 1
            durations.append(cur_dur)
            episodes.append(cur_ep)
        else:
            cur_dur = 0
            in_ep = False
            durations.append(0)
            episodes.append(0)

    return pd.DataFrame(
        {
            "date": [ts.date() for ts in clean.index],
            "wealth_index": wealth.values,
            "running_peak": peak.values,
            "drawdown": drawdown.values,
            "is_underwater": is_underwater.values,
            "drawdown_duration_days": durations,
            "episode_id": episodes,
        }
    )


def extract_drawdown_episodes(dd_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize distinct drawdown episodes including peak-to-trough and recovery durations."""
    cols = [
        "episode_id",
        "peak_date",
        "start_underwater_date",
        "trough_date",
        "recovery_date",
        "max_drawdown",
        "peak_to_trough_days",
        "recovery_days",
        "total_duration_days",
        "recovered",
    ]
    if dd_df.empty or not dd_df["is_underwater"].any():
        return pd.DataFrame(columns=cols)

    rows: list[dict[str, object]] = []
    underwater_episodes = sorted(ep for ep in dd_df["episode_id"].unique() if ep > 0)

    for ep in underwater_episodes:
        ep_mask = dd_df["episode_id"] == ep
        ep_indices = dd_df.index[ep_mask]
        first_idx = int(ep_indices[0])
        last_idx = int(ep_indices[-1])

        peak_date = (
            dd_df.loc[first_idx - 1, "date"] if first_idx > 0 else dd_df.loc[first_idx, "date"]
        )
        trough_idx = int(dd_df.loc[ep_indices, "drawdown"].idxmin())
        trough_date = dd_df.loc[trough_idx, "date"]
        max_dd = float(dd_df.loc[trough_idx, "drawdown"])

        recovered = (last_idx + 1) < len(dd_df)
        recovery_date = dd_df.loc[last_idx + 1, "date"] if recovered else None
        peak_to_trough_days = int(trough_idx - first_idx + 1)
        total_duration_days = int(last_idx - first_idx + 1)
        recovery_days = int((last_idx + 1) - trough_idx) if recovered else None

        rows.append(
            {
                "episode_id": int(ep),
                "peak_date": peak_date,
                "start_underwater_date": dd_df.loc[first_idx, "date"],
                "trough_date": trough_date,
                "recovery_date": recovery_date,
                "max_drawdown": max_dd,
                "peak_to_trough_days": peak_to_trough_days,
                "recovery_days": recovery_days,
                "total_duration_days": total_duration_days,
                "recovered": recovered,
            }
        )

    return pd.DataFrame(rows, columns=cols)


def summarize_drawdowns(dd_df: pd.DataFrame) -> dict[str, object]:
    """Compute scalar drawdown summary metrics from a drawdown time series."""
    if dd_df.empty:
        return {
            "max_drawdown": float("nan"),
            "max_drawdown_date": None,
            "average_drawdown": float("nan"),
            "average_underwater_drawdown": float("nan"),
            "longest_drawdown_days": 0,
            "max_recovery_days": None,
            "pct_time_underwater": float("nan"),
        }

    max_dd = float(dd_df["drawdown"].min())
    max_dd_idx = int(dd_df["drawdown"].idxmin())
    max_dd_date = dd_df.loc[max_dd_idx, "date"]
    avg_dd = float(dd_df["drawdown"].mean())
    underwater = dd_df.loc[dd_df["is_underwater"], "drawdown"]
    avg_underwater = float(underwater.mean()) if not underwater.empty else 0.0
    longest_days = int(dd_df["drawdown_duration_days"].max())
    pct_underwater = float(dd_df["is_underwater"].mean())

    episodes = extract_drawdown_episodes(dd_df)
    recovered_eps = episodes[episodes["recovered"]] if not episodes.empty else pd.DataFrame()
    max_rec_days = int(recovered_eps["recovery_days"].max()) if not recovered_eps.empty else None

    return {
        "max_drawdown": max_dd,
        "max_drawdown_date": max_dd_date,
        "average_drawdown": avg_dd,
        "average_underwater_drawdown": avg_underwater,
        "longest_drawdown_days": longest_days,
        "max_recovery_days": max_rec_days,
        "pct_time_underwater": pct_underwater,
    }


def historical_var_cvar(
    returns: pd.Series,
    confidence: float,
) -> tuple[float, float]:
    """Compute historical VaR and CVaR at confidence level ``confidence`` (e.g. 0.95)."""
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence must lie strictly in (0, 1).")
    clean = returns.dropna().astype("float64")
    if clean.empty:
        return float("nan"), float("nan")
    var = float(np.quantile(clean.to_numpy(), 1.0 - confidence))
    tail = clean[clean <= var]
    cvar = float(tail.mean()) if not tail.empty else var
    return var, cvar


def compute_downside_volatility(
    returns: pd.Series,
    *,
    mar: float = 0.0,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> float:
    """Annualized semi-deviation below ``mar``: ``sqrt(mean(min(r - mar, 0)**2)) * sqrt(252)``."""
    clean = returns.dropna().astype("float64")
    if len(clean) < 2:
        return float("nan")
    downside = np.minimum(clean.to_numpy() - mar, 0.0)
    return float(np.sqrt(np.mean(downside**2)) * np.sqrt(trading_days))


def compute_upside_volatility(
    returns: pd.Series,
    *,
    mar: float = 0.0,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> float:
    """Annualized semi-deviation above ``mar``: ``sqrt(mean(max(r - mar, 0)**2)) * sqrt(252)``."""
    clean = returns.dropna().astype("float64")
    if len(clean) < 2:
        return float("nan")
    upside = np.maximum(clean.to_numpy() - mar, 0.0)
    return float(np.sqrt(np.mean(upside**2)) * np.sqrt(trading_days))


def compute_rolling_risk(
    returns: pd.Series,
    *,
    window: int = 20,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> pd.DataFrame:
    """Compute rolling annualized volatility, downside volatility, and upside volatility."""
    cols = [
        f"rolling_vol_{window}d",
        f"rolling_downside_vol_{window}d",
        f"rolling_upside_vol_{window}d",
    ]
    if returns.empty or window < 2:
        return pd.DataFrame(columns=cols)

    clean = returns.dropna().astype("float64").sort_index()
    scale = np.sqrt(trading_days)
    vol = clean.rolling(window=window, min_periods=window).std(ddof=1) * scale

    down_sq = np.minimum(clean, 0.0) ** 2
    down_vol = np.sqrt(down_sq.rolling(window=window, min_periods=window).mean()) * scale

    up_sq = np.maximum(clean, 0.0) ** 2
    up_vol = np.sqrt(up_sq.rolling(window=window, min_periods=window).mean()) * scale

    return pd.DataFrame(
        {
            cols[0]: vol,
            cols[1]: down_vol,
            cols[2]: up_vol,
        },
        index=clean.index,
    )


def compute_worst_rolling_window_return(returns: pd.Series, window: int) -> float:
    """Compute worst cumulative return over any contiguous ``window``-day period."""
    clean = returns.dropna().astype("float64")
    if len(clean) < window or window <= 0:
        return float("nan")
    rolling_cum = (
        (1.0 + clean).rolling(window=window, min_periods=window).apply(np.prod, raw=True) - 1.0
    ).dropna()
    return float(rolling_cum.min()) if not rolling_cum.empty else float("nan")


def compute_risk_metrics(
    returns: pd.Series,
    *,
    trading_days: int = TRADING_DAYS_PER_YEAR,
    vol_window: int = 20,
) -> dict[str, object]:
    """Compute comprehensive volatility, tail-risk (VaR/CVaR), and drawdown summary."""
    clean = returns.dropna().astype("float64")
    dd_df = compute_drawdown_series(clean)
    dd_summary = summarize_drawdowns(dd_df)

    if len(clean) < 2:
        return {
            "annualized_volatility": float("nan"),
            "downside_volatility": float("nan"),
            "upside_volatility": float("nan"),
            "var_90": float("nan"),
            "var_95": float("nan"),
            "var_99": float("nan"),
            "cvar_90": float("nan"),
            "cvar_95": float("nan"),
            "cvar_99": float("nan"),
            "worst_5d_return": float("nan"),
            "worst_20d_return": float("nan"),
            "current_vol_percentile": float("nan"),
            **dd_summary,
        }

    ann_vol = float(clean.std(ddof=1) * np.sqrt(trading_days))
    down_vol = compute_downside_volatility(clean, trading_days=trading_days)
    up_vol = compute_upside_volatility(clean, trading_days=trading_days)

    var_90, cvar_90 = historical_var_cvar(clean, 0.90)
    var_95, cvar_95 = historical_var_cvar(clean, 0.95)
    var_99, cvar_99 = historical_var_cvar(clean, 0.99)

    roll_risk = compute_rolling_risk(clean, window=vol_window, trading_days=trading_days)
    roll_vol = roll_risk[f"rolling_vol_{vol_window}d"].dropna()
    if not roll_vol.empty:
        latest_vol = float(roll_vol.iloc[-1])
        vol_pct = float((roll_vol <= latest_vol).mean())
    else:
        vol_pct = float("nan")

    return {
        "annualized_volatility": ann_vol,
        "downside_volatility": down_vol,
        "upside_volatility": up_vol,
        "var_90": var_90,
        "var_95": var_95,
        "var_99": var_99,
        "cvar_90": cvar_90,
        "cvar_95": cvar_95,
        "cvar_99": cvar_99,
        "worst_5d_return": compute_worst_rolling_window_return(clean, 5),
        "worst_20d_return": compute_worst_rolling_window_return(clean, 20),
        "current_vol_percentile": vol_pct,
        **dd_summary,
    }
