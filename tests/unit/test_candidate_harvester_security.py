"""
Unit test suite for Upstream Harvester & Reality Gap Security Hardening
"""
import unittest
import os
import json
import tempfile
import shutil
from src.mlops.candidate_harvester import CandidateHarvester
from src.strategy.reality_gap_evaluator import RealityGapEvaluator


class TestCandidateHarvesterSecurity(unittest.TestCase):
    def setUp(self):
        self.harvester = CandidateHarvester(staging_dir="models_staging")

    def test_zombie_1328_1329_hard_blocked(self):
        """Xác nhận Trial 1328 & 1329 cực đoan bị chặn tuyệt đối không bao giờ được harvest."""
        self.assertTrue(self.harvester._is_blacklisted_or_zombie("MB_combo2_win_58692518_1328_combo2", "1328_combo2"))
        self.assertTrue(self.harvester._is_blacklisted_or_zombie("MB_combo2_win_54454938_1329_combo2", "1329_combo2"))

    def test_retired_model_blocked(self):
        """Xác nhận mô hình đã nằm trong models_champion/retired bị chặn tự động."""
        self.assertTrue(self.harvester._is_blacklisted_or_zombie("MB_m1_combo2_win_114_0271_m1_combo2", "0271_m1_combo2"))

    def test_find_weights_returns_none_when_no_weights(self):
        """Xác nhận không tìm thấy weights nếu candidate chỉ là file phantom không có file nhị phân."""
        res = self.harvester._find_weights_file("MB_non_existent_gene_99999", "99999_fake")
        self.assertIsNone(res)

    def test_reality_gap_missing_weights_mode(self):
        """Xác nhận RealityGapEvaluator gán MISSING_MODEL_WEIGHTS và không bịa PnL số học."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cand_id = "MB_fake_unweighted_model_001"
            cand_thresh = os.path.join(tmp_dir, f"{cand_id}_threshold.json")
            with open(cand_thresh, "w", encoding="utf-8") as f:
                json.dump({
                    "stream": "match2",
                    "pnl": 5000000,
                    "win_rate": 30.0,
                    "trades": 90,
                    "gene": {"thr_pct": 50.0}
                }, f)

            evaluator = RealityGapEvaluator(staging_dir=tmp_dir)
            res = evaluator.evaluate_candidate(cand_thresh)

            self.assertEqual(res.get("inference_mode"), "MISSING_MODEL_WEIGHTS")
            self.assertIsNone(res.get("sandbox_simulated", {}).get("pnl"))
            self.assertEqual(res.get("status"), "UNCHECKED")
            self.assertFalse(res.get("production_ready"))

            # Xác nhận file _audit.json tự động được ghi nhận trên đĩa
            audit_path = os.path.join(tmp_dir, f"{cand_id}_audit.json")
            self.assertTrue(os.path.exists(audit_path))
            with open(audit_path, "r", encoding="utf-8") as af:
                saved_data = json.load(af)
            self.assertEqual(saved_data.get("inference_mode"), "MISSING_MODEL_WEIGHTS")


if __name__ == "__main__":
    unittest.main()
