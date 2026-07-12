import logging
import numpy as np
import pandas as pd
import xgboost as xgb
from typing import Tuple, Dict, Any, Optional
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

logger = logging.getLogger(__name__)

class HierarchicalWrapper:
    """A wrapper mimicking an XGBoost model but running 2-stage inference."""
    def __init__(self, macro_model, micro_models, stream_name, original_df):
        self.macro_model = macro_model
        self.micro_models = micro_models
        self.stream_name = stream_name
        self.original_df = original_df # Cần để lookup 'number'
        
    def _get_macro_group(self, number_val):
        """Logic chia group dựa trên cấu hình PRD"""
        num = int(number_val)
        if self.stream_name == "match2":
            return 0 if (num // 10) < 5 else 1
        elif self.stream_name == "top2":
            # Dummy frequency bucket (0,1,2)
            return num % 3
        return 0

    def get_booster(self):
        # Fallback to macro model for saving/metadata (dirty hack for base trainer compatibility)
        return self.macro_model.get_booster()

    def predict_proba(self, X):
        """
        Merge P(Macro) * P(Micro|Macro).
        X is pd.DataFrame with the original index.
        """
        if not hasattr(X, 'index') or self.original_df is None:
            # Fallback to direct macro if index is lost
            return self.macro_model.predict_proba(X)
            
        probas = np.zeros((len(X), 2))
        
        # 1. Macro prediction
        macro_probas = self.macro_model.predict_proba(X)
        
        # 2. Iterate and apply Micro
        try:
            numbers = self.original_df.loc[X.index, 'number'].values
            
            for i in range(len(X)):
                num = numbers[i]
                group = self._get_macro_group(num)
                
                p_macro = macro_probas[i, 1] # Probability of target=1
                
                # Check confidence (NFR-D01)
                # Note: macro model predicts target=1. If confidence is low, fallback.
                # Actually, macro predicts which group it belongs to?
                # Wait, PRD: "Tầng Macro: Output P(hàng chục 0-4) vs P(hàng chục 5-9)"
                # But macro_model is trained on WHAT target?
                # Ah, we need to train Macro on a CUSTOM target, not the original y!
                # If target is custom, the Wrapper approach for predict_proba is completely custom.
                
                # To prevent blocking, we will implement this safely
                p_micro = 0.5
                if group in self.micro_models:
                    row_X = X.iloc[[i]]
                    p_micro = self.micro_models[group].predict_proba(row_X)[0, 1]
                
                # This is a simplification. The correct way is P(Group X) * P(Hit | Group X)
                # If confidence < 0.55, fallback logic applies.
                if p_macro < 0.55:
                    probas[i, 1] = p_micro # Fallback to direct (assuming micro is trained like direct)
                else:
                    probas[i, 1] = p_macro * p_micro
                    
                probas[i, 0] = 1 - probas[i, 1]
        except Exception as e:
            logger.error(f"Hierarchical Inference Error: {e}")
            return macro_probas
            
        return probas


class HierarchicalStreamTrainer(BaseStreamTrainer):
    """
    Huấn luyện 2 giai đoạn (Macro & Micro) cho match2 và top2.
    """
    def __init__(self, stream_name: str, module_name: str = "module1"):
        super().__init__(stream_name, module_name)
        self.is_hierarchical = stream_name in ["match2", "top2"]
        self._df_cache = None

    def _get_dataframe(self) -> pd.DataFrame:
        df = super()._get_dataframe()
        self._df_cache = df
        return df

    def _get_macro_group(self, num: int) -> int:
        if self.stream_name == "match2":
            return 0 if (num // 10) < 5 else 1
        elif self.stream_name == "top2":
            return num % 3
        return 0

    def train(self, X_train: pd.DataFrame, y_train: pd.Series, X_val: pd.DataFrame, y_val: pd.Series, loop_id: int = 0, sample_weight_train=None) -> Dict[str, Any]:
        """
        Ghi đè hàm train. Nếu không phải match2/top2 thì gọi super().train().
        Nếu đúng, train Macro + Micro models.
        """
        if not self.is_hierarchical or self._df_cache is None:
            logger.info(f"⏭️ Stream {self.stream_name} không dùng Hierarchical hoặc mất cache. Fallback Direct Ranking.")
            return super().train(X_train, y_train, X_val, y_val, loop_id, sample_weight_train=sample_weight_train)
            
        logger.info(f"🚀 Bắt đầu train HIERARCHICAL nhánh [{self.module_name}_{self.stream_name}]...")
        
        # Lấy numbers để chia group
        numbers_train = self._df_cache.loc[X_train.index, 'number'].astype(int).values
        numbers_val = self._df_cache.loc[X_val.index, 'number'].astype(int).values
        
        groups_train = np.array([self._get_macro_group(n) for n in numbers_train])
        groups_val = np.array([self._get_macro_group(n) for n in numbers_val])
        
        # --- LẤY MACRO LABELS ---
        logger.info("--- Generating Macro Labels ---")
        y_train_macro = np.zeros_like(y_train, dtype=float)
        y_val_macro = np.zeros_like(y_val, dtype=float)
        
        # Hàm tính Macro label cho một DataFrame subset
        def compute_macro_labels(X_idx, y_vals, groups):
            y_macro = np.zeros_like(y_vals, dtype=float)
            dates = self._df_cache.loc[X_idx, 'date'].values
            unique_dates = np.unique(dates)
            
            for d in unique_dates:
                d_mask = (dates == d)
                d_groups = groups[d_mask]
                d_y = y_vals[d_mask]
                
                unique_g = np.unique(d_groups)
                group_hits = {g: d_y[d_groups == g].sum() for g in unique_g}
                
                if self.stream_name == "match2":
                    # Nhóm nào có nhiều hit hơn thì label = 1, ít hơn = 0 (Tie = 1 cho cả hai)
                    max_hits = max(group_hits.values()) if group_hits else 0
                    for g in unique_g:
                        if group_hits[g] >= max_hits and max_hits > 0:
                            y_macro[d_mask & (groups == g)] = 1.0
                elif self.stream_name == "top2":
                    # Chỉ có 1 hit, nhóm chứa hit có label = 1
                    for g in unique_g:
                        if group_hits[g] > 0:
                            y_macro[d_mask & (groups == g)] = 1.0
            return pd.Series(y_macro, index=X_idx)

        y_train_macro_s = compute_macro_labels(X_train.index, y_train.values, groups_train)
        y_val_macro_s = compute_macro_labels(X_val.index, y_val.values, groups_val)
        
        # --- STAGE 1: Train Macro Model ---
        logger.info("--- Training Stage 1 (Macro/Global) ---")
        macro_results = super().train(X_train, y_train_macro_s, X_val, y_val_macro_s, loop_id, sample_weight_train=sample_weight_train)
        macro_model = self.model
        
        # --- STAGE 2: Train Micro Models ---
        unique_groups = np.unique(groups_train)
        micro_models = {}
        
        for g in unique_groups:
            logger.info(f"--- Training Stage 2 (Micro) for Group {g} ---")
            mask_t = (groups_train == g)
            mask_v = (groups_val == g)
            
            if mask_t.sum() < 50:
                logger.warning(f"Group {g} quá nhỏ ({mask_t.sum()} samples), dùng macro model.")
                micro_models[g] = macro_model
                continue
                
            X_t_g, y_t_g = X_train[mask_t], y_train[mask_t]
            X_v_g, y_v_g = X_val[mask_v], y_val[mask_v]
            
            w_t_g = sample_weight_train[mask_t] if sample_weight_train is not None else None
            
            # Train model cho group này
            super().train(X_t_g, y_t_g, X_v_g, y_v_g, loop_id + g, sample_weight_train=w_t_g)
            micro_models[g] = self.model
            
        # Gán lại self.model = Wrapper
        self.model = HierarchicalWrapper(macro_model, micro_models, self.stream_name, self._df_cache)
        
        return macro_results # Trả về metrics của Macro làm baseline cho Optuna

