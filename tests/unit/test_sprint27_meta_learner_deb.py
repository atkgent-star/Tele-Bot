import unittest
from src.models.meta_learner_brier_deb import calculate_brier_score, compute_expert_advantages, calculate_deb_prediction

class TestMetaLearnerDEB(unittest.TestCase):
    def test_calculate_brier_score(self):
        # Dự đoán 0.8, thực tế 1 (nổ) -> Lỗi là 0.2^2 = 0.04
        self.assertAlmostEqual(calculate_brier_score(0.8, 1), 0.04)
        # Dự đoán 0.2, thực tế 0 (tịt) -> Lỗi là 0.2^2 = 0.04
        self.assertAlmostEqual(calculate_brier_score(0.2, 0), 0.04)
        # Dự đoán tự tin 1.0, nhưng xịt 0 -> Lỗi là 1.0
        self.assertAlmostEqual(calculate_brier_score(1.0, 0), 1.0)
        
    def test_compute_expert_advantages(self):
        expert_forecasts = {
            "expert_A": [0.8, 0.9, 0.7],  # Dự đoán giỏi
            "expert_B": [0.1, 0.2, 0.0]   # Dự đoán hèn nhát (luôn báo tịt)
        }
        actuals = [1, 1, 0] # Lịch sử thực tế
        baseline_prob = 0.27
        
        advantages = compute_expert_advantages(expert_forecasts, actuals, baseline_prob, decay_factor=1.0)
        
        # Random Brier:
        # Kỳ 0 (thực 1): (0.27 - 1)^2 = 0.5329
        # Kỳ 1 (thực 1): (0.27 - 1)^2 = 0.5329
        # Kỳ 2 (thực 0): (0.27 - 0)^2 = 0.0729
        # Total Random Brier = 1.1387 / 3 = 0.3795
        
        # Expert A Brier:
        # Kỳ 0: (0.8 - 1)^2 = 0.04
        # Kỳ 1: (0.9 - 1)^2 = 0.01
        # Kỳ 2: (0.7 - 0)^2 = 0.49
        # Total A Brier = 0.54 / 3 = 0.18
        # Advantage A = 0.3795 - 0.18 = 0.1995 (> 0)
        
        self.assertTrue(advantages["expert_A"] > 0)
        self.assertIn("expert_B", advantages)

    def test_calculate_deb_prediction_relu_cutoff(self):
        # Trường hợp 1 chuyên gia có lợi thế dương, 1 chuyên gia có lợi thế âm
        historical_forecasts = {
            "good_expert": [0.9, 0.9],
            "bad_expert": [0.0, 0.0]
        }
        historical_actuals = [1, 1]
        
        current_forecasts = {
            "good_expert": 0.8,
            "bad_expert": 0.1
        }
        
        result = calculate_deb_prediction(
            current_forecasts, 
            historical_forecasts, 
            historical_actuals, 
            baseline_prob=0.27, 
            decay_factor=1.0
        )
        
        weights = result["expert_weights"]
        
        # Bad expert phải bị cắt vốn hoàn toàn (weight = 0) do ReLU
        self.assertEqual(weights["bad_expert"], 0.0)
        # Good expert ăn trọn 100% vốn
        self.assertEqual(weights["good_expert"], 1.0)
        # Xác suất tổng hợp = dự đoán của good_expert
        self.assertEqual(result["deb_probability"], 0.8)

    def test_calculate_deb_prediction_fallback_all_bad(self):
        # Nếu tất cả chuyên gia đều dự đoán tệ hơn đánh bừa
        historical_forecasts = {
            "bad1": [0.0, 0.0],
            "bad2": [0.0, 0.0]
        }
        historical_actuals = [1, 1]
        current_forecasts = {"bad1": 0.5, "bad2": 0.5}
        
        result = calculate_deb_prediction(current_forecasts, historical_forecasts, historical_actuals, 0.27, 1.0)
        
        # Tất cả bị cắt vốn, không Allocate
        self.assertEqual(result["deb_probability"], 0.0)
        self.assertEqual(result["expert_weights"]["bad1"], 0.0)
        self.assertEqual(result["expert_weights"]["bad2"], 0.0)

if __name__ == '__main__':
    unittest.main()
