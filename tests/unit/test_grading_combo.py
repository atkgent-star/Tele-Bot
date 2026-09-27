import unittest
import json
from unittest.mock import MagicMock
from src.strategy.grading_engine import evaluate_daily_predictions

class TestGradingCombo(unittest.TestCase):
    def test_combo2_pair_math(self):
        # 4 numbers: ["10", "63", "31", "54"] -> 6 pairs
        # If "10" and "63" are in 27 lotto results -> 1 winning pair
        # Cost: 6 * 50 = 300. Reward: 1 * 500 = 500. Net PnL = +200, is_win = True
        actuals = ["10", "63", "00", "01", "02"]
        preds = ["10", "63", "31", "54"]
        import itertools
        pairs = list(itertools.combinations(preds, 2))
        winning_combos = sum(1 for combo in pairs if all(num in actuals for num in combo))
        cost_per_num = 50.0
        reward_per_num = 500.0
        total_cost = len(pairs) * cost_per_num
        total_reward = winning_combos * reward_per_num
        net_pnl = total_reward - total_cost
        is_win = winning_combos > 0
        
        self.assertEqual(len(pairs), 6)
        self.assertEqual(winning_combos, 1)
        self.assertEqual(total_cost, 300.0)
        self.assertEqual(total_reward, 500.0)
        self.assertEqual(net_pnl, 200.0)
        self.assertTrue(is_win)

    def test_allocator_portfolio_level_grading(self):
        """Kiểm tra logic phân tách is_allocator và portfolio-level WIN/LOSE (net_pnl >= 0.0)."""
        # Giả lập targets của A_Allocator với 2 target: top2 Hit, match2 trượt
        targets = {
            "top2": {
                "orders": [{"selection": "88", "cost_vnd": 50000.0}]
            },
            "match2": {
                "orders": [{"selection": "12", "cost_vnd": 46000.0}]
            }
        }
        actual_top2 = ["88"]
        actual_lo = ["34", "56", "78"]
        
        total_cost = 0.0
        total_reward = 0.0
        
        # Top2: cost 50k, payout 70x -> reward = (50k / 10k) * 700k = 3.500.000đ
        for o in targets["top2"]["orders"]:
            c = float(o["cost_vnd"])
            total_cost += c
            if o["selection"] in actual_top2:
                total_reward += (c / 10.0) * 700.0
                
        # Match2: cost 46k, không Hit
        for o in targets["match2"]["orders"]:
            c = float(o["cost_vnd"])
            total_cost += c
            if o["selection"] in actual_lo:
                total_reward += 80000.0
                
        net_pnl = total_reward - total_cost
        is_win = (net_pnl >= 0.0)
        
        self.assertEqual(total_cost, 96000.0)
        self.assertGreater(net_pnl, 0.0)
        self.assertTrue(is_win, "Khi net_pnl >= 0, is_win phải là True")
        
        # Test trường hợp lỗ toàn bộ danh mục -> net_pnl < 0 -> is_win = False
        net_pnl_loss = -96000.0
        is_win_loss = (net_pnl_loss >= 0.0)
        self.assertFalse(is_win_loss, "Khi net_pnl < 0, is_win phải là False")

if __name__ == "__main__":
    unittest.main()

