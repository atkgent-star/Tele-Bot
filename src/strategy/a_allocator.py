import numpy as np
import pandas as pd
import logging
from xgboost import XGBClassifier
from sklearn.model_selection import TimeSeriesSplit
from typing import Dict, Any

logger = logging.getLogger(__name__)

A_VERSION = "v1_interim"

def get_a_version_warning() -> str:
    return f"⚠️ [A_ALLOCATOR] Running in {A_VERSION} mode. This is the Emergency Patch A v1 without Market Defenders."

class A_Allocator:
    """
    Module A: The Allocator (Emergency Patch A v1)
    Thay thế cho M4 Meta-Evolution bị lỗi KFold Leakage.
    Sử dụng XGBClassifier và TimeSeriesSplit.
    """
    def __init__(self, n_splits: int = 5):
        self.n_splits = n_splits
        self.allocator_models = {} # Chứa meta-models tương ứng với các luồng (Match 2, Top 2...)
        logger.warning(get_a_version_warning())
        
    def build_oof_meta_features(self, X_base: pd.DataFrame, y_base: pd.Series, base_trainer_class, stream_name: str) -> np.ndarray:
        """
        Huấn luyện Base Model theo TimeSeriesSplit (KHÔNG shuffle) và trả về OOF predictions.
        Đảm bảo tuyệt đối không rò rỉ dữ liệu tương lai.
        """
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
        """
        Huấn luyện Meta-Model (XGBClassifier) từ OOF predictions của Module 1, 2 và 3.
        Tuân thủ RULE: Tuyệt đối không dùng class_weight='balanced'.
        """
        from src.strategy.b2_calibrator import B2_Calibrator
        b2 = B2_Calibrator()
        b2.fit()
        
        cal_m1 = b2.calibrate_array(f"m1_{stream_name}", oof_m1)
        cal_m2 = b2.calibrate_array(f"m2_{stream_name}", oof_m2)
        cal_m3 = b2.calibrate_array(f"m3_{stream_name}", oof_m3)
        
        # Feature Matrix cho Allocator gồm 3 cột: Xác suất từ M1, M2, M3 đã nắn chỉnh
        X_meta = np.column_stack((cal_m1, cal_m2, cal_m3))
        
        # XGBClassifier mặc định không cân bằng class, an toàn chống Statistical Illusion
        allocator_model = XGBClassifier(
            n_estimators=100,
            learning_rate=0.05,
            max_depth=3,
            objective='binary:logistic',
            random_state=42,
            n_jobs=1 # Chống CPU Thrashing
        )
        allocator_model.fit(X_meta, y_true)
        
        self.allocator_models[stream_name] = allocator_model
        logger.info(f"🧠 [A_ALLOCATOR {stream_name}] Đã huấn luyện XGBClassifier thành công trên {len(X_meta)} mẫu.")
        
    def allocate_capital(self, stream_name: str, p_m1: Dict[str, float], p_m2: Dict[str, float], p_m3: Dict[str, float]) -> Dict[str, float]:
        """
        Đưa ra phán quyết phân bổ cuối cùng bằng cách ensemble xác suất từ 3 luồng M1, M2, M3.
        (Thay thế cho predict_final_proba cũ).
        """
        if stream_name not in self.allocator_models:
            raise ValueError(f"A_Allocator cho {stream_name} chưa được huấn luyện!")
            
        allocator_model = self.allocator_models[stream_name]
        
        # Gộp tất cả các con số độc nhất từ cả 3 model
        all_nums = set(p_m1.keys()) | set(p_m2.keys()) | set(p_m3.keys())
        
        final_probas = {}
        for num in all_nums:
            v1 = float(p_m1.get(num, 0.0))
            v2 = float(p_m2.get(num, 0.0))
            v3 = float(p_m3.get(num, 0.0))
            
            # Predict the probability of WIN (class 1)
            X_infer = np.array([[v1, v2, v3]])
            
            # [BUG FIX]: XGBoost tạo ra các bước nhảy phẳng (flat predictions). 
            # Cộng thêm một epsilon rất nhỏ (v1+v2+v3) * 1e-4 để làm Tie-Breaker, 
            # đảm bảo các con số có xác suất gốc cao hơn sẽ được rank cao hơn nếu bị rớt chung vào 1 Leaf Node.
            base_prob = float(allocator_model.predict_proba(X_infer)[0, 1])
            final_probas[num] = base_prob + (v1 + v2 + v3) * 1e-5
            
        # Lọc ra top 3 số có xác suất cao nhất
        top_nums = sorted(final_probas.items(), key=lambda x: x[1], reverse=True)[:3]
        return {k: v for k, v in top_nums}

if __name__ == "__main__":
    learner = A_Allocator()
    print("✅ Đã khởi tạo thành công A_Allocator.")
