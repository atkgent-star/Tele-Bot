"""
Unit Tests for Sprint 52 Task 52.12: Vector Cosine Portfolio Integration
Kiểm tra CombinatorialPortfolioEngine tích hợp tự động bộ lọc Vector Cosine Similarity khi sinh tổ hợp Combo.
"""

import unittest
import numpy as np
from src.strategy.combinatorial_portfolio_engine import CombinatorialPortfolioEngine, TargetType


class TestVectorCosinePortfolio(unittest.TestCase):
    """Test suite cho Combinatorial Portfolio Engine với Vector Cosine."""

    def test_solve_combo_applies_vector_filtering(self):
        """Khi tensor matrix có 33 chiều, solve_combo tự động áp dụng lọc vector cosine."""
        engine = CombinatorialPortfolioEngine(region="MB", mode="offline")
        
        # Giả lập tensor 100 số x 33 chiều
        np.random.seed(42)
        tensor_mat = np.random.randn(100, 33)
        # Thiết lập số 23 và 47 có xác suất hiệu chuẩn cao (joint_p <= 0.45, EV > 0) và vector đồng nhất
        tensor_mat[23, 0] = 0.60
        tensor_mat[47, 0] = 0.55
        tensor_mat[47, 1:] = tensor_mat[23, 1:] + np.random.normal(0, 0.01, 32)
        
        tensor_result = {
            "number_ranks": [23, 47, 12, 34, 56, 78],
            "tensor_matrix": tensor_mat
        }
        
        result_cb2 = engine.solve_combo(tensor_result, combo_size=2)
        self.assertEqual(result_cb2.target_type, TargetType.CB2)
        self.assertGreater(len(result_cb2.orders), 0)
        
        # Đảm bảo cặp (23, 47) được sinh ra trong danh mục
        selections = [set(o["selection"]) for o in result_cb2.orders]
        self.assertIn({"23", "47"}, selections)


if __name__ == "__main__":
    unittest.main()
