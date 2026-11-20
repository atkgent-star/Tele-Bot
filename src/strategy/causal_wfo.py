"""Build chronological walk-forward folds with a separate internal vault."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.strategy.cpcv_block_splitter import BlockFold


def build_causal_folds(df, n_folds=10, vault_days=30, gap_days=30, min_train_days=730):
    dates = pd.to_datetime(df["date"], errors="raise")
    if dates.isna().any() or vault_days < 1 or gap_days < 1 or n_folds < 1:
        raise ValueError("Invalid dates or walk-forward split settings")
    vault_start = dates.max().normalize() - pd.Timedelta(days=vault_days - 1)
    active_indices = np.flatnonzero((dates < vault_start).to_numpy())
    vault_indices = np.flatnonzero((dates >= vault_start).to_numpy())
    if not len(active_indices) or not len(vault_indices):
        raise ValueError("Walk-forward requires both active history and an internal vault")
    active_dates = dates.iloc[active_indices]
    first_day = active_dates.min().normalize()
    first_validation = first_day + pd.Timedelta(days=min_train_days + gap_days)
    last_validation = active_dates.max().normalize() - pd.Timedelta(days=gap_days)
    available_days = (last_validation - first_validation).days + 1
    val_window = available_days // n_folds
    if val_window < 1:
        raise ValueError("Not enough historical days for the requested walk-forward folds")
    previous_validation = set()
    folds = []
    for fold_number in range(1, n_folds + 1):
        val_start = first_validation + pd.Timedelta(days=(fold_number - 1) * val_window)
        val_end = last_validation if fold_number == n_folds else val_start + pd.Timedelta(days=val_window - 1)
        train_end = val_start - pd.Timedelta(days=gap_days)
        train_idx = np.flatnonzero((dates < train_end).to_numpy())
        val_idx = np.flatnonzero(((dates >= val_start) & (dates < val_end + pd.Timedelta(days=1))).to_numpy())
        if not len(train_idx) or not len(val_idx):
            raise ValueError(f"Fold {fold_number} has an empty train or validation set")
        train_dates, val_dates = dates.iloc[train_idx], dates.iloc[val_idx]
        if train_dates.max() >= val_dates.min() or (val_dates.min() - train_dates.max()).days < gap_days:
            raise ValueError(f"Fold {fold_number} is not strictly chronological with the required gap")
        val_days = set(val_dates.dt.normalize())
        if previous_validation & val_days:
            raise ValueError("Walk-forward validation windows overlap")
        previous_validation.update(val_days)
        folds.append(BlockFold(fold_id=fold_number, train_start=str(first_day.date()), train_end=str(train_end.date()),
            val_start=str(val_start.date()), val_end=str(val_end.date()), train_indices=train_idx, val_indices=val_idx,
            vault_indices=vault_indices, purge_days=gap_days))
    return folds, {
        "kind": "forward", "all_folds_causal": True, "validation_windows_nonoverlapping": True,
        "folds": len(folds), "gap_days": gap_days, "warmup_days": min_train_days,
        "validation_window_days": val_window, "internal_vault_start": str(vault_start.date()),
        "first_validation": str(dates.iloc[folds[0].val_idx].min().date()),
        "last_validation": str(dates.iloc[folds[-1].val_idx].max().date()),
    }
