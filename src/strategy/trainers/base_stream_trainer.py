import logging
from abc import ABC, abstractmethod
from typing import Tuple, List, Dict, Any, Optional
import os
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.metrics import average_precision_score, log_loss
from src.strategy.random_split_validator import PurgedTimeSeriesSplit
from src.mlops.model_registry import ModelRegistry

import json
import math
import optuna
from optuna.samplers import TPESampler

class CemeteryAwareSampler(TPESampler):
    """
    SPRINT 42 STEP 3: Cemetery-Aware Sampler (Bản Hoàn Chỉnh)
    - Tự động nạp cache 1 lần duy nhất lúc khởi tạo.
    - Lọc chính xác theo stream_name.
    - Dùng Min-Max Normalized Euclidean Distance.
    - Thử resample liên tục (max 50 lần) để ép TPE đổi hướng.
    """
    GENE_SEARCH_SPACE = {
        "max_depth":        (2, 8),
        "lr":               (0.01, 0.15),
        "sub":              (0.6, 1.0),
        "col":              (0.6, 1.0),
        "lambda":           (0.5, 5.0),
        "kelly_fraction":   (0.01, 0.30),
        "max_dd_limit":     (0.15, 0.60),
        "daily_penalty":    (1_000, 50_000),
        "dd_penalty_mult":  (0.5, 5.0),
    }

    def __init__(self, stream_name, cemetery_file="cache/evolution_cemetery.jsonl", distance_threshold=0.25, **kwargs):  # GAP-4 FIX: 0.10→0.25 tránh block toàn bộ gene space khi Cemetery đầy
        super().__init__(**kwargs)
        self.stream_name = stream_name
        self.cemetery_file = cemetery_file
        self.distance_threshold = distance_threshold
        self.dead_genes = self._load_cemetery()

    def _load_cemetery(self) -> list:
        genes = []
        if os.path.exists(self.cemetery_file):
            with open(self.cemetery_file, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        data = json.loads(line.strip())
                        if data.get("stream") == self.stream_name and "params" in data:
                            genes.append(data["params"])
                    except Exception:
                        pass
        return genes

    def _is_safe(self, params: dict, search_space: dict) -> bool:
        if not self.dead_genes:
            return True
            
        for dead in self.dead_genes:
            dist = 0.0
            valid_keys = 0
            for k, v in params.items():
                if k in dead and k in search_space:
                    dist_obj = search_space[k]
                    # _space được truyền vào là dict
                    if isinstance(dist_obj, dict) and 'low' in dist_obj and 'high' in dist_obj:
                        low, high = dist_obj['low'], dist_obj['high']
                        if dist_obj.get('log', False):
                            # Tránh lỗi log(0) bằng cách clip về một số nhỏ
                            low = max(low, 1e-9)
                            v = max(v, 1e-9)
                            dead_v = max(dead[k], 1e-9)
                            norm_v = (math.log(v) - math.log(low)) / (math.log(high) - math.log(low) + 1e-9)
                            norm_d = (math.log(dead_v) - math.log(low)) / (math.log(high) - math.log(low) + 1e-9)
                        else:
                            norm_v = (v - low) / (high - low + 1e-9)
                            norm_d = (dead[k] - low) / (high - low + 1e-9)
                            
                        diff = norm_v - norm_d
                        dist += diff ** 2
                        valid_keys += 1
            if valid_keys > 0:
                dist = math.sqrt(dist / valid_keys)
                if dist < self.distance_threshold:
                    return False # Không an toàn!
        return True

    def sample_relative(self, study, trial, search_space):
        # Cố ép TPE lấy mẫu tránh xa nghĩa trang
        for _ in range(50):
            params = super().sample_relative(study, trial, search_space)
            if not params:
                return params
            if self._is_safe(params, search_space):
                return params
        return {}

# Thêm basicConfig để đảm bảo log INFO được hiển thị ra màn hình khi chạy bằng lệnh python
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

class BaseStreamTrainer(ABC):
    """
    Template Trainer dùng chung cho tất cả 6 nhánh của Module 1 & 2.
    Đảm bảo việc huấn luyện thống nhất, sử dụng scale_pos_weight chuẩn, và tương tác với Model Registry.
    """
    
    def __init__(self, stream_name: str, module_name: str = "module1"):
        self.stream_name = stream_name
        self.module_name = module_name
        self.model = None
        self.registry = ModelRegistry()
        
    def get_features(self, df_columns: list) -> list:
        """Định nghĩa danh sách các features (cột) được phép sử dụng để train nhánh này theo từng Module"""
        # Loại bỏ các cột target và metadata (Bao gồm cả 3-digit)
        meta_cols = [
            'date', 'number', 'is_inference', 
            'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 
            'match_3_hits', 'is_top_3', 'combo_2_hits', 'combo_3_hits',
            'm8_consensus_hits', 'number_3d', 'center', 'last2', 
            'is_top3', 'match3_hits'
        ]
        
        # M1 là tập hợp tất cả tính năng cơ bản (Thống kê, Vạn Lý, Astro, Macro)
        m1_features = [c for c in df_columns if c not in meta_cols and not c.startswith('m2_') and not c.startswith('m3_')]
        
        valid_cols = []
        if self.module_name == "m1":
            # M1 dùng thuần Thống kê + Vạn Lý cơ bản + Macro + Astro
            valid_cols = m1_features
        elif self.module_name == "m2":
            # M2 dùng toàn bộ features cơ bản + tín hiệu Cá nhân hóa
            valid_cols = m1_features + [c for c in df_columns if c.startswith("m2_")]
        elif self.module_name == "m3":
            # M3 dùng toàn bộ features cơ bản + tín hiệu Autoregressive
            valid_cols = m1_features + [c for c in df_columns if c.startswith("m3_")]
            
        return valid_cols
        
    def get_hyperparams(self) -> dict:
        """Định nghĩa hyperparameters theo từng Module - Đã được tuning để chống Overfitting (Học vẹt)"""
        # Áp dụng Kỷ luật sắt: Cây nấm lùn (max_depth thấp), phạt nặng (reg_lambda/alpha cao)
        base_tuning = {
            "max_depth": 3,               # Giảm độ sâu để tránh học vẹt. Trả lại 72 features nên cho phép depth 3
            "learning_rate": 0.05,        # Đẩy learning rate chậm lại
            "colsample_bytree": 0.7,      # Chỉ lấy 70% tính năng ngẫu nhiên mỗi cây để tránh thiên vị
            "subsample": 0.8,             # Bootstrap lấy mẫu để tạo tính ngẫu nhiên tốt hơn
            "reg_lambda": 2.0,            # L2 Regularization (Phạt nặng các trọng số lớn)
            "reg_alpha": 0.5              # L1 Regularization (Ép các tính năng rác về 0)
        }
        
        # Có thể tùy biến riêng cho M2/M3 nếu cần, nhưng hiện tại dùng chung chuẩn chống Overfitting
        return base_tuning

    def _get_dataframe(self) -> pd.DataFrame:
        """Hook để subclass override data source."""
        from src.strategy.feature_engineer import FeatureEngineer
        fe = FeatureEngineer()
        return fe.build_dataset(region_code="MB", use_cache=True)

    def get_threshold_scan_range(self) -> Tuple[int, int]:
        """Hook để subclass override range percentile cho threshold scan."""
        return (70, 99)

    def get_min_pnl_to_promote(self) -> float:
        """Hook để override điều kiện promote (Top3 cho phép PnL âm)."""
        return -999999999.0
        
    def prepare_data(self, df: pd.DataFrame, target_col: str):
        """Tách X và y"""
        features = self.get_features(df.columns.tolist())
        missing_cols = [col for col in features if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Thiếu các cột Feature sau trong tập dữ liệu: {missing_cols}")
            
        X = df[features].copy()
        
        # Incremental Label Encoding thay cho get_dummies (Tiết kiệm RAM 10x-30x)
        if not hasattr(self, 'encode_maps') or self.encode_maps is None:
            self.encode_maps = {}
            
        for col in X.select_dtypes(include=['object', 'category']).columns:
            X[col] = X[col].astype(str)
            if col not in self.encode_maps:
                self.encode_maps[col] = {}
            
            mapping = self.encode_maps[col]
            for val in X[col].unique():
                if val not in mapping:
                    mapping[val] = len(mapping)
                    
            X[col] = X[col].map(mapping).fillna(-1).astype(int)
            
        X = X.astype(float)
                
        y = df[target_col].astype(int)
        y = np.clip(y, 0, 1) # Binarize cho bài toán classification
        return X, y

    def prepare_data_with_index(self, df: pd.DataFrame, target_col: str) -> Tuple[pd.DataFrame, pd.Series, pd.Index]:
        """
        Wrapper bắt buộc quanh prepare_data() để giữ nguyên index gốc.
        """
        X, y = self.prepare_data(df, target_col)
        if not set(X.index).issubset(set(df.index)):
            raise ValueError(
                "prepare_data() đã làm mất liên kết index với DataFrame gốc "
                "(có thể do reset_index(drop=True) bên trong). "
                "Sửa prepare_data() để KHÔNG reset_index, chỉ dropna()."
            )
        return X, y, X.index

    def compute_scale_pos_weight(self, y_train: pd.Series) -> float:
        """Tự động tính toán scale_pos_weight để cân bằng dữ liệu Imbalanced"""
        pos = y_train.sum()
        neg = len(y_train) - pos
        if pos == 0:
            return 1.0 # Tránh lỗi chia cho 0
        return float(neg / pos)

    def train(self, X_train: pd.DataFrame, y_train: pd.Series, X_val: pd.DataFrame, y_val: pd.Series, loop_id: int = 0, sample_weight_train=None) -> Dict[str, Any]:
        """
        Khởi tạo và huấn luyện mô hình XGBoost.
        loop_id được dùng để seed khác nhau mỗi vòng (Diversity).
        """
        logger.info(f"🚀 Bắt đầu train nhánh [{self.module_name}_{self.stream_name}]...")
        
        # Tự động mã hóa các cột object/string sang dạng số (One-Hot Encoding)
        try:
            X_train = X_train.astype(float)
            X_val = X_val.astype(float)
        except Exception:
            X_train = pd.get_dummies(X_train).astype(float)
            X_val = pd.get_dummies(X_val).astype(float)
            X_val = X_val.reindex(columns=X_train.columns, fill_value=0)
        
        spw = self.compute_scale_pos_weight(y_train)
        logger.info(f"⚖️ Scale Pos Weight = {spw:.2f} (Pos: {y_train.sum()}, Neg: {len(y_train) - y_train.sum()})")
        
        import os
        # Phân bổ CPU: Đọc biến môi trường từ dinhso_engine (ưu tiên 1)
        env_threads = os.environ.get("DINHSO_MAX_THREADS")
        if env_threads and env_threads.isdigit():
            safe_n_jobs = int(env_threads)
        else:
            cpu_cores = os.cpu_count() or 4
            safe_n_jobs = max(1, min(4, cpu_cores // 3))

        base_params = {
            'n_estimators': 300,           # Tăng lên 300 vì đã có Early Stopping 20 rounds
            'scale_pos_weight': spw,
            'eval_metric': 'aucpr',        # Chuyển sang PR-AUC theo khuyến nghị của DS Review Board
            'random_state': 42 + loop_id,  # Diversity: mỗi Chuyên Gia một seed khác nhau
            'n_jobs': safe_n_jobs,
            'nthread': safe_n_jobs
        }
        base_params.update(self.get_hyperparams())
        
        existing_model = getattr(self, "model", None)
        
        base_params['early_stopping_rounds'] = 20
        self.model = xgb.XGBClassifier(**base_params)
        
        fit_params = {
            'eval_set': [(X_val, y_val)],
            'verbose': False
        }
        
        if sample_weight_train is not None:
            fit_params['sample_weight'] = sample_weight_train
            logger.info("⚖️ Đã kích hoạt GAN Sample Weighting cho tập huấn luyện.")
        
        if existing_model is not None and hasattr(existing_model, "get_booster"):
            try:
                fit_params['xgb_model'] = existing_model.get_booster()
                logger.info("🧠 Warm Start: Tiếp tục học từ Memory trước đó (Checkpoint)!")
            except Exception as e:
                logger.warning(f"Không thể warm start: {e}")

        # XGBoost >= 1.6: use early_stopping_rounds in fit() and eval_set
        try:
            self.model.fit(
                X_train, y_train,
                **fit_params
            )
        except ValueError as e:
            if "feature_names mismatch" in str(e) and 'xgb_model' in fit_params:
                logger.warning(f"⚠️ Feature mismatch với Checkpoint cũ. Sẽ bỏ qua Warm Start và train lại từ đầu. Lỗi: {e}")
                del fit_params['xgb_model']
                self.model.fit(
                    X_train, y_train,
                    **fit_params
                )
            else:
                raise e
        
        # Đánh giá nội bộ trên tập Validation (Sử dụng PR-AUC thay cho ROC-AUC)
        train_preds = self.model.predict_proba(X_train)[:, 1]
        train_pr_auc = average_precision_score(y_train, train_preds)
        
        val_preds = self.model.predict_proba(X_val)[:, 1]
        val_pr_auc = average_precision_score(y_val, val_preds)
        loss = log_loss(y_val, val_preds)
        
        metrics = {
            "val_auc": val_pr_auc, # Giữ key cũ để không break tương thích ngược với registry
            "val_pr_auc": val_pr_auc,
            "val_log_loss": loss,
            "best_iteration": getattr(self.model, 'best_iteration', 500)
        }
        
        logger.info(f"✅ Đã train xong [{self.stream_name}]. Train PR-AUC = {train_pr_auc:.4f} | Validation PR-AUC = {val_pr_auc:.4f}")
        return metrics

    def promote_if_qualified(self, val_auc: float) -> bool:
        """Gửi model sang Registry để đánh giá Promote"""
        if self.model is None:
            raise ValueError("Mô hình chưa được train! Gọi .train() trước.")
            
        return self.registry.save_and_promote(
            model=self.model,
            module=self.module_name,
            stream=self.stream_name,
            auc_score=val_auc
        )
        
    def load_latest(self) -> bool:
        """Tải mô hình Production mới nhất kèm kiểm tra version drift (DL-5)"""
        import os, json
        import xgboost
        import sklearn
        
        ubj_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.ubj"
        meta_path = ubj_path.replace(".ubj", "_ubj_meta.json")
        
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r") as f:
                    meta = json.load(f)
                if meta.get("xgb_version") != xgboost.__version__ or meta.get("sklearn_version") != sklearn.__version__:
                    logger.warning(f"⚠️ Version drift detected! (XGB: {meta.get('xgb_version')} != {xgboost.__version__}). Ignored warm start.")
                    return False
            except Exception as e:
                logger.warning(f"Lỗi đọc {meta_path}: {e}")
                return False
                
        loaded_model = self.registry.load_latest_model(self.module_name, self.stream_name)
        if loaded_model is not None:
            self.model = loaded_model
            logger.info(f"♻️ Đã nạp model Production cho nhánh [{self.stream_name}].")
            return True
        return False
        
    def predict_proba(self, X):
        """Trả về xác suất [0.0 -> 1.0]"""
        import pandas as pd
        import numpy as np
        import glob
        import json
        
        if self.model is None:
            raise ValueError("Mô hình chưa được khởi tạo!")
            
        features = self.get_features(X.columns.tolist())
        X_infer = X[features].copy()
        
        # Thử load encode_maps nếu chưa có (trong trường hợp Inference load model từ disk)
        if not hasattr(self, 'encode_maps'):
            prefix = f"MB_{self.module_name}_{self.stream_name}"
            maps_files = glob.glob(f"models_champion/{prefix}_win_*_encode_maps.json")
            if maps_files:
                try:
                    with open(maps_files[0], "r", encoding="utf-8") as f:
                        self.encode_maps = json.load(f)
                except Exception:
                    pass
                    
        # Apply Label Encoding nếu có maps (mô hình chuẩn mới), ngược lại dùng get_dummies (Legacy fallback)
        if getattr(self, 'encode_maps', None):
            for col, mapping in self.encode_maps.items():
                if col in X_infer.columns:
                    X_infer[col] = X_infer[col].astype(str).map(mapping).fillna(-1).astype(int)
            X_infer = X_infer.astype(float)
        else:
            try:
                X_infer = X_infer.astype(float)
            except Exception:
                X_infer = pd.get_dummies(X_infer).astype(float)
            
        # Đảm bảo khớp với model's feature_names
        if self.model and hasattr(self.model, "feature_names_in_"):
            expected_cols = self.model.feature_names_in_
            X_infer = X_infer.reindex(columns=expected_cols, fill_value=0)
            
        return self.model.predict_proba(X_infer)[:, 1]

    def predict_proba_safe(self, X):
        """Unified predict interface cho cả Classifier và Regressor"""
        import xgboost as xgb
        import numpy as np
        if hasattr(self.model, 'predict_proba'):
            probas = self.model.predict_proba(X)
            if len(probas.shape) == 2:
                return probas[:, 1]
            return probas
        else:
            raw = self.model.predict(X)
            mn, mx = raw.min(), raw.max()
            if mx > mn:
                return (raw - mn) / (mx - mn)
            return raw

    def _get_schema_hash(self, df) -> str:
        import hashlib
        cols = sorted(list(df.columns))
        return hashlib.md5(",".join(cols).encode()).hexdigest()

    def _inner_cv(
        self, df_train, target_col: str, params: dict,
        cost: float, win_payout: float, n_inner: int = 3
    ) -> list:
        """Inner Cross-Validation cho Optuna objective."""
        from sklearn.model_selection import TimeSeriesSplit
        import xgboost as xgb
        import numpy as np

        tss    = TimeSeriesSplit(n_splits=n_inner)
        X, y   = self.prepare_data(df_train, target_col)
        pnls   = []

        for tr_idx, val_idx in tss.split(X):
            X_tr, y_tr   = X.iloc[tr_idx], y.iloc[tr_idx]
            X_v,  y_v    = X.iloc[val_idx], y.iloc[val_idx]

            import os
            env_threads = os.environ.get("DINHSO_MAX_THREADS")
            if env_threads and env_threads.isdigit():
                safe_n_jobs = int(env_threads)
            else:
                cpu_cores = os.cpu_count() or 4
                safe_n_jobs = max(1, min(4, cpu_cores // 3))

            tmp_params = {"verbosity": 0, "random_state": 42, "n_jobs": safe_n_jobs}
            if hasattr(self, 'get_hyperparams'):
                tmp_params.update(self.get_hyperparams())
            tmp_params.update({
                "max_depth":        params.get("max_depth", 3),
                "learning_rate":    params.get("lr", 0.05),
                "subsample":        params.get("sub", 0.8),
                "colsample_bytree": params.get("col", 0.8),
                "reg_lambda":       params.get("lambda", 1.0),
            })
            
            # Tính scale_pos_weight động (Gap 3 fix)
            spw = self.compute_scale_pos_weight(y_tr)
            tmp_params["scale_pos_weight"] = spw

            if hasattr(self, 'model') and isinstance(self.model, xgb.XGBClassifier):
                tmp = xgb.XGBClassifier(**tmp_params)
            else:
                tmp = xgb.XGBRegressor(**tmp_params)

            # Tính GAN sample weights
            weights_tr = None
            if "gan_score" in df_train.columns:
                weights_tr = 0.5 + df_train.loc[X_tr.index, "gan_score"].values

            # Thêm early_stopping_rounds (Gap 3 fix)
            tmp.fit(X_tr, y_tr, sample_weight=weights_tr, eval_set=[(X_v, y_v)], verbose=False)

            preds     = tmp.predict_proba(X_v)[:, 1] if hasattr(tmp, 'predict_proba') else tmp.predict(X_v)
            thr_pct   = params.get("thr_pct", params.get("threshold_pct", 50))  # FIX: fallback 85→50 (trung tính, không thiên vị)
            threshold = float(np.percentile(preds, thr_pct))

            dates_v = df_train.iloc[val_idx]['date'].values
            
            from src.config.gene_schema import INITIAL_BANKROLL
            kelly_fraction = params.get("kelly_fraction", 0.0)
            max_dd_limit = params.get("max_dd_limit", 1.0)
            max_l_streak_limit = params.get("max_l_streak_limit", 1000)
            daily_penalty = params.get("daily_penalty", 10000.0)
            dd_penalty_mult = params.get("dd_penalty_mult", 0.0)
            
            bankroll = INITIAL_BANKROLL
            peak_bankroll = bankroll
            
            daily_results = {}
            for i, pred in enumerate(preds):
                d = dates_v[i]
                if d not in daily_results:
                    daily_results[d] = {"bets": 0, "hits": 0}
                if pred > threshold:
                    daily_results[d]["bets"] += 1
                    if int(y_v.iloc[i]) > 0:
                        daily_results[d]["hits"] += 1
            
            survival_days = 0
            total_days = len(daily_results)
            current_dd = 0
            current_streak = 0
            fold_pnl = 0
            
            if kelly_fraction > 0:
                for d in sorted(daily_results.keys()):
                    day_bets = daily_results[d]["bets"]
                    day_hits = daily_results[d]["hits"]
                    
                    if day_bets > 0:
                        bet_amount_per_num = (bankroll * kelly_fraction) / day_bets
                        day_cost = bet_amount_per_num * day_bets
                        day_revenue = bet_amount_per_num * day_hits * (win_payout / cost)
                        bankroll += (day_revenue - day_cost)
                        
                        if day_hits == 0:
                            current_streak += 1  # GAP-1 FIX: +1 mỗi ngày thua, không cộng theo số tín hiệu
                        else:
                            current_streak = 0
                            
                    peak_bankroll = max(peak_bankroll, bankroll)
                    current_dd = (peak_bankroll - bankroll) / peak_bankroll if peak_bankroll > 0 else 0
                    
                    if current_dd > max_dd_limit or current_streak > max_l_streak_limit:
                        penalty = -1_000_000 - (total_days - survival_days) * daily_penalty
                        fold_pnl = penalty
                        
                        # SPRINT42 STEP 3: Ghi danh vào Nghĩa trang Tiến hóa (Cemetery) với Deduplication (P1)
                        try:
                            import os, json, hashlib
                            from datetime import datetime
                            os.makedirs("cache", exist_ok=True)
                            cem_path = "cache/evolution_cemetery.jsonl"
                            
                            # Hash params to avoid duplicate deaths
                            param_str = json.dumps(params, sort_keys=True)
                            p_hash = hashlib.md5(param_str.encode()).hexdigest()
                            
                            # Caching known hashes in memory to prevent slow disk reads
                            if not hasattr(self, '_known_dead_hashes'):
                                self._known_dead_hashes = set()
                                
                            if p_hash not in self._known_dead_hashes:
                                self._known_dead_hashes.add(p_hash)
                                cause = "bankrupt_dd" if current_dd > max_dd_limit else "bankrupt_streak"
                                with open(cem_path, "a", encoding="utf-8") as _cf:
                                    _cf.write(json.dumps({
                                        "stream": self.module_name + "_" + self.stream_name,
                                        "date": datetime.now().isoformat(),
                                        "death_day": survival_days,
                                        "max_dd_hit": round(current_dd, 4),
                                        "max_streak_hit": current_streak,
                                        "params": params,
                                        "hash": p_hash,
                                        "cause": cause
                                    }) + "\n")
                        except Exception:
                            pass
                            
                        break
                        
                    survival_days += 1
                else:
                    fold_pnl = (bankroll - INITIAL_BANKROLL) - (current_dd * dd_penalty_mult * INITIAL_BANKROLL)
            else:
                for d in daily_results.values():
                    fold_pnl += d["hits"] * (win_payout - cost) - (d["bets"] - d["hits"]) * cost
            pnls.append(fold_pnl)

        return pnls

    def _save_champion_with_audit(self, oos_pnl: float, oos_log: list, gene: dict, df_full, n_folds: int, schema_hash: str):
        import json, glob, os, pickle
        import pandas as pd
        import xgboost as xgb
        import sklearn

        os.makedirs("models_champion", exist_ok=True)
        os.makedirs("cache/models", exist_ok=True)

        prefix = f"MB_{self.module_name}_{self.stream_name}"
        base   = f"models_champion/{prefix}_win_{int(oos_pnl)}"

        # Xóa các champion cũ .json
        for f in glob.glob(f"models_champion/{prefix}_win_*.json"):
            if not f.endswith("_threshold.json") and "_encode_maps" not in f:
                os.remove(f)
                logger.info(f"🗑️ Removed old champion JSON: {f}")
                
        # P0 FIX: OOS Audit Retention Policy (Chỉ giữ 1 bản gần nhất)
        audit_files = sorted(glob.glob(f"models_champion/{prefix}_win_*_oos_audit.jsonl"), key=os.path.getmtime)
        while len(audit_files) > 0: # Sẽ ghi bản mới sau, nên xóa hết bản cũ
            old_audit = audit_files.pop(0)
            try:
                os.remove(old_audit)
                logger.info(f"🗑️ Removed old audit: {old_audit}")
            except Exception:
                pass

        # 1. Model weights
        self.model.get_booster().save_model(f"{base}.json")
        
        # 1.5. Encode maps metadata (Blocker cho Inference)
        if getattr(self, 'encode_maps', None):
            with open(f"{base}_encode_maps.json", "w", encoding="utf-8") as f:
                json.dump(self.encode_maps, f, ensure_ascii=False, indent=2)

        # 2. Gene + threshold metadata + DL-7 Lineage
        with open(f"{base}_threshold.json", "w") as f:
            json.dump({
                "threshold_pct":   gene.get("thr_pct", gene.get("threshold_pct", 85)),
                "best_gene":       gene,
                "oos_pnl":         int(oos_pnl),
                "n_trades":        len([t for t in oos_log if t.get("allocated")]),
                "win_rate":        round(
                    len([t for t in oos_log if t.get("hit") and t.get("allocated")]) /
                    max(len([t for t in oos_log if t.get("allocated")]), 1) * 100, 2
                ) if len([t for t in oos_log if t.get("allocated")]) > 0 else 0,
                "wfo_certified":   True,
                "lineage": {
                    "data_hash":          schema_hash,
                    "n_training_rows":    len(df_full),
                    "train_date_range":   f"{df_full['date'].min()} → {df_full['date'].max()}",
                    "n_folds":            n_folds,
                    "feature_version":    "v2.5_wfo",
                    "xgb_version":        xgb.__version__,
                    "trained_at":         str(pd.Timestamp.now()),
                    "champion_path":      f"{base}.json",
                }
            }, f, indent=2)

        # DS-1 & SPRINT42-1 Patch: Kelly Sizing & End-of-Day Bankroll Update
        from src.config.gene_schema import INITIAL_BANKROLL
        running_bankroll = INITIAL_BANKROLL
        peak_bankroll = INITIAL_BANKROLL
        
        kelly_fraction = gene.get("kelly_fraction", 0.0)
        
        # Tự động suy luận cost_per_bet từ log (thường là 23k)
        cost_per_bet = 23.0
        for t in oos_log:
            if t.get("allocated") and not t.get("hit"):
                cost_per_bet = float(abs(t.get("pnl", 23.0)))
                break
                
        oos_log_sorted = sorted(oos_log, key=lambda x: x.get("date", ""))
        
        from collections import defaultdict
        daily_trades = defaultdict(list)
        for trade in oos_log_sorted:
            daily_trades[trade["date"]].append(trade)
            
        for d in sorted(daily_trades.keys()):
            trades_today = daily_trades[d]
            allocated_today = [t for t in trades_today if t.get("allocated")]
            
            bankroll_start_of_day = running_bankroll
            
            if len(allocated_today) > 0 and kelly_fraction > 0:
                daily_budget = bankroll_start_of_day * kelly_fraction
                bet_per_num = daily_budget / len(allocated_today)
                multiplier = bet_per_num / cost_per_bet
            else:
                multiplier = 1.0 # Fixed bet
                
            daily_pnl = 0
            for trade in trades_today:
                if trade.get("allocated"):
                    trade["pnl"] = int(trade.get("pnl", 0) * multiplier)
                    daily_pnl += trade["pnl"]
                else:
                    trade["pnl"] = 0
                trade["bankroll_before"] = bankroll_start_of_day
                
            # Chốt sổ cuối ngày
            running_bankroll += daily_pnl
            if running_bankroll > peak_bankroll:
                peak_bankroll = running_bankroll
                
            daily_dd = round((peak_bankroll - running_bankroll) / peak_bankroll, 4) if peak_bankroll > 0 else 0
            for trade in trades_today:
                trade["bankroll_after"] = running_bankroll
                trade["drawdown_pct"] = daily_dd

        # Cập nhật tổng PnL sau khi đã áp dụng Kelly
        scaled_total_pnl = sum(t.get("pnl", 0) for t in oos_log_sorted)
        
        # 3. DL-2: OOS Audit log kèm Header
        allocated_trades = [t for t in oos_log_sorted if t.get("allocated")]
        with open(f"{base}_oos_audit.jsonl", "w", encoding="utf-8") as f:
            header = {
                "_type":              "AUDIT_HEADER",
                "schema_version":     "v2.5_wfo",
                "n_rows_expected":    len(allocated_trades),
                "n_bets_expected":    len(allocated_trades),
                "total_pnl_expected": int(scaled_total_pnl),
                "stream":             self.stream_name,
                "created_at":         str(pd.Timestamp.now()),
            }
            f.write(json.dumps(header, ensure_ascii=False) + "\n")
            for trade in allocated_trades:
                f.write(json.dumps(trade, ensure_ascii=False) + "\n")

        # 4 & 5. DL-5: Warm Start checkpoint (.ubj) kèm Meta (HF-1 fix)
        ubj_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.ubj"
        
        if isinstance(self.model, xgb.Booster):
            self.model.save_model(ubj_path)
        else:
            self.model.get_booster().save_model(ubj_path)
            
        meta_path = ubj_path.replace(".ubj", "_ubj_meta.json")
        with open(meta_path, "w") as mf:
            json.dump({
                "xgb_version":    xgb.__version__,
                "sklearn_version":sklearn.__version__,
                "stream":         self.stream_name,
                "module":         self.module_name,
                "created_at":     str(pd.Timestamp.now()),
            }, mf, indent=2)

        logger.info(f"🏆 Champion saved: {base}.json | OOS PnL={int(oos_pnl):,} | WFO Certified")

        # HOT-SWAP SIGNAL: Ghi marker để engine biết có champion mới → trigger inference ngay
        # Engine sẽ đọc file này trong master_dispatcher_job và kích hoạt post_train_inference_job
        try:
            import json as _json
            marker_path = "cache/models/.new_champion_ready"
            marker_data = {
                "stream": f"{self.module_name}_{self.stream_name}",
                "champion_path": f"{base}.json",
                "oos_pnl": int(oos_pnl),
                "promoted_at": str(pd.Timestamp.now()),
            }
            with open(marker_path, "w", encoding="utf-8") as _mf:
                _json.dump(marker_data, _mf)
            logger.info(f"[HOT-SWAP] Signal written: {marker_path} → engine will trigger inference.")
        except Exception as _me:
            logger.warning(f"[HOT-SWAP] Khong the ghi marker: {_me}")


    def get_target_col(self):
        target_map = {
            "match2": "match_2_hits",
            "match3": "match_3_hits",
            "top2":   "is_top_2",
            "top3":   "is_top_3",
            "combo2": "combo_2_hits",
            "combo3": "combo_3_hits"
        }
        return target_map.get(self.stream_name, "match_2_hits")

    def run_infinite_loop(self, loops: int = 1, time_budget_seconds: float = 0):
        """
        Walk-Forward Optimization: Expanding Window + Nested Optuna.
        Kết quả: Champion model được chứng nhận bằng OOS audit log.
        
        SPRINT 42.5: Đưa max_l_streak_limit thành Learned Parameter
        """
        import time, os, gc, glob
        
        streak_upper = 50
        try:
            with open("cache/baseline_audit_sprint42.json", "r", encoding="utf-8") as f:
                baseline_data = json.load(f)
                stream_key = f"{self.module_name}_{self.stream_name}"
                metrics = baseline_data.get("streams", {}).get(stream_key, {})
                baseline_max = metrics.get("max_lose_streak", 30)
                streak_upper = max(20, int(baseline_max * 1.5))
        except Exception:
            pass
            
        import time as _time
        _wall_start = _time.time()

        from src.strategy.wfo_splitter import WFOSplitter
        import optuna, os
        import numpy as np
        from src.strategy.evolutionary_gym import get_payout_config
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        # --- Time-Aware Budget Planning ---
        # Ước tính dựa trên kinh nghiệm thực đo:
        #   - Mỗi fold Optuna (50 trials): ~15-20 phút
        #   - Bước train full + save champion: ~3 phút
        _OVERHEAD_FINAL_SECS = 300      # 5 phút cho Retrain 100% data + Save
        _SECS_PER_FOLD_EST   = 14 * 60  # ~14 phút/fold (ước lượng thận trọng)
        _MIN_OPTUNA_TRIALS   = 15       # Optuna tối thiểu để học được
        _MAX_OPTUNA_TRIALS   = 50       # Optuna tối đa (hiệu suất giảm dần)

        if time_budget_seconds > 0:
            usable = time_budget_seconds - _OVERHEAD_FINAL_SECS
            _n_folds = max(3, min(5, int(usable // _SECS_PER_FOLD_EST)))
            _optuna_timeout_per_fold = max(
                _MIN_OPTUNA_TRIALS * 15,  # Ít nhất 15s * 15 trials = 225s
                (usable / _n_folds) * 0.80  # 80% slot dành cho Optuna, 20% train
            )
            logger.info(
                f"[TIME-AWARE] Budget={time_budget_seconds/60:.0f}m | "
                f"n_folds={_n_folds} | optuna_timeout/fold={_optuna_timeout_per_fold/60:.1f}m"
            )
        else:
            _n_folds = 5
            _optuna_timeout_per_fold = None  # Không giới hạn → dùng n_trials=50

        os.makedirs("models", exist_ok=True)
        os.makedirs("models_champion", exist_ok=True)
        os.makedirs("cache/models", exist_ok=True)

        target_col = self.get_target_col()

        try:
            mapped_stream_name = self.stream_name
            if mapped_stream_name == "cb2":
                mapped_stream_name = "combo2"
            elif mapped_stream_name == "cb3":
                mapped_stream_name = "combo3"
                
            payout_cfg = get_payout_config("MB", "offline")
            cost = float(payout_cfg.get(f"{mapped_stream_name}_cost", 23.0))
            win_payout   = float(payout_cfg.get(f"{mapped_stream_name}_payout", 80.0))
        except Exception:
            cost, win_payout = 23.0, 80.0

        df_full  = self._get_dataframe()
        
        if df_full is None or len(df_full) == 0:
            raise RuntimeError(
                f"_get_dataframe() trả về DataFrame rỗng cho stream '{self.stream_name}'."
            )

        min_expected_days = 730 + 16 + 365
        actual_days = (
            pd.to_datetime(df_full['date']).max() - pd.to_datetime(df_full['date']).min()
        ).days
        if actual_days < min_expected_days:
            raise RuntimeError(
                f"df_full chỉ có {actual_days} ngày dữ liệu, cần tối thiểu "
                f"{min_expected_days} ngày để tạo dù chỉ 1 fold WFO hợp lệ."
            )

        logger.info(
            f"[WFO] Loaded {len(df_full)} rows, "
            f"{actual_days} days range for stream '{self.stream_name}'"
        )

        try:
            import hashlib
            schema_hash = hashlib.md5(pd.util.hash_pandas_object(df_full.columns).values).hexdigest()
        except:
            schema_hash = "unknown"

        splitter = WFOSplitter(n_folds=_n_folds, val_window_days=365, gap_days=16, min_train_days=730)
        folds    = list(splitter.split(df_full))
        
        if not folds:
            raise RuntimeError(
                f"WFOSplitter trả về 0 fold cho stream '{self.stream_name}'. "
                f"Kiểm tra: đủ dữ liệu chưa (xem log [WFO] Loaded ở trên), "
                f"hoặc min_train_days/gap_days/val_window_days có phù hợp với data range không."
            )
            
        splitter.validate_no_leakage(folds, df_full)
        logger.info(f"[WFO] {len(folds)} fold hợp lệ được tạo cho stream '{self.stream_name}'")

        oos_log   = []
        best_gene = None

        db_path = f"sqlite:///models/optuna_wfo_{self.stream_name}.db"

        for fold in folds:
            logger.info(
                f"\n[WFO] Fold {fold.fold_id}/{len(folds)}: "
                f"Train {fold.train_start}→{fold.train_end} ({fold.n_train} rows) | "
                f"Val {fold.val_start}→{fold.val_end} ({fold.n_val} rows)"
            )

            df_train = df_full.iloc[fold.train_idx].copy()
            df_val   = df_full.iloc[fold.val_idx].copy()

            n_inner_val = max(30, len(df_train) // 10)
            df_inner_train = df_train.iloc[:-n_inner_val]
            df_inner_val   = df_train.iloc[-n_inner_val:]

            # Hàm mục tiêu cho Nested Optuna
            # SPRINT 43: thr_pct hoàn toàn do Optuna tự quyết định (0-99)
            # 0% = threshold=min(preds) → bet tất cả, 99% = threshold=max → bet 1 số duy nhất
            # Không hardcode giới hạn — AI tự học từ PnL và Cemetery để tìm giá trị tối ưu.
            def optuna_objective(trial):
                params = {
                    "max_depth":        trial.suggest_int("max_depth", 2, 6),
                    "learning_rate":    trial.suggest_float("lr", 0.01, 0.15, log=True),
                    "subsample":        trial.suggest_float("sub", 0.6, 1.0),
                    "colsample_bytree": trial.suggest_float("col", 0.6, 1.0),
                    "reg_lambda":       trial.suggest_float("lambda", 0.5, 5.0),
                    "threshold_pct":    trial.suggest_int("thr_pct", 0, 99),  # Không hardcode — AI tự quyết
                    # SPRINT 42: Tham số tiến hóa rủi ro (Kelly & Drawdown Limit)
                    "kelly_fraction":   trial.suggest_float("kelly_fraction",  0.01, 0.30, log=True),
                    "max_dd_limit":     trial.suggest_float("max_dd_limit",    0.15, 0.60),
                    "max_l_streak_limit": trial.suggest_int("max_l_streak_limit", 5, streak_upper),
                    "daily_penalty":    trial.suggest_float("daily_penalty",   1_000, 50_000, log=True),
                    "dd_penalty_mult":  trial.suggest_float("dd_penalty_mult", 0.5,  5.0),
                }
                
                # SPRINT42 STEP 3: Lớp cổng gác (Gatekeeper) Pruning chặn đứng sample_independent
                if isinstance(study.sampler, CemeteryAwareSampler) and study.sampler.dead_genes:
                    # Dùng dict thay vì Optuna distributions để tương thích mọi version
                    _space = {
                        "max_depth": {"low": 2, "high": 6, "log": False},
                        "lr": {"low": 0.01, "high": 0.15, "log": True},
                        "sub": {"low": 0.6, "high": 1.0, "log": False},
                        "col": {"low": 0.6, "high": 1.0, "log": False},
                        "lambda": {"low": 0.5, "high": 5.0, "log": False},
                        "thr_pct": {"low": 0, "high": 99, "log": False},
                        "kelly_fraction": {"low": 0.01, "high": 0.30, "log": True},
                        "max_dd_limit": {"low": 0.15, "high": 0.60, "log": False},
                        "max_l_streak_limit": {"low": 5, "high": streak_upper, "log": False},
                        "daily_penalty": {"low": 1000, "high": 50000, "log": True},
                        "dd_penalty_mult": {"low": 0.5, "high": 5.0, "log": False},
                    }
                    if not study.sampler._is_safe(params, _space):
                        raise optuna.TrialPruned("Gene bị loại vì quá gần Nghĩa trang (Sudden Death Zone)!")

                inner_pnls = self._inner_cv(
                    df_inner_train, target_col, params,
                    cost=cost, win_payout=win_payout, n_inner=3
                )
                return float(np.mean(inner_pnls))

            study = optuna.create_study(
                direction="maximize",
                study_name=f"wfo_{self.stream_name}_fold{fold.fold_id}",
                storage=db_path,
                load_if_exists=True,
                sampler=CemeteryAwareSampler(stream_name=self.module_name + "_" + self.stream_name, seed=42)
            )
            existing_trials = len(study.trials)
            
            # SPRINT 42 PATCH: Không bị chặn bởi _MAX_OPTUNA_TRIALS cứng nếu đang chạy theo Time Budget (Round-Robin)
            if _optuna_timeout_per_fold is not None:
                trials_to_run = 1000  # Dùng số rất lớn, tiến trình sẽ tự dừng khi hết giờ (_optuna_timeout_per_fold)
            else:
                trials_to_run = max(20, _MAX_OPTUNA_TRIALS - existing_trials) # Luôn ép chạy thêm ít nhất 20 vòng

            if trials_to_run > 0:
                logger.info(f"  [Resume] Fold {fold.fold_id}: Chạy thêm tối đa {trials_to_run} trials (Đã có {existing_trials})...")
                if _optuna_timeout_per_fold is not None:
                    study.optimize(
                        optuna_objective,
                        timeout=_optuna_timeout_per_fold,
                        n_trials=trials_to_run,
                        n_jobs=1,
                        show_progress_bar=False
                    )
                else:
                    study.optimize(optuna_objective, n_trials=trials_to_run, n_jobs=1, show_progress_bar=False)
            else:
                logger.info(f"  [Resume] Fold {fold.fold_id}: Đã đủ {existing_trials} trials. Bỏ qua.")

            best_gene = study.best_params
            _best_value = study.best_value
            logger.info(f"  Best gene: {best_gene} | Inner PnL: {_best_value:.0f}")

            # === MEMORY CLEANUP sau mỗi Optuna fold ===
            del study
            import gc
            gc.collect()

            # Ghi đè tham số để train cho Val OOS
            original_get_hyperparams = self.get_hyperparams
            
            def overridden_get_hyperparams_fold():
                hp = original_get_hyperparams()
                hp.update({
                    "max_depth": best_gene.get("max_depth"),
                    "learning_rate": best_gene.get("lr"),
                    "subsample": best_gene.get("sub"),
                    "colsample_bytree": best_gene.get("col"),
                    "reg_lambda": best_gene.get("lambda"),
                })
                return hp
                
            self.get_hyperparams = overridden_get_hyperparams_fold
            try:
                X_tr, y_tr = self.prepare_data(df_train, target_col)
                X_inner_val, y_inner_val = self.prepare_data(df_inner_val, target_col)
                
                weights_tr = None
                if "gan_score" in df_train.columns:
                    weights_tr = 0.5 + df_train.loc[X_tr.index, "gan_score"].values
                    
                self.train(X_tr, y_tr, X_inner_val, y_inner_val, loop_id=fold.fold_id, sample_weight_train=weights_tr)
            finally:
                self.get_hyperparams = original_get_hyperparams

            # OOS Evaluate (Tạo Audit Log)
            X_val, y_val_raw, val_kept_idx = self.prepare_data_with_index(df_val, target_col)
            # Khởi tạo model inference safe
            self.predict_proba_safe = getattr(self, "predict_proba_safe", lambda x: self.predict_proba(x))
            val_preds   = self.predict_proba_safe(X_val)
            
            _thr_pct = best_gene.get("thr_pct", best_gene.get("threshold_pct", 50))  # FIX: fallback 93→50 (trung tính, không thiên vị)
            threshold   = float(np.percentile(val_preds, _thr_pct))

            n_dropped = len(df_val) - len(val_kept_idx)
            if n_dropped > 0:
                logger.warning(
                    f"[WFO Fold {fold.fold_id}] prepare_data() đã loại {n_dropped}/{len(df_val)} "
                    f"dòng khỏi val set (NaN hoặc thiếu target). Các dòng này KHÔNG được grade."
                )

            for pos, orig_idx in enumerate(val_kept_idx):
                df_row    = df_val.loc[orig_idx]
                pred      = float(val_preds[pos])
                allocated = pred > threshold
                hit       = int(y_val_raw.loc[orig_idx]) > 0
                pnl       = (win_payout - cost) if (allocated and hit) else (-cost if allocated else 0)
                oos_log.append({
                    "date":         str(df_row.get("date", "")),
                    "number":       int(df_row.get("number", df_row.get("number_3d", 0))),
                    "fold_id":      fold.fold_id,
                    "proba":        round(pred, 6),
                    "threshold":    round(threshold, 6),
                    "allocated":    allocated,
                    "hit":          hit,
                    "pnl":          int(pnl),
                    "train_period": f"{fold.train_start}→{fold.train_end}",
                    "gene_used":    best_gene,
                })

            # === WFO FOLD CLEANUP: Giải phóng RAM trước khi bước sang fold tiếp theo ===
            try:
                del df_train, df_val, X_tr, y_tr, X_inner_val, y_inner_val
                del X_val, y_val_raw, val_preds
            except NameError:
                pass  # Bỏ qua nếu biến chưa được tạo (fold bị skip do exception)
            import gc
            gc.collect()
            logger.info(f"[WFO] Fold {fold.fold_id} cleanup done. RAM freed.")

        if best_gene is None or not oos_log:
            raise RuntimeError(
                f"Training loop hoàn thành nhưng không có best_gene hoặc oos_log. "
                f"Điều này KHÔNG nên xảy ra nếu folds không rỗng — kiểm tra exception "
                f"bị nuốt (swallowed) ở đâu đó bên trong vòng lặp fold."
            )

        total_oos_pnl = sum(t["pnl"] for t in oos_log)
        min_pnl = self.get_min_pnl_to_promote()
        
        # SPRINT43 FIX: Outer Gate Check — Lá Chắn Cuối Cùng (Fixed 3 bugs)
        # BUG-1 FIX: ratio_net tính đúng theo từng dòng dự báo (không hardcode 57/23)
        # BUG-2 FIX: Bỏ cap cứng 100k — player tự quyết tỷ trọng, hết vốn mới khai tử
        # BUG-3 FIX: Streak đếm theo NGÀY có PnL âm, không đếm từng tín hiệu riêng lẻ
        from src.config.gene_schema import INITIAL_BANKROLL
        from collections import defaultdict as _ddict

        # BUG-1 FIX: Lấy ratio hoàn vốn đúng cho stream này
        try:
            _mapped = self.stream_name
            if _mapped == "cb2": _mapped = "combo2"
            elif _mapped == "cb3": _mapped = "combo3"
            _c = float(payout_cfg.get(f"{_mapped}_cost",   cost))
            _p = float(payout_cfg.get(f"{_mapped}_payout", win_payout))
            ratio_net = (_p - _c) / _c if _c > 0 else (57.0 / 23.0)
        except Exception:
            ratio_net = (win_payout - cost) / cost if cost > 0 else (57.0 / 23.0)

        # BUG-2 & BUG-3 FIX: Gom tín hiệu theo ngày, tính bankroll daily
        _daily_signals = _ddict(list)
        for _t in sorted(oos_log, key=lambda x: x.get("date", "")):
            if _t.get("allocated"):
                _daily_signals[_t["date"]].append(_t)

        bankroll = INITIAL_BANKROLL
        peak     = bankroll
        max_dd   = 0.0
        current_l_streak = 0
        max_l_streak     = 0

        for _d in sorted(_daily_signals.keys()):
            _signals   = _daily_signals[_d]
            _n         = len(_signals)
            if _n == 0:
                continue

            # Kelly fraction từ gene của tín hiệu đầu ngày
            _gene      = _signals[0].get("gene_used", best_gene)
            _kelly_f   = _gene.get("kelly_fraction", 0.05)

            # Ngân sách ngày chia đều cho N tín hiệu
            # Player tự quyết kelly_fraction — không áp cap cứng
            _budget_per = (bankroll * _kelly_f) / _n
            # Giới hạn duy nhất: không thể phân bổ nhiều hơn vốn còn lại
            _budget_per = min(_budget_per, bankroll / _n)

            _hits   = sum(1 for _s in _signals if _s["hit"])
            _misses = _n - _hits
            _daily_pnl = _hits * _budget_per * ratio_net - _misses * _budget_per

            bankroll += _daily_pnl

            # BUG-3: Streak tính theo ngày âm liên tiếp
            if _daily_pnl >= 0:
                current_l_streak = 0
            else:
                current_l_streak += 1
                if current_l_streak > max_l_streak:
                    max_l_streak = current_l_streak

            if bankroll > peak:
                peak = bankroll
            else:
                _dd = (peak - bankroll) / peak if peak > 0 else 1.0
                if _dd > max_dd:
                    max_dd = _dd

            # Hết vốn → khai tử
            if bankroll <= 0:
                max_dd = 1.0
                break
                    
        limit_dd = best_gene.get("max_dd_limit", 0.50)
        limit_l_streak = best_gene.get("max_l_streak_limit", 30)
        
        logger.info(f"\n🚀 === WFO COMPLETION ===")
        logger.info(f"Tổng OOS PnL (True Blind Test): {total_oos_pnl:,}d")
        logger.info(f"Max OOS Drawdown: {max_dd:.1%} (Gene Limit: {limit_dd:.1%})")
        logger.info(f"Max Lose Streak: {max_l_streak} (Gene Limit: {limit_l_streak})")
        
        if max_dd > limit_dd or max_l_streak > limit_l_streak:
            fail_reason = "outer_gate_drawdown" if max_dd > limit_dd else "outer_gate_lose_streak"
            logger.error(
                f"❌ [OUTER GATE FAILED] {fail_reason}! DD: {max_dd:.1%}/{limit_dd:.1%}, "
                f"Streak: {max_l_streak}/{limit_l_streak}. Tử hình Champion!"
            )
            # GAP FIX G1: Ghi gene chết vào Cemetery để Optuna tránh vùng gene này ở thế hệ sau
            import hashlib
            cemetery_path = "cache/evolution_cemetery.jsonl"
            os.makedirs("cache", exist_ok=True)
            
            param_str = json.dumps(best_gene, sort_keys=True)
            p_hash = hashlib.md5(param_str.encode()).hexdigest()
            
            if not hasattr(self, '_known_dead_hashes'):
                self._known_dead_hashes = set()
                
            if p_hash not in self._known_dead_hashes:
                self._known_dead_hashes.add(p_hash)
                dead_record = {
                    "stream":        f"{self.module_name}_{self.stream_name}",
                    "reason":        fail_reason,
                    "max_dd":        round(max_dd, 4),
                    "dd_limit":      round(limit_dd, 4),
                    "max_l_streak":  max_l_streak,
                    "streak_limit":  limit_l_streak,
                    "total_oos_pnl": total_oos_pnl,
                    "params":        best_gene,
                    "hash":          p_hash,
                    "timestamp":     str(pd.Timestamp.now()),
                }
                with open(cemetery_path, "a", encoding="utf-8") as _cf:
                    _cf.write(json.dumps(dead_record) + "\n")
                logger.info(f"⚰️  Gene đã được lưu vào Nghĩa trang: {cemetery_path}")
            # Không gọi promote

        elif total_oos_pnl >= min_pnl:
            logger.info("🏆 Đạt chuẩn, tiến hành Retrain 100% data với Best Gene và lưu Champion...")
            X_full, y_full = self.prepare_data(df_full, target_col)
            n_ev = max(30, len(X_full) // 10)
            
            original_get_hyperparams = self.get_hyperparams
            
            def overridden_get_hyperparams_final():
                hp = original_get_hyperparams()
                hp.update({
                    "max_depth": best_gene.get("max_depth"),
                    "learning_rate": best_gene.get("lr"),
                    "subsample": best_gene.get("sub"),
                    "colsample_bytree": best_gene.get("col"),
                    "reg_lambda": best_gene.get("lambda"),
                })
                return hp
                
            self.get_hyperparams = overridden_get_hyperparams_final
            try:
                self.train(X_full.iloc[:-n_ev], y_full.iloc[:-n_ev],
                           X_full.iloc[-n_ev:], y_full.iloc[-n_ev:])
            finally:
                self.get_hyperparams = original_get_hyperparams
                
            self._save_champion_with_audit(total_oos_pnl, oos_log, best_gene, df_full, len(folds), schema_hash)
        else:
            logger.warning(
                f"❌ OOS PnL={total_oos_pnl:,} < min_pnl={min_pnl:,}. "
                "Champion không được promote."
            )
