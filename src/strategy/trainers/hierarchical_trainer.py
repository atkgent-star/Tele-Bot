import os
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
        """Logic chia group cho hierarchical training (Match2: 00..49 vs 50..99)."""
        num = int(number_val)
        if self.stream_name == "match2":
            return 0 if (num // 10) < 5 else 1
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
        if hasattr(bundle, "predict_proba") and hasattr(bundle, "ranker_"):
            logger.info(f"[HierarchicalWrapper] Loaded standalone DailyRankerClassifierAdapter: {path}")
            return bundle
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


def _build_macro_labels(dates: np.ndarray, y_vals: np.ndarray, groups: np.ndarray, stream_name: str) -> np.ndarray:
    """Build daily Macro labels for 2-stage hierarchical training (Tạo nhãn Macro theo từng ngày)."""
    y_macro = np.zeros_like(y_vals, dtype=float)
    for d in np.unique(dates):
        d_mask = (dates == d)
        d_groups = groups[d_mask]
        d_y = y_vals[d_mask]
        unique_g = np.unique(d_groups)
        group_hits = {g: d_y[d_groups == g].sum() for g in unique_g}
        if stream_name == "match2":
            max_hits = max(group_hits.values()) if group_hits else 0
            for g in unique_g:
                if group_hits[g] >= max_hits and max_hits > 0:
                    y_macro[d_mask & (groups == g)] = 1.0
        elif stream_name == "top2":
            for g in unique_g:
                if group_hits[g] > 0:
                    y_macro[d_mask & (groups == g)] = 1.0
    return y_macro


def _coerce_numeric_matrix(X_tr: pd.DataFrame, X_v: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Coerce feature frames to float consistently for XGBoost fit/predict (Chuẩn hóa float matrix train/val)."""
    try:
        return X_tr.astype(float), X_v.astype(float)
    except Exception:
        X_tr_d = pd.get_dummies(X_tr).astype(float)
        X_v_d = pd.get_dummies(X_v).astype(float).reindex(columns=X_tr_d.columns, fill_value=0.0)
        return X_tr_d, X_v_d


class HierarchicalStreamTrainer(BaseStreamTrainer):
    """
    Huấn luyện 2 giai đoạn (Macro & Micro) cho match2; top2 dùng single-stage classifier.
    """
    def __init__(self, stream_name: str, module_name: str = "module1"):
        super().__init__(stream_name, module_name)
        # Default disabled for both match2 and top2; enable match2 only via env flag
        # (Mặc định tắt cho cả match2 và top2; chỉ bật match2 khi có cờ DINHSO_ENABLE_HIERARCHICAL_MATCH2=1)
        self.is_hierarchical = (
            stream_name == "match2"
            and os.environ.get("DINHSO_ENABLE_HIERARCHICAL_MATCH2", "0") == "1"
        )
        self._df_cache = None

    def _get_dataframe(self) -> pd.DataFrame:
        df = super()._get_dataframe()
        self._df_cache = df
        return df

    def _get_macro_group(self, num: int) -> int:
        if self.stream_name == "match2":
            return 0 if (num // 10) < 5 else 1
        return 0

    def _resolve_numbers_and_dates(
        self,
        X_feat: pd.DataFrame,
        df_source: Optional[pd.DataFrame] = None,
        idx_override: Optional[Any] = None,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Resolve exact row numbers and dates without mutating shared trainer state."""
        src_df = df_source if df_source is not None else self._df_cache
        target_idx = idx_override if idx_override is not None else X_feat.index
        numbers = None
        dates = None
        if src_df is not None:
            try:
                if "number" in src_df.columns:
                    numbers = src_df.loc[target_idx, "number"].astype(int).values
            except (KeyError, Exception):
                numbers = None
            try:
                if "date" in src_df.columns:
                    dates = src_df.loc[target_idx, "date"].astype(str).values
            except (KeyError, Exception):
                dates = None

        if numbers is None:
            if "number" in X_feat.columns:
                numbers = X_feat["number"].astype(int).values
            else:
                numbers = np.array([i % 100 for i in range(len(X_feat))], dtype=int)
        if dates is None:
            dates = np.repeat(np.arange(len(X_feat) // 100 + 1), 100)[:len(X_feat)]
        return numbers, dates

    def _fit_inner_stage_model(
        self,
        X_tr_f: pd.DataFrame,
        y_tr_arr: np.ndarray,
        X_v_f: pd.DataFrame,
        y_v_arr: np.ndarray,
        base_params: dict,
        sample_weight=None,
        dates_tr: Optional[np.ndarray] = None,
        dates_v: Optional[np.ndarray] = None,
        use_ranking: bool = False,
        objective_mode: str = "binary",
    ):
        """Fit one isolated XGBoost stage model (binary or daily Top-K ranker) for Inner CV.
        (Train cô lập 1 stage Macro/Micro cho Inner CV, hỗ trợ cả binary và Daily Top-K Ranking.)
        """
        from src.strategy.trainers.daily_ranker import (
            DailyRankerClassifierAdapter,
            is_ranking_objective,
        )

        stage_params = dict(base_params)
        stage_params.pop("objective_mode", None)
        stage_params.setdefault("n_estimators", 200)
        stage_params.setdefault("early_stopping_rounds", 20)

        fw = None
        if self.module_name in ("m1", "m2", "m3"):
            try:
                fw = self._compute_module_feature_weights(X_tr_f.columns)
            except Exception:
                fw = None

        if use_ranking and is_ranking_objective(objective_mode):
            rank_stage_params = dict(stage_params)
            rank_stage_params.pop("eval_metric", None)
            rank_stage_params.pop("objective_mode", None)
            est = DailyRankerClassifierAdapter(
                objective_mode=objective_mode,
                eval_metric="ndcg@5",
                **rank_stage_params,
            )
            est.fit(
                X_tr_f,
                y_tr_arr,
                dates=dates_tr,
                eval_set=[(X_v_f, y_v_arr)],
                eval_dates=dates_v,
                sample_weight=sample_weight,
                feature_weights=fw,
                verbose=False,
            )
            return est

        y_tr_s = pd.Series(y_tr_arr, index=X_tr_f.index)
        stage_params["scale_pos_weight"] = self.compute_scale_pos_weight(y_tr_s)
        stage_params["eval_metric"] = "aucpr" if len(np.unique(y_v_arr)) >= 2 else "logloss"
        est = self._make_inner_estimator(stage_params)
        fit_kw: Dict[str, Any] = {
            "sample_weight": sample_weight,
            "eval_set": [(X_v_f, y_v_arr)],
            "verbose": False,
        }
        if fw is not None:
            try:
                if hasattr(est, "get_params") and "feature_weights" in est.get_params():
                    est.set_params(feature_weights=fw)
                else:
                    fit_kw["feature_weights"] = fw
            except Exception:
                pass
        est.fit(X_tr_f, y_tr_arr, **fit_kw)
        return est

    def _resolve_hierarchical_relevance_labels(
        self,
        X_feat: pd.DataFrame,
        fallback_y: np.ndarray,
        df_source: Optional[pd.DataFrame] = None,
    ) -> np.ndarray:
        """Resolve non-negative multi-hit relevance labels (0, 1, 2, 3+) for match2 ranking.
        (Lấy nhãn relevance đa bậc raw_hit_count cho XGBRanker để thưởng cao hơn cho số nhiều nháy.)
        """
        src_df = df_source if df_source is not None else self._df_cache
        if src_df is not None and self.stream_name == "match2" and "match_2_hits" in src_df.columns:
            try:
                if set(X_feat.index).issubset(src_df.index):
                    raw = src_df.loc[X_feat.index, "match_2_hits"].astype(float).values
                    return np.maximum(0.0, raw)
            except Exception:
                pass
        return np.maximum(0.0, np.asarray(fallback_y, dtype=float))

    def _fit_and_predict_inner_fold(
        self,
        X_tr: pd.DataFrame,
        y_tr: pd.Series,
        X_v: pd.DataFrame,
        y_v: pd.Series,
        df_inner_tr: pd.DataFrame,
        df_inner_val: pd.DataFrame,
        val_kept_idx,
        tmp_params: dict,
        sample_weight_train=None,
        X_es: Optional[pd.DataFrame] = None,
        y_es: Optional[pd.Series] = None,
        df_inner_es: Optional[pd.DataFrame] = None,
        es_kept_idx: Optional[Any] = None,
    ) -> np.ndarray:
        """Phương án 2 (R1-ML-02 + Daily Top-K Ranking): Inner CV khớp 100% kiến trúc HierarchicalWrapper như Outer Gate & Final Retrain (Leak-free early stopping via X_es/y_es)."""
        if not self.is_hierarchical:
            return super()._fit_and_predict_inner_fold(
                X_tr, y_tr, X_v, y_v, df_inner_tr, df_inner_val, val_kept_idx,
                tmp_params, sample_weight_train=sample_weight_train,
                X_es=X_es, y_es=y_es, df_inner_es=df_inner_es, es_kept_idx=es_kept_idx,
            )

        from src.strategy.trainers.daily_ranker import is_ranking_objective

        objective_mode = str(tmp_params.get("objective_mode", "binary")).strip().lower()
        use_micro_ranking = is_ranking_objective(objective_mode)

        use_es = X_es is not None and y_es is not None and len(X_es) > 0
        X_eval_src = X_es if use_es else X_v
        y_eval_src = y_es if use_es else y_v
        df_eval_src = df_inner_es if (use_es and df_inner_es is not None) else df_inner_val
        eval_kept = es_kept_idx if (use_es and es_kept_idx is not None) else X_eval_src.index

        X_tr_f, X_v_f = _coerce_numeric_matrix(X_tr, X_v)
        if use_es:
            _, X_ev_f = _coerce_numeric_matrix(X_tr, X_eval_src)
        else:
            X_ev_f = X_v_f

        numbers_tr, dates_tr = self._resolve_numbers_and_dates(X_tr_f, df_source=df_inner_tr)
        numbers_ev, dates_ev = self._resolve_numbers_and_dates(X_ev_f, df_source=df_eval_src, idx_override=eval_kept)
        numbers_v, _ = self._resolve_numbers_and_dates(X_v_f, df_source=df_inner_val, idx_override=val_kept_idx)

        groups_tr = np.array([self._get_macro_group(n) for n in numbers_tr])
        groups_ev = np.array([self._get_macro_group(n) for n in numbers_ev])

        y_tr_vals = np.asarray(y_tr, dtype=float)
        y_ev_vals = np.asarray(y_eval_src, dtype=float)
        y_tr_rel = self._resolve_hierarchical_relevance_labels(X_tr_f, y_tr_vals, df_source=df_inner_tr) if use_micro_ranking else y_tr_vals
        y_ev_rel = self._resolve_hierarchical_relevance_labels(X_ev_f, y_ev_vals, df_source=df_eval_src) if use_micro_ranking else y_ev_vals

        y_tr_macro = _build_macro_labels(dates_tr, y_tr_vals, groups_tr, self.stream_name)
        y_ev_macro = _build_macro_labels(dates_ev, y_ev_vals, groups_ev, self.stream_name)

        macro_model = self._fit_inner_stage_model(
            X_tr_f, y_tr_macro, X_ev_f, y_ev_macro, tmp_params, sample_weight=sample_weight_train
        )

        micro_models = {}
        base_seed = int(tmp_params.get("random_state", 42))
        for g in np.unique(groups_tr):
            mask_t = (groups_tr == g)
            mask_ev = (groups_ev == g)
            y_t_g = y_tr_rel[mask_t] if use_micro_ranking else y_tr_vals[mask_t]
            y_ev_g = y_ev_rel[mask_ev] if use_micro_ranking else y_ev_vals[mask_ev]
            if int(mask_t.sum()) < 50 or int(mask_ev.sum()) == 0 or len(np.unique(y_t_g)) < 2:
                micro_models[int(g)] = macro_model
                continue
            w_t_g = sample_weight_train[mask_t] if sample_weight_train is not None else None
            micro_params = {**tmp_params, "random_state": base_seed + int(g)}
            micro_models[int(g)] = self._fit_inner_stage_model(
                X_tr_f.iloc[mask_t], y_t_g, X_ev_f.iloc[mask_ev], y_ev_g,
                micro_params, sample_weight=w_t_g,
                dates_tr=dates_tr[mask_t], dates_v=dates_ev[mask_ev],
                use_ranking=use_micro_ranking, objective_mode=objective_mode,
            )

        wrapper = HierarchicalWrapper(macro_model, micro_models, self.stream_name, original_df=df_inner_val)
        wrapper.set_predict_context(numbers_v)
        return wrapper.predict_proba(X_v_f)[:, 1]

    def train(self, X_train: pd.DataFrame, y_train: pd.Series, X_val: pd.DataFrame, y_val: pd.Series, loop_id: int = 0, sample_weight_train=None) -> Dict[str, Any]:
        """
        Ghi đè hàm train. Nếu không phải match2 (is_hierarchical=False) hoặc mất cache thì dùng Direct Ranking.
        Nếu đúng, train Macro + Micro models (binary hoặc Daily Top-K Ranking) và trả cả Macro lẫn Micro PR-AUC.
        """
        if not self.is_hierarchical or self._df_cache is None:
            logger.info(f"⏭️ Stream {self.stream_name} dùng Direct Single-Stage Ranking (is_hierarchical={self.is_hierarchical}).")
            return super().train(X_train, y_train, X_val, y_val, loop_id, sample_weight_train=sample_weight_train)

        from src.strategy.trainers.daily_ranker import (
            DailyRankerClassifierAdapter,
            is_ranking_objective,
        )

        hp_all = self.get_hyperparams() if hasattr(self, "get_hyperparams") else {}
        objective_mode = str(hp_all.get("objective_mode", "binary")).strip().lower()
        use_micro_ranking = is_ranking_objective(objective_mode)

        logger.info(f"🚀 Bắt đầu train HIERARCHICAL nhánh [{self.module_name}_{self.stream_name}] (objective_mode={objective_mode})...")

        numbers_train, dates_train = self._resolve_numbers_and_dates(X_train, df_source=self._df_cache)
        numbers_val, dates_val = self._resolve_numbers_and_dates(X_val, df_source=self._df_cache)

        groups_train = np.array([self._get_macro_group(n) for n in numbers_train])
        groups_val = np.array([self._get_macro_group(n) for n in numbers_val])

        # --- LẤY MACRO LABELS ---
        logger.info("--- Generating Macro Labels ---")
        y_train_macro_s = pd.Series(
            _build_macro_labels(dates_train, y_train.values, groups_train, self.stream_name),
            index=X_train.index,
        )
        y_val_macro_s = pd.Series(
            _build_macro_labels(dates_val, y_val.values, groups_val, self.stream_name),
            index=X_val.index,
        )

        # --- STAGE 1: Train Macro Model (always binary 00..49 vs 50..99) ---
        logger.info("--- Training Stage 1 (Macro/Global) ---")
        macro_results = super().train(X_train, y_train_macro_s, X_val, y_val_macro_s, loop_id, sample_weight_train=sample_weight_train)
        macro_model = self.model

        # --- STAGE 2: Train Micro Models (Binary or Daily Top-K XGBRanker) ---
        unique_groups = np.unique(groups_train)
        micro_models = {}
        X_train_f, X_val_f = _coerce_numeric_matrix(X_train, X_val)
        y_val_micro_preds = macro_model.predict_proba(X_val_f)[:, 1].copy()

        y_train_rel_all = self._resolve_hierarchical_relevance_labels(X_train_f, y_train.values, df_source=self._df_cache) if use_micro_ranking else y_train.values
        y_val_rel_all = self._resolve_hierarchical_relevance_labels(X_val_f, y_val.values, df_source=self._df_cache) if use_micro_ranking else y_val.values

        for g in unique_groups:
            logger.info(f"--- Training Stage 2 (Micro) for Group {g} (mode={objective_mode}) ---")
            mask_t = (groups_train == g)
            mask_v = (groups_val == g)

            if mask_t.sum() < 50 or mask_v.sum() == 0 or len(np.unique(y_train.values[mask_t])) < 2:
                logger.warning(f"Group {g} quá nhỏ hoặc đơn lớp ({mask_t.sum()} samples), dùng macro model.")
                micro_models[g] = macro_model
                continue

            X_t_g, y_t_g = X_train[mask_t], y_train[mask_t]
            X_v_g, y_v_g = X_val[mask_v], y_val[mask_v]
            w_t_g = sample_weight_train[mask_t] if sample_weight_train is not None else None

            if use_micro_ranking:
                import os
                env_threads = os.environ.get("DINHSO_MAX_THREADS")
                safe_n_jobs = int(env_threads) if (env_threads and env_threads.isdigit()) else max(1, min(4, (os.cpu_count() or 4) // 3))
                rank_params = {
                    "n_estimators": 300,
                    "early_stopping_rounds": 20,
                    "random_state": 42 + int(loop_id) + int(g),
                    "n_jobs": safe_n_jobs,
                    "nthread": safe_n_jobs,
                }
                rank_params.update(hp_all)
                rank_params.pop("objective_mode", None)
                rank_params.pop("eval_metric", None)
                fw = self._compute_module_feature_weights(X_train_f.columns) if self.module_name in ("m1", "m2", "m3") else None
                ranker = DailyRankerClassifierAdapter(
                    objective_mode=objective_mode,
                    eval_metric="ndcg@5",
                    **rank_params,
                )
                ranker.fit(
                    X_train_f.iloc[mask_t],
                    y_train_rel_all[mask_t],
                    dates=dates_train[mask_t],
                    eval_set=[(X_val_f.iloc[mask_v], y_val_rel_all[mask_v])],
                    eval_dates=dates_val[mask_v],
                    sample_weight=w_t_g,
                    feature_weights=fw,
                    verbose=False,
                )
                micro_models[g] = ranker
                y_val_micro_preds[mask_v] = ranker.predict_proba(X_val_f.iloc[mask_v])[:, 1]
            else:
                super().train(X_t_g, y_t_g, X_v_g, y_v_g, loop_id + g, sample_weight_train=w_t_g)
                micro_models[g] = self.model
                X_vg_f, _ = _coerce_numeric_matrix(X_v_g, X_v_g)
                y_val_micro_preds[mask_v] = micro_models[g].predict_proba(X_vg_f)[:, 1]

        wrapper = HierarchicalWrapper(macro_model, micro_models, self.stream_name, self._df_cache)
        wrapper.set_predict_context(numbers_val)
        self.model = wrapper

        from sklearn.metrics import average_precision_score
        y_val_arr = np.asarray(y_val, dtype=int)
        if len(np.unique(y_val_arr)) >= 2:
            val_micro_pr_auc = float(average_precision_score(y_val_arr, y_val_micro_preds))
            val_hier_pr_auc = float(average_precision_score(y_val_arr, wrapper.predict_proba(X_val_f)[:, 1]))
        else:
            val_micro_pr_auc = 0.0
            val_hier_pr_auc = 0.0

        return {
            **macro_results,
            "val_macro_pr_auc": float(macro_results.get("val_pr_auc", macro_results.get("val_auc", 0.0))),
            "val_micro_pr_auc": val_micro_pr_auc,
            "val_hierarchical_pr_auc": val_hier_pr_auc,
            "objective_mode": objective_mode,
        }

