"""
Unit tests for Module M3 Inference deprecation and 3D fallback (TASK-M3-10, TASK-M3-13)
"""
import pytest
import pandas as pd
from unittest.mock import MagicMock
from src.pipeline.model_inference import run_m3_on_the_fly, run_m1_m2_inference


class TestM3InferenceArchitecture:
    def test_run_m3_on_the_fly_deprecated(self):
        """Test that run_m3_on_the_fly is deprecated and returns empty list cleanly."""
        res = run_m3_on_the_fly()
        assert isinstance(res, list)
        assert len(res) == 0

    def test_3d_fallback_skips_when_3d_data_missing(self):
        """Test that 3D stream (top3/match3) is skipped safely when day_data_X_3d is None."""
        mock_3d_model = MagicMock()
        mock_2d_model = MagicMock()
        mock_2d_model.predict.return_value = [0.25] * 100

        loaded_models = {
            "m3_top3": mock_3d_model,
            "m1_match2": mock_2d_model,
        }

        # 2D data only, 3D data is None
        day_data_X = pd.DataFrame({"feat_1": [1.0] * 100})
        day_data_numbers = [f"{i:02d}" for i in range(100)]

        probas = run_m1_m2_inference(
            loaded_models=loaded_models,
            day_data_X=day_data_X,
            day_data_numbers=day_data_numbers,
            day_data_X_3d=None,
            day_data_numbers_3d=None
        )

        assert "m3_top3" not in probas, "3D model should be safely skipped when 3D data is None"
        assert "m1_match2" in probas, "2D model should be processed normally"

