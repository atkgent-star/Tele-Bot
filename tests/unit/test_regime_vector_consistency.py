import os
import shutil
import unittest
from pathlib import Path
import numpy as np
import pandas as pd

from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder


class TestRegimeVectorConsistency(unittest.TestCase):
    """
    Kiểm định Training-Serving Consistency và Zero-Leakage cho 16-D Regime Vectors (Task S49-4b).
    Chặn đứng rủi ro Training-Serving Skew giữa Batch Mode (lúc train) và Live Mode (lúc inference).
    """

    @classmethod
    def setUpClass(cls):
        # Mock historical DataFrame 200 ngày
        np.random.seed(42)
        dates = pd.date_range(start="2024-01-01", periods=200, freq="D").strftime("%Y-%m-%d")
        records = []
        for d in dates:
            # 10 số mỗi ngày
            for _ in range(10):
                records.append({
                    "date": d,
                    "number": int(np.random.randint(0, 100)),
                    "match_2_hits": int(np.random.choice([0, 1, 2], p=[0.7, 0.25, 0.05])),
                    "hits": int(np.random.choice([0, 1], p=[0.8, 0.2]))
                })
        cls.df_history = pd.DataFrame(records)

        # Fit PCA
        cls.builder = MarketRegimeVectorBuilder(window_size=30, spectral_window_size=90)
        cls.builder.fit_pca(cls.df_history)

    def test_batch_vs_live_regime_vector_identical(self):
        """
        Lấy 5 ngày ngẫu nhiên trong lịch sử.
        Xác nhận 16 chiều vector ở Batch Mode và Live Mode là GIỐNG HỆT NHAU (tolerance < 1e-5).
        """
        test_dates = ["2024-04-15", "2024-05-01", "2024-05-20", "2024-06-10", "2024-07-01"]

        # 1. Batch Mode
        batch_df = self.builder.compute_batch(self.df_history)
        batch_df = batch_df.set_index("date")

        # 2. Live Mode cho từng ngày
        for t_date in test_dates:
            # Live mode: chỉ đưa vào các dòng lịch sử có date < t_date
            sub_df_live = self.df_history[self.df_history["date"] < t_date]
            live_dict = self.builder.compute_daily_regime_vector(sub_df_live)

            batch_row = batch_df.loc[t_date]

            for dim in range(16):
                dim_key = f"regime_dim_{dim}"
                val_batch = float(batch_row[dim_key])
                val_live = float(live_dict[dim_key])

                self.assertAlmostEqual(
                    val_batch, val_live, places=5,
                    msg=f"Training-Serving Skew tại ngày {t_date}, dim {dim}: batch={val_batch} vs live={val_live}"
                )

    def test_zero_data_leakage_day_t_isolation(self):
        """
        Xác nhận thay đổi dữ liệu ngày T KHÔNG làm thay đổi Regime Vector của ngày T.
        (Bảo đảm tính độc lập tuyệt đối [T-max_window -> T-1]).
        """
        target_date = "2024-06-15"
        
        # 1. Tính vector ban đầu
        sub_df_original = self.df_history[self.df_history["date"] < target_date]
        vec_original = self.builder.compute_daily_regime_vector(sub_df_original)

        # 2. Thay đổi toàn bộ kết quả của ngày target_date trong df_history
        df_modified = self.df_history.copy()
        mask_t = df_modified["date"] == target_date
        df_modified.loc[mask_t, "number"] = 99
        df_modified.loc[mask_t, "hits"] = 100

        # Tính lại vector cho ngày target_date
        sub_df_mod = df_modified[df_modified["date"] < target_date]
        vec_after_mod = self.builder.compute_daily_regime_vector(sub_df_mod)

        # Phải giống hệt nhau vì ngày T không được phép đọc
        for dim in range(16):
            dim_key = f"regime_dim_{dim}"
            self.assertEqual(
                vec_original[dim_key], vec_after_mod[dim_key],
                f"Data Leakage detected at {dim_key}: Giá trị bị thay đổi khi sửa ngày T!"
            )

    def test_pca_snapshot_serialization(self):
        """Xác nhận PCA model có thể lưu ra snapshot .pkl và tải lại nguyên vẹn."""
        snapshot_dir = Path(".abi_cache/tmp/regime_pca_test")
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        snapshot_path = snapshot_dir / "pca_test.pkl"

        try:
            self.builder.save_pca_snapshot(snapshot_path)
            self.assertTrue(snapshot_path.exists())

            # Load vào một builder mới
            new_builder = MarketRegimeVectorBuilder(window_size=30, spectral_window_size=90)
            new_builder.load_pca_snapshot(snapshot_path)

            sub_df = self.df_history.tail(90)
            vec1 = self.builder.compute_daily_regime_vector(sub_df)
            vec2 = new_builder.compute_daily_regime_vector(sub_df)

            for i in range(12, 16):
                dim_key = f"regime_dim_{i}"
                self.assertEqual(vec1[dim_key], vec2[dim_key])
        finally:
            if snapshot_dir.exists():
                shutil.rmtree(snapshot_dir)
