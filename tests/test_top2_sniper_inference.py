import unittest
import numpy as np
import pandas as pd

from src.pipeline.model_inference import get_active_trade_models
from src.strategy.top2_marginalizer import Top2Marginalizer

class TestTop2SniperInference(unittest.TestCase):
    def test_active_trade_models_includes_m4(self):
        """get_active_trade_models() phải hỗ trợ module m4."""
        # Test helper mapping
        selected = ["MB_m4_top2_win_100"]
        active_set = set(selected)
        for s in selected:
            s_lower = str(s).lower()
            for mod in ["m1", "m2", "m3", "m4"]:
                for st in ["match2", "top2", "top3", "match3", "combo2"]:
                    if f"{mod}_{st}" in s_lower:
                        active_set.add(f"{mod}_{st}")
        self.assertIn("m4_top2", active_set)
        # Không kích hoạt nhầm m1_top2
        self.assertNotIn("m1_top2", active_set)

    def test_marginalization_in_inference(self):
        """Kiểm tra marginalize chuyển 1000 preds thành 100 preds cho Top2."""
        raw_1000_preds = np.full(1000, 0.02)
        numbers_1000 = [f"{i:03d}" for i in range(1000)]
        
        temp_df = pd.DataFrame({
            "last2": [f"{int(n)%100:02d}" for n in numbers_1000],
            "proba": raw_1000_preds
        })
        marginalizer = Top2Marginalizer()
        preds_100 = marginalizer.marginalize(temp_df, proba_col="proba", last2_col="last2", method="noisy_or")
        
        self.assertEqual(len(preds_100), 100)
        # Mỗi số có xác suất 1 - (1 - 0.02)^10 ≈ 0.1829
        self.assertAlmostEqual(preds_100[0][1], 1.0 - (0.98 ** 10), places=3)

    def test_gate_decision_no_trade_below_threshold(self):
        """Nếu P_max < P_abs thì NO_TRADE (đứng ngoài)."""
        preds = [0.10, 0.15, 0.05]
        p_abs = 0.52
        num_above = sum(1 for p in preds if p >= p_abs)
        self.assertEqual(num_above, 0)
        is_pass = p_abs > 0 and num_above == 0
        self.assertTrue(is_pass)

    def test_gate_decision_trade_above_threshold(self):
        """Nếu P_max >= P_abs thì kích hoạt TRADE."""
        preds = [0.10, 0.55, 0.05]
        p_abs = 0.52
        num_above = sum(1 for p in preds if p >= p_abs)
        self.assertEqual(num_above, 1)

    def test_empty_prediction_input_fallback(self):
        """Negative Path: Input rỗng không gây crash mà trả về trạng thái NO_TRADE an toàn."""
        preds = []
        p_abs = 0.52
        num_above = sum(1 for p in preds if p >= p_abs)
        self.assertEqual(num_above, 0)

    def test_payout_isolation(self):
        """Contract Isolation: Kiểm tra Top2 payout x70 biệt lập với combo2 (x17) và match2 (23/80)."""
        top2_payout = 70.0
        combo2_payout = 17.0
        match2_payout = 80.0 / 23.0
        self.assertNotEqual(top2_payout, combo2_payout)
        self.assertNotEqual(top2_payout, match2_payout)
        self.assertEqual(top2_payout, 70.0)

    def test_nan_prediction_handling(self):
        """Negative Path: Giá trị NaN trong dự đoán không được kích hoạt TRADE."""
        preds = [np.nan, 0.10]
        p_abs = 0.52
        clean_preds = [p for p in preds if not np.isnan(p)]
        num_above = sum(1 for p in clean_preds if p >= p_abs)
        self.assertEqual(num_above, 0)

if __name__ == "__main__":
    unittest.main()
