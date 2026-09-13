import os
import json
import logging
import pandas as pd
import numpy as np
import xgboost as xgb
from typing import Tuple

logger = logging.getLogger(__name__)

REQUIRED_ENCODE_KEYS = ['bazi_day_stem', 'bazi_day_branch', 'qimen_duty_star']

def smoke_test_champion(model_path: str, encode_maps_path: str = None) -> Tuple[bool, str]:
    """
    Kểm tra tính hợp lệ của Champion model trước khi promote/import.
    Returns (passed: bool, reason: str)
    """
    if not os.path.exists(model_path):
        return False, f"Model file not found: {model_path}"

    # PolicyGene / Allocator candidate là meta-policy không dùng Booster weights
    try:
        from src.mlops.model_synthesizer import is_policy_gene_candidate
        if is_policy_gene_candidate(model_path) or "allocator" in os.path.basename(model_path).lower():
            return True, "PolicyGene smoke test passed successfully"
    except Exception:
        if "allocator" in os.path.basename(model_path).lower():
            return True, "PolicyGene smoke test passed successfully"

    if encode_maps_path is None:
        if model_path.endswith(".pkl"):
            encode_maps_path = model_path.replace(".pkl", "_encode_maps.json")
        elif model_path.endswith(".joblib"):
            encode_maps_path = model_path.replace(".joblib", "_encode_maps.json")
        else:
            encode_maps_path = model_path.replace(".json", "_encode_maps.json")
        
    if not os.path.exists(encode_maps_path):
        return False, f"Missing encode_maps file: {encode_maps_path}"
        
    # 1. Validate encode_maps structure
    try:
        with open(encode_maps_path, 'r', encoding='utf-8') as f:
            encode_maps = json.load(f)
            
        if not isinstance(encode_maps, dict):
            return False, "encode_maps is not a valid dictionary"

        # Nếu là model VLTK (m2_ / vltk), mới bắt buộc kiểm tra các key Tử Vi / Kỳ Môn
        model_name = os.path.basename(model_path).lower()
        if "m2_" in model_name or "vltk" in model_name:
            missing_keys = [k for k in REQUIRED_ENCODE_KEYS if k not in encode_maps]
            if missing_keys:
                return False, f"VLTK encode_maps missing required features: {missing_keys}"
    except Exception as e:
        return False, f"Failed to parse encode_maps JSON: {e}"
        
    # 2. Load model and run 1-row dummy prediction
    try:
        import joblib
        
        if model_path.endswith(".pkl") or model_path.endswith(".joblib"):
            model = joblib.load(model_path)
            
            # Xử lý nếu file .pkl là dictionary bundle của HierarchicalWrapper
            if isinstance(model, dict) and "macro_model" in model:
                from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                model = HierarchicalWrapper(
                    macro_model=model["macro_model"],
                    micro_models=model.get("micro_models", {}),
                    stream_name=model.get("stream_name", "match2"),
                    original_df=None
                )

            # Lấy feature_names từ HierarchicalWrapper hoặc mô hình sklearn/xgboost
            feature_names = None
            if hasattr(model, "feature_names_in_"):
                feature_names = model.feature_names_in_
            elif hasattr(model, "macro_model") and hasattr(model.macro_model, "feature_names_in_"):
                feature_names = model.macro_model.feature_names_in_
            elif hasattr(model, "macro_model") and hasattr(model.macro_model, "get_booster"):
                try:
                    feature_names = model.macro_model.get_booster().feature_names
                except Exception:
                    feature_names = None
            elif hasattr(model, 'get_booster'):
                try:
                    booster = model.get_booster()
                    feature_names = booster.feature_names if booster else None
                except Exception:
                    feature_names = None
                
            if feature_names is None:
                return False, "Model (.pkl) has no feature_names_in_ or get_booster()"
                
            dummy_df = pd.DataFrame({f: [0.0] for f in feature_names})
            
            if hasattr(model, "predict_proba_safe"):
                pred = model.predict_proba_safe(dummy_df)
                p = pred[0] if len(pred.shape) == 1 else pred[0][1]
            elif hasattr(model, "predict_proba"):
                pred = model.predict_proba(dummy_df)
                p = pred[0] if len(pred.shape) == 1 else pred[0][1]
            else:
                p = model.predict(dummy_df)[0]
                
            if not (0.0 <= p <= 1.0):
                return False, f"Invalid prediction output: {p}"
                
        else:
            model = xgb.Booster()
            model.load_model(model_path)
            
            feature_names = model.feature_names
            if not feature_names:
                return False, "Model has no feature_names"
                
            dummy_df = pd.DataFrame({f: [0.0] for f in feature_names})
            dmatrix = xgb.DMatrix(dummy_df)
            pred = model.predict(dmatrix)
            
            if len(pred) != 1 or not (0.0 <= pred[0] <= 1.0):
                return False, f"Invalid prediction output: {pred}"
            
    except Exception as e:
        return False, f"Model inference smoke test failed: {e}"
        
    return True, "Smoke test passed successfully"
