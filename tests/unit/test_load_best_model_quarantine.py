"""
Unit Tests for Task 52.2: load_best_model Quarantine Gate
Kiểm tra load_best_model tự động bỏ qua các model âm vốn.
"""

import unittest
import os
import json
import shutil
from src.pipeline.model_inference import load_best_model


class TestLoadBestModelQuarantine(unittest.TestCase):
    """Test quarantine logic trong load_best_model."""

    def setUp(self):
        self.test_dir = ".abi_cache/tmp/test_load_best_model"
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)
        os.makedirs(self.test_dir, exist_ok=True)

    def tearDown(self):
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_load_best_model_rejects_negative_pnl(self):
        """Khi model có PnL <= 0, load_best_model trả về None khi min_pnl > 0."""
        # Gọi load_best_model với prefix của Match3 âm vốn (MB_m1_match3_win_-1133777)
        model = load_best_model("m1_match3", min_pnl=0.0)
        self.assertIsNone(model, "Model m1_match3 âm vốn (-118k) đáng lẽ phải bị chặn bởi Quarantine Gate!")


if __name__ == "__main__":
    unittest.main()
