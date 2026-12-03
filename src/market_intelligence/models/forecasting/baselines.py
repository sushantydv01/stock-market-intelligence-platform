"""Baseline 5-day return predictors and out-of-sample evaluation metrics."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import mean_absolute_error, root_mean_squared_error


class ZeroReturnBaseline:
    """Baseline predicting zero 5-day forward return on every observation."""

    def fit(self, X: object, y: object) -> ZeroReturnBaseline:
        return self

    def predict(self, X: object) -> np.ndarray:
        return np.zeros(len(X), dtype="float64")  # type: ignore[arg-type]


class HistoricalMeanBaseline:
    """Baseline predicting the training-window mean 5-day forward return."""

    def __init__(self) -> None:
        self.mean_return_: float = 0.0

    def fit(self, X: object, y: np.ndarray) -> HistoricalMeanBaseline:
        arr = np.asarray(y, dtype="float64")
        valid = arr[np.isfinite(arr)]
        self.mean_return_ = float(np.mean(valid)) if len(valid) > 0 else 0.0
        return self

    def predict(self, X: object) -> np.ndarray:
        return np.full(len(X), self.mean_return_, dtype="float64")  # type: ignore[arg-type]


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute MAE, RMSE, out-of-sample R^2, directional accuracy, and bias metrics."""
    yt = np.asarray(y_true, dtype="float64")
    yp = np.asarray(y_pred, dtype="float64")
    if len(yt) == 0:
        return {
            "observations": 0.0,
            "mae": float("nan"),
            "rmse": float("nan"),
            "r2_oos": float("nan"),
            "directional_accuracy": float("nan"),
            "mean_prediction": float("nan"),
            "mean_realized": float("nan"),
            "prediction_bias": float("nan"),
        }

    mae = float(mean_absolute_error(yt, yp))
    rmse = float(root_mean_squared_error(yt, yp))

    ss_res = float(np.sum((yt - yp) ** 2))
    ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))
    r2_oos = float(1.0 - ss_res / ss_tot) if ss_tot > 1e-16 else float("nan")

    # Directional accuracy: sign agreement on non-zero realized returns (or >=0 vs <0 if zero pred).
    non_zero_pred = yp != 0.0
    if np.any(non_zero_pred):
        dir_acc = float(np.mean((yp >= 0.0) == (yt >= 0.0)))
    else:
        # Zero-return baseline predicts 0.0 -> compare against non-negative/positive direction
        dir_acc = float(np.mean(yt >= 0.0))

    mean_pred = float(np.mean(yp))
    mean_real = float(np.mean(yt))
    return {
        "observations": float(len(yt)),
        "mae": mae,
        "rmse": rmse,
        "r2_oos": r2_oos,
        "directional_accuracy": dir_acc,
        "mean_prediction": mean_pred,
        "mean_realized": mean_real,
        "prediction_bias": float(mean_pred - mean_real),
    }
