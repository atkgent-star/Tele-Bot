import os
import json
import pytest
import numpy as np
import pandas as pd
from unittest.mock import MagicMock, patch

from src.pipeline.model_inference import resolve_p_abs, run_m1_m2_inference

def test_resolve_p_abs_env_override(monkeypatch):
    """Test 1: Env override có ưu tiên cao nhất."""
    monkeypatch.setenv("CIO_P_ABS_M1_MATCH2", "0.45")
    p_abs, source = resolve_p_abs("m1_match2")
    assert p_abs == 0.45
    assert source == "env_override"

def test_resolve_p_abs_cio_advisor(tmp_path, monkeypatch):
    """Test 2: CIO Advisor cache được ưu tiên thứ hai."""
    monkeypatch.chdir(tmp_path)
    os.makedirs("cache", exist_ok=True)
    with open("cache/cio_confidence_thresholds.json", "w") as f:
        json.dump({"m1_match2": {"p_abs": 0.38, "method": "oos_scan"}}, f)
    
    # Đảm bảo không có env override
    monkeypatch.delenv("CIO_P_ABS_M1_MATCH2", raising=False)
    p_abs, source = resolve_p_abs("m1_match2")
    assert p_abs == 0.38
    assert source == "cio_advisor"

def test_resolve_p_abs_threshold_json_fallback(tmp_path, monkeypatch):
    """Test 3: Threshold JSON p10 fallback khi CIO Advisor chưa chạy."""
    monkeypatch.chdir(tmp_path)
    os.makedirs("models_champion", exist_ok=True)
    with open("models_champion/MB_m1_match2_win_500_hash1_threshold.json", "w") as f:
        json.dump({"p_abs_oos_p10": 0.29, "p_abs_method": "oos_percentile_10"}, f)
    
    monkeypatch.delenv("CIO_P_ABS_M1_MATCH2", raising=False)
    p_abs, source = resolve_p_abs("m1_match2")
    assert p_abs == 0.29
    assert source == "threshold_json_p10_fallback"

def test_resolve_p_abs_no_source_found(tmp_path, monkeypatch):
    """Test 4: Fallback 0.0 khi không có nguồn nào."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CIO_P_ABS_M1_MATCH2", raising=False)
    p_abs, source = resolve_p_abs("m1_match2")
    assert p_abs == 0.0
    assert source == "no_source_found"

def test_run_m1_m2_inference_confidence_gate_pass(tmp_path, monkeypatch):
    """Test 5: Khi P_max < P_abs -> Agent PASS (trả về dict rỗng)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CIO_P_ABS_M1_MATCH2", "0.75") # Ngưỡng cao hơn max pred
    
    mock_model = MagicMock()
    # Mock predict_proba trả về [0.1, 0.4] (max = 0.4 < 0.75)
    mock_model.predict_proba.return_value = np.array([[0.9, 0.1], [0.6, 0.4]])
    mock_model.feature_names_in_ = ["f1"]
    
    loaded_models = {"m1_match2": mock_model}
    day_data_X = pd.DataFrame({"f1": [1.0, 2.0]})
    day_data_numbers = ["01", "02"]
    
    proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers)
    assert proba_dict["m1_match2"] == {}

def test_run_m1_m2_inference_confidence_gate_active(tmp_path, monkeypatch):
    """Giữ phân phối đầy đủ khi ít nhất một dự đoán vượt P_abs."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CIO_P_ABS_M1_MATCH2", "0.35") # 0.4 đạt, 0.1 rớt
    
    mock_model = MagicMock()
    mock_model.predict_proba.return_value = np.array([[0.9, 0.1], [0.6, 0.4]])
    mock_model.feature_names_in_ = ["f1"]
    
    loaded_models = {"m1_match2": mock_model}
    day_data_X = pd.DataFrame({"f1": [1.0, 2.0]})
    day_data_numbers = ["01", "02"]
    
    proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers)
    assert "02" in proba_dict["m1_match2"]
    # Confidence gate là gate toàn stream; downstream cần đủ phân phối để
    # tự chọn percentile, nên không được loại từng số tại inference.
    assert proba_dict["m1_match2"]["01"] == 0.1
    assert proba_dict["m1_match2"]["02"] == 0.4
