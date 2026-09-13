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

if __name__ == "__main__":
    unittest.main()
