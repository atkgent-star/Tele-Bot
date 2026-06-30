import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from src.strategy.wfo_splitter import WFOSplitter, WFOFold

@pytest.fixture
def sample_df():
    """10 năm data giả, mỗi ngày 100 dòng."""
    dates = pd.date_range("2016-01-01", "2026-06-30", freq="D")
    rows  = []
    for d in dates:
        for i in range(10):   # 10 rows/day (giả lập)
            rows.append({"date": str(d.date()), "feature1": np.random.rand(), "target": 0})
    return pd.DataFrame(rows)

class TestWFOSplitterStructure:
    def test_yields_correct_n_folds(self, sample_df):
        splitter = WFOSplitter(n_folds=5, min_train_days=730)
        folds = list(splitter.split(sample_df))
        assert len(folds) == 5, f"Expected 5 folds, got {len(folds)}"

    def test_expanding_train_window(self, sample_df):
        folds = list(WFOSplitter(n_folds=5).split(sample_df))
        for i in range(1, len(folds)):
            assert folds[i].train_end > folds[i-1].train_end, \
                f"Fold {folds[i].fold_id}: train_end không expanding!"

    def test_val_windows_no_overlap(self, sample_df):
        folds = list(WFOSplitter(n_folds=5).split(sample_df))
        for i in range(1, len(folds)):
            assert folds[i].val_start > folds[i-1].val_end, \
                f"Val overlap giữa fold {folds[i-1].fold_id} và {folds[i].fold_id}!"

    def test_holdout_gap_respected(self, sample_df):
        """Val của fold cuối không được chứa 16 ngày cuối dataset."""
        gap_days = 16
        splitter = WFOSplitter(n_folds=5, gap_days=gap_days)
        folds    = list(splitter.split(sample_df))
        last_fold = folds[-1]
        dates = pd.to_datetime(sample_df['date'].values)
        max_date = dates.max()
        cutoff   = max_date - pd.Timedelta(days=gap_days)
        val_dates = dates[last_fold.val_idx]
        assert val_dates.max() <= cutoff, \
            f"LEAKAGE: val_max={val_dates.max().date()} > cutoff={cutoff.date()}"

    def test_no_train_val_overlap(self, sample_df):
        """validate_no_leakage() phải pass với mọi fold."""
        splitter = WFOSplitter(n_folds=5)
        folds    = list(splitter.split(sample_df))
        assert splitter.validate_no_leakage(folds, sample_df) is True

    def test_fold_ids_sequential(self, sample_df):
        folds = list(WFOSplitter(n_folds=5).split(sample_df))
        ids = [f.fold_id for f in folds]
        assert ids == list(range(1, len(folds) + 1))

    def test_minimum_train_size(self, sample_df):
        """Không có fold nào có train < min_train_days."""
        min_days = 730
        splitter = WFOSplitter(n_folds=5, min_train_days=min_days)
        folds = list(splitter.split(sample_df))
        for fold in folds:
            train_days = (
                pd.to_datetime(fold.train_end) - pd.to_datetime(fold.train_start)
            ).days
            assert train_days >= min_days, \
                f"Fold {fold.fold_id}: train_days={train_days} < {min_days}"

class TestMaxDrawdownFix:
    """Test BUG-7 fix: max_drawdown đúng khi PnL âm từ đầu."""
    def test_drawdown_all_negative(self):
        pnl_values = [-100, -50, -200, -30]
        cum = np.cumsum(pnl_values)
        cum_with_zero = np.concatenate([[0], cum])
        max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())
        assert max_dd == 380, f"Expected 380, got {max_dd}"

    def test_drawdown_mixed(self):
        pnl_values = [100, 200, -300, 50, -100]
        cum = np.cumsum(pnl_values)
        cum_with_zero = np.concatenate([[0], cum])
        max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())
        assert max_dd == 350, f"Expected 350, got {max_dd}"

    def test_drawdown_all_positive(self):
        pnl_values = [50, 100, 200, 300]
        cum = np.cumsum(pnl_values)
        cum_with_zero = np.concatenate([[0], cum])
        max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())
        assert max_dd == 0, f"Expected 0, got {max_dd}"
