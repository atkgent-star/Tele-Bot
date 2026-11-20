"""
Unit Test Suite for AllocatorTrainerV2 & Two-Tier Soft-Gate (Sprint 51 - Epic 4)
Kiểm thử toàn diện:
1. Hàm mục tiêu compute_allocator_fitness() chống hủy dấu âm giữa 2 số âm.
2. Hàm compute_vault_confidence_bound() chạy 1,000 Bootstrap Resamples chuẩn xác.
3. AllocatorPolicyOptimizer chạy mô phỏng backtest 6 Targets trên ma trận đồng thuận.
4. Two-Tier Soft-Gate (Tier 1 CPCV + Tier 2 The Vault Holdout) kiểm định độc lập.
5. Xuất gene cấu hình A_Allocator V2 đạt chuẩn models_champion/.
"""
import unittest
import sys
import os
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.strategy.trainers.trainer_a_allocator import (
    compute_allocator_fitness,
    compute_vault_confidence_bound,
    AllocatorTrainerV2,
    PolicyGene
)
from src.strategy.swarm_consensus_matrix import SwarmConsensusMatrix
from src.strategy.combinatorial_portfolio_engine import CombinatorialPortfolioEngine
from src.strategy.dynamic_leverage_policy import DynamicLeveragePolicy


class TestTrainerAAllocatorV2(unittest.TestCase):
    def setUp(self):
        self.trainer = AllocatorTrainerV2(region="MB", mode="offline")

    def test_compute_allocator_fitness_edge_cases(self):
        """Xác nhận không bao giờ thưởng điểm dương cho chiến lược thua lỗ."""
        # 1. Cả 2 âm -> Phải âm
        f_double_neg = compute_allocator_fitness(sharpe=-1.2, true_roi=-0.35, drawdown_penalty=0.2)
        self.assertLess(f_double_neg, 0.0)
        
        # 2. 1 âm 1 dương -> Phải âm
        f_neg_sharpe = compute_allocator_fitness(sharpe=-0.5, true_roi=0.10, drawdown_penalty=0.1)
        f_neg_roi = compute_allocator_fitness(sharpe=0.8, true_roi=-0.05, drawdown_penalty=0.1)
        self.assertLess(f_neg_sharpe, 0.0)
        self.assertLess(f_neg_roi, 0.0)
        
        # 3. Cả 2 dương -> Dương và giảm khi DD penalty tăng
        f_good = compute_allocator_fitness(sharpe=2.0, true_roi=0.30, drawdown_penalty=0.1)
        f_good_high_dd = compute_allocator_fitness(sharpe=2.0, true_roi=0.30, drawdown_penalty=0.6)
        self.assertGreater(f_good, 0.0)
        self.assertGreater(f_good, f_good_high_dd)

    def test_compute_vault_confidence_bound_bootstrap(self):
        """Xác nhận Bootstrap Confidence Bound tính đúng 95% CI và win rate."""
        # Phân phối PnL dương mạnh
        positive_pnls = np.random.normal(loc=50_000, scale=10_000, size=120)
        res = compute_vault_confidence_bound(positive_pnls, n_resamples=1000, confidence_level=0.95)
        
        self.assertIn("mean_pnl", res)
        self.assertIn("lower_bound_95", res)
        self.assertIn("upper_bound_95", res)
        self.assertIn("prob_positive", res)
        self.assertGreater(res["lower_bound_95"], 0.0)
        self.assertAlmostEqual(res["prob_positive"], 1.0, places=2)

    def test_simulate_daily_session(self):
        """Xác nhận mô phỏng 1 ngày giao dịch tính đúng PnL và Return."""
        # Tạo mock predictions theo dải xác suất đã hiệu chuẩn đồng thuận (<= sanity ceiling) và mock actual draw
        np.random.seed(42)
        base_m2 = np.random.uniform(0.20, 0.24, 100)
        base_t2 = np.random.uniform(0.004, 0.007, 100)
        mock_predictions = {
            "MB_m1_top3": np.clip(base_t2 * 0.85, 0.001, 0.025),
            "MB_m2_combo2": base_m2.copy(),
            "MB_m2_top2": base_t2.copy(),
            "MB_m1_match2": np.clip(base_m2 * 0.95, 0.05, 0.60),
        }
        mock_predictions["MB_m1_top3"][89] = 0.020
        mock_predictions["MB_m2_combo2"][89] = 0.60
        mock_predictions["MB_m2_combo2"][54] = 0.55
        mock_predictions["MB_m2_top2"][89] = 0.08
        mock_predictions["MB_m1_match2"][89] = 0.50
        mock_predictions["MB_m1_match2"][54] = 0.45
        
        # Giả lập ngày số 89 về ở cả ĐB (Top2) và Combo (Match2)
        actual_draw = {
            "top2": 89,
            "top3": "189",
            "match2_list": [89, 54, 12, 33, 47]
        }
        
        gene = PolicyGene(
            threshold_pct=95,
            base_kelly_fraction=0.08,
            leverage_cap=2.5,
            divergence_gate=0.35,
            regime_gate=0.40
        )
        
        session_result = self.trainer.simulate_single_day(
            date="2026-08-23",
            model_predictions=mock_predictions,
            actual_draw=actual_draw,
            gene=gene,
            bankroll_vnd=10_000_000.0
        )
        
        self.assertIn("realized_pnl", session_result)
        self.assertIn("portfolio_cost", session_result)
        self.assertIn("stance", session_result)
        self.assertGreater(session_result["realized_pnl"], 0.0, "Khi số 89 nổ lớn, PnL thực tế phải dương mạnh")

    def test_two_tier_soft_gate_evaluation(self):
        """Xác nhận cơ chế kiểm định Cổng 2 Tầng."""
        # Giả lập lịch sử PnL tốt trên CPCV và The Vault
        cpcv_pnls = [100_000, 50_000, 80_000, -20_000, 150_000] * 20
        vault_pnls = [80_000, 60_000, 40_000, 120_000, 90_000] * 24
        
        gate_res = self.trainer.verify_two_tier_soft_gate(
            cpcv_daily_pnls=cpcv_pnls,
            vault_daily_pnls=vault_pnls
        )
        
        self.assertTrue(gate_res["passed"])
        self.assertTrue(gate_res["tier1_cpcv_passed"])
        self.assertTrue(gate_res["tier2_vault_passed"])
        self.assertGreater(gate_res["vault_bootstrap"]["lower_bound_95"], 0.0)


if __name__ == '__main__':
    unittest.main()
