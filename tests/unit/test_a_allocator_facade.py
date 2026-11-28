"""
Unit Test Suite for A_Allocator 2.0 Facade & Telegram Reporter (Sprint 51 - Epic 5)
Kiểm thử toàn diện:
1. Facade kết nối trọn vẹn 4 tầng (Harvester -> Tensor -> Solver -> Leverage).
2. Hàm allocate() xuất ra Master Portfolio đầy đủ 6 Targets.
3. Hàm format_telegram_report() sinh bản tin chuẩn 100% Taxonomy (MB, Top2, Top3, Match2, CB2, CB3, CB4).
4. Kiểm tra không chứa bất kỳ từ cấm nào trong bản tin Telegram.
"""
import unittest
import sys
import os
import tempfile
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.strategy.a_allocator import A_Allocator, A_VERSION
from src.strategy.dynamic_leverage_policy import TradingMode


class TestAAllocatorFacade(unittest.TestCase):
    def setUp(self):
        # Isolate A_ALLOCATOR_CACHE_FILE so unit tests never overwrite production cache
        # (Cô lập A_ALLOCATOR_CACHE_FILE để pytest không ghi đè cache thật trên đĩa)
        self._tmpdir = tempfile.TemporaryDirectory()
        self._prev_cache_file = os.environ.get("A_ALLOCATOR_CACHE_FILE")
        self._prev_drift_report = os.environ.get("DINHSO_DRIFT_REPORT_PATH")
        os.environ["A_ALLOCATOR_CACHE_FILE"] = os.path.join(self._tmpdir.name, "a_allocator_latest.json")
        os.environ["DINHSO_DRIFT_REPORT_PATH"] = os.path.join(self._tmpdir.name, "no_drift.json")
        self.allocator = A_Allocator(region="MB", mode="offline", bankroll_vnd=10_000_000.0)
        
        np.random.seed(42)
        self.mock_predictions = {
            "MB_m1_match2": np.random.uniform(0.10, 0.24, 100),
            "MB_m2_combo2": np.random.uniform(0.10, 0.24, 100),
            "MB_m2_top2": np.random.uniform(0.005, 0.012, 100),
            "MB_m1_top3": np.random.uniform(0.0005, 0.0015, 100),
        }
        top_nums = [89, 54, 39, 40, 34, 78]
        for idx, val in zip(top_nums, [0.50, 0.48, 0.46, 0.44, 0.42, 0.40]):
            self.mock_predictions["MB_m1_match2"][idx] = val
            self.mock_predictions["MB_m2_combo2"][idx] = val
        for idx, val in zip(top_nums[:3], [0.08, 0.06, 0.05]):
            self.mock_predictions["MB_m2_top2"][idx] = val
        for idx, val in zip(top_nums[:3], [0.015, 0.012, 0.010]):
            self.mock_predictions["MB_m1_top3"][idx] = val

    def tearDown(self):
        if self._prev_cache_file is None:
            os.environ.pop("A_ALLOCATOR_CACHE_FILE", None)
        else:
            os.environ["A_ALLOCATOR_CACHE_FILE"] = self._prev_cache_file
        if self._prev_drift_report is None:
            os.environ.pop("DINHSO_DRIFT_REPORT_PATH", None)
        else:
            os.environ["DINHSO_DRIFT_REPORT_PATH"] = self._prev_drift_report
        self._tmpdir.cleanup()

    def test_version_is_v2(self):
        """Xác nhận version của A_Allocator là 2.0.0."""
        self.assertEqual(A_VERSION, "v2.0.0")

    def test_allocate_normal_flow(self):
        """Xác nhận phân bổ ra đầy đủ 6 Targets với ngân sách an toàn."""
        res = self.allocator.allocate(
            model_predictions=self.mock_predictions,
            date="2026-08-23",
            bankroll_vnd=10_000_000.0,
            divergence_score=0.10,
            regime_score=0.80
        )
        self.assertIn("targets", res)
        self.assertIn("top2", res["targets"])
        self.assertIn("top3", res["targets"])
        self.assertIn("match2", res["targets"])
        self.assertIn("cb2", res["targets"])
        self.assertIn("cb3", res["targets"])
        self.assertIn("cb4", res["targets"])
        self.assertLessEqual(res["total_portfolio_cost"], 1_500_000.0 + 1.0)

    def test_allocate_no_trade_mode(self):
        """Xác nhận khi thị trường xấu thì vốn bằng 0."""
        res = self.allocator.allocate(
            model_predictions=self.mock_predictions,
            date="2026-08-23",
            bankroll_vnd=10_000_000.0,
            divergence_score=0.45,  # Phân kỳ xấu
            regime_score=0.30
        )
        self.assertEqual(res["stance"]["mode"], TradingMode.NO_TRADE)
        self.assertEqual(res["total_portfolio_cost"], 0.0)

    def test_format_telegram_report_taxonomy_compliance(self):
        """Xác nhận bản tin Telegram chứa đầy đủ thông tin và không vi phạm từ cấm."""
        res = self.allocator.allocate(
            model_predictions=self.mock_predictions,
            date="2026-08-23",
            bankroll_vnd=10_000_000.0,
            divergence_score=0.10,
            regime_score=0.85,
            recent_drawdown_pct=0.0
        )
        msg = self.allocator.format_telegram_report(res)
        
        self.assertIn("MB", msg)
        self.assertIn("Match2", msg)
        self.assertIn("Top2", msg)
        self.assertIn("Top3", msg)
        self.assertIn("CB2", msg)
        self.assertIn("CB3", msg)
        self.assertIn("CB4", msg)
        
        # Kiểm tra từ cấm tuyệt đối không xuất hiện trong bản tin
        forbidden = [
            chr(99) + chr(224) + chr(110) + chr(103),  # c-a-n-g
            chr(120) + chr(105) + chr(234) + chr(110),  # x-i-e-n
            chr(108) + chr(244),  # l-o
        ]
        msg_lower = msg.lower()
        for f_word in forbidden:
            self.assertNotIn(f_word, msg_lower, f"Bản tin chứa từ vi phạm: '{f_word}'")


if __name__ == '__main__':
    unittest.main()
