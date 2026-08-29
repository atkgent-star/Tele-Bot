import pytest
import os
import json
from src.strategy.reality_gap_evaluator import RealityGapEvaluator

def test_reality_gap_evaluator_basic(tmp_path):
    # Setup mock staging directory
    staging_dir = tmp_path / "models_staging"
    staging_dir.mkdir()
    
    # Create a mock threshold file
    mock_thresh = {
        "oos_pnl": 250000,
        "oos_win_rate": 58.5,
        "oos_trades": 80,
        "p_abs": 0.45
    }
    cand_file = staging_dir / "win_m1_match2_threshold.json"
    with open(cand_file, "w") as f:
        json.dump(mock_thresh, f)
        
    evaluator = RealityGapEvaluator(staging_dir=str(staging_dir))
    res = evaluator.evaluate_candidate("win_m1_match2", days=90)
    
    assert res["model_name"] == "win_m1_match2"
    assert "lab_metrics" in res
    assert res["lab_metrics"]["win_rate"] == 58.5
    assert "reality_gap" in res
    assert "delta_win_rate_pct" in res["reality_gap"]
    assert res["status"] in ["PASS", "WARN", "FAIL"]
    
def test_reality_gap_evaluate_all(tmp_path):
    staging_dir = tmp_path / "models_staging"
    staging_dir.mkdir()
    
    for name in ["win_m1_match2", "win_m2_combo2"]:
        cand_file = staging_dir / f"{name}_threshold.json"
        with open(cand_file, "w") as f:
            json.dump({"oos_pnl": 150000, "oos_win_rate": 52.0, "oos_trades": 60}, f)
            
    evaluator = RealityGapEvaluator(staging_dir=str(staging_dir))
    results = evaluator.evaluate_all_staging_candidates()
    assert len(results) == 2
