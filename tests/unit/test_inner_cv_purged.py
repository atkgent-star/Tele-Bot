import pytest
import pandas as pd
import numpy as np
import copy
from unittest.mock import patch
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
from src.strategy.random_split_validator import PurgedTimeSeriesSplit

class MockStreamTrainer(BaseStreamTrainer):
    def __init__(self):
        super().__init__(stream_name="match2", module_name="m1")

    def get_features(self, columns):
        return ["f1", "f2", "cat_col"]

def test_inner_cv_uses_purged_time_series_split():
    """Kiểm tra _inner_cv dùng PurgedTimeSeriesSplit thay vì TimeSeriesSplit cũ."""
    trainer = MockStreamTrainer()
    
    dates = pd.date_range("2025-01-01", periods=120, freq="D")
    rows = []
    for d in dates:
        for _ in range(5):
            rows.append({
                "date": str(d.date()),
                "f1": np.random.randn(),
                "f2": np.random.randn(),
                "cat_col": np.random.choice(["A", "B", "C"]),
                "is_match_2": np.random.choice([0, 1]),
            })
    
    df_train = pd.DataFrame(rows)
    params = {"max_depth": 2, "lr": 0.05, "sub": 0.8, "col": 0.8, "lambda": 1.0, "thr_pct": 50}

    with patch.object(PurgedTimeSeriesSplit, 'split', wraps=PurgedTimeSeriesSplit(n_splits=3, purge_days=7, min_train_days=30).split) as mock_split:
        pnls = trainer._inner_cv(
            df_train=df_train,
            target_col="is_match_2",
            params=params,
            cost=10.0,
            win_payout=70.0,
            n_inner=3,
            return_detail=True
        )
        assert mock_split.called
        assert len(pnls) > 0

class DropnaTrainer(BaseStreamTrainer):
    """Trainer giả lập trường hợp prepare_data loại bỏ dòng NaN ở giữa tập dữ liệu."""
    def __init__(self):
        super().__init__(stream_name="match2", module_name="m1")

    def get_features(self, columns):
        return ["f1", "f2", "cat_col"]

    def prepare_data(self, df: pd.DataFrame, target_col: str, fit_encoders: bool = True):
        X, y = super().prepare_data(df, target_col, fit_encoders=fit_encoders)
        # Drop các dòng có f1 < -1.5 (giả lập dropna ngẫu nhiên ở giữa)
        keep_mask = X["f1"] >= -1.5
        return X[keep_mask], y[keep_mask]

def test_inner_cv_index_alignment_with_dropped_rows():
    """Kiểm tra không bị lỗi Index Misalignment khi prepare_data loại bỏ dòng ở giữa tập val."""
    trainer = DropnaTrainer()
    
    dates = pd.date_range("2025-01-01", periods=120, freq="D")
    rows = []
    for d in dates:
        for _ in range(5):
            rows.append({
                "date": str(d.date()),
                "f1": np.random.randn(),
                "f2": np.random.randn(),
                "cat_col": np.random.choice(["A", "B", "C"]),
                "is_match_2": np.random.choice([0, 1]),
            })
    
    df_train = pd.DataFrame(rows)
    params = {"max_depth": 2, "lr": 0.05, "sub": 0.8, "col": 0.8, "lambda": 1.0, "thr_pct": 50}

    # Không được raise IndexError hay KeyError
    pnls = trainer._inner_cv(
        df_train=df_train,
        target_col="is_match_2",
        params=params,
        cost=10.0,
        win_payout=70.0,
        n_inner=3,
        return_detail=True
    )
    assert len(pnls) > 0
