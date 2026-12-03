"""Descriptive volatility-based market regime classification and transition analysis."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from market_intelligence.validation.market_data_validation import normalize_date_series

REGIME_LABELS = ("Low Volatility", "Normal Volatility", "High Volatility")


@dataclass(frozen=True)
class RegimeResult:
    """Regime time series, per-regime statistics, and transition probabilities."""

    regime_series_df: pd.DataFrame
    regime_summary_df: pd.DataFrame
    transition_matrix_df: pd.DataFrame
    low_threshold: float
    high_threshold: float


def classify_volatility_regimes(
    ticker_df: pd.DataFrame,
    *,
    ticker: str,
    train_fraction: float = 0.80,
    vol_window: int = 20,
) -> RegimeResult:
    """Classify historical trading days into Low / Normal / High volatility regimes.

    Thresholds (33rd and 67th percentiles of ``vol_20d``) are calibrated strictly on
    the initial ``train_fraction`` chronological segment so held-out test regimes never
    incorporate future volatility information. Descriptive historical summary only;
    regimes are not presented as price-prediction signals.
    """
    work = ticker_df.copy()
    work["date"] = normalize_date_series(work["date"])
    work = work.sort_values("date", kind="mergesort").reset_index(drop=True)

    adj = pd.to_numeric(work["adj_close"], errors="coerce").astype("float64")
    ret_1d = adj.pct_change(fill_method=None)
    vol_20d = ret_1d.rolling(window=vol_window, min_periods=vol_window).std(ddof=1) * np.sqrt(252.0)
    fwd_5d = adj.shift(-5) / adj - 1.0

    valid_vol = vol_20d.dropna()
    if len(valid_vol) < 30:
        raise ValueError(f"Insufficient volatility observations for regime analysis of {ticker}.")

    train_cutoff = max(20, int(round(len(work) * train_fraction)))
    train_vol = vol_20d.iloc[:train_cutoff].dropna()
    if train_vol.empty:
        train_vol = valid_vol

    low_thresh = float(train_vol.quantile(1.0 / 3.0))
    high_thresh = float(train_vol.quantile(2.0 / 3.0))

    regimes = pd.Series(pd.NA, index=work.index, dtype="object")
    mask_valid = vol_20d.notna()
    regimes.loc[mask_valid & (vol_20d <= low_thresh)] = "Low Volatility"
    regimes.loc[mask_valid & (vol_20d > low_thresh) & (vol_20d <= high_thresh)] = (
        "Normal Volatility"
    )
    regimes.loc[mask_valid & (vol_20d > high_thresh)] = "High Volatility"

    series_df = pd.DataFrame(
        {
            "ticker": ticker,
            "date": work["date"],
            "split": np.where(work.index < train_cutoff, "development", "out_of_sample"),
            "vol_20d": vol_20d,
            "ret_1d": ret_1d,
            "fwd_5d_return": fwd_5d,
            "regime": regimes,
        }
    )

    labeled = series_df.dropna(subset=["regime"]).copy().reset_index(drop=True)
    # Compute consecutive regime spell lengths
    spell_ids = (labeled["regime"] != labeled["regime"].shift(1)).cumsum().rename("spell_id")
    spells = (
        labeled.groupby([spell_ids, "regime"], sort=False).size().reset_index(name="spell_days")
    )

    # Transition counts & row-normalized probabilities
    transitions = pd.crosstab(
        labeled["regime"].iloc[:-1].values,
        labeled["regime"].iloc[1:].values,
        rownames=["from_regime"],
        colnames=["to_regime"],
    ).reindex(index=REGIME_LABELS, columns=REGIME_LABELS, fill_value=0)
    trans_probs = transitions.div(transitions.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    trans_probs = trans_probs.reset_index()
    trans_probs.insert(0, "ticker", ticker)

    summary_rows: list[dict[str, object]] = []
    total_days = len(labeled)
    for reg in REGIME_LABELS:
        sub = labeled[labeled["regime"] == reg]
        reg_spells = spells[spells["regime"] == reg]["spell_days"]
        self_prob = float(trans_probs.loc[trans_probs["from_regime"] == reg, reg].iloc[0])
        if sub.empty:
            summary_rows.append(
                {
                    "ticker": ticker,
                    "regime": reg,
                    "days": 0,
                    "pct_of_sample": 0.0,
                    "mean_daily_return": float("nan"),
                    "annualized_return_approx": float("nan"),
                    "realized_annualized_vol": float("nan"),
                    "mean_5d_fwd_return": float("nan"),
                    "avg_spell_days": 0.0,
                    "max_spell_days": 0,
                    "self_transition_prob": self_prob,
                    "low_vol_threshold": low_thresh,
                    "high_vol_threshold": high_thresh,
                }
            )
            continue

        r_sub = sub["ret_1d"].dropna()
        f5_sub = sub["fwd_5d_return"].dropna()
        summary_rows.append(
            {
                "ticker": ticker,
                "regime": reg,
                "days": int(len(sub)),
                "pct_of_sample": float(len(sub) / total_days),
                "mean_daily_return": float(r_sub.mean()) if not r_sub.empty else float("nan"),
                "annualized_return_approx": (
                    float(r_sub.mean() * 252.0) if not r_sub.empty else float("nan")
                ),
                "realized_annualized_vol": (
                    float(r_sub.std(ddof=1) * np.sqrt(252.0)) if len(r_sub) >= 2 else float("nan")
                ),
                "mean_5d_fwd_return": float(f5_sub.mean()) if not f5_sub.empty else float("nan"),
                "avg_spell_days": float(reg_spells.mean()) if not reg_spells.empty else 0.0,
                "max_spell_days": int(reg_spells.max()) if not reg_spells.empty else 0,
                "self_transition_prob": self_prob,
                "low_vol_threshold": low_thresh,
                "high_vol_threshold": high_thresh,
            }
        )

    return RegimeResult(
        regime_series_df=series_df,
        regime_summary_df=pd.DataFrame(summary_rows),
        transition_matrix_df=trans_probs,
        low_threshold=low_thresh,
        high_threshold=high_thresh,
    )
