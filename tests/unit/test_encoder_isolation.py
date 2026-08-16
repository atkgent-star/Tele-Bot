import pytest
import json
import os
import shutil
import numpy as np
import pandas as pd
from unittest.mock import MagicMock

from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer


class DummyEncoderTrainer(BaseStreamTrainer):
    """Lớp kế thừa giả lập để test Encoder Isolation & Warm-Start Safe Guard."""
    def __init__(self):
        self.module_name = "test_mod"
        self.stream_name = "test_stream"
        self.model = None
        self.encode_maps = {}

    def get_target_col(self):
        return "target"

    def get_features(self, cols=None):
        return ["cat_feature", "num_feature"]


class TestEncoderIsolationAndWarmStart:
    """Bộ kiểm định Unit Tests cho Encoder Isolation & is_warm_start_safe Guard (Task S48-4)."""

    @pytest.fixture(autouse=True)
    def cleanup_snapshots(self):
        os.makedirs("cache/models", exist_ok=True)
        snapshot_path = "cache/models/.last_encode_maps_test_mod_test_stream.json"
        if os.path.exists(snapshot_path):
            os.remove(snapshot_path)
        yield
        if os.path.exists(snapshot_path):
            os.remove(snapshot_path)

    def test_encoder_isolation_unseen_categories(self):
        """Xác nhận fit_encoders=False ánh xạ giá trị lạ thành -1 và không làm biến đổi encode_maps."""
        trainer = DummyEncoderTrainer()
        
        # 1. Tập Train có các categories: 'A', 'B'
        df_train = pd.DataFrame({
            "cat_feature": ["A", "B", "A"],
            "num_feature": [1.0, 2.0, 3.0],
            "target": [0, 1, 0]
        })
        X_tr, y_tr = trainer.prepare_data(df_train, "target", fit_encoders=True)
        
        assert "cat_feature" in trainer.encode_maps
        assert trainer.encode_maps["cat_feature"] == {"A": 0, "B": 1}
        assert list(X_tr["cat_feature"]) == [0.0, 1.0, 0.0]

        # 2. Tập Val có category mới lạ: 'C' (unseen)
        df_val = pd.DataFrame({
            "cat_feature": ["B", "C", "A"],
            "num_feature": [4.0, 5.0, 6.0],
            "target": [1, 0, 1]
        })
        X_val, y_val, _ = trainer.prepare_data_with_index(df_val, "target", fit_encoders=False)
        
        # 'C' phải bị ánh xạ thành -1
        assert list(X_val["cat_feature"]) == [1.0, -1.0, 0.0]
        # encode_maps của trainer TUYỆT ĐỐI không bị mutate thêm 'C'
        assert trainer.encode_maps["cat_feature"] == {"A": 0, "B": 1}
        assert "C" not in trainer.encode_maps["cat_feature"]

    def test_is_warm_start_safe_true_when_identical(self):
        """Xác nhận is_warm_start_safe trả về True khi encode_maps khớp 100% snapshot."""
        trainer = DummyEncoderTrainer()
        trainer.encode_maps = {"cat_col": {"X": 0, "Y": 1}}
        trainer._save_encode_maps_snapshot()

        mock_existing_model = MagicMock()
        mock_existing_model.get_booster.return_value = "mock_booster"

        # Cùng mapping
        is_safe = trainer.is_warm_start_safe(mock_existing_model, {"cat_col": {"X": 0, "Y": 1}})
        assert is_safe is True

    def test_is_warm_start_safe_false_when_different(self):
        """Xác nhận is_warm_start_safe trả về False khi encode_maps bị lệch hoặc thiếu snapshot."""
        trainer = DummyEncoderTrainer()
        trainer.encode_maps = {"cat_col": {"X": 0, "Y": 1}}
        trainer._save_encode_maps_snapshot()

        mock_existing_model = MagicMock()
        mock_existing_model.get_booster.return_value = "mock_booster"

        # Khác mapping (ví dụ: fold mới có thứ tự khác hoặc thêm key mới)
        is_safe = trainer.is_warm_start_safe(mock_existing_model, {"cat_col": {"X": 1, "Y": 0}})
        assert is_safe is False

        # Không có booster
        assert trainer.is_warm_start_safe(None, {"cat_col": {"X": 0, "Y": 1}}) is False
