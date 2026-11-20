import pandas as pd
import pytest

from src.strategy.causal_wfo import build_causal_folds


def test_walk_forward_uses_only_earlier_training_and_disjoint_validation_windows():
    dates = pd.date_range("2024-01-01", periods=240, freq="D")
    frame = pd.DataFrame({"date": dates.repeat(2), "number": [0, 1] * len(dates)})
    folds, coverage = build_causal_folds(frame, n_folds=3, vault_days=10, gap_days=5, min_train_days=30)
    seen_validation = set()
    for fold in folds:
        train = set(frame.iloc[fold.train_idx]["date"])
        val = set(frame.iloc[fold.val_idx]["date"])
        vault = set(frame.iloc[fold.vault_idx]["date"])
        assert (min(val) - max(train)).days >= 5
        assert max(val) < min(vault)
        assert not seen_validation.intersection(val)
        seen_validation.update(val)
    assert coverage["all_folds_causal"] and coverage["validation_windows_nonoverlapping"]


def test_walk_forward_rejects_insufficient_history():
    frame = pd.DataFrame({"date": pd.date_range("2025-01-01", periods=20)})
    with pytest.raises(ValueError):
        build_causal_folds(frame, n_folds=3, vault_days=10, gap_days=5, min_train_days=30)
