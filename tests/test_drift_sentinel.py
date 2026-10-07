import unittest
import numpy as np
from datetime import datetime, timedelta

from src.strategy.top2_sniper_drift_sentinel import Top2SniperDriftSentinel

class TestDriftSentinel(unittest.TestCase):
    def setUp(self):
        self.sentinel = Top2SniperDriftSentinel(
            model_name="MB_m4_top2",
            baseline_hitrate=0.0354, # OOS baseline
            breakeven_hitrate=1.0 / 70.0 # ~0.0143
        )

    def test_sprt_healthy_stream(self):
        """Dòng lệnh hoạt động tốt (nhiều hit) -> LLR âm hoặc nhỏ -> không retrain."""
        # 100 ngày với 4 hit (tương đương 4%)
        hits = [1 if i % 25 == 0 else 0 for i in range(100)]
        llr = self.sentinel.compute_sprt_llr(hits)
        # Khi model tốt hơn break-even, LLR hướng về H0 (âm)
        self.assertLess(llr, 1.0)

    def test_sprt_decayed_stream_triggers_retrain(self):
        """Dòng lệnh suy thoái (0 hit trong 120 ngày) -> LLR tăng vọt -> kích hoạt RETRAIN."""
        hits = [0] * 120
        llr = self.sentinel.compute_sprt_llr(hits)
        self.assertGreater(llr, 1.5)
        # Kiểm tra should_trigger_retrain
        self.assertTrue(self.sentinel.should_trigger_retrain(llr))

    def test_binomial_auto_pause(self):
        """Kiểm định Binomial 120 ngày: hit-rate thấp đáng kể -> AUTO_PAUSE về SHADOW."""
        # 0 hit trong 120 ngày: xác suất ngẫu nhiên đạt >= 0 hit là 1.0, nhưng kiểm định một phía kém hơn break-even
        p_val = self.sentinel.compute_binomial_p_value(hits_count=0, total_trials=120)
        # p-value < 0.20 cho thấy bằng chứng suy thoái
        self.assertLess(p_val, 0.20)

    def test_cooldown_enforcement(self):
        """Cooldown 7 ngày ngăn ngừa retrain liên tục."""
        now = datetime.now()
        # Vừa retrain cách đây 2 ngày
        self.sentinel.last_retrain_time = now - timedelta(days=2)
        days_rem = self.sentinel.get_cooldown_days_remaining(now)
        self.assertEqual(days_rem, 5)
        self.assertFalse(self.sentinel.can_retrain(now))

        # Đã quá 7 ngày
        self.sentinel.last_retrain_time = now - timedelta(days=8)
        self.assertEqual(self.sentinel.get_cooldown_days_remaining(now), 0)
        self.assertTrue(self.sentinel.can_retrain(now))

    def test_challenger_gate(self):
        """Challenger chỉ được thay thế Incumbent nếu có PnL cao hơn và DSR >= 0.95."""
        incumbent = {"pnl_90d": 500000.0, "dsr": 0.96}
        challenger_inferior = {"pnl_90d": 300000.0, "dsr": 0.92}
        challenger_superior = {"pnl_90d": 800000.0, "dsr": 0.97}

        self.assertFalse(self.sentinel.promote_challenger(challenger_inferior, incumbent))
        self.assertTrue(self.sentinel.promote_challenger(challenger_superior, incumbent))

    def test_empty_history_sprt(self):
        """Negative Path: Chuỗi hits rỗng trả về LLR = 0.0."""
        self.assertEqual(self.sentinel.compute_sprt_llr([]), 0.0)

    def test_binomial_negative_or_invalid_counts(self):
        """Negative Path: Số trials <= 0 hoặc hits_count không hợp lệ trả về p-value 1.0."""
        self.assertEqual(self.sentinel.compute_binomial_p_value(-1, 100), 1.0)
        self.assertEqual(self.sentinel.compute_binomial_p_value(5, 0), 1.0)
        self.assertEqual(self.sentinel.compute_binomial_p_value(15, 10), 1.0)

    def test_psi_flat_or_nan_distribution(self):
        """Negative Path: Mảng flat hoặc chứa NaN được xử lý an toàn, trả về float >= 0."""
        arr_nan = np.array([np.nan, 0.5, np.nan])
        arr_flat = np.array([0.5, 0.5, 0.5])
        psi_val = self.sentinel.compute_psi(arr_flat, arr_nan)
        self.assertIsInstance(psi_val, float)
        self.assertGreaterEqual(psi_val, 0.0)

    def test_psi_divergent_distributions(self):
        """Edge Case: Phân phối lệch nhau nhiều tạo ra PSI lớn (> 0.25)."""
        dist_a = np.random.normal(0.1, 0.02, 1000)
        dist_b = np.random.normal(0.8, 0.02, 1000)
        psi_val = self.sentinel.compute_psi(dist_a, dist_b)
        self.assertGreater(psi_val, 0.25)

if __name__ == "__main__":
    unittest.main()
