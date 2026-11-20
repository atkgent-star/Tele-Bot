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
        # Fallback to macro model ONLY for XGBoost metadata/feature importance queries.
        # WARNING: Do NOT use this for saving champions! Use save_bundle() instead.
        return self.macro_model.get_booster()

    @property
    def feature_names_in_(self):
        if hasattr(self.macro_model, 'feature_names_in_'):
            return self.macro_model.feature_names_in_
        if hasattr(self.macro_model, 'get_booster'):
            booster = self.macro_model.get_booster()
            if booster and booster.feature_names:
                return np.array(booster.feature_names)
        return None

    @property
    def feature_names(self):
        if hasattr(self.macro_model, 'get_booster'):
            booster = self.macro_model.get_booster()
            if booster and booster.feature_names:
                return booster.feature_names
        return None

    def save_bundle(self, path: str):
        """Serialize toàn bộ HierarchicalWrapper (Macro + tất cả Micro) vào file pkl.
        
        Phải dùng hàm này thay vì get_booster().save_model() để tránh mất Micro models.
        original_df KHÔNG được serialize (quá lớn, sẽ inject lại lúc inference).
        """
        import joblib, os
        os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
        bundle = {
            "macro_model":  self.macro_model,
            "micro_models": self.micro_models,
            "stream_name":  self.stream_name,
        }
        joblib.dump(bundle, path, compress=3)
        logger.info(f"[HierarchicalWrapper] Bundle saved: {path} (macro + {len(self.micro_models)} micro models)")

    @classmethod
    def load_bundle(cls, path: str, original_df=None, mmap_mode=None):
        """Load HierarchicalWrapper từ file pkl được tạo bởi save_bundle().
        
        Args:
            path: Đường dẫn đến file .pkl
            original_df: DataFrame đầy đủ để inject cho predict_proba (có thể inject sau).
            mmap_mode: Chế độ memory-mapping cho joblib ('r' để tiết kiệm RAM, default None).
        """
        import joblib
        try:
            bundle = joblib.load(path, mmap_mode=mmap_mode) if mmap_mode else joblib.load(path)
        except Exception as _mmap_err:
            if mmap_mode:
                logger.warning(f"[HierarchicalWrapper] mmap_mode={mmap_mode} failed ({_mmap_err}), falling back to normal load")
                bundle = joblib.load(path)
            else:
                raise
        instance = cls(
            macro_model=bundle["macro_model"],
            micro_models=bundle["micro_models"],
            stream_name=bundle["stream_name"],
            original_df=original_df,
        )
        logger.info(f"[HierarchicalWrapper] Bundle loaded: {path} (macro + {len(instance.micro_models)} micro models, mmap_mode={mmap_mode})")
        return instance

    def set_predict_context(self, numbers: np.ndarray):
        """Inject mảng 'number' values để dùng thay cho original_df khi inference.
        
        Dùng cho Live Trading: thay vì nạp original_df (hàng trăm MB) vào RAM,
        chỉ cần truyền mảng [num_0, num_1, ..., num_N] tương ứng với từng row của X.
        
        Ví dụ (inference_bot.py):
            for num in range(100):
                if hasattr(model, 'set_predict_context'):
                    model.set_predict_context(np.array([num]))
                prob = model.predict_proba(final_row)[0][1]
        """
        self._predict_numbers = numbers

    def predict_proba(self, X):
        """
        Merge P(Macro) * P(Micro|Macro) theo 2-stage Hierarchical architecture.
        
        X là pd.DataFrame. Ưu tiên lookup 'number' theo thứ tự:
          1. self._predict_numbers (được set qua set_predict_context – Live Inference)
          2. self.original_df.loc[X.index]  (được inject khi WFO)
          3. Fallback: macro_model only (degraded mode, log WARNING)
        """
        probas = np.zeros((len(X), 2))
        
        # 1. Macro prediction (luôn chạy)
        macro_probas = self.macro_model.predict_proba(X)
        
        # 2. Resolve mảng 'number' để chọn đúng Micro Model
        numbers = None
        
        # Ưu tiên 1: context được set explicitly (Live Inference)
        if hasattr(self, '_predict_numbers') and self._predict_numbers is not None:
            if len(self._predict_numbers) == len(X):
                numbers = self._predict_numbers
            else:
                logger.warning(f"[HierarchicalWrapper] _predict_numbers length mismatch ({len(self._predict_numbers)} vs {len(X)}). Fallback macro.")

        # Ưu tiên 2: Cột 'number' trực tiếp trong X nếu có
        if numbers is None and isinstance(X, pd.DataFrame) and 'number' in X.columns:
            try:
                numbers = X['number'].astype(int).values
            except Exception:
                numbers = None

        # Ưu tiên 3: lookup từ original_df (WFO mode)
        if numbers is None and self.original_df is not None:
            try:
                if isinstance(self.original_df, pd.DataFrame) and 'number' in self.original_df.columns:
                    if set(X.index).issubset(self.original_df.index):
                        numbers = self.original_df.loc[X.index, 'number'].astype(int).values
                    elif len(self.original_df) == len(X):
                        numbers = self.original_df['number'].astype(int).values
                    elif len(self.original_df) >= len(X):
                        numbers = self.original_df['number'].iloc[:len(X)].astype(int).values
                    else:
                        # Modulo 100 fallback (dữ liệu DinhSo luôn được cấu trúc 100 số 00-99 mỗi ngày)
                        numbers = np.array([i % 100 for i in range(len(X))], dtype=int)
            except Exception as e:
                logger.debug(f"[HierarchicalWrapper] Positional lookup fallback: {e}")
                numbers = np.array([i % 100 for i in range(len(X))], dtype=int)

        # Fallback cuối cùng: Modulo 100 theo vị trí dòng
        if numbers is None:
            logger.info("[HierarchicalWrapper] Dùng positional modulo 100 cho number lookup.")
            numbers = np.array([i % 100 for i in range(len(X))], dtype=int)
        
        # 3. Tính P(Micro|Macro) vector hóa
        try:
            p_macro = macro_probas[:, 1]
            p_micro = np.full(len(X), 0.5)
            groups = np.array([self._get_macro_group(n) for n in numbers])
            
            for group, micro_model in self.micro_models.items():
                mask = (groups == group)
                if np.any(mask):
                    if isinstance(X, pd.DataFrame):
                        sub_X = X.iloc[mask]
                    else:
                        sub_X = X[mask]
                    p_micro[mask] = micro_model.predict_proba(sub_X)[:, 1]
            
            # Monotonic log-odds pooling (Trộn tuyến tính không gian logit, xóa bỏ nghịch lý nhân >= 0.55)
            w_macro = float(getattr(self, "macro_weight", 0.35))
            w_macro = min(max(w_macro, 0.0), 1.0)
            p_macro_clip = np.clip(p_macro, 1e-6, 1.0 - 1e-6)
            p_micro_clip = np.clip(p_micro, 1e-6, 1.0 - 1e-6)
            logit_macro = np.log(p_macro_clip / (1.0 - p_macro_clip))
            logit_micro = np.log(p_micro_clip / (1.0 - p_micro_clip))
            pooled_logit = w_macro * logit_macro + (1.0 - w_macro) * logit_micro
            probas[:, 1] = 1.0 / (1.0 + np.exp(-pooled_logit))
            probas[:, 0] = 1.0 - probas[:, 1]
        except Exception as e:
            logger.error(f"[HierarchicalWrapper] Micro inference error: {e}. Fallback macro.")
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
        
        # Lấy numbers an toàn để chia group
        try:
            numbers_train = self._df_cache.loc[X_train.index, 'number'].astype(int).values
        except (KeyError, Exception):
            if 'number' in X_train.columns:
                numbers_train = X_train['number'].astype(int).values
            else:
                numbers_train = np.array([i % 100 for i in range(len(X_train))], dtype=int)

        try:
            numbers_val = self._df_cache.loc[X_val.index, 'number'].astype(int).values
        except (KeyError, Exception):
            if 'number' in X_val.columns:
                numbers_val = X_val['number'].astype(int).values
            else:
                numbers_val = np.array([i % 100 for i in range(len(X_val))], dtype=int)
        
        groups_train = np.array([self._get_macro_group(n) for n in numbers_train])
        groups_val = np.array([self._get_macro_group(n) for n in numbers_val])
        
        # --- LẤY MACRO LABELS ---
        logger.info("--- Generating Macro Labels ---")
        y_train_macro = np.zeros_like(y_train, dtype=float)
        y_val_macro = np.zeros_like(y_val, dtype=float)
        
        # Hàm tính Macro label cho một DataFrame subset
        def compute_macro_labels(X_idx, y_vals, groups):
            y_macro = np.zeros_like(y_vals, dtype=float)
            try:
                dates = self._df_cache.loc[X_idx, 'date'].values
            except (KeyError, Exception):
                dates = np.repeat(np.arange(len(y_vals) // 100 + 1), 100)[:len(y_vals)]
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

