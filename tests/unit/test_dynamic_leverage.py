"""
Unit Test Suite for DynamicLeveragePolicy (Sprint 51 - Epic 3)
Kiểm thử toàn diện:
1. Trần an toàn cứng MAX_EFFECTIVE_EXPOSURE = 0.15 (15% bankroll).
2. Chế độ NO_TRADE: Vốn = 0 khi thị trường xấu, phân kỳ cao hoặc EV âm.
3. Chế độ BALANCED: Leverage = 1.0x khi thị trường bình thường.
4. Chế độ SNIPER_OVERDRIVE: Leverage = 2.0x - 3.0x khi có giao thoa Alpha cao (nhưng clip về 15%).
5. Regime-Conditioned Risk Gate: Tự động hạ đòn bẩy khi Divergence cao hoặc Anti-Sniper phạt.
6. Apply leverage lên toàn bộ Master Portfolio (Top2, Top3, Match2, CB2, CB3, CB4).
"""
import unittest
import sys
import os
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.strategy.dynamic_leverage_policy import (
    DynamicLeveragePolicy,
    TradingMode,
    MAX_EFFECTIVE_EXPOSURE,
    compute_final_stake_fraction
)
from src.strategy.swarm_consensus_matrix import SwarmConsensusMatrix
from src.strategy.combinatorial_portfolio_engine import CombinatorialPortfolioEngine


class TestDynamicLeveragePolicy(unittest.TestCase):
    def setUp(self):
        self.policy = DynamicLeveragePolicy(max_exposure_cap=0.15)
        self.engine = CombinatorialPortfolioEngine(region="MB", mode="offline")
        self.matrix_engine = SwarmConsensusMatrix()
        
        # Mock tensor result
        np.random.seed(42)
        mock_predictions = {
            "MB_m1_top3": np.random.uniform(0.1, 0.9, 100),
            "MB_m2_combo2": np.random.uniform(0.1, 0.9, 100),
            "MB_m2_top2": np.random.uniform(0.1, 0.9, 100),
        }
        mock_predictions["MB_m1_top3"][89] = 0.99
        mock_predictions["MB_m2_combo2"][89] = 0.98
        mock_predictions["MB_m2_top2"][89] = 0.97

        self.tensor_result = self.matrix_engine.compute_number_tensor(mock_predictions)
        self.master_portfolio = self.engine.solve_all_targets(self.tensor_result)

    def test_compute_final_stake_fraction_hard_cap(self):
        """Xác nhận không bao giờ vượt trần 0.15 bất kể đòn bẩy là bao nhiêu."""
        # Case 1: Kelly 0.15 * 3.0 = 0.45 -> Clip về 0.15
        self.assertEqual(compute_final_stake_fraction(0.15, 3.0), 0.15)
        
        # Case 2: Kelly 0.05 * 2.0 = 0.10 -> 0.10 (< 0.15)
        self.assertEqual(compute_final_stake_fraction(0.05, 2.0), 0.10)
        
        # Case 3: NO_TRADE (trading_stance = 0.0) -> 0.0
        self.assertEqual(compute_final_stake_fraction(0.15, 3.0, trading_stance=0.0), 0.0)

    def test_evaluate_trading_stance_no_trade_on_high_divergence(self):
        """Xác nhận chuyển sang NO_TRADE khi phân kỳ giữa các mô hình quá cao (> 0.35)."""
        stance = self.policy.evaluate_trading_stance(
            tensor_result=self.tensor_result,
            divergence_score=0.45,  # Phân kỳ cực cao
            anti_sniper_penalty=0.8,
            regime_score=0.30       # Regime xấu
        )
        self.assertEqual(stance["mode"], TradingMode.NO_TRADE)
        self.assertEqual(stance["leverage_multiplier"], 0.0)
        self.assertEqual(stance["effective_exposure_fraction"], 0.0)
        self.assertFalse(stance["risk_gate_passed"])

    def test_evaluate_trading_stance_sniper_overdrive_on_alpha_synergy(self):
        """Xác nhận kích hoạt SNIPER_OVERDRIVE khi có Alpha Synergy và thị trường thuận lợi."""
        stance = self.policy.evaluate_trading_stance(
            tensor_result=self.tensor_result,
            divergence_score=0.08,  # Đồng thuận cao
            anti_sniper_penalty=1.0,
            regime_score=0.85       # Regime tốt
        )
        self.assertEqual(stance["mode"], TradingMode.SNIPER_OVERDRIVE)
        self.assertGreaterEqual(stance["leverage_multiplier"], 2.0)
        self.assertLessEqual(stance["effective_exposure_fraction"], MAX_EFFECTIVE_EXPOSURE)
        self.assertTrue(stance["risk_gate_passed"])

    def test_evaluate_trading_stance_balanced_on_normal_conditions(self):
        """Xác nhận chế độ BALANCED khi điều kiện trung bình."""
        # Xóa synergy signals để giả lập điều kiện bình thường
        normal_tensor = dict(self.tensor_result)
        normal_tensor["synergy_signals"] = {"alpha_king_match2": [], "super_sniper_top2": []}
        
        stance = self.policy.evaluate_trading_stance(
            tensor_result=normal_tensor,
            divergence_score=0.20,
            anti_sniper_penalty=0.9,
            regime_score=0.60
        )
        self.assertEqual(stance["mode"], TradingMode.BALANCED)
        self.assertEqual(stance["leverage_multiplier"], 1.0)
        self.assertTrue(stance["risk_gate_passed"])

    def test_apply_leverage_to_portfolio_no_trade_zeroes_all_costs(self):
        """Xác nhận khi NO_TRADE thì tổng chi phí toàn danh mục bị triệt tiêu về 0."""
        stance = {
            "mode": TradingMode.NO_TRADE,
            "leverage_multiplier": 0.0,
            "effective_exposure_fraction": 0.0,
            "risk_gate_passed": False
        }
        scaled_portfolio = self.policy.apply_leverage_to_portfolio(
            master_portfolio=self.master_portfolio,
            stance_result=stance,
            bankroll_vnd=10_000_000.0
        )
        self.assertEqual(scaled_portfolio["total_portfolio_cost"], 0.0)
        self.assertEqual(scaled_portfolio["summary"]["match2_cost"], 0.0)
        self.assertEqual(scaled_portfolio["summary"]["top2_cost"], 0.0)

    def test_apply_leverage_to_portfolio_respects_bankroll_exposure_cap(self):
        """Xác nhận tổng chi phí danh mục không bao giờ vượt 15% bankroll."""
        bankroll = 10_000_000.0  # 10M
        max_allowed_cost = bankroll * MAX_EFFECTIVE_EXPOSURE  # 1.5M
        
        stance = {
            "mode": TradingMode.SNIPER_OVERDRIVE,
            "leverage_multiplier": 3.0,
            "effective_exposure_fraction": 0.15,
            "risk_gate_passed": True
        }
        scaled_portfolio = self.policy.apply_leverage_to_portfolio(
            master_portfolio=self.master_portfolio,
            stance_result=stance,
            bankroll_vnd=bankroll
        )
        self.assertLessEqual(scaled_portfolio["total_portfolio_cost"], max_allowed_cost + 1.0)


if __name__ == '__main__':
    unittest.main()
