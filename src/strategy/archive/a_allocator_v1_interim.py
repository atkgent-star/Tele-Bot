"""
ARCHIVED COPY OF A_ALLOCATOR V1_INTERIM (EMERGENCY PATCH)
Archive Date: 2026-08-23
Reason: Superseded by A_Allocator 2.0 (Sprint 51 - Multi-Target Autonomous Combinatorial Engine)
Original Version: v1_interim
"""

import numpy as np
import pandas as pd
import logging
from xgboost import XGBClassifier
from sklearn.model_selection import TimeSeriesSplit
from typing import Dict, Any

logger = logging.getLogger(__name__)

A_VERSION = "v1_interim"

def get_a_version_warning() -> str:
    return f"⚠️ [A_ALLOCATOR ARCHIVE] Running in {A_VERSION} mode. Archived legacy version."

class A_AllocatorLegacy:
    """
    Module A: The Allocator (Emergency Patch A v1 - ARCHIVED)
    """
    def __init__(self, n_splits: int = 5):
        self.n_splits = n_splits
        self.allocator_models = {}
        logger.warning(get_a_version_warning())
        
    def build_oof_meta_features(self, X_base: pd.DataFrame, y_base: pd.Series, base_trainer_class, stream_name: str) -> np.ndarray:
        tscv = TimeSeriesSplit(n_splits=self.n_splits)
        oof_preds = np.zeros(len(X_base))
        
        X_np = X_base.reset_index(drop=True)
        y_np = y_base.reset_index(drop=True)
        
        for train_idx, val_idx in tscv.split(X_np):
            X_tr, y_tr = X_np.iloc[train_idx], y_np.iloc[train_idx]
            X_va, y_va = X_np.iloc[val_idx], y_np.iloc[val_idx]
            
            trainer = base_trainer_class()
            trainer.train(X_tr, y_tr, X_va, y_va)
            
            oof_preds[val_idx] = trainer.predict_proba(X_va)
            
        return oof_preds

    def train_allocator(self, stream_name: str, oof_m1: np.ndarray, oof_m2: np.ndarray, oof_m3: np.ndarray, y_true: np.ndarray):
        from src.strategy.b2_calibrator import B2_Calibrator
        b2 = B2_Calibrator()
        b2.fit()
        
        cal_m1 = b2.calibrate_array(f"m1_{stream_name}", oof_m1)
        cal_m2 = b2.calibrate_array(f"m2_{stream_name}", oof_m2)
        cal_m3 = b2.calibrate_array(f"m3_{stream_name}", oof_m3)
        
        X_meta = np.column_stack((cal_m1, cal_m2, cal_m3))
        
        allocator_model = XGBClassifier(
            n_estimators=100,
            learning_rate=0.05,
            max_depth=3,
            objective='binary:logistic',
            random_state=42,
            n_jobs=1
        )
        allocator_model.fit(X_meta, y_true)
        
        self.allocator_models[stream_name] = allocator_model
        logger.info(f"🧠 [A_ALLOCATOR {stream_name}] Đã huấn luyện XGBClassifier thành công trên {len(X_meta)} mẫu.")
        
    def allocate_capital(self, stream_name: str, p_m1: Dict[str, float], p_m2: Dict[str, float], p_m3: Dict[str, float]) -> Dict[str, float]:
        if stream_name not in self.allocator_models:
            raise ValueError(f"A_Allocator cho {stream_name} chưa được huấn luyện!")
            
        allocator_model = self.allocator_models[stream_name]
        all_nums = set(p_m1.keys()) | set(p_m2.keys()) | set(p_m3.keys())
        
        final_probas = {}
        for num in all_nums:
            v1 = float(p_m1.get(num, 0.0))
            v2 = float(p_m2.get(num, 0.0))
            v3 = float(p_m3.get(num, 0.0))
            X_infer = np.array([[v1, v2, v3]])
            base_prob = float(allocator_model.predict_proba(X_infer)[0, 1])
            final_probas[num] = base_prob + (v1 + v2 + v3) * 1e-5
            
        top_nums = sorted(final_probas.items(), key=lambda x: x[1], reverse=True)[:3]
        return {k: v for k, v in top_nums}
