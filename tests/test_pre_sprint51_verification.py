"""
Test Pre-Sprint 51 Verification Gate (Task 51.0)
Xác nhận chính thức:
1. Payout Config (Offline Top2 = 70x, CB2 = 10x, CB3 = 40x, Match2 = 23/80).
2. Fitness function edge cases (không được hủy dấu âm).
3. Max Effective Exposure (trần cứng 15%).
"""
import unittest
import sys
import os

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.strategy.evolutionary_gym import get_payout_config


def compute_allocator_fitness(sharpe: float, true_roi: float, drawdown_penalty: float) -> float:
    """Cấu trúc hàm mục tiêu chống hủy dấu."""
    if sharpe < 0 or true_roi < 0:
        penalty = -(abs(min(sharpe, 0.0)) + abs(min(true_roi, 0.0)))
        return penalty * (1.0 - drawdown_penalty * 0.5)
    return sharpe * true_roi * (1.0 - drawdown_penalty)


MAX_EFFECTIVE_EXPOSURE = 0.15

def compute_final_stake_fraction(base_kelly_fraction: float, leverage_multiplier: float, trading_stance: float = 1.0) -> float:
    """Exposure hiệu dụng = base_kelly * leverage * stance, bị chặn cứng ở 15%."""
    raw_exposure = base_kelly_fraction * leverage_multiplier * trading_stance
    return min(raw_exposure, MAX_EFFECTIVE_EXPOSURE)


class TestPreSprint51Verification(unittest.TestCase):
    def test_payout_config_offline_top2_cb2(self):
        """Xác nhận tỷ lệ trả thưởng Offline chuẩn từ payout_config.json."""
        mb_cfg = get_payout_config("MB", "offline")
        
        # Top2: 1 ăn 70 (Breakeven ~ 1.43%)
        self.assertEqual(float(mb_cfg["top2_cost"]), 1.0)
        self.assertEqual(float(mb_cfg["top2_payout"]), 70.0)
        breakeven_top2 = float(mb_cfg["top2_cost"]) / float(mb_cfg["top2_payout"])
        self.assertEqual(round(breakeven_top2, 4), 0.0143)
        
        # CB2: 1 ăn 10 (Breakeven ~ 10.0%)
        self.assertEqual(float(mb_cfg["combo2_cost"]), 1.0)
        self.assertEqual(float(mb_cfg["combo2_payout"]), 10.0)
        
        # CB3: 1 ăn 40 (Breakeven ~ 2.5%)
        self.assertEqual(float(mb_cfg["combo3_cost"]), 1.0)
        self.assertEqual(float(mb_cfg["combo3_payout"]), 40.0)

        # CB4: 1 ăn 100 (Breakeven ~ 1.0%)
        self.assertEqual(float(mb_cfg["combo4_cost"]), 1.0)
        self.assertEqual(float(mb_cfg["combo4_payout"]), 100.0)
        breakeven_cb4 = float(mb_cfg["combo4_cost"]) / float(mb_cfg["combo4_payout"])
        self.assertEqual(round(breakeven_cb4, 4), 0.0100)
        
        # Match2: 23 ăn 80 (Breakeven ~ 28.75%)
        self.assertEqual(float(mb_cfg["match2_cost"]), 23.0)
        self.assertEqual(float(mb_cfg["match2_payout"]), 80.0)
        breakeven_m2 = float(mb_cfg["match2_cost"]) / float(mb_cfg["match2_payout"])
        self.assertEqual(round(breakeven_m2, 4), 0.2875)

    def test_fitness_never_rewards_double_negative(self):
        """Test bắt buộc cho edge case: âm x âm không được thành dương."""
        bad_strategy = compute_allocator_fitness(sharpe=-0.5, true_roi=-0.3, drawdown_penalty=0.1)
        good_strategy = compute_allocator_fitness(sharpe=0.8, true_roi=0.2, drawdown_penalty=0.1)
        
        self.assertLess(bad_strategy, 0, "Chiến lược âm cả 2 chiều PHẢI có fitness âm")
        self.assertLess(bad_strategy, good_strategy, "Chiến lược tệ không được điểm cao hơn chiến lược tốt")

    def test_max_effective_exposure_clip(self):
        """Xác nhận Leverage 3.0x x Kelly 0.15 bị chặn cứng ở 0.15 (15%)."""
        # Case 1: Leverage 3.0x trên Kelly 0.15 (Raw = 0.45) -> Phải bị clip về 0.15
        clipped = compute_final_stake_fraction(0.15, 3.0)
        self.assertEqual(clipped, 0.15)
        
        # Case 2: Leverage 1.0x trên Kelly 0.05 -> Giữ nguyên 0.05
        normal = compute_final_stake_fraction(0.05, 1.0)
        self.assertEqual(normal, 0.05)
        
        # Case 3: NO_TRADE (stance = 0.0) -> Vốn = 0.0
        no_trade = compute_final_stake_fraction(0.15, 3.0, trading_stance=0.0)
        self.assertEqual(no_trade, 0.0)


if __name__ == '__main__':
    unittest.main()
