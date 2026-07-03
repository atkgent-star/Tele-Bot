import pytest
import os
import json
from src.strategy.expert_divergence_scanner import ExpertDivergenceScanner
from src.strategy.antisniper_state import DynamicAntiSniper
from src.pipeline.allocation import Module1Allocator

def test_divergence_scanner_weights(tmp_path):
    """Test đọc trọng số Softmax từ PR-AUC đúng tỷ lệ"""
    cache_dir = tmp_path / "cache"
    os.makedirs(cache_dir, exist_ok=True)
    
    holdout_file = cache_dir / "holdout_results.json"
    holdout_data = {
        "m1_match2": {"val_pr_auc": 0.2, "accuracy": 0.85},
        "m2_match2": {"val_pr_auc": 0.1, "accuracy": 0.81},
        "m3_match2": {"val_pr_auc": 0.1, "accuracy": 0.88}
    }
    with open(holdout_file, "w") as f:
        json.dump(holdout_data, f)
        
    scanner = ExpertDivergenceScanner(str(cache_dir))
    # m1 có pr_auc cao nhất, trọng số phải cao nhất
    assert scanner.weights["m1"] > scanner.weights["m2"]
    assert scanner.weights["m2"] == scanner.weights["m3"]

def test_anti_sniper_repricing(tmp_path):
    """Test Penalty Exponential Decay"""
    cache_dir = tmp_path / "cache"
    os.makedirs(cache_dir, exist_ok=True)
    
    sniper = DynamicAntiSniper(str(cache_dir), decay_factor=0.8)
    
    # Chưa thua -> multiplier 1.0
    assert sniper.get_repricing_multiplier("m1") == 1.0
    
    sniper.update_model_result("m1", "LOSE")
    assert sniper.get_repricing_multiplier("m1") == 0.8
    
    sniper.update_model_result("m1", "LOSE")
    assert sniper.get_repricing_multiplier("m1") == pytest.approx(0.64) # 0.8^2
    
    # 2 Wins reset penalty
    sniper.update_model_result("m1", "WIN")
    assert sniper.get_repricing_multiplier("m1") == pytest.approx(0.64)
    sniper.update_model_result("m1", "WIN")
    assert sniper.get_repricing_multiplier("m1") == 1.0

def test_allocator_integration(tmp_path, mocker):
    """Test kết hợp Divergence và Anti-Sniper"""
    mocker.patch('src.strategy.expert_divergence_scanner.ExpertDivergenceScanner._load_and_compute_pr_auc_weights', return_value={"m1": 0.33, "m2": 0.33, "m3": 0.33})
    mocker.patch('src.strategy.antisniper_state.DynamicAntiSniper.get_repricing_multiplier', return_value=0.5) # Bị phạt 50% vốn
    
    allocator = Module1Allocator()
    
    # Đồng thuận cao (probas bằng nhau -> divergence = 0)
    # Không bị phạt thì multiplier = 1.5, nhưng bị phạt trung bình 0.495 (vì trọng số 0.33 x 3 = 0.99) -> 1.5 * 0.495 = 0.7425
    mult = allocator.calculate_final_kelly_multiplier(0.8, 0.8, 0.8)
    assert mult == pytest.approx(0.7425)
    
    # Bất đồng cao (probas lệch xa)
    # Divergence > 0.3 sẽ giảm vốn, ví dụ còn 0.5
    # Bị phạt thêm 0.5 -> Final < 0.25
    mult2 = allocator.calculate_final_kelly_multiplier(0.1, 0.9, 0.5)
    assert mult2 < 0.5
