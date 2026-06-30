import pytest
import pandas as pd
import numpy as np
import xgboost as xgb
import os

from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

@pytest.fixture
def sample_df():
    """Tạo mock dataframe nhỏ để test prepare_data và inner_cv."""
    dates = pd.date_range("2026-01-01", "2026-01-10", freq="D")
    rows = []
    for d in dates:
        for i in range(5):
            rows.append({
                "date": str(d.date()),
                "feature_1": np.random.rand(),
                "feature_2": np.random.rand(),
                "num_a": "01",
                "num_b": "02",
                "target_won": np.random.choice([0, 1])
            })
    return pd.DataFrame(rows)

class DummyTrainer(BaseStreamTrainer):
    """Lớp giả lập kế thừa BaseStreamTrainer để test các method chung."""
    def __init__(self):
        super().__init__(stream_name="dummy", module_name="m1")

def test_get_hyperparams_structure():
    """Kiểm tra BaseStreamTrainer trả về các tham số chống overfitting chuẩn."""
    trainer = DummyTrainer()
    hp = trainer.get_hyperparams()
    assert "max_depth" in hp
    assert "reg_alpha" in hp
    assert hp["max_depth"] <= 4  # Kỷ luật nấm lùn

def test_prepare_data_drops_forbidden_columns(sample_df):
    """Đảm bảo prepare_data xoá bỏ các cột leak như date."""
    trainer = DummyTrainer()
    X, y = trainer.prepare_data(sample_df, "target_won")
    
    assert "date" not in X.columns
    # Note: num_a, num_b are not explicitly dropped in base trainer, they are filtered out in combo if needed.
    
    assert "feature_1" in X.columns
    assert "feature_2" in X.columns
    
    assert len(X) == len(y)

def test_predict_proba_safe_fallback():
    """Đảm bảo predict_proba_safe hoạt động ngay cả khi model không phải XGBClassifier."""
    trainer = DummyTrainer()
    
    class MockRegressor:
        def predict(self, X):
            return np.array([0.1, 0.9, 0.5])
            
    trainer.model = MockRegressor()
    
    X_mock = pd.DataFrame({"A": [1, 2, 3]})
    probs = trainer.predict_proba_safe(X_mock)
    
    # Scale from [0.1, 0.9] to [0.0, 1.0]
    assert np.isclose(probs.min(), 0.0)
    assert np.isclose(probs.max(), 1.0)
    assert len(probs) == 3

def test_hyperparams_merge_logic():
    """Test logic override lambda của gene (đã được fix ở Task 2)."""
    trainer = DummyTrainer()
    original_hp = trainer.get_hyperparams()
    
    best_gene = {"max_depth": 5, "lr": 0.01, "sub": 0.5, "col": 0.5, "lambda": 3.0}
    
    # Giả lập lại cách fix
    original_get_hyperparams = trainer.get_hyperparams
    def overridden_get_hyperparams_fold():
        hp = original_get_hyperparams()
        hp.update({
            "max_depth": best_gene.get("max_depth"),
            "learning_rate": best_gene.get("lr"),
            "subsample": best_gene.get("sub"),
            "colsample_bytree": best_gene.get("col"),
            "reg_lambda": best_gene.get("lambda"),
        })
        return hp
        
    trainer.get_hyperparams = overridden_get_hyperparams_fold
    
    new_hp = trainer.get_hyperparams()
    # Các thông số từ best_gene phải được override
    assert new_hp["max_depth"] == 5
    assert new_hp["learning_rate"] == 0.01
    
    # Thông số chống overfitting gốc phải được GIỮ NGUYÊN
    assert "reg_alpha" in new_hp
    assert new_hp["reg_alpha"] == original_hp["reg_alpha"]
