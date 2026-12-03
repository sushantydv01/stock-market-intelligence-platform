"""Distribution, hypothesis testing, and descriptive calendar/seasonal analysis."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.stattools import adfuller

from market_intelligence.analytics.returns import compute_periodic_returns

WEEKDAY_ORDER = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")


def compute_distribution_stats(
    returns: pd.Series,
    *,
    lags: tuple[int, ...] = (1, 2, 5, 10, 21),
) -> dict[str, object]:
    """Compute moments, quantiles, frequencies, and autocorrelations for daily returns."""
    clean = returns.dropna().astype("float64")
    n = len(clean)
    if n == 0:
        out: dict[str, object] = {
            "observations": 0,
            "mean": float("nan"),
            "median": float("nan"),
            "std": float("nan"),
            "variance": float("nan"),
            "skewness": float("nan"),
            "excess_kurtosis": float("nan"),
            "min": float("nan"),
            "max": float("nan"),
            "p01": float("nan"),
            "p05": float("nan"),
            "p25": float("nan"),
            "p75": float("nan"),
            "p95": float("nan"),
            "p99": float("nan"),
            "iqr": float("nan"),
            "positive_pct": float("nan"),
            "negative_pct": float("nan"),
            "zero_pct": float("nan"),
        }
        for lag in lags:
            out[f"autocorr_lag_{lag}"] = float("nan")
        return out

    arr = clean.to_numpy()
    std_val = float(clean.std(ddof=1)) if n >= 2 else float("nan")
    var_val = float(clean.var(ddof=1)) if n >= 2 else float("nan")

    if n >= 3 and np.isfinite(std_val) and std_val > 1e-16:
        skew_val = float(stats.skew(arr, bias=False))
        kurt_val = float(stats.kurtosis(arr, fisher=True, bias=False)) if n >= 4 else float("nan")
    else:
        skew_val = float("nan")
        kurt_val = float("nan")

    p25 = float(np.quantile(arr, 0.25))
    p75 = float(np.quantile(arr, 0.75))

    result: dict[str, object] = {
        "observations": int(n),
        "mean": float(np.mean(arr)),
        "median": float(np.median(arr)),
        "std": std_val,
        "variance": var_val,
        "skewness": skew_val,
        "excess_kurtosis": kurt_val,
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
        "p01": float(np.quantile(arr, 0.01)),
        "p05": float(np.quantile(arr, 0.05)),
        "p25": p25,
        "p75": p75,
        "p95": float(np.quantile(arr, 0.95)),
        "p99": float(np.quantile(arr, 0.99)),
        "iqr": float(p75 - p25),
        "positive_pct": float((arr > 0.0).mean()),
        "negative_pct": float((arr < 0.0).mean()),
        "zero_pct": float((arr == 0.0).mean()),
    }

    for lag in lags:
        if n > lag + 1:
            x0 = clean.iloc[:-lag].to_numpy()
            x1 = clean.iloc[lag:].to_numpy()
            if float(np.std(x0, ddof=1)) > 1e-16 and float(np.std(x1, ddof=1)) > 1e-16:
                ac = float(np.corrcoef(x0, x1)[0, 1])
                result[f"autocorr_lag_{lag}"] = ac if np.isfinite(ac) else float("nan")
            else:
                result[f"autocorr_lag_{lag}"] = float("nan")
        else:
            result[f"autocorr_lag_{lag}"] = float("nan")

    return result


def run_statistical_tests(
    returns: pd.Series,
    *,
    ljung_box_lags: tuple[int, ...] = (5, 10, 20),
) -> list[dict[str, object]]:
    """Run Jarque-Bera, Augmented Dickey-Fuller, and Ljung-Box tests with safe guards."""
    clean = returns.dropna().astype("float64")
    n = len(clean)
    arr = clean.to_numpy()
    is_constant = n < 2 or float(np.std(arr, ddof=1)) <= 1e-16

    rows: list[dict[str, object]] = []

    # 1. Jarque-Bera normality test (H0: skewness=0 and excess kurtosis=0)
    if n >= 8 and not is_constant:
        jb_res = stats.jarque_bera(arr)
        rows.append(
            {
                "test_name": "jarque_bera",
                "lag": None,
                "observations": n,
                "statistic": float(jb_res.statistic),
                "p_value": float(jb_res.pvalue),
                "null_hypothesis": (
                    "Returns follow a normal distribution (skew=0, excess kurtosis=0)"
                ),
                "reject_at_5pct": bool(jb_res.pvalue < 0.05),
                "note": "Large N often rejects normality for mild fat tails.",
            }
        )
    else:
        rows.append(
            {
                "test_name": "jarque_bera",
                "lag": None,
                "observations": n,
                "statistic": float("nan"),
                "p_value": float("nan"),
                "null_hypothesis": (
                    "Returns follow a normal distribution (skew=0, excess kurtosis=0)"
                ),
                "reject_at_5pct": None,
                "note": "Skipped: constant series or fewer than 8 observations.",
            }
        )

    # 2. Augmented Dickey-Fuller unit-root test (H0: unit root / non-stationary)
    if n >= 20 and not is_constant:
        adf_res = adfuller(arr, autolag="AIC", result_object=False)
        rows.append(
            {
                "test_name": "augmented_dickey_fuller",
                "lag": int(adf_res[2]),
                "observations": int(adf_res[3]),
                "statistic": float(adf_res[0]),
                "p_value": float(adf_res[1]),
                "null_hypothesis": "Series has a unit root (non-stationary)",
                "reject_at_5pct": bool(adf_res[1] < 0.05),
                "note": "Tests linear unit root; does not rule out volatility clustering.",
            }
        )
    else:
        rows.append(
            {
                "test_name": "augmented_dickey_fuller",
                "lag": None,
                "observations": n,
                "statistic": float("nan"),
                "p_value": float("nan"),
                "null_hypothesis": "Series has a unit root (non-stationary)",
                "reject_at_5pct": None,
                "note": "Skipped: constant series or fewer than 20 observations.",
            }
        )

    # 3. Ljung-Box autocorrelation test (H0: no serial correlation up to lag k)
    valid_lags = [lag for lag in ljung_box_lags if n > lag + 5]
    if valid_lags and not is_constant:
        lb_df = acorr_ljungbox(clean, lags=valid_lags, return_df=True)
        for lag in valid_lags:
            stat = float(lb_df.loc[lag, "lb_stat"])
            pval = float(lb_df.loc[lag, "lb_pvalue"])
            rows.append(
                {
                    "test_name": "ljung_box",
                    "lag": int(lag),
                    "observations": n,
                    "statistic": stat,
                    "p_value": pval,
                    "null_hypothesis": f"No autocorrelation up to lag {lag}",
                    "reject_at_5pct": bool(pval < 0.05),
                    "note": "Statistical significance does not imply tradable predictability.",
                }
            )
    else:
        for lag in ljung_box_lags:
            rows.append(
                {
                    "test_name": "ljung_box",
                    "lag": int(lag),
                    "observations": n,
                    "statistic": float("nan"),
                    "p_value": float("nan"),
                    "null_hypothesis": f"No autocorrelation up to lag {lag}",
                    "reject_at_5pct": None,
                    "note": "Skipped: constant series or insufficient observations for lag.",
                }
            )

    return rows


def compute_weekday_analysis(returns: pd.Series) -> pd.DataFrame:
    """Compute descriptive return distribution by weekday with observation counts."""
    cols = [
        "weekday",
        "observations",
        "mean",
        "median",
        "std",
        "min",
        "p25",
        "p75",
        "max",
        "positive_pct",
    ]
    clean = returns.dropna().astype("float64")
    if clean.empty:
        return pd.DataFrame(columns=cols)

    df = pd.DataFrame({"return": clean.values, "weekday": clean.index.day_name()})
    rows: list[dict[str, object]] = []
    for wd in WEEKDAY_ORDER:
        sub = df.loc[df["weekday"] == wd, "return"]
        if sub.empty:
            continue
        rows.append(
            {
                "weekday": wd,
                "observations": int(len(sub)),
                "mean": float(sub.mean()),
                "median": float(sub.median()),
                "std": float(sub.std(ddof=1)) if len(sub) >= 2 else float("nan"),
                "min": float(sub.min()),
                "p25": float(sub.quantile(0.25)),
                "p75": float(sub.quantile(0.75)),
                "max": float(sub.max()),
                "positive_pct": float((sub > 0.0).mean()),
            }
        )
    return pd.DataFrame(rows, columns=cols)


def compute_monthly_seasonality(prices: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute chronological monthly returns and descriptive calendar-month summary."""
    monthly_rets = compute_periodic_returns(prices, "ME")
    chron_cols = ["year", "month", "month_name", "period_end_date", "monthly_return"]
    season_cols = [
        "month",
        "month_name",
        "observations",
        "mean",
        "median",
        "std",
        "min",
        "max",
        "positive_pct",
    ]
    if monthly_rets.empty:
        return pd.DataFrame(columns=chron_cols), pd.DataFrame(columns=season_cols)

    chron = pd.DataFrame(
        {
            "year": monthly_rets.index.year,
            "month": monthly_rets.index.month,
            "month_name": monthly_rets.index.month_name(),
            "period_end_date": [ts.date() for ts in monthly_rets.index],
            "monthly_return": monthly_rets.values,
        }
    )

    season_rows: list[dict[str, object]] = []
    for m in range(1, 13):
        sub = chron.loc[chron["month"] == m, "monthly_return"]
        if sub.empty:
            continue
        m_name = str(chron.loc[chron["month"] == m, "month_name"].iloc[0])
        season_rows.append(
            {
                "month": m,
                "month_name": m_name,
                "observations": int(len(sub)),
                "mean": float(sub.mean()),
                "median": float(sub.median()),
                "std": float(sub.std(ddof=1)) if len(sub) >= 2 else float("nan"),
                "min": float(sub.min()),
                "max": float(sub.max()),
                "positive_pct": float((sub > 0.0).mean()),
            }
        )

    return chron, pd.DataFrame(season_rows, columns=season_cols)


def compute_quarterly_performance(prices: pd.Series) -> pd.DataFrame:
    """Compute chronological quarterly returns from resampled quarter-end prices."""
    q_rets = compute_periodic_returns(prices, "QE")
    cols = ["year", "quarter", "period_end_date", "quarterly_return"]
    if q_rets.empty:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(
        {
            "year": q_rets.index.year,
            "quarter": q_rets.index.quarter,
            "period_end_date": [ts.date() for ts in q_rets.index],
            "quarterly_return": q_rets.values,
        }
    )
