"""
Unit tests for Module M3 Feature Weights (TASK-M3-14)
Verifies feature_weights x15.0 are assigned to M3 features during training.
"""
import pytest
import numpy as np
import pandas as pd
from unittest.mock import MagicMock, patch
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer


class DummyM3Trainer(BaseStreamTrainer):
    def __init__(self):
        super().__init__(stream_name="match2", module_name="m3")
        self.region = "MB"


class TestM3FeatureWeights:
    def test_m3_feature_weights_injection(self):
        """Test that M3 features receive boost_val=15.0 in fit_params."""
        trainer = DummyM3Trainer()
        cols = ["number", "gan", "m3_NUM_BatQuai", "m3_WX_BongDuong", "random_feat"]
        X_train = pd.DataFrame(np.random.randn(20, len(cols)), columns=cols)
        y_train = pd.Series([0, 1] * 10)
        X_val = pd.DataFrame(np.random.randn(10, len(cols)), columns=cols)
        y_val = pd.Series([0, 1] * 5)

        with patch("xgboost.XGBClassifier") as mock_xgb:
            mock_inst = MagicMock()
            mock_xgb.return_value = mock_inst
            # Mock fit & predict_proba so evaluation metrics work without TypeError
            mock_inst.fit = MagicMock()
            mock_inst.predict_proba.side_effect = lambda X: np.column_stack([np.full(len(X), 0.5), np.full(len(X), 0.5)])
            mock_inst.predict.side_effect = lambda X: np.zeros(len(X))

            trainer.train(X_train, y_train, X_val, y_val)

            assert mock_inst.fit.called, "model.fit should be called"
            _, kwargs = mock_inst.fit.call_args
            assert "feature_weights" in kwargs, "feature_weights must be in fit kwargs"

            fw = kwargs["feature_weights"]
            assert len(fw) == len(cols)
            # gan should have boost 15.0
            assert fw[1] == 15.0
            # m3_NUM_BatQuai should have boost 15.0
            assert fw[2] == 15.0
            # m3_WX_BongDuong should have boost 15.0
            assert fw[3] == 15.0
            # random_feat should be 1.0
            assert fw[4] == 1.0
