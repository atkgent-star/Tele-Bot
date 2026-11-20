"""
Unit Test Suite for CombinatorialPortfolioEngine (Sprint 51 - Epic 2)
Kiểm thử toàn diện:
1. Tự động tính toán điểm hòa vốn và Expected Value (EV) cho cả 6 Targets.
2. Sinh danh mục Top2 (Bạch thủ, Tam thủ, Super Sniper).
3. Sinh danh mục Top3 (Ghép Tâm Center_Digit 0-9 với đuôi Champion).
4. Sinh danh mục Match2 (Dàn Nền P95 + Dàn Bắn Tỉa Sniper).
5. Sinh tổ hợp CB2, CB3, CB4 từ Top Alpha numbers và chỉ giữ các tổ hợp có EV > 0.
6. Đảm bảo đúng bảng Payout Offline MB: Top2 (70x), CB2 (10x), CB3 (40x), CB4 (100x), Top3 (400x).
"""
import unittest
import sys
import os
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.strategy.swarm_consensus_matrix import SwarmConsensusMatrix, SwarmGeneticHarvester
from src.strategy.combinatorial_portfolio_engine import (
    CombinatorialPortfolioEngine,
    TargetAllocationResult,
    TargetType
)


class TestCombinatorialPortfolioEngine(unittest.TestCase):
    def setUp(self):
        self.engine = CombinatorialPortfolioEngine(region="MB", mode="offline")
        
        # Giả lập ma trận tensor 100 số từ SwarmConsensusMatrix
        self.harvester = SwarmGeneticHarvester()
        self.matrix_engine = SwarmConsensusMatrix(harvester=self.harvester)
        
        np.random.seed(42)
        mock_predictions = {
            "MB_m1_top3": np.random.uniform(0.0005, 0.005, 100),
            "MB_m2_combo2": np.random.uniform(0.05, 0.25, 100),
            "MB_m2_top2": np.random.uniform(0.005, 0.012, 100),
            "MB_m1_match2": np.random.uniform(0.15, 0.25, 100),
            "MB_m2_match2": np.random.uniform(0.15, 0.25, 100),
        }
        # Cố tình đẩy số 89, 54, 02 thành Top Alpha trong dải xác suất đã hiệu chuẩn (<= sanity ceiling)
        mock_predictions["MB_m1_top3"][89] = 0.020
        mock_predictions["MB_m2_combo2"][89] = 0.60
        mock_predictions["MB_m2_top2"][89] = 0.08
        mock_predictions["MB_m1_match2"][89] = 0.50
        mock_predictions["MB_m2_match2"][89] = 0.48
        
        mock_predictions["MB_m1_top3"][54] = 0.015
        mock_predictions["MB_m2_combo2"][54] = 0.58
        mock_predictions["MB_m2_top2"][54] = 0.05
        mock_predictions["MB_m1_match2"][54] = 0.45
        mock_predictions["MB_m2_match2"][54] = 0.44
        
        mock_predictions["MB_m1_top3"][2] = 0.010
        mock_predictions["MB_m2_combo2"][2] = 0.55
        mock_predictions["MB_m2_top2"][2] = 0.04
        mock_predictions["MB_m1_match2"][2] = 0.40
        mock_predictions["MB_m2_match2"][2] = 0.38

        self.tensor_result = self.matrix_engine.compute_number_tensor(mock_predictions)

    def test_payout_breakeven_math(self):
        """Xác nhận các ngưỡng hòa vốn chuẩn định lượng."""
        be = self.engine.get_breakeven_thresholds()
        self.assertAlmostEqual(be[TargetType.TOP2], 1.0 / 70.0, places=4)
        self.assertAlmostEqual(be[TargetType.TOP3], 1.0 / 400.0, places=4)
        self.assertAlmostEqual(be[TargetType.MATCH2], 23.0 / 80.0, places=4)
        self.assertAlmostEqual(be[TargetType.CB2], 1.0 / 10.0, places=4)
        self.assertAlmostEqual(be[TargetType.CB3], 1.0 / 40.0, places=4)
        self.assertAlmostEqual(be[TargetType.CB4], 1.0 / 100.0, places=4)

    def test_solve_top2_portfolio(self):
        """Xác nhận sinh danh mục Top2 gồm Bạch Thủ và Super Sniper."""
        res = self.engine.solve_top2(self.tensor_result)
        self.assertIsInstance(res, TargetAllocationResult)
        self.assertEqual(res.target_type, TargetType.TOP2)
        self.assertGreater(len(res.orders), 0)
        
        # Số 89 phải có trong danh mục Top2
        order_numbers = [o["number"] for o in res.orders]
        self.assertIn(89, order_numbers)
        self.assertGreater(res.total_cost, 0)

    def test_solve_top3_center_digit_expansion(self):
        """Xac nhan sinh danh muc Top3 Sniper: chon 1-2 tam Center_Digit uu tu, KHONG bao dan 10 tam."""
        res = self.engine.solve_top3(self.tensor_result, top_tail_count=1, max_centers_per_tail=2)
        self.assertIsInstance(res, TargetAllocationResult)
        self.assertEqual(res.target_type, TargetType.TOP3)
        # Sniper design: max 2 tam/so duoi (max_centers_per_tail=2), KHONG bao 10 tam de bao ve ROI
        self.assertGreater(len(res.orders), 0)
        self.assertLessEqual(len(res.orders), 2, "Sniper Top3 chi chon 1-2 tam tot nhat - KHONG bao dan 10 tam")

        # Kiem tra ve co dang 3 chu so
        for o in res.orders:
            self.assertEqual(len(o["selection"]), 3)
            self.assertTrue(o["selection"].endswith("89"), f"Expected ends with '89', got {o['selection']}")

    def test_solve_match2_base_and_sniper(self):
        """Xác nhận sinh danh mục Match2 phân tầng Dàn Nền và Dàn Bắn Tỉa."""
        res = self.engine.solve_match2(self.tensor_result)
        self.assertIsInstance(res, TargetAllocationResult)
        self.assertEqual(res.target_type, TargetType.MATCH2)
        
        # Phải có ít nhất 1 lệnh bắn tỉa cho số 89
        order_dict = {o["number"]: o for o in res.orders}
        self.assertIn(89, order_dict)
        self.assertGreaterEqual(order_dict[89]["contracts"], 10, "Số 89 (Alpha King) phải được cấp tối thiểu 10 HĐ")

    def test_solve_combos_cb2_cb3_cb4(self):
        """Xác nhận sinh các tổ hợp CB2, CB3, CB4 lọc theo EV > 0."""
        res_cb2 = self.engine.solve_combo(self.tensor_result, combo_size=2)
        res_cb3 = self.engine.solve_combo(self.tensor_result, combo_size=3)
        res_cb4 = self.engine.solve_combo(self.tensor_result, combo_size=4)
        
        self.assertEqual(res_cb2.target_type, TargetType.CB2)
        self.assertEqual(res_cb3.target_type, TargetType.CB3)
        self.assertEqual(res_cb4.target_type, TargetType.CB4)
        
        # Mọi tổ hợp được duyệt phải có EV >= 0
        for o in res_cb2.orders + res_cb3.orders + res_cb4.orders:
            self.assertGreaterEqual(o["expected_value"], 0.0, "Tổ hợp đưa vào danh mục phải có EV >= 0")

    def test_solve_all_targets_master_portfolio(self):
        """Xác nhận hàm tổng hợp solve_all_targets sinh đầy đủ 6 targets."""
        master = self.engine.solve_all_targets(self.tensor_result)
        self.assertIn("targets", master)
        self.assertIn("total_portfolio_cost", master)
        self.assertIn("summary", master)
        
        targets = master["targets"]
        self.assertIn("top2", targets)
        self.assertIn("top3", targets)
        self.assertIn("match2", targets)
        self.assertIn("cb2", targets)
        self.assertIn("cb3", targets)
        self.assertIn("cb4", targets)


if __name__ == '__main__':
    unittest.main()
