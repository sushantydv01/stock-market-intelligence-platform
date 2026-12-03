"""Leakage-safe chronological walk-forward and final held-out splits with purge gaps."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class WalkForwardFold:
    """Indices and date boundaries for a single purged expanding-window fold."""

    fold_id: int
    train_idx: np.ndarray
    val_idx: np.ndarray
    train_start_date: object
    train_end_date: object
    val_start_date: object
    val_end_date: object
    purge_gap_sessions: int


@dataclass(frozen=True)
class ChronologicalDatasetSplit:
    """Complete chronological split with walk-forward dev folds and untouched test set."""

    folds: list[WalkForwardFold]
    final_train_idx: np.ndarray
    final_test_idx: np.ndarray
    final_train_start_date: object
    final_train_end_date: object
    final_test_start_date: object
    final_test_end_date: object
    purge_gap_sessions: int


def build_chronological_splits(
    dates: pd.Series,
    *,
    n_folds: int = 4,
    test_fraction: float = 0.20,
    purge_days: int = 5,
    min_train_size: int = 252,
) -> ChronologicalDatasetSplit:
    """Create purged expanding-window walk-forward folds and an untouched final test set.

    Guarantees:
    - ``dates`` are strictly monotonically increasing (asserted).
    - Every training window ends at least ``purge_days`` trading sessions before the
      validation or final test window starts, preventing overlapping 5-day forward
      return label leakage.
    """
    if n_folds < 1:
        raise ValueError("n_folds must be >= 1.")
    if not 0.05 <= test_fraction <= 0.50:
        raise ValueError("test_fraction must be in [0.05, 0.50].")
    if purge_days < 0:
        raise ValueError("purge_days must be >= 0.")

    n = len(dates)
    if n < min_train_size + purge_days + n_folds * 10:
        raise ValueError(
            f"Insufficient observations ({n}) for chronological walk-forward splitting."
        )

    dt_arr = pd.to_datetime(dates).reset_index(drop=True)
    if not dt_arr.is_monotonic_increasing:
        raise ValueError("Dates must be sorted chronologically before splitting.")

    test_size = max(10, int(round(n * test_fraction)))
    dev_end = n - test_size
    final_train_end = dev_end - purge_days
    if final_train_end < min_train_size:
        raise ValueError("Insufficient training observations before held-out test purge gap.")

    final_train_idx = np.arange(0, final_train_end, dtype=int)
    final_test_idx = np.arange(dev_end, n, dtype=int)

    # Carve n_folds equal validation blocks after an initial training core.
    usable_val_span = dev_end - (min_train_size + purge_days)
    if usable_val_span < n_folds * 10:
        raise ValueError("Insufficient development span for requested n_folds and purge_days.")

    val_block = usable_val_span // n_folds
    folds: list[WalkForwardFold] = []
    for k in range(n_folds):
        val_start = (min_train_size + purge_days) + k * val_block
        val_end = dev_end if k == n_folds - 1 else val_start + val_block
        train_end = val_start - purge_days
        if train_end < min_train_size or val_end <= val_start:
            raise ValueError(f"Invalid fold boundaries at fold {k}.")

        train_idx = np.arange(0, train_end, dtype=int)
        val_idx = np.arange(val_start, val_end, dtype=int)
        folds.append(
            WalkForwardFold(
                fold_id=k + 1,
                train_idx=train_idx,
                val_idx=val_idx,
                train_start_date=dates.iloc[train_idx[0]],
                train_end_date=dates.iloc[train_idx[-1]],
                val_start_date=dates.iloc[val_idx[0]],
                val_end_date=dates.iloc[val_idx[-1]],
                purge_gap_sessions=purge_days,
            )
        )

    return ChronologicalDatasetSplit(
        folds=folds,
        final_train_idx=final_train_idx,
        final_test_idx=final_test_idx,
        final_train_start_date=dates.iloc[final_train_idx[0]],
        final_train_end_date=dates.iloc[final_train_idx[-1]],
        final_test_start_date=dates.iloc[final_test_idx[0]],
        final_test_end_date=dates.iloc[final_test_idx[-1]],
        purge_gap_sessions=purge_days,
    )
