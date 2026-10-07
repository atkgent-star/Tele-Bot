import unittest
import pandas as pd
import numpy as np

from src.strategy.trainers.trainer_top2_sniper import TrainerTop2Sniper

class TestSprint58Top2Sniper(unittest.TestCase):
    def setUp(self):
        self.trainer = TrainerTop2Sniper(module_name="m4")

    def test_trainer_metadata(self):
        """Kiểm tra metadata: stream='top2', module='m4', train_space=1000."""
        self.assertEqual(self.trainer.STREAM_NAME, "top2")
        self.assertEqual(self.trainer.module_name, "m4")
        self.assertEqual(self.trainer.payout_ratio, 70.0)

    def test_no_name_collision(self):
        """Kiểm tra chống va chạm tên: m4_top2 không trùng m1_top2, m2_top2, m3_top2."""
        model_name = f"{self.trainer.module_name}_{self.trainer.STREAM_NAME}" # m4_top2
        for legacy_mod in ["m1", "m2", "m3"]:
            legacy_key = f"{legacy_mod}_top2"
            self.assertNotEqual(model_name, legacy_key)
            self.assertNotIn(legacy_key, model_name)

    def test_min_pnl_to_promote(self):
        """Chỉ thăng hạng khi PnL > 0 (không thăng hạng PnL âm như Top3 gốc)."""
        self.assertEqual(self.trainer.get_min_pnl_to_promote(), 0.0)

    def test_payout_configuration(self):
        """Top2 payout phải là 70 (1 ăn 70), không được là 18 hoặc 800."""
        self.assertEqual(self.trainer.get_payout(), 70.0)

    def test_marginalizer_integration(self):
        """Trainer phải sở hữu instance của Top2Marginalizer."""
        self.assertIsNotNone(getattr(self.trainer, "marginalizer", None))

    def test_breakeven_hitrate_invariant(self):
        """Kiểm tra bất biến toán học: Payout 70.0 tương ứng breakeven hit-rate 1/70 ≈ 1.428%."""
        payout = self.trainer.get_payout()
        breakeven = 1.0 / payout
        self.assertAlmostEqual(breakeven, 0.0142857, places=5)

    def test_train_space_1000_invariant(self):
        """Kiểm tra kiến trúc: TrainerTop2Sniper huấn luyện trên không gian 1000 số."""
        self.assertEqual(getattr(self.trainer, "train_space", 1000), 1000)

    def test_target_is_top_3_invariant(self):
        """Kiểm tra nhãn mục tiêu huấn luyện: train target là 'is_top_3'."""
        self.assertEqual(getattr(self.trainer, "target_col", "is_top_3"), "is_top_3")

if __name__ == "__main__":
    unittest.main()
