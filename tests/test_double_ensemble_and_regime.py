import pytest
import numpy as np
import pandas as pd
from datetime import date
from pathlib import Path
import tempfile

from src.mlops.double_ensemble_reweighter import (
    DoubleEnsembleSampleReweighter,
    predict_double_ensemble,
    save_double_ensemble_artifact,
    load_double_ensemble_artifact,
)
from src.strategy.regime_router import RegimeRouter, REGIME_FEATURE_COLUMNS
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer


class DummyTrainer(BaseStreamTrainer):
    def get_features(self, df_columns: list) -> list:
        return [c for c in df_columns if c.startswith("feat_")]


def test_double_ensemble_reweighter_computes_weights():
    reweighter = DoubleEnsembleSampleReweighter(n_models=4, bins_sr=5)
    np.random.seed(42)
    loss_trajs = np.random.uniform(0.1, 0.9, size=(50, 4))
    weights = reweighter.compute_sample_weights(loss_trajs)

    assert len(weights) == 50
    assert np.all(weights > 0)
    assert weights.mean() == pytest.approx(1.0, abs=1e-2)


def test_double_ensemble_predict_and_artifact_save_load(tmp_path):
    import xgboost as xgb
    np.random.seed(42)
    X = np.random.randn(40, 5)
    y = np.random.randint(0, 2, 40)

    m1 = xgb.XGBClassifier(n_estimators=10, max_depth=2, eval_metric="logloss", verbosity=0)
    m1.fit(X[:, [0, 1, 2]], y)

    m2 = xgb.XGBClassifier(n_estimators=10, max_depth=2, eval_metric="logloss", verbosity=0)
    m2.fit(X[:, [2, 3, 4]], y)

    sub_models = [(m1, [0, 1, 2]), (m2, [2, 3, 4])]

    # Test predict_double_ensemble (H5 FIX)
    preds = predict_double_ensemble(sub_models, X)
    assert len(preds) == 40
    assert np.all((preds >= 0.0) & (preds <= 1.0))

    # Test save and load (H5 FIX)
    art_path = save_double_ensemble_artifact(
        sub_models=sub_models,
        stream="test_stream",
        fold_id="fold0",
        feature_mask_hash="a1b2c3d4",
        output_dir=str(tmp_path),
    )
    assert Path(art_path).exists()
    assert "MB_test_stream_double_ensemble_fold0_maska1b2c3d4.pkl" in art_path or "a1b2c3d4" in art_path

    loaded_sub_models = load_double_ensemble_artifact(art_path)
    assert len(loaded_sub_models) == 2
    preds_loaded = predict_double_ensemble(loaded_sub_models, X)
    np.testing.assert_allclose(preds, preds_loaded, atol=1e-5)


def test_regime_router_blocks_vault_dates():
    router = RegimeRouter(k_experts=3)
    np.random.seed(42)
    vault_dates = pd.date_range("2026-04-10", "2026-04-25", freq="D")
    X = pd.DataFrame(np.random.randn(len(vault_dates), 4), index=vault_dates)
    y = pd.Series(np.random.randint(0, 2, len(vault_dates)), index=vault_dates)
    regime_feat = pd.DataFrame(np.random.randn(len(vault_dates), 4), index=vault_dates, columns=REGIME_FEATURE_COLUMNS)

    with pytest.raises(ValueError, match="VAULT BREACH"):
        router.fit(X, y, regime_feat, dates=vault_dates, vault_cutoff_date=date(2026, 4, 18))


def test_regime_router_semantic_cluster_labels_and_predict():
    router = RegimeRouter(k_experts=3, temperature=0.5)
    np.random.seed(42)
    active_dates = pd.date_range("2026-01-01", "2026-03-31", freq="D")
    n = len(active_dates)

    X = pd.DataFrame(np.random.randn(n, 6), index=active_dates)
    y = pd.Series(np.random.randint(0, 2, n), index=active_dates)
    regime_feat = pd.DataFrame(np.random.randn(n, 4), index=active_dates, columns=REGIME_FEATURE_COLUMNS)

    router.fit(X, y, regime_feat, dates=active_dates, vault_cutoff_date=date(2026, 4, 18))

    # Verify semantic cluster labels (M4 FIX)
    assert len(router.cluster_labels_map) > 0
    assigned_labels = set(router.cluster_labels_map.values())
    assert "HighVolatility" in assigned_labels or "TrendingUp" in assigned_labels or "Sideways" in assigned_labels

    # Verify predict_proba_weighted
    preds = router.predict_proba_weighted(X.iloc[:10], regime_feat.iloc[:10])
    assert len(preds) == 10
    assert np.all((preds >= 0.0) & (preds <= 1.0))


def test_base_stream_trainer_double_ensemble_blocks_vault_dates():
    trainer = DummyTrainer("stream_test", "module_test")
    vault_dates = pd.date_range("2026-04-15", "2026-04-20", freq="D")
    X = pd.DataFrame(np.random.randn(len(vault_dates), 4), index=vault_dates)
    y = pd.Series(np.random.randint(0, 2, len(vault_dates)), index=vault_dates)

    with pytest.raises(ValueError, match="VAULT BREACH"):
        trainer._build_xgb_with_double_ensemble(X, y, n_sub_models=3, vault_cutoff_date=date(2026, 4, 18))
