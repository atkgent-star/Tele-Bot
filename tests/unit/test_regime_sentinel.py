"""
Unit Tests for Sprint 52 Epic 4: Daily Regime Sentinel Agent
Kiểm tra khả năng tính toán Shannon Entropy, phát hiện Concept Drift, và tạo Regime State JSON.
"""

import unittest
import os
import json
import shutil
import numpy as np
from src.pipeline.regime_sentinel import RegimeSentinelAgent


class TestRegimeSentinel(unittest.TestCase):
    """Test suite cho Regime Sentinel Agent."""

    def setUp(self):
        self.test_dir = ".abi_cache/tmp/test_regime_cache"
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)
        os.makedirs(self.test_dir, exist_ok=True)
        self.sentinel = RegimeSentinelAgent(cache_dir=self.test_dir)

    def tearDown(self):
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_shannon_entropy_uniform_vs_peaked(self):
        """Phân phối đều có Entropy cao (~6.64), phân phối tập trung có Entropy thấp."""
        # 1. Phân phối đều (Uniform 100 số -> log2(100) ≈ 6.64)
        uniform_p = np.ones(100) / 100.0
        h_uniform = self.sentinel.compute_shannon_entropy(uniform_p)
        self.assertAlmostEqual(h_uniform, 6.6438, places=2)
        
        # 2. Phân phối tập trung vào 5 số (Peak)
        peaked_p = np.zeros(100)
        peaked_p[:5] = 0.20
        h_peaked = self.sentinel.compute_shannon_entropy(peaked_p)
        self.assertAlmostEqual(h_peaked, 2.3219, places=2)
        
        # 3. Phân loại Regime
        self.assertEqual(self.sentinel.classify_regime(h_uniform), "NOISE_REGIME")
        self.assertEqual(self.sentinel.classify_regime(h_peaked), "CLUSTERING_REGIME")

    def test_detect_drift_score(self):
        """Ma trận khác biệt lớn tạo ra drift_score cao và kích hoạt drift_detected=True."""
        np.random.seed(42)
        mat_a = np.random.randn(100, 33)
        # Ma trận tương đồng (ít drift)
        mat_b = mat_a + np.random.normal(0, 0.05, (100, 33))
        # Ma trận đột biến (drift mạnh)
        mat_c = np.random.randn(100, 33)
        
        score_low, drift_low = self.sentinel.detect_drift(mat_a, mat_b, threshold=0.15)
        score_high, drift_high = self.sentinel.detect_drift(mat_a, mat_c, threshold=0.15)
        
        self.assertFalse(drift_low)
        self.assertTrue(drift_high)
        self.assertGreater(score_high, score_low)

    def test_bayesian_expert_weights_update(self):
        """Chuyên gia có PnL dương được tăng tỷ trọng, PnL âm bị giảm tỷ trọng."""
        prev_weights = {"m1": 0.25, "m2": 0.25, "m3": 0.25, "m8": 0.25}
        daily_pnls = {"m1": 15000.0, "m2": -5000.0, "m3": 2000.0, "m8": 0.0}
        
        new_weights = self.sentinel.update_bayesian_expert_weights(prev_weights, daily_pnls, eta=0.0001)
        
        # Tổng trọng số phải luôn bằng 1.0
        self.assertAlmostEqual(sum(new_weights.values()), 1.0, places=5)
        # m1 có PnL cao nhất phải có trọng số lớn nhất
        self.assertGreater(new_weights["m1"], prev_weights["m1"])
        # m2 có PnL âm phải có trọng số giảm
        self.assertLess(new_weights["m2"], prev_weights["m2"])

    def test_generate_and_save_regime_state(self):
        """Kiểm tra xuất file JSON trạng thái thị trường."""
        state = self.sentinel.generate_regime_state(
            target_date="2026-08-24",
            dummy_matrix=np.random.randn(100, 33)
        )
        
        expected_path = os.path.join(self.test_dir, "regime_state_20260824.json")
        self.assertTrue(os.path.exists(expected_path))
        
        with open(expected_path, "r", encoding="utf-8") as f:
            saved_data = json.load(f)
            
        self.assertEqual(saved_data["date"], "2026-08-24")
        self.assertIn("regime_label", saved_data)
        self.assertIn("recommended_mode", saved_data)
        self.assertIn("expert_weights", saved_data)


if __name__ == "__main__":
    unittest.main()
