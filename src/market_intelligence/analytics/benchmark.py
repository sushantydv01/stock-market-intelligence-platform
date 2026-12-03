"""Benchmark-relative performance, beta, Jensen's alpha, tracking error, and asymmetric risk."""

from __future__ import annotations

import numpy as np
import pandas as pd

from market_intelligence.analytics.risk_free import TRADING_DAYS_PER_YEAR


def _align_two_series(
    asset_returns: pd.Series,
    benchmark_returns: pd.Series,
    rf_daily: pd.Series | None = None,
) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "asset": asset_returns.astype("float64"),
            "bench": benchmark_returns.astype("float64"),
        }
    )
    if rf_daily is not None:
        df["rf"] = rf_daily.reindex(df.index).astype("float64")
        df = df.dropna(subset=["asset", "bench", "rf"])
    else:
        df["rf"] = 0.0
        df = df.dropna(subset=["asset", "bench"])
    return df


def _safe_ols_beta_alpha(
    asset_excess: np.ndarray,
    bench_excess: np.ndarray,
    *,
    min_obs: int = 10,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> tuple[float, float]:
    """Compute OLS beta and annualized Jensen's alpha, guarding zero variance/short samples."""
    if len(asset_excess) < min_obs or len(bench_excess) < min_obs:
        return float("nan"), float("nan")
    var_b = float(np.var(bench_excess, ddof=1))
    if not np.isfinite(var_b) or var_b <= 1e-16:
        return float("nan"), float("nan")
    cov_ab = float(np.cov(asset_excess, bench_excess, ddof=1)[0, 1])
    beta = cov_ab / var_b
    alpha_daily = float(np.mean(asset_excess) - beta * np.mean(bench_excess))
    return float(beta), float(alpha_daily * trading_days)


def _safe_corr(x: np.ndarray, y: np.ndarray, *, min_obs: int = 10) -> float:
    if len(x) < min_obs or len(y) < min_obs:
        return float("nan")
    sx = float(np.std(x, ddof=1))
    sy = float(np.std(y, ddof=1))
    if sx <= 1e-16 or sy <= 1e-16:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def compute_rolling_benchmark_metrics(
    asset_returns: pd.Series,
    benchmark_returns: pd.Series,
    *,
    window: int = 60,
    rf_daily: pd.Series | None = None,
) -> pd.DataFrame:
    """Compute rolling beta and rolling correlation against the benchmark on aligned dates."""
    cols = [f"rolling_beta_{window}d", f"rolling_corr_{window}d"]
    aligned = _align_two_series(asset_returns, benchmark_returns, rf_daily=rf_daily)
    if aligned.empty or window < 2:
        return pd.DataFrame(columns=cols)

    asset_ex = aligned["asset"] - aligned["rf"]
    bench_ex = aligned["bench"] - aligned["rf"]
    cov_ab = asset_ex.rolling(window=window, min_periods=window).cov(bench_ex)
    var_b = bench_ex.rolling(window=window, min_periods=window).var(ddof=1)
    rolling_beta = cov_ab / var_b.where(var_b > 1e-16)
    rolling_corr = (
        aligned["asset"].rolling(window=window, min_periods=window).corr(aligned["bench"])
    )

    return pd.DataFrame(
        {
            cols[0]: rolling_beta,
            cols[1]: rolling_corr,
        },
        index=aligned.index,
    )


def compute_benchmark_metrics(
    asset_returns: pd.Series,
    benchmark_returns: pd.Series,
    *,
    rf_daily: pd.Series | None = None,
    trading_days: int = TRADING_DAYS_PER_YEAR,
    min_obs: int = 20,
    is_benchmark: bool = False,
) -> dict[str, object]:
    """Compute full-period & conditional benchmark-relative metrics on aligned trading dates."""
    if is_benchmark:
        aligned = _align_two_series(asset_returns, benchmark_returns, rf_daily=rf_daily)
        return {
            "aligned_observations": int(len(aligned)),
            "annualized_excess_return_vs_benchmark": 0.0,
            "relative_cumulative_return": 0.0,
            "beta": 1.0 if len(aligned) >= min_obs else float("nan"),
            "jensens_alpha": 0.0 if len(aligned) >= min_obs else float("nan"),
            "tracking_error": 0.0,
            "information_ratio": float("nan"),
            "benchmark_correlation": 1.0 if len(aligned) >= min_obs else float("nan"),
            "downside_beta": 1.0 if len(aligned) >= min_obs else float("nan"),
            "upside_beta": 1.0 if len(aligned) >= min_obs else float("nan"),
            "downside_correlation": 1.0 if len(aligned) >= min_obs else float("nan"),
            "upside_correlation": 1.0 if len(aligned) >= min_obs else float("nan"),
        }

    aligned = _align_two_series(asset_returns, benchmark_returns, rf_daily=rf_daily)
    if len(aligned) < min_obs:
        return {
            "aligned_observations": int(len(aligned)),
            "annualized_excess_return_vs_benchmark": float("nan"),
            "relative_cumulative_return": float("nan"),
            "beta": float("nan"),
            "jensens_alpha": float("nan"),
            "tracking_error": float("nan"),
            "information_ratio": float("nan"),
            "benchmark_correlation": float("nan"),
            "downside_beta": float("nan"),
            "upside_beta": float("nan"),
            "downside_correlation": float("nan"),
            "upside_correlation": float("nan"),
        }

    asset_arr = aligned["asset"].to_numpy()
    bench_arr = aligned["bench"].to_numpy()
    asset_ex = (aligned["asset"] - aligned["rf"]).to_numpy()
    bench_ex = (aligned["bench"] - aligned["rf"]).to_numpy()

    beta, jensens_alpha = _safe_ols_beta_alpha(
        asset_ex,
        bench_ex,
        min_obs=min_obs,
        trading_days=trading_days,
    )

    active = asset_arr - bench_arr
    ann_active = float(np.mean(active) * trading_days)
    te = float(np.std(active, ddof=1) * np.sqrt(trading_days))
    info_ratio = float(ann_active / te) if np.isfinite(te) and te > 1e-16 else float("nan")

    cum_asset = float(np.prod(1.0 + asset_arr) - 1.0)
    cum_bench = float(np.prod(1.0 + bench_arr) - 1.0)
    rel_cum = cum_asset - cum_bench

    full_corr = _safe_corr(asset_arr, bench_arr, min_obs=min_obs)

    neg_mask = bench_arr < 0.0
    pos_mask = bench_arr > 0.0
    down_beta, _ = _safe_ols_beta_alpha(
        asset_ex[neg_mask],
        bench_ex[neg_mask],
        min_obs=min(min_obs, 10),
        trading_days=trading_days,
    )
    up_beta, _ = _safe_ols_beta_alpha(
        asset_ex[pos_mask],
        bench_ex[pos_mask],
        min_obs=min(min_obs, 10),
        trading_days=trading_days,
    )
    down_corr = _safe_corr(asset_arr[neg_mask], bench_arr[neg_mask], min_obs=min(min_obs, 10))
    up_corr = _safe_corr(asset_arr[pos_mask], bench_arr[pos_mask], min_obs=min(min_obs, 10))

    return {
        "aligned_observations": int(len(aligned)),
        "annualized_excess_return_vs_benchmark": ann_active,
        "relative_cumulative_return": rel_cum,
        "beta": beta,
        "jensens_alpha": jensens_alpha,
        "tracking_error": te,
        "information_ratio": info_ratio,
        "benchmark_correlation": full_corr,
        "downside_beta": down_beta,
        "upside_beta": up_beta,
        "downside_correlation": down_corr,
        "upside_correlation": up_corr,
    }
