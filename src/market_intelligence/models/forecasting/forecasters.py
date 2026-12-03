"""Train-only Ridge and Random Forest 5-day return forecasters with walk-forward tuning."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from market_intelligence.models.forecasting.baselines import (
    HistoricalMeanBaseline,
    ZeroReturnBaseline,
    compute_regression_metrics,
)
from market_intelligence.models.forecasting.splits import ChronologicalDatasetSplit


@dataclass(frozen=True)
class ModelEvaluationBundle:
    """Complete walk-forward and final held-out test outputs for a single ticker."""

    ticker: str
    feature_columns: list[str]
    selected_ridge_alpha: float
    selected_rf_max_depth: int
    walk_forward_df: pd.DataFrame
    test_metrics_df: pd.DataFrame
    test_predictions_df: pd.DataFrame
    final_ridge_pipeline: Pipeline
    final_rf_pipeline: Pipeline
    fold_ridge_pipelines: list[Pipeline]
    fold_rf_pipelines: list[Pipeline]


def make_ridge_pipeline(alpha: float = 10.0) -> Pipeline:
    """Build a leakage-safe Ridge pipeline (median imputer + standard scaler + Ridge)."""
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scaler", StandardScaler()),
            ("model", Ridge(alpha=alpha)),
        ]
    )


def make_rf_pipeline(*, max_depth: int = 4, n_estimators: int = 120) -> Pipeline:
    """Build a memory-conservative Random Forest pipeline (single-threaded for 8 GB RAM)."""
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            (
                "model",
                RandomForestRegressor(
                    n_estimators=n_estimators,
                    max_depth=max_depth,
                    min_samples_leaf=20,
                    max_features="sqrt",
                    random_state=42,
                    n_jobs=1,
                ),
            ),
        ]
    )


def evaluate_ticker_forecasters(
    ticker: str,
    df_supervised: pd.DataFrame,
    feature_columns: list[str],
    split: ChronologicalDatasetSplit,
    *,
    ridge_alphas: tuple[float, ...] = (1.0, 10.0, 100.0, 500.0),
    rf_depths: tuple[int, ...] = (3, 5),
) -> ModelEvaluationBundle:
    """Tune hyperparameters solely on walk-forward dev folds, then evaluate untouched test set."""
    X_all = df_supervised[feature_columns].to_numpy(dtype="float64")
    y_all = df_supervised["target_fwd_5d_return"].to_numpy(dtype="float64")
    dates = df_supervised["date"].reset_index(drop=True)

    # 1. Select Ridge alpha and RF max_depth strictly via mean validation RMSE across dev folds.
    best_alpha = ridge_alphas[0]
    best_ridge_rmse = float("inf")
    for alpha in ridge_alphas:
        fold_rmses: list[float] = []
        for fold in split.folds:
            pipe = make_ridge_pipeline(alpha=alpha)
            pipe.fit(X_all[fold.train_idx], y_all[fold.train_idx])
            pred = pipe.predict(X_all[fold.val_idx])
            fold_rmses.append(compute_regression_metrics(y_all[fold.val_idx], pred)["rmse"])
        mean_rmse = float(np.mean(fold_rmses))
        if mean_rmse < best_ridge_rmse:
            best_ridge_rmse = mean_rmse
            best_alpha = alpha

    best_depth = rf_depths[0]
    best_rf_rmse = float("inf")
    for depth in rf_depths:
        fold_rmses = []
        for fold in split.folds:
            pipe = make_rf_pipeline(max_depth=depth)
            pipe.fit(X_all[fold.train_idx], y_all[fold.train_idx])
            pred = pipe.predict(X_all[fold.val_idx])
            fold_rmses.append(compute_regression_metrics(y_all[fold.val_idx], pred)["rmse"])
        mean_rmse = float(np.mean(fold_rmses))
        if mean_rmse < best_rf_rmse:
            best_rf_rmse = mean_rmse
            best_depth = depth

    # 2. Record walk-forward fold performance across all 4 models.
    wf_rows: list[dict[str, object]] = []
    fold_ridge_pipes: list[Pipeline] = []
    fold_rf_pipes: list[Pipeline] = []

    for fold in split.folds:
        X_tr, y_tr = X_all[fold.train_idx], y_all[fold.train_idx]
        X_va, y_va = X_all[fold.val_idx], y_all[fold.val_idx]

        zero_m = ZeroReturnBaseline().fit(X_tr, y_tr)
        mean_m = HistoricalMeanBaseline().fit(X_tr, y_tr)
        ridge_m = make_ridge_pipeline(alpha=best_alpha).fit(X_tr, y_tr)
        rf_m = make_rf_pipeline(max_depth=best_depth).fit(X_tr, y_tr)

        fold_ridge_pipes.append(ridge_m)
        fold_rf_pipes.append(rf_m)

        for model_name, model in [
            ("zero_return_baseline", zero_m),
            ("historical_mean_baseline", mean_m),
            ("ridge_regression", ridge_m),
            ("random_forest", rf_m),
        ]:
            preds = model.predict(X_va)
            metrics = compute_regression_metrics(y_va, preds)
            wf_rows.append(
                {
                    "ticker": ticker,
                    "fold_id": fold.fold_id,
                    "model": model_name,
                    "train_obs": int(len(fold.train_idx)),
                    "val_obs": int(len(fold.val_idx)),
                    "purge_gap_sessions": fold.purge_gap_sessions,
                    "train_end_date": fold.train_end_date,
                    "val_start_date": fold.val_start_date,
                    "val_end_date": fold.val_end_date,
                    **metrics,
                }
            )

    # 3. Fit final models on purged development set and evaluate once on untouched held-out test.
    X_ftr, y_ftr = X_all[split.final_train_idx], y_all[split.final_train_idx]
    X_te, y_te = X_all[split.final_test_idx], y_all[split.final_test_idx]
    te_dates = dates.iloc[split.final_test_idx].reset_index(drop=True)

    zero_final = ZeroReturnBaseline().fit(X_ftr, y_ftr)
    mean_final = HistoricalMeanBaseline().fit(X_ftr, y_ftr)
    ridge_final = make_ridge_pipeline(alpha=best_alpha).fit(X_ftr, y_ftr)
    rf_final = make_rf_pipeline(max_depth=best_depth).fit(X_ftr, y_ftr)

    test_rows: list[dict[str, object]] = []
    pred_rows: list[pd.DataFrame] = []

    for model_name, model in [
        ("zero_return_baseline", zero_final),
        ("historical_mean_baseline", mean_final),
        ("ridge_regression", ridge_final),
        ("random_forest", rf_final),
    ]:
        preds = model.predict(X_te)
        metrics = compute_regression_metrics(y_te, preds)
        test_rows.append(
            {
                "ticker": ticker,
                "model": model_name,
                "split": "final_test",
                "train_obs": int(len(split.final_train_idx)),
                "test_obs": int(len(split.final_test_idx)),
                "purge_gap_sessions": split.purge_gap_sessions,
                "train_end_date": split.final_train_end_date,
                "test_start_date": split.final_test_start_date,
                "test_end_date": split.final_test_end_date,
                "selected_ridge_alpha": best_alpha if model_name == "ridge_regression" else np.nan,
                "selected_rf_max_depth": best_depth if model_name == "random_forest" else np.nan,
                **metrics,
            }
        )
        pred_rows.append(
            pd.DataFrame(
                {
                    "ticker": ticker,
                    "date": te_dates.values,
                    "model": model_name,
                    "realized_fwd_5d_return": y_te,
                    "predicted_fwd_5d_return": preds,
                    "error": y_te - preds,
                    "abs_error": np.abs(y_te - preds),
                }
            )
        )

    return ModelEvaluationBundle(
        ticker=ticker,
        feature_columns=feature_columns,
        selected_ridge_alpha=best_alpha,
        selected_rf_max_depth=best_depth,
        walk_forward_df=pd.DataFrame(wf_rows),
        test_metrics_df=pd.DataFrame(test_rows),
        test_predictions_df=pd.concat(pred_rows, ignore_index=True),
        final_ridge_pipeline=ridge_final,
        final_rf_pipeline=rf_final,
        fold_ridge_pipelines=fold_ridge_pipes,
        fold_rf_pipelines=fold_rf_pipes,
    )
