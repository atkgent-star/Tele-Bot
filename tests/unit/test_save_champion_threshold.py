import os
import json
import pytest
import numpy as np
import pandas as pd
import xgboost as xgb
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

class MockTrainer(BaseStreamTrainer):
    def __init__(self):
        super().__init__(stream_name="match2", module_name="m1")
        self.model = xgb.XGBClassifier(n_estimators=2, max_depth=2)
        X = np.array([[1, 2], [3, 4]])
        y = np.array([0, 1])
        self.model.fit(X, y)

def test_save_swarm_champion_p_abs_calculation(tmp_path, monkeypatch):
    """Test S47-2: Export p_abs_oos_p10 and p_abs_method to _threshold.json."""
    monkeypatch.chdir(tmp_path)
    trainer = MockTrainer()
    
    df_full = pd.DataFrame({
        "date": ["2025-01-01", "2025-01-02"],
        "f1": [1, 2],
        "target": [0, 1]
    })
    
    # Kịch bản 1: Có allocated trades với probabilities
    oos_log_with_bets = [
        {"date": "2025-01-01", "allocated": True, "hit": False, "proba": 0.30, "pnl": -23.0},
        {"date": "2025-01-01", "allocated": True, "hit": True, "proba": 0.60, "pnl": 50.0},
        {"date": "2025-01-02", "allocated": True, "hit": True, "proba": 0.80, "pnl": 50.0},
        {"date": "2025-01-02", "allocated": False, "hit": False, "proba": 0.10, "pnl": 0.0},
    ]
    
    gene = {"thr_pct": 85, "max_depth": 3, "lr": 0.05}
    trainer._save_swarm_champion_with_audit(
        oos_pnl=100.0,
        oos_log=oos_log_with_bets,
        gene=gene,
        df_full=df_full,
        n_folds=3,
        schema_hash="hash123",
        gene_hash="geneabc"
    )
    
    threshold_path = "models_champion/MB_m1_match2_win_100_geneabc_threshold.json"
    assert os.path.exists(threshold_path)
    
    with open(threshold_path) as f:
        data = json.load(f)
    
    assert "p_abs_oos_p10" in data
    assert "p_abs_method" in data
    assert data["p_abs_method"] == "oos_percentile_10"
    # p10 of [0.30, 0.60, 0.80]
    expected_p10 = float(np.percentile([0.30, 0.60, 0.80], 10))
    assert np.isclose(data["p_abs_oos_p10"], expected_p10, atol=1e-4)

def test_save_swarm_champion_p_abs_fallback_when_empty(tmp_path, monkeypatch):
    """Test S47-2 Vấn đề 4: Fallback an toàn p_abs = 1.0 khi không có trade nào trong OOS."""
    monkeypatch.chdir(tmp_path)
    trainer = MockTrainer()
    
    df_full = pd.DataFrame({
        "date": ["2025-01-01", "2025-01-02"],
        "f1": [1, 2],
        "target": [0, 1]
    })
    
    # Kịch bản 2: Không có trade nào được allocate
    oos_log_empty = [
        {"date": "2025-01-01", "allocated": False, "hit": False, "proba": 0.10, "pnl": 0.0},
        {"date": "2025-01-02", "allocated": False, "hit": False, "proba": 0.20, "pnl": 0.0},
    ]
    
    gene = {"thr_pct": 85, "max_depth": 3, "lr": 0.05}
    trainer._save_swarm_champion_with_audit(
        oos_pnl=0.0,
        oos_log=oos_log_empty,
        gene=gene,
        df_full=df_full,
        n_folds=3,
        schema_hash="hash123",
        gene_hash="emptygene"
    )
    
    threshold_path = "models_champion/MB_m1_match2_win_0_emptygene_threshold.json"
    assert os.path.exists(threshold_path)
    
    with open(threshold_path) as f:
        data = json.load(f)
    
    assert data["p_abs_oos_p10"] == 1.0
    assert data["p_abs_method"] == "no_oos_data_default_block"
