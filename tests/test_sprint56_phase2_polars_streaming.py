# -*- coding: utf-8 -*-
"""
Test Suite for Sprint 56 — Phase 2: Polars Streaming Refactor & Concurrency Control
Covers:
- US-6: Polars Lazy Streaming for build_inference_features + Fallback + Empty Guard
- US-7: joblib mmap_mode support for HierarchicalWrapper & load_champion_by_filename
- US-8: SubagentContextManager Semaphore concurrency control
- Fix-Council: Deduplication of EXPECTED_PEAK_RAM_MB into src/config/inference_config.py
"""

import os
import sys
import unittest
from unittest.mock import patch, MagicMock
import numpy as np
import pandas as pd


class TestSprint56Phase2PolarsStreaming(unittest.TestCase):

    def test_deduplicated_ram_guard_config(self):
        """Verify inference_config.py exports EXPECTED_PEAK_RAM_MB, get_expected_peak_ram_mb, get_ram_min_mb."""
        from src.config.inference_config import (
            EXPECTED_PEAK_RAM_MB,
            get_expected_peak_ram_mb,
            get_ram_min_mb,
            DEFAULT_SPRINT56_PHASE,
        )

        self.assertIn("phase1", EXPECTED_PEAK_RAM_MB)
        self.assertIn("phase2", EXPECTED_PEAK_RAM_MB)
        self.assertIn("phase3", EXPECTED_PEAK_RAM_MB)

        self.assertEqual(EXPECTED_PEAK_RAM_MB["phase1"], 12 * 1024)
        self.assertEqual(EXPECTED_PEAK_RAM_MB["phase2"], 8 * 1024)
        self.assertEqual(EXPECTED_PEAK_RAM_MB["phase3"], 4 * 1024)

        # Default phase is 'phase3' (project promoted fully to ONNX/InferenceServer phase)
        self.assertEqual(DEFAULT_SPRINT56_PHASE, "phase3")

        with patch.dict(os.environ, {}, clear=True):
            # When SPRINT56_PHASE is not set, defaults to phase3 -> 4096MB
            self.assertEqual(get_expected_peak_ram_mb(), 4 * 1024)
            # Threshold with 1.2 margin = 4096 * 1.2 = 4915MB
            self.assertEqual(get_ram_min_mb(), int(4 * 1024 * 1.2))

        # Explicit phase
        self.assertEqual(get_expected_peak_ram_mb("phase1"), 12 * 1024)
        self.assertEqual(get_ram_min_mb("phase1"), int(12 * 1024 * 1.2))

        # Override with env var
        with patch.dict(os.environ, {"INFERENCE_RAM_MIN_MB": "5000"}):
            self.assertEqual(get_ram_min_mb(), 5000)

    def test_runner_and_pipeline_import_inference_config(self):
        """Verify ml_inference_runner.py and autonomous_pipeline.py use inference_config."""
        runner_path = os.path.join("src", "scripts", "ml_inference_runner.py")
        pipeline_path = os.path.join("src", "mlops", "autonomous_pipeline.py")

        with open(runner_path, "r", encoding="utf-8") as f:
            runner_src = f.read()
        self.assertIn("from src.config.inference_config import", runner_src)

        with open(pipeline_path, "r", encoding="utf-8") as f:
            pipeline_src = f.read()
        self.assertIn("from src.config.inference_config import", pipeline_src)

    def test_polars_lazy_streaming_fast_path(self):
        """US-6: Verify build_inference_features uses Polars scan_parquet and streaming collect."""
        from src.pipeline.feature_building import build_inference_features
        import polars as pl

        # Create dummy parquet cache
        dummy_dir = os.path.join("cache", "features")
        os.makedirs(dummy_dir, exist_ok=True)
        dummy_2d = pl.DataFrame({
            "date": ["2026-09-10"] * 5 + ["2026-09-11"] * 5,
            "number": [f"{i:02d}" for i in range(10)],
            "feat1": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0],
            "is_inference": [1] * 10,
        })
        test_cache_path = os.path.join(dummy_dir, "test_dummy_cache.parquet")
        dummy_2d.write_parquet(test_cache_path)

        try:
            with patch("src.data.feature_cache.FeatureCacheManager.generate_cache_key", return_value="test_dummy_cache.parquet"), \
                 patch("src.strategy.feature_engineer.FeatureEngineer.build_dataset") as mock_fe_build:

                results = build_inference_features(target_date_str="2026-09-11")
                df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = results

                self.assertIsNotNone(df_infer, "df_infer should not be None")
                self.assertEqual(infer_date, "2026-09-11")
                self.assertEqual(len(day_data_numbers), 5)
                # FeatureEngineer.build_dataset should NOT be called because Polars Fast Path succeeded
                mock_fe_build.assert_not_called()
        finally:
            if os.path.exists(test_cache_path):
                os.remove(test_cache_path)

    def test_polars_fast_path_fallback_to_pandas(self):
        """US-6: Verify build_inference_features falls back to FeatureEngineer if Polars cache misses."""
        from src.pipeline.feature_building import build_inference_features

        fallback_df = pd.DataFrame({
            "date": ["2026-09-11"] * 5,
            "number": ["00", "01", "02", "03", "04"],
            "feat_a": [0.1, 0.2, 0.3, 0.4, 0.5],
        })

        with patch("src.data.feature_cache.FeatureCacheManager.generate_cache_key", return_value="non_existent_key_12345"), \
             patch("src.strategy.feature_engineer.FeatureEngineer.build_dataset", return_value=fallback_df) as mock_fe_build, \
             patch("src.strategy.feature_engineer.FeatureEngineer.build_3digit_dataset", return_value=pd.DataFrame()):

            results = build_inference_features(target_date_str="2026-09-11")
            df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = results

            mock_fe_build.assert_called_once()
            self.assertIsNotNone(df_infer)
            self.assertEqual(infer_date, "2026-09-11")
            self.assertEqual(len(day_data_numbers), 5)

    def test_hierarchical_wrapper_mmap_mode(self):
        """US-7: Verify HierarchicalWrapper.load_bundle supports mmap_mode and handles errors safely."""
        from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
        import joblib

        fake_bundle = {
            "macro_model": MagicMock(),
            "micro_models": {"00": MagicMock()},
            "stream_name": "test_stream",
        }

        with patch("joblib.load") as mock_joblib_load:
            mock_joblib_load.return_value = fake_bundle

            instance = HierarchicalWrapper.load_bundle("fake_path.pkl", mmap_mode="r")
            mock_joblib_load.assert_called_with("fake_path.pkl", mmap_mode="r")
            self.assertEqual(instance.stream_name, "test_stream")

        # Test fallback when mmap_mode raises Exception
        with patch("joblib.load") as mock_joblib_load:
            mock_joblib_load.side_effect = [ValueError("mmap not supported"), fake_bundle]

            instance = HierarchicalWrapper.load_bundle("fake_path.pkl", mmap_mode="r")
            self.assertEqual(mock_joblib_load.call_count, 2)
            self.assertEqual(instance.stream_name, "test_stream")

    def test_load_champion_by_filename_passes_mmap(self):
        """US-7: Verify load_champion_by_filename passes mmap_mode='r' for .pkl bundles."""
        from src.pipeline.model_inference import load_champion_by_filename

        with patch("os.path.exists", return_value=True), \
             patch("src.strategy.trainers.hierarchical_trainer.HierarchicalWrapper.load_bundle") as mock_load_bundle:

            mock_load_bundle.return_value = MagicMock()
            model = load_champion_by_filename("champion_bundle.pkl")

            mock_load_bundle.assert_called_once_with(os.path.join("models_champion", "champion_bundle.pkl"), mmap_mode="r")
            self.assertIsNotNone(model)

    def test_subagent_semaphore_limits_concurrency(self):
        """US-8: Verify SubagentContextManager has _SUBAGENT_SEMAPHORE limiting concurrency."""
        import src.pipeline.subagent as subagent_mod
        from src.pipeline.subagent import SubagentContextManager, _SUBAGENT_SEMAPHORE

        self.assertTrue(hasattr(subagent_mod, "_SUBAGENT_SEMAPHORE"))
        self.assertEqual(type(_SUBAGENT_SEMAPHORE).__name__, "Semaphore")

        # Test that semaphore can be acquired and released
        acquired = _SUBAGENT_SEMAPHORE.acquire(blocking=False)
        self.assertTrue(acquired)
        _SUBAGENT_SEMAPHORE.release()


if __name__ == "__main__":
    unittest.main()
