import pytest
import os
import json
from unittest.mock import MagicMock, patch
from src.strategy.reality_gap_evaluator import RealityGapEvaluator, ModelArtifactMissingError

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
    # Thêm mock model weights file thỏa mãn chốt chặn Sprint 55
    with open(staging_dir / "win_m1_match2.joblib", "wb") as bf:
        bf.write(b"mock_weights")
        
    evaluator = RealityGapEvaluator(staging_dir=str(staging_dir))
    with patch.object(evaluator, "_load_xgb_booster", return_value=MagicMock()):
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
        with open(staging_dir / f"{name}.joblib", "wb") as bf:
            bf.write(b"mock_weights")
            
    evaluator = RealityGapEvaluator(staging_dir=str(staging_dir))
    with patch.object(evaluator, "_load_xgb_booster", return_value=MagicMock()):
        results = evaluator.evaluate_all_staging_candidates()
    assert len(results) == 2


def test_reality_gap_evaluator_with_null_oos_pnl(tmp_path):
    """
    Kiểm thử phòng vệ: khi threshold file chứa oos_pnl = None (null trong JSON),
    RealityGapEvaluator phải fallback an toàn sang pnl/objective_value thay vì crash float(None).
    """
    staging_dir = tmp_path / "models_staging"
    staging_dir.mkdir()

    mock_thresh = {
        "stream": "match2",
        "region": "MB",
        "oos_pnl": None,
        "pnl": 111476.0,
        "oos_win_rate": None,
        "win_rate": 55.2,
        "oos_trades": None,
        "trades": 64,
        "p_abs": None,
    }
    cand_file = staging_dir / "win_m1_match2_threshold.json"
    with open(cand_file, "w") as f:
        json.dump(mock_thresh, f)
    with open(staging_dir / "win_m1_match2.joblib", "wb") as bf:
        bf.write(b"mock_weights")

    evaluator = RealityGapEvaluator(staging_dir=str(staging_dir))
    with patch.object(evaluator, "_load_xgb_booster", return_value=MagicMock()):
        res = evaluator.evaluate_candidate("win_m1_match2", days=90)

    assert res["model_name"] == "win_m1_match2"
    assert "lab_metrics" in res
    assert res["lab_metrics"]["pnl"] == 111476.0
    assert res["lab_metrics"]["win_rate"] == 55.2
    assert res["lab_metrics"]["trades"] == 64
    # Đảm bảo không bị crash TypeError
    assert not any("AUDIT_CRASH" in issue for issue in res.get("issues", []))


def test_reality_gap_raises_when_missing_booster(tmp_path):
    """Xác nhận chốt chặn Sprint 55: Thiếu booster weights phải ném ModelArtifactMissingError."""
    staging_dir = tmp_path / "models_staging"
    staging_dir.mkdir()
    cand_file = staging_dir / "win_ghost_model_threshold.json"
    with open(cand_file, "w") as f:
        json.dump({"oos_pnl": 100000}, f)

    evaluator = RealityGapEvaluator(staging_dir=str(staging_dir))
    with pytest.raises(ModelArtifactMissingError):
        evaluator.evaluate_candidate("win_ghost_model", days=90)

