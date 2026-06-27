import numpy as np
import pandas as pd
import logging
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import KFold
from typing import Dict, Any

logger = logging.getLogger(__name__)

class MetaEvolutionLearner:
    """
    Module 4: Kẻ Thống Trị Level 1 (Meta-Evolution).
    Sử dụng kỹ thuật Out-Of-Fold (OOF) Stacking để tổng hợp dự đoán từ 12 Base Models (Module 1 & 2).
    Logistic Regression được chọn làm Meta-Model để tránh Overfitting và dễ dàng diễn giải trọng số.
    """
    def __init__(self, n_splits: int = 5):
        self.n_splits = n_splits
        self.meta_models = {} # Chứa 6 meta-models tương ứng với 6 luồng (Match 2, Top 2...)
        
    def generate_oof_predictions(self, X_base: pd.DataFrame, y_base: pd.Series, base_trainer_class, stream_name: str) -> np.ndarray:
        """
        Huấn luyện Base Model theo K-Fold và trả về OOF predictions.
        Đảm bảo không rò rỉ dữ liệu khi huấn luyện Meta-Model.
        """
        kf = KFold(n_splits=self.n_splits, shuffle=True, random_state=42)
        oof_preds = np.zeros(len(X_base))
        
        X_np = X_base.reset_index(drop=True)
        y_np = y_base.reset_index(drop=True)
        
        for train_idx, val_idx in kf.split(X_np):
            X_tr, y_tr = X_np.iloc[train_idx], y_np.iloc[train_idx]
            X_va, y_va = X_np.iloc[val_idx], y_np.iloc[val_idx]
            
            # Khởi tạo lại Base Model cho mỗi Fold
            trainer = base_trainer_class()
            trainer.train(X_tr, y_tr, X_va, y_va)
            
            # Predict trên tập Validation (Chưa từng nhìn thấy)
            oof_preds[val_idx] = trainer.predict_proba(X_va)
            
        return oof_preds

    def train_meta_model(self, stream_name: str, oof_m1: np.ndarray, oof_m2: np.ndarray, oof_m3: np.ndarray, y_true: np.ndarray):
        """
        Huấn luyện Meta-Model (Logistic Regression) từ OOF predictions của Module 1, 2 và 3.
        """
        # Feature Matrix cho Meta-Model gồm 3 cột: Xác suất từ M1, M2, M3
        X_meta = np.column_stack((oof_m1, oof_m2, oof_m3))
        
        meta_model = LogisticRegression(class_weight='balanced', random_state=42)
        meta_model.fit(X_meta, y_true)
        
        self.meta_models[stream_name] = meta_model
        
        weights = meta_model.coef_[0]
        logger.info(f"🧠 [META-MODEL {stream_name}] Trọng số M1: {weights[0]:.3f} | M2: {weights[1]:.3f} | M3: {weights[2]:.3f} | Bias: {meta_model.intercept_[0]:.3f}")
        
    def predict_final_proba(self, stream_name: str, p_m1: Dict[str, float], p_m2: Dict[str, float], p_m3: Dict[str, float]) -> Dict[str, float]:
        """
        Đưa ra phán quyết cuối cùng (Meta-Evolution) bằng cách ensemble (cộng gộp có trọng số) 
        xác suất của từng con số từ 3 luồng M1, M2, M3.
        """
        if stream_name not in self.meta_models:
            raise ValueError(f"Meta-Model cho {stream_name} chưa được huấn luyện!")
            
        meta_model = self.meta_models[stream_name]
        
        # Gộp tất cả các con số độc nhất từ cả 3 model
        all_nums = set(p_m1.keys()) | set(p_m2.keys()) | set(p_m3.keys())
        
        final_probas = {}
        for num in all_nums:
            v1 = float(p_m1.get(num, 0.0))
            v2 = float(p_m2.get(num, 0.0))
            v3 = float(p_m3.get(num, 0.0))
            
            # Predict the probability of WIN (class 1)
            X_infer = np.array([[v1, v2, v3]])
            final_probas[num] = float(meta_model.predict_proba(X_infer)[0, 1])
            
        # Lọc ra top 3 số có xác suất cao nhất
        top_nums = sorted(final_probas.items(), key=lambda x: x[1], reverse=True)[:3]
        return {k: v for k, v in top_nums}

if __name__ == "__main__":
    learner = MetaEvolutionLearner()
    print("✅ Đã khởi tạo thành công MetaEvolutionLearner.")
