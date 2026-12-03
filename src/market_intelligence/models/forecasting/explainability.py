"""Explainability: Ridge coefficients, RF importances, held-out permutation & fold stability."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

from market_intelligence.models.forecasting.forecasters import ModelEvaluationBundle


def compute_explainability_table(
    bundle: ModelEvaluationBundle,
    df_supervised: pd.DataFrame,
    final_test_idx: np.ndarray,
    *,
    n_repeats: int = 8,
) -> pd.DataFrame:
    """Compute Ridge coefficients, RF importances, held-out permutation importance & fold std.

    Feature importance describes model sensitivity on historical data and must not be
    interpreted as causal proof.
    """
    cols = bundle.feature_columns
    X_test = df_supervised[cols].to_numpy(dtype="float64")[final_test_idx]
    y_test = df_supervised["target_fwd_5d_return"].to_numpy(dtype="float64")[final_test_idx]

    ridge_final_coefs = bundle.final_ridge_pipeline.named_steps["model"].coef_
    rf_final_imp = bundle.final_rf_pipeline.named_steps["model"].feature_importances_

    # Fold stability across walk-forward folds
    ridge_fold_coefs = np.vstack(
        [p.named_steps["model"].coef_ for p in bundle.fold_ridge_pipelines]
    )
    rf_fold_imps = np.vstack(
        [p.named_steps["model"].feature_importances_ for p in bundle.fold_rf_pipelines]
    )

    ridge_perm = permutation_importance(
        bundle.final_ridge_pipeline,
        X_test,
        y_test,
        scoring="neg_root_mean_squared_error",
        n_repeats=n_repeats,
        random_state=42,
        n_jobs=1,
    )
    rf_perm = permutation_importance(
        bundle.final_rf_pipeline,
        X_test,
        y_test,
        scoring="neg_root_mean_squared_error",
        n_repeats=n_repeats,
        random_state=42,
        n_jobs=1,
    )

    rows: list[dict[str, object]] = []
    for i, feat in enumerate(cols):
        ridge_signs = np.sign(ridge_fold_coefs[:, i])
        non_zero_signs = ridge_signs[ridge_signs != 0]
        sign_consistency = (
            float(np.abs(np.mean(non_zero_signs))) if len(non_zero_signs) > 0 else 0.0
        )
        rows.append(
            {
                "ticker": bundle.ticker,
                "feature": feat,
                "ridge_coef": float(ridge_final_coefs[i]),
                "ridge_abs_coef": float(abs(ridge_final_coefs[i])),
                "ridge_coef_fold_mean": float(np.mean(ridge_fold_coefs[:, i])),
                "ridge_coef_fold_std": float(np.std(ridge_fold_coefs[:, i], ddof=1))
                if ridge_fold_coefs.shape[0] >= 2
                else 0.0,
                "ridge_sign_consistency": sign_consistency,
                "ridge_perm_importance_mean": float(ridge_perm.importances_mean[i]),
                "ridge_perm_importance_std": float(ridge_perm.importances_std[i]),
                "rf_impurity_importance": float(rf_final_imp[i]),
                "rf_impurity_fold_mean": float(np.mean(rf_fold_imps[:, i])),
                "rf_impurity_fold_std": float(np.std(rf_fold_imps[:, i], ddof=1))
                if rf_fold_imps.shape[0] >= 2
                else 0.0,
                "rf_perm_importance_mean": float(rf_perm.importances_mean[i]),
                "rf_perm_importance_std": float(rf_perm.importances_std[i]),
            }
        )

    return (
        pd.DataFrame(rows)
        .sort_values("rf_impurity_importance", ascending=False)
        .reset_index(drop=True)
    )
