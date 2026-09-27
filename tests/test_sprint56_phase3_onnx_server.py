# -*- coding: utf-8 -*-
"""
Test Suite for Sprint 56 — Phase 3: ONNX Exporter, Calibration Parity & Inference Server
Covers:
- US-9: onnx_exporter.py with Calibration Parity Check & Non-blocking Audit Status (C2, M3 fixes)
- US-10: inference_server.py FastAPI Server with /reload, /health, /infer & asyncio.Lock (C3 fix)
- US-11: post_promote_hook.py HTTP call to /reload with 5s timeout & graceful fail-safe (C3 fix)
- US-12: reality_gap_evaluator.py _resolve_model_for_audit & PRODUCTION_ELIGIBLE_MODES (H2 fix)
"""

import os
import sys
import json
import unittest
from unittest.mock import patch, MagicMock
import numpy as np


class TestSprint56Phase3ONNXServer(unittest.TestCase):

    def test_onnx_exporter_failure_handling_and_audit_status(self):
        """US-9: Verify export failure does not crash and records status in cache/onnx_export_status.json (M3 fix)."""
        from src.mlops.onnx_exporter import export_champion_to_onnx

        test_json = "nonexistent_model_xyz.json"
        test_out = "cache/test_model.onnx"
        status_path = "cache/onnx_export_status.json"

        # Should return False gracefully
        result = export_champion_to_onnx(test_json, test_out, n_features=10)
        self.assertFalse(result, "Exporting nonexistent model should return False without raising")

        # Must record status
        self.assertTrue(os.path.exists(status_path))
        with open(status_path, "r", encoding="utf-8") as f:
            status_data = json.load(f)
        self.assertIn("nonexistent_model_xyz.json", status_data)
        self.assertEqual(status_data["nonexistent_model_xyz.json"]["state"], "EXPORT_FAILED")

    def test_calibration_parity_check_logic(self):
        """US-9: Verify validate_onnx_calibration_parity correctly compares ECE within max_ece_delta (C2 fix)."""
        from src.mlops.onnx_exporter import validate_onnx_calibration_parity

        X_val = np.random.randn(50, 10).astype(np.float32)
        y_val = np.ones(50)

        # Mock predictions: identical -> delta = 0.0 <= 0.005 -> True
        with patch("src.mlops.onnx_exporter._predict_fp32", return_value=np.full(50, 0.6)), \
             patch("src.mlops.onnx_exporter._predict_onnx", return_value=np.full(50, 0.6)):

            is_valid = validate_onnx_calibration_parity(
                "fake_fp32.onnx", "fake_int8.onnx", X_val, y_val, max_ece_delta=0.005
            )
            self.assertTrue(is_valid)

        # Mock predictions: large drift (0.9 vs 0.1 on label 1.0 -> ECE 0.1 vs 0.9, delta=0.8) -> False
        with patch("src.mlops.onnx_exporter._predict_fp32", return_value=np.full(50, 0.9)), \
             patch("src.mlops.onnx_exporter._predict_onnx", return_value=np.full(50, 0.1)):

            is_valid = validate_onnx_calibration_parity(
                "fake_fp32.onnx", "fake_int8.onnx", X_val, y_val, max_ece_delta=0.005
            )
            self.assertFalse(is_valid)

    def test_inference_server_endpoints_and_lock(self):
        """US-10: Verify FastAPI InferenceServer defines /health, /reload, /infer with _CACHE_LOCK (C3 fix)."""
        import asyncio
        import src.pipeline.inference_server as server_mod
        from src.pipeline.inference_server import app, get_cache_lock

        # Check endpoints registered on app
        routes = [r.path for r in app.routes]
        self.assertIn("/health", routes)
        self.assertIn("/reload", routes)
        self.assertIn("/infer", routes)

        # BUG-SP56-002 design: _CACHE_LOCK là None ở module-level (lazy-init trong lifespan)
        # → trước khi lifespan chạy, get_cache_lock() == None
        self.assertIsNone(get_cache_lock())

        # Sau khi inject vào async context (mô phỏng lifespan), Lock phải là asyncio.Lock
        async def _verify_lock():
            server_mod._CACHE_LOCK = asyncio.Lock()
            lock = get_cache_lock()
            self.assertEqual(type(lock).__name__, "Lock")
            server_mod._CACHE_LOCK = None  # restore về None sau test

        asyncio.run(_verify_lock())

    def test_post_promote_hook_triggers_reload(self):
        """US-11: Verify post_promote_hook sends /reload to InferenceServer and handles offline server gracefully."""
        from src.mlops.post_promote_hook import notify_inference_server_reload
        import requests

        # 1. Successful reload call
        mock_resp = MagicMock(ok=True, status_code=200)
        mock_resp.json.return_value = {"status": "reloaded", "n_models": 5}
        with patch("requests.post", return_value=mock_resp) as mock_post:
            success = notify_inference_server_reload(port=17820)
            self.assertTrue(success)
            mock_post.assert_called_with("http://127.0.0.1:17820/reload", timeout=5)

        # 2. Server offline / connection error -> Must return False and not crash
        with patch("requests.post", side_effect=requests.exceptions.ConnectionError("Connection refused")):
            success = notify_inference_server_reload(port=17820)
            self.assertFalse(success)

    def test_reality_gap_evaluator_resolve_model(self):
        """US-12: Verify _resolve_model_for_audit checks ONNX export status before serving binary (H2 fix)."""
        from src.strategy.reality_gap_evaluator import _resolve_model_for_audit

        # Scenario 1: ONNX exists and export status is SUCCESS -> Serve ONNX
        with patch("os.path.exists", return_value=True), \
             patch("builtins.open", unittest.mock.mock_open(read_data='{"champ_abc.json": {"state": "SUCCESS"}}')):
            model_path, mode = _resolve_model_for_audit("champ_abc")
            self.assertEqual(mode, "REAL_XGBOOST_ONNX_INT8")
            self.assertTrue(model_path.endswith(".onnx"))

        # Scenario 2: ONNX export failed or absent -> Fallback to JSON FP32
        with patch("os.path.exists", side_effect=lambda p: False if p.endswith(".onnx") else True):
            model_path, mode = _resolve_model_for_audit("champ_abc")
            self.assertEqual(mode, "REAL_XGBOOST")
            self.assertTrue(model_path.endswith(".json"))

    def test_production_eligible_modes_includes_onnx(self):
        """US-12: Verify PRODUCTION_ELIGIBLE_MODES includes REAL_XGBOOST_ONNX_INT8."""
        from src.strategy.reality_gap_evaluator import PRODUCTION_ELIGIBLE_MODES

        self.assertIn("REAL_XGBOOST_ONNX_INT8", PRODUCTION_ELIGIBLE_MODES)
        self.assertIn("REAL_XGBOOST", PRODUCTION_ELIGIBLE_MODES)


if __name__ == "__main__":
    unittest.main()
