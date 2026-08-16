import unittest
from src.strategy.dynamic_sizing_controller import DynamicSizingController


class TestDynamicSizingController(unittest.TestCase):
    """
    Kiểm thử Bộ Điều Khiển Quy Mô Lệnh Động (Sprint 49 Task S49-7).
    Bao phủ 15 models và các chế độ thị trường (Tập trung, Phòng thủ, Đứng ngoài).
    """

    def setUp(self):
        self.controller = DynamicSizingController()

    def test_concentrated_alpha_mode_combo2(self):
        """
        Khi thị trường có Xu hướng rõ rệt (W1 cao, Entropy thấp),
        Combo 2 phải co cụm về Top 2-4 Cặp VIP và cấp 100% tỷ trọng vốn.
        """
        regime_vector = {
            "regime_dim_0": 0.09,  # W1 cao (trên mu 0.05)
            "regime_dim_1": 0.70,  # Entropy thấp (dưới mu 0.85)
        }
        res = self.controller.calculate_sizing("m2_combo2", regime_vector, confidence=0.60)

        self.assertEqual(res["mode"], "CONCENTRATED_ALPHA")
        self.assertEqual(res["action"], "ALLOCATE")
        self.assertLessEqual(res["k_recommended"], 4)
        self.assertGreaterEqual(res["k_recommended"], 2)
        self.assertEqual(res["kelly_scale_factor"], 1.0)

    def test_defensive_shield_mode_match2(self):
        """
        Khi thị trường nhiễu (Entropy cao),
        Match 2 mở rộng dàn số (5-8 số) và rải mỏng vốn để bảo vệ xác suất Hit.
        """
        regime_vector = {
            "regime_dim_0": 0.03,  # W1 thấp
            "regime_dim_1": 0.92,  # Entropy cao
        }
        res = self.controller.calculate_sizing("m1_match2", regime_vector, confidence=0.45)

        self.assertEqual(res["mode"], "DEFENSIVE_SHIELD")
        self.assertEqual(res["action"], "ALLOCATE")
        self.assertGreaterEqual(res["k_recommended"], 4)
        self.assertLessEqual(res["k_recommended"], 8)
        self.assertEqual(res["kelly_scale_factor"], 0.5)

    def test_selective_gate_system_pass_high_entropy(self):
        """
        Khi thị trường hỗn loạn cực độ (Entropy cực cao) và Confidence thấp dưới ngưỡng,
        Selective Gate lập tức kích hoạt ĐỨNG NGOÀI (PASS / 0 lệnh).
        """
        regime_vector = {
            "regime_dim_0": 0.01,
            "regime_dim_1": 0.99,  # Cực kỳ hỗn loạn
        }
        # Confidence 0.15 thấp hơn selective_gate_threshold (0.30)
        res = self.controller.calculate_sizing("m1_top2", regime_vector, confidence=0.15)

        self.assertEqual(res["mode"], "SYSTEM_PASS")
        self.assertEqual(res["action"], "PASS")
        self.assertEqual(res["k_recommended"], 0)
        self.assertEqual(res["kelly_scale_factor"], 0.0)

    def test_support_all_stream_types(self):
        """Xác nhận controller hỗ trợ toàn diện các phân hệ: combo, match, top, allocator, m8."""
        regime_vector = {"regime_dim_0": 0.05, "regime_dim_1": 0.85}
        streams = [
            "m1_combo2", "m2_combo2", "m1_combo3", "m2_combo3",
            "m1_match2", "m2_match2", "m3_match2",
            "m1_top2", "m2_top2", "m3_top2",
            "m1_top3", "m1_match3", "m3_top3",
            "a_allocator", "m8_consensus"
        ]
        for s in streams:
            res = self.controller.calculate_sizing(s, regime_vector, confidence=0.50)
            self.assertIn("k_recommended", res)
            self.assertIn("action", res)
            self.assertIn("mode", res)
            self.assertIn("kelly_scale_factor", res)
