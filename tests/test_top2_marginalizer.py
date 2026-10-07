import unittest
import numpy as np
import pandas as pd

from src.strategy.top2_marginalizer import Top2Marginalizer

class TestTop2Marginalizer(unittest.TestCase):
    def setUp(self):
        self.marginalizer = Top2Marginalizer()

    def test_noisy_or_formula(self):
        """Test công thức Noisy-OR: 1 - prod(1 - p_i)."""
        probs = np.array([0.1, 0.2, 0.3])
        # 1 - (0.9 * 0.8 * 0.7) = 1 - 0.504 = 0.496
        expected = 1.0 - (0.9 * 0.8 * 0.7)
        result = self.marginalizer.combine_probabilities(probs, method="noisy_or")
        self.assertAlmostEqual(result, expected, places=5)

    def test_max_formula(self):
        """Test công thức Max: max(p_i)."""
        probs = np.array([0.1, 0.55, 0.3])
        result = self.marginalizer.combine_probabilities(probs, method="max")
        self.assertAlmostEqual(result, 0.55, places=5)

    def test_boundary_probabilities(self):
        """Test xác suất biên: [0, 0] -> 0, [1, 0] -> 1, rỗng -> 0."""
        self.assertAlmostEqual(self.marginalizer.combine_probabilities(np.array([]), method="noisy_or"), 0.0)
        self.assertAlmostEqual(self.marginalizer.combine_probabilities(np.array([0.0, 0.0]), method="noisy_or"), 0.0)
        self.assertAlmostEqual(self.marginalizer.combine_probabilities(np.array([1.0, 0.2]), method="noisy_or"), 1.0)

    def test_marginalize_dataframe_1000_to_100(self):
        """Test gộp 1000 dòng thành 100 số có xác suất đúng định dạng."""
        # Tạo dummy DataFrame 1000 số cho 1 ngày
        rows = []
        for c in range(10):
            for xy in range(100):
                rows.append({
                    "date": "2026-10-06",
                    "number_3d": c * 100 + xy,
                    "center": str(c),
                    "last2": f"{xy:02d}",
                    "proba": 0.05
                })
        df = pd.DataFrame(rows)
        
        preds_100 = self.marginalizer.marginalize(df, proba_col="proba", method="noisy_or")
        # Kết quả phải đủ 100 số
        self.assertEqual(len(preds_100), 100)
        # Mỗi số có xác suất 1 - (1 - 0.05)^10 = 1 - (0.95)^10 ≈ 0.40126
        expected_p = 1.0 - (0.95 ** 10)
        for num_str, p in preds_100:
            self.assertAlmostEqual(p, expected_p, places=4)

    def test_rank_top_k(self):
        """Test trích xuất Top-k số cao nhất."""
        preds = [("05", 0.8), ("12", 0.9), ("99", 0.1), ("44", 0.7)]
        top2 = self.marginalizer.get_top_k(preds, k=2)
        self.assertEqual(top2, ["12", "05"])

    def test_empty_dataframe_fallback(self):
        """Negative Path: DataFrame rỗng trả về danh sách rỗng, không crash."""
        empty_df = pd.DataFrame()
        result = self.marginalizer.marginalize(empty_df)
        self.assertEqual(result, [])

    def test_nan_inf_handling(self):
        """Negative Path: Mảng chứa NaN hoặc Inf được xử lý an toàn không crash."""
        probs_with_nan = np.array([0.1, np.nan, 0.2, np.inf])
        res = self.marginalizer.combine_probabilities(probs_with_nan, method="noisy_or")
        self.assertFalse(np.isnan(res))
        self.assertFalse(np.isinf(res))
        self.assertGreaterEqual(res, 0.0)
        self.assertLessEqual(res, 1.0)

    def test_unknown_method_raises_value_error(self):
        """Negative Path: Phương thức marginalize không hợp lệ báo lỗi rõ ràng."""
        with self.assertRaises(ValueError):
            self.marginalizer.combine_probabilities([0.1, 0.2], method="invalid_formula")

    def test_missing_columns_in_df(self):
        """Negative Path: Thiếu cột proba trả về rỗng thay vì raise KeyError."""
        df_bad = pd.DataFrame({"some_other_col": [1, 2, 3]})
        res = self.marginalizer.marginalize(df_bad, proba_col="proba")
        self.assertEqual(res, [])

if __name__ == "__main__":
    unittest.main()
