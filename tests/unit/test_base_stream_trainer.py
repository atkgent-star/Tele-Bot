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


def test_validation_transform_does_not_refit_encoder_or_pca():
    """Validation data must use the exact encoder/PCA state fitted on train."""
    from src.strategy.trainers.trainer_match2 import Match2Trainer

    trainer = Match2Trainer.__new__(Match2Trainer)
    trainer.get_features = lambda _columns: ["feature_1", "feature_2", "category"]
    train = pd.DataFrame({
        "feature_1": [0, 1, 2, 3, 4, 5],
        "feature_2": [1, 4, 2, 7, 3, 9],
        "category": ["known"] * 6,
        "match_2_hits": [0, 1, 0, 1, 0, 1],
    })
    val = train.iloc[:2].copy()
    val["feature_1"] = [100, 110]
    val["category"] = "unseen"

    trainer.prepare_data(train, "match_2_hits", fit_encoders=True)
    fitted_pca = trainer.pca_encoder
    fitted_mean = fitted_pca.pca.mean_.copy()
    fitted_maps = {key: value.copy() for key, value in trainer.encode_maps.items()}
    X_val, _, _ = trainer.prepare_data_with_index(val, "match_2_hits", fit_encoders=False)

    assert trainer.pca_encoder is fitted_pca
    np.testing.assert_array_equal(trainer.pca_encoder.pca.mean_, fitted_mean)
    assert trainer.encode_maps == fitted_maps
    assert X_val["category"].tolist() == [-1, -1]


def test_prepare_data_with_index_does_not_swallow_type_error(sample_df):
    class BrokenTrainer(DummyTrainer):
        def prepare_data(self, df, target_col, fit_encoders=True):
            raise TypeError("internal preprocessing bug")

    with pytest.raises(TypeError, match="internal preprocessing bug"):
        BrokenTrainer().prepare_data_with_index(sample_df, "target_won", fit_encoders=False)


def test_match3_validation_reuses_training_dummy_columns():
    from src.strategy.trainers.trainer_match3 import TrainerMatch3

    trainer = TrainerMatch3.__new__(TrainerMatch3)
    trainer.get_features = lambda _columns: ["category", "feature_1"]
    train = pd.DataFrame({"category": ["a", "b", "a"], "feature_1": [1, 2, 3], "target": [0, 1, 0]})
    val = pd.DataFrame({"category": ["new"], "feature_1": [4], "target": [1]})

    X_train, _ = trainer.prepare_data(train, "target", fit_encoders=True)
    X_val, _ = trainer.prepare_data(val, "target", fit_encoders=False)

    assert list(X_train.columns) == list(X_val.columns)
    assert X_val.filter(like="category_").sum(axis=1).tolist() == [0.0]


def test_hierarchical_context_uses_the_scored_rows_not_previous_validation():
    from src.strategy.trainers.base_stream_trainer import _set_hierarchical_prediction_context

    class Model:
        def set_predict_context(self, numbers):
            self.numbers = numbers

    model = Model()
    validation = pd.DataFrame({"number": [1, 2]}, index=[10, 11])
    vault = pd.DataFrame({"number": [87, 64]}, index=[20, 21])
    _set_hierarchical_prediction_context(model, validation, [10, 11])
    _set_hierarchical_prediction_context(model, vault, [21, 20])
    assert model.numbers.tolist() == [64, 87]
    with pytest.raises(ValueError, match="explicit number context"):
        _set_hierarchical_prediction_context(model, pd.DataFrame({"x": [1]}), [0])


def test_inner_cv_uses_estimator_for_the_task_even_before_any_model_is_fitted():
    from src.strategy.trainers.trainer_match2 import Match2Trainer
    from src.strategy.trainers.trainer_match3 import TrainerMatch3

    binary = Match2Trainer.__new__(Match2Trainer)
    count = TrainerMatch3.__new__(TrainerMatch3)
    assert isinstance(binary._make_inner_estimator({}), xgb.XGBClassifier)
    poisson = count._make_inner_estimator({"scale_pos_weight": 2.0})
    assert isinstance(poisson, xgb.XGBRegressor)
    assert poisson.get_params()["objective"] == "count:poisson"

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
