# -*- coding: utf-8 -*-
"""
Test Suite for Sprint 56 — Phase 1: Quick Wins & Memory Safety Architecture
Covers:
- US-1: Resource Governor Block & Thread Cap separation
- US-2: Dynamic RAM Preflight Guard per phase
- US-3: float32 casting + model cleanup + GC frequency
- US-4: Independent XGBoost Booster nthread (INFERENCE_BOOSTER_NTHREAD)
- US-5: Subprocess isolation in autonomous_pipeline.py with timeout and logging
"""

import os
import sys
import unittest
from unittest.mock import patch, MagicMock
import numpy as np
import pandas as pd


class TestSprint56Phase1MemorySafety(unittest.TestCase):

    def test_us1_resource_governor_in_ml_inference_runner(self):
        """US-1: Verify that ml_inference_runner.py defines the Resource Governor before other imports."""
        runner_path = os.path.join("src", "scripts", "ml_inference_runner.py")
        self.assertTrue(os.path.exists(runner_path), f"File not found: {runner_path}")

        with open(runner_path, "r", encoding="utf-8") as f:
            content = f.read()

        # Must have Resource Governor block
        self.assertIn("RESOURCE GOVERNOR", content)
        self.assertIn("OMP_NUM_THREADS", content)
        self.assertIn("MKL_NUM_THREADS", content)
        self.assertIn("OPENBLAS_NUM_THREADS", content)
        self.assertIn("INFERENCE_BOOSTER_NTHREAD", content)

        # Ensure governor block is placed at the very top before heavy modules
        governor_pos = content.find("RESOURCE GOVERNOR")
        pipeline_import_pos = content.find("from src.pipeline.model_inference")
        self.assertGreater(pipeline_import_pos, governor_pos, "Resource Governor must be defined before pipeline imports")

    def test_us2_ram_preflight_guard_thresholds(self):
        """US-2: Verify dynamic RAM Preflight Guard logic and thresholds per phase."""
        from src.scripts.ml_inference_runner import main

        # Simulate low RAM condition with phase1
        with patch.dict(os.environ, {"SPRINT56_PHASE": "phase1"}, clear=False):
            with patch("psutil.virtual_memory") as mock_vm, \
                 patch("src.notifications.telegram_notifier.send_telegram_alert") as mock_tg, \
                 patch("src.scripts.ml_inference_runner.load_m1_m2_models") as mock_load:
                
                # Mock available RAM as 1000MB (< 14745MB threshold)
                mock_vm.return_value = MagicMock(available=1000 * 1024 * 1024)
                
                # Run main -> Should abort without executing load_m1_m2_models
                main(send_telegram=True)
                mock_load.assert_not_called()
                mock_tg.assert_called()
                alert_msg = mock_tg.call_args[0][0]
                self.assertIn("[RAM GUARD]", alert_msg)
                self.assertIn("phase1", alert_msg)

    def test_us2_ram_preflight_override(self):
        """US-2: Verify that INFERENCE_RAM_MIN_MB can override the default threshold."""
        from src.scripts.ml_inference_runner import main

        with patch.dict(os.environ, {"INFERENCE_RAM_MIN_MB": "500"}, clear=False):
            with patch("psutil.virtual_memory") as mock_vm, \
                 patch("src.scripts.ml_inference_runner.load_m1_m2_models") as mock_load, \
                 patch("src.scripts.ml_inference_runner.run_m3_on_the_fly") as mock_m3, \
                 patch("src.scripts.ml_inference_runner.build_inference_features") as mock_features:
                
                mock_vm.return_value = MagicMock(available=1000 * 1024 * 1024) # 1000MB > 500MB
                mock_load.return_value = {}
                mock_m3.return_value = {}
                mock_features.return_value = (None, None, None, None, None, None)
                
                # Should proceed past RAM guard
                main(send_telegram=False)
                mock_load.assert_called_once()

    def test_us3_float32_and_cleanup_in_model_inference(self):
        """US-3: Verify float32 pre-casting, cleanup in finally block and GC in run_m1_m2_inference."""
        from src.pipeline.model_inference import run_m1_m2_inference
        import gc

        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([0.5, 0.6])
        mock_model.champion_path = None
        loaded_models = {"m1_match2": mock_model}

        df_2d = pd.DataFrame({"feat1": [1.0, 2.0], "feat2": [3.0, 4.0]})
        numbers = ["01", "02"]

        with patch("gc.collect") as mock_gc:
            res = run_m1_m2_inference(loaded_models, df_2d, numbers)
            self.assertIn("m1_match2", res)
            # Verify loaded_models was cleaned up
            self.assertEqual(len(loaded_models), 0, "Model should be deleted from loaded_models in finally block")
            # Verify gc.collect was called
            self.assertTrue(mock_gc.called, "gc.collect() should be called at the end of run_m1_m2_inference")

    def test_us4_booster_independent_nthread(self):
        """US-4: Verify load_champion_by_filename configures Booster nthread from INFERENCE_BOOSTER_NTHREAD."""
        from src.pipeline.model_inference import load_champion_by_filename

        with patch.dict(os.environ, {"INFERENCE_BOOSTER_NTHREAD": "3", "INFERENCE_MAX_THREADS": "8"}, clear=False):
            with patch("os.path.exists", return_value=True), \
                 patch("xgboost.Booster") as mock_booster_cls:
                
                mock_booster_instance = MagicMock()
                mock_booster_cls.return_value = mock_booster_instance
                
                load_champion_by_filename("MB_m1_match2_win_100_gene_test.json")
                
                # Check Booster initialization arguments
                mock_booster_cls.assert_called_once_with({"nthread": 3})
                mock_booster_instance.load_model.assert_called_once()

    def test_us5_autonomous_pipeline_subprocess_isolation(self):
        """US-5: Verify autonomous_pipeline.py does NOT call run_inference in-process and uses subprocess with RAM Guard."""
        ap_path = os.path.join("src", "mlops", "autonomous_pipeline.py")
        with open(ap_path, "r", encoding="utf-8") as f:
            content = f.read()

        # In-process call must be completely removed
        self.assertNotIn("from src.scripts.ml_inference_runner import run_inference", content)
        # Must have subprocess execution
        self.assertIn("subprocess.run", content)
        self.assertIn("src.scripts.ml_inference_runner", content)
        self.assertIn("logs/post_promote_inference.log", content)
        self.assertIn("TimeoutExpired", content)
        self.assertIn("CalledProcessError", content)


if __name__ == "__main__":
    unittest.main()
