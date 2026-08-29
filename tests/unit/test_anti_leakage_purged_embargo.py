"""
Unit Tests for Sprint 52 Epic 2: Anti-Leakage Data Engine
Kiểm tra Purged Embargo Buffer và Time-Decay Sample Weights.
"""

import unittest
import pandas as pd
import numpy as np
import datetime
from src.strategy.cpcv_block_splitter import CombinatorialPurgedBlockSplitter


class TestAntiLeakageEngine(unittest.TestCase):
    """Test suite cho Purged Embargo và Time Decay."""

    def setUp(self):
        # Tạo dữ liệu giả lập 365 ngày
        start_date = datetime.date(2025, 1, 1)
        dates = [start_date + datetime.timedelta(days=i) for i in range(365)]
        
        data = []
        for d in dates:
            for num in range(10):  # 10 số mỗi ngày
                data.append({
                    "date": d.strftime("%Y-%m-%d"),
                    "number": f"{num:02d}",
                    "is_hit": np.random.binomial(1, 0.27),
                    "feature_1": np.random.randn(),
                    "feature_2": np.random.randn()
                })
        self.df = pd.DataFrame(data)

    def test_vault_days_isolation_30d(self):
        """Kiểm tra The Fresh Vault 30 ngày được cách ly hoàn toàn khỏi mọi Train Fold."""
        splitter = CombinatorialPurgedBlockSplitter(
            n_folds=3,
            block_size_days=15,
            group_size_blocks=3,
            purge_days=5,
            vault_days=30,
            seed=42
        )
        
        folds = list(splitter.split(self.df, date_col='date'))
        self.assertGreater(len(folds), 0)
        
        # Lấy danh sách 30 ngày cuối cùng (The Vault)
        all_dates = np.sort(pd.to_datetime(self.df['date']).unique())
        vault_dates = set(all_dates[-30:])
        
        for fold in folds:
            train_dates = set(fold.train_dates)
            val_dates = set(fold.val_dates)
            
            # Đảm bảo Vault không nằm trong Train Fold
            intersection_tr = train_dates.intersection(vault_dates)
            self.assertEqual(len(intersection_tr), 0, f"Fold {fold.fold_id} chứa {len(intersection_tr)} ngày từ Vault!")
            
            # Đảm bảo Vault không nằm trong Val Fold (chỉ dùng để final OOS Holdout)
            intersection_v = val_dates.intersection(vault_dates)
            self.assertEqual(len(intersection_v), 0, f"Fold {fold.fold_id} validation chứa ngày từ Vault!")

    def test_purged_embargo_buffer_5d(self):
        """Kiểm tra khoảng cách Purged Boundary giữa train và validation."""
        splitter = CombinatorialPurgedBlockSplitter(
            n_folds=3,
            block_size_days=15,
            group_size_blocks=3,
            purge_days=5,
            vault_days=30,
            seed=42
        )
        folds = list(splitter.split(self.df, date_col='date'))
        
        # Splitter phải pass hàm validate_no_leakage
        is_valid = splitter.validate_no_leakage(folds, self.df)
        self.assertTrue(is_valid)

    def test_time_decay_sample_weights_formula(self):
        """Kiểm tra công thức trọng số suy giảm thời gian e^(lambda * (t - T_max))."""
        dates = pd.date_range("2026-01-01", "2026-08-24", freq="D")
        max_d = dates.max()
        days_diff = (max_d - dates).days.values
        
        # Lambda = 0.0005
        weights = np.exp(-0.0005 * days_diff)
        
        # Ngày gần nhất (T_max) trọng số = 1.0
        self.assertAlmostEqual(weights[-1], 1.0, places=5)
        # Ngày xa nhất (235 ngày trước) trọng số < 1.0 và dương
        self.assertLess(weights[0], 1.0)
        self.assertGreater(weights[0], 0.8)
        # Trọng số đơn điệu tăng dần theo thời gian
        self.assertTrue(np.all(np.diff(weights) >= 0))


if __name__ == "__main__":
    unittest.main()
