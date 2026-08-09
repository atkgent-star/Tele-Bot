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

    def __init__(self, stream_name, cemetery_file="cache/evolution_cemetery.jsonl", distance_threshold=None, **kwargs):
        super().__init__(**kwargs)
        if distance_threshold is None:
            distance_threshold = float(os.environ.get("CEMETERY_DISTANCE_THRESHOLD", "0.25"))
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
        """Chỉ promote Champion khi OOS Net PnL > 0 (Không lỗ tiền thật).
        Override trong subclass nếu stream có yêu cầu ngưỡng khác.
        """
        return 0.0
        
    def get_target_col(self):
        target_map = {
            "match2": "match_2_hits",
            "match3": "match_3_hits",
            "top2":   "is_top_2",
            "top3":   "is_top_3",
            "top2_and_3": "is_top2_and_3"
        }
        return target_map.get(self.stream_name, "match_2_hits")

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
            
        for col in X.select_dtypes(include=['object', 'category', 'string']).columns:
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
        
        # SPRINT42 STEP 4b: Khắc phục M1 bỏ quên Gan/Vạn Lý (Feature Weights)
        if self.module_name == "m1":
            if existing_model is not None and hasattr(existing_model, "get_booster"):
                logger.info("⚖️ Bỏ qua Feature Weights vì đang dùng Warm Start (để tránh conflict cấu trúc cây).")
            else:
                try:
                    import numpy as np
                    feature_weights = np.ones(X_train.shape[1])
                    for i, col in enumerate(X_train.columns):
                        c = col.lower()
                        if "gan" in c or "nhip" in c or "bazi" in c or "shadow" in c or "qimen" in c:
                            feature_weights[i] = 10.0
                    fit_params['feature_weights'] = feature_weights
                    logger.info(f"⚖️ Đã tiêm Feature Weights x10 cho {(feature_weights > 1.0).sum()} biến Gan/Vạn Lý của M1.")
                except Exception as e:
                    logger.warning(f"Không thể thiết lập Feature Weights cho M1: {e}")

        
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
        """Gửi model sang Registry để Allocate giá Promote"""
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
        cost: float, win_payout: float, n_inner: int = 3,
        return_detail: bool = False
    ) -> list:
        """Inner Cross-Validation cho Optuna objective."""
        from sklearn.model_selection import TimeSeriesSplit
        import xgboost as xgb
        import numpy as np
        import copy

        _backup_maps = copy.deepcopy(self.encode_maps) if hasattr(self, 'encode_maps') else None
        try:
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

                # Dùng hub_seed nếu có (từ biến môi trường) để inner XGBoost cũng khác seed giữa các shard
                _inner_seed = int(os.environ.get("HUB_RUN_SEED", 42))
                tmp_params = {"verbosity": 0, "random_state": _inner_seed, "n_jobs": safe_n_jobs}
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

                # SPRINT42 STEP 4b: Tiêm Feature Weights cho Optuna inner loop của M1
                inner_fit_kwargs = {
                    "sample_weight": weights_tr,
                    "eval_set": [(X_v, y_v)],
                    "verbose": False
                }
                
                if self.module_name == "m1":
                    try:
                        fw = np.ones(X_tr.shape[1])
                        for i, col in enumerate(X_tr.columns):
                            c = col.lower()
                            if "gan" in c or "nhip" in c or "bazi" in c or "shadow" in c or "qimen" in c:
                                fw[i] = 10.0
                        inner_fit_kwargs["feature_weights"] = fw
                    except Exception:
                        pass

                # Thêm early_stopping_rounds (Gap 3 fix)
                tmp.fit(X_tr, y_tr, **inner_fit_kwargs)

                preds     = tmp.predict_proba(X_v)[:, 1] if hasattr(tmp, 'predict_proba') else tmp.predict(X_v)
                thr_pct   = params.get("thr_pct", params.get("threshold_pct", 50))  # FIX: fallback 85→50 (trung tính, không thiên vị)
                threshold = float(np.percentile(preds, thr_pct))

                dates_v = df_train.iloc[val_idx]['date'].values
                raw_targets_v = df_train.iloc[val_idx][target_col].values
            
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
                        if "match" in self.stream_name.lower():
                            daily_results[d]["hits"] += int(raw_targets_v[i])
                        else:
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
                            if "combo" in self.stream_name.lower():
                                import math
                                n_combo = int(self.stream_name.replace("combo", ""))
                                if day_bets >= n_combo:
                                    possible_combos = math.comb(day_bets, n_combo)
                                    winning_combos = math.comb(day_hits, n_combo) if day_hits >= n_combo else 0
                                    bet_amount_per_combo = (bankroll * kelly_fraction) / possible_combos
                                    day_cost = bet_amount_per_combo * possible_combos
                                    day_revenue = bet_amount_per_combo * winning_combos * (win_payout / cost)
                                    bankroll += (day_revenue - day_cost)
                                    
                                    if winning_combos == 0:
                                        current_streak += 1
                                    else:
                                        current_streak = 0
                            else:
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
            
                total_hits = sum(d["hits"] for d in daily_results.values())
                total_bets = sum(d["bets"] for d in daily_results.values())
                win_rate = total_hits / total_bets if total_bets > 0 else 0.0
            
                if kelly_fraction > 0:
                    net_pnl = bankroll - INITIAL_BANKROLL
                    fitness = fold_pnl
                else:
                    net_pnl = fold_pnl
                    fitness = fold_pnl
                
                if return_detail:
                    pnls.append({
                        "net_pnl": net_pnl,
                        "fitness": fitness,
                        "win_rate": win_rate
                    })
                else:
                    pnls.append(fold_pnl)

            return pnls
        finally:
            if hasattr(self, 'encode_maps'):
                self.encode_maps = _backup_maps

    @staticmethod
    def _deduplicate_swarm(candidates: list, val_preds_map: dict, threshold: float = 0.7) -> list:
        import json
        import numpy as np
        import logging
        logger = logging.getLogger(__name__)
        kept = []
        for gene_info in candidates:
            gene_key = f"{gene_info.get('fold_id', 'unknown')}:{json.dumps(gene_info['params'], sort_keys=True)}"
            preds = val_preds_map.get(gene_key)
            if preds is None or len(preds) == 0:
                kept.append(gene_info)
                continue
                
            is_redundant = False
            for kept_gene in kept:
                kept_key = f"{kept_gene.get('fold_id', 'unknown')}:{json.dumps(kept_gene['params'], sort_keys=True)}"
                kept_preds = val_preds_map.get(kept_key, [])
                if len(kept_preds) == len(preds) and len(preds) > 1:
                    corr = np.corrcoef(preds, kept_preds)[0, 1]
                    if corr > threshold:
                        is_redundant = True
                        break
                        
            if not is_redundant:
                kept.append(gene_info)
                
        logger.info(f"  [Diversity Filter] {len(candidates)} → {len(kept)} candidates (threshold={threshold})")
        return kept

    def _save_swarm_champion_with_audit(self, oos_pnl: float, oos_log: list, gene: dict, df_full, n_folds: int, schema_hash: str, gene_hash: str):
        import json, os, logging
        import pandas as pd
        import xgboost as xgb
        import sklearn
        import numpy as np
        logger = logging.getLogger(__name__)

        os.makedirs("models_champion", exist_ok=True)
        os.makedirs("cache/models", exist_ok=True)

        prefix = f"MB_{self.module_name}_{self.stream_name}"
        base   = f"models_champion/{prefix}_win_{int(oos_pnl)}_{gene_hash}"

        # 1. Model weights
        from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
        if isinstance(self.model, HierarchicalWrapper):
            # Lưu bundle pkl (Macro + Micro)
            self.model.save_bundle(f"{base}.pkl")
            # Vẫn lưu Macro XGBoost JSON (để compatibility nếu cần check feature importance)
            self.model.get_booster().save_model(f"{base}_macro_only.json")
            champion_path = f"{base}.pkl"
        else:
            self.model.get_booster().save_model(f"{base}.json")
            champion_path = f"{base}.json"

        # 1.5. Encode maps metadata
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
                    "champion_path":      champion_path,
                }
            }, f, indent=2)

        # DS-1 & SPRINT42-1 Patch: Kelly Sizing
        from src.config.gene_schema import INITIAL_BANKROLL
        running_bankroll = INITIAL_BANKROLL
        peak_bankroll = INITIAL_BANKROLL
        kelly_fraction = gene.get("kelly_fraction", 0.0)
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
            
        equity_curve = []
        for d in sorted(daily_trades.keys()):
            trades_today = daily_trades[d]
            allocated_today = [t for t in trades_today if t.get("allocated")]
            bankroll_start_of_day = running_bankroll
            if len(allocated_today) > 0 and kelly_fraction > 0:
                daily_budget = bankroll_start_of_day * kelly_fraction
                bet_per_num = daily_budget / len(allocated_today)
                multiplier = bet_per_num / cost_per_bet
            else:
                multiplier = 1.0
                
            daily_pnl = 0
            for trade in trades_today:
                if trade.get("allocated"):
                    trade["pnl"] = int(trade.get("pnl", 0) * multiplier)
                    daily_pnl += trade["pnl"]
                else:
                    trade["pnl"] = 0
                trade["bankroll_before"] = bankroll_start_of_day
                
            running_bankroll += daily_pnl
            if running_bankroll > peak_bankroll:
                peak_bankroll = running_bankroll
                
            daily_dd = round((peak_bankroll - running_bankroll) / peak_bankroll, 4) if peak_bankroll > 0 else 0
            for trade in trades_today:
                trade["bankroll_after"] = running_bankroll
                trade["drawdown_pct"] = daily_dd
                if trade.get("allocated"):
                    equity_curve.append({"date": d, "cumulative_pnl": running_bankroll - INITIAL_BANKROLL})

        scaled_total_pnl = sum(t.get("pnl", 0) for t in oos_log_sorted)
        
        # 3. DL-2: OOS Audit log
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

        # 4 & 5. DL-5: Warm Start checkpoint (.ubj)
        ubj_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.ubj"
        if isinstance(self.model, HierarchicalWrapper):
            self.model.save_bundle(ubj_path.replace(".ubj", ".pkl"))
        elif isinstance(self.model, xgb.Booster):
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

        # S44-9: DS Artifacts Export
        try:
            # 1. Feature Importance
            importance_scores = self.model.get_booster().get_score(importance_type='gain')
            with open(f"{base}_xai_importance.json", "w", encoding="utf-8") as f:
                json.dump({
                    "top_features": sorted(importance_scores.items(), key=lambda x: x[1], reverse=True)[:20],
                    "importance_type": "gain",
                }, f, indent=2, ensure_ascii=False)
            
            # 2. Calibration Metrics (Brier Score)
            if allocated_trades:
                y_true = np.array([1 if t["hit"] else 0 for t in allocated_trades])
                y_pred = np.array([t["proba"] for t in allocated_trades])
                brier = float(np.mean((y_pred - y_true) ** 2))
                with open(f"{base}_calibration.json", "w", encoding="utf-8") as f:
                    json.dump({"brier_score": round(brier, 4), "model_id": gene_hash}, f, indent=2)
            
            # 3. Equity Curve
            with open(f"{base}_equity_curve.json", "w", encoding="utf-8") as f:
                json.dump(equity_curve, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"Failed to export DS Artifacts: {e}")

        logger.info(f"🏆 Swarm Champion saved: {champion_path} | OOS PnL={int(oos_pnl):,} | WFO Certified")

    def run_infinite_loop(self, loops: int = 1, time_budget_seconds: float = 0):
        """
        Vòng lặp tiến hóa (WFO & Optuna).
        - Đổi thành V5 Swarm WFO
        """
        import time as _time
        import logging
        logger = logging.getLogger(__name__)
        import pandas as pd
        _wall_start = _time.time()

        from src.strategy.wfo_splitter import WFOSplitter
        import optuna, os, json
        import numpy as np
        from src.strategy.evolutionary_gym import get_payout_config
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        _OVERHEAD_FINAL_SECS = 300
        _SECS_PER_FOLD_EST   = 14 * 60
        _MIN_OPTUNA_TRIALS   = 15
        _MAX_OPTUNA_TRIALS   = 50

        if time_budget_seconds > 0:
            usable = time_budget_seconds - _OVERHEAD_FINAL_SECS
            _n_folds = max(3, min(5, int(usable // _SECS_PER_FOLD_EST)))
            _optuna_timeout_per_fold = max(
                _MIN_OPTUNA_TRIALS * 15,
                (usable / _n_folds) * 0.80
            )
            logger.info(
                f"[TIME-AWARE] Budget={time_budget_seconds/60:.0f}m | "
                f"n_folds={_n_folds} | optuna_timeout/fold={_optuna_timeout_per_fold/60:.1f}m"
            )
        else:
            _n_folds = 5
            _optuna_timeout_per_fold = None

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
            raise RuntimeError(f"_get_dataframe() trả về rỗng cho stream '{self.stream_name}'.")

        min_expected_days = 730 + 16 + 365
        actual_days = (pd.to_datetime(df_full['date']).max() - pd.to_datetime(df_full['date']).min()).days
        if actual_days < min_expected_days:
            raise RuntimeError(f"df_full chỉ có {actual_days} ngày dữ liệu, cần tối thiểu {min_expected_days}")

        logger.info(f"[WFO] Loaded {len(df_full)} rows, {actual_days} days range for stream '{self.stream_name}'")

        try:
            import hashlib
            schema_hash = hashlib.md5(pd.util.hash_pandas_object(df_full.columns).values).hexdigest()
        except:
            schema_hash = "unknown"

        splitter = WFOSplitter(n_folds=_n_folds, val_window_days=365, gap_days=16, min_train_days=730)
        folds    = list(splitter.split(df_full))
        
        if not folds:
            raise RuntimeError("WFOSplitter trả về 0 fold")
            
        splitter.validate_no_leakage(folds, df_full)
        logger.info(f"[WFO] {len(folds)} fold hợp lệ được tạo cho stream '{self.stream_name}'")

        db_path = f"sqlite:///models/optuna_wfo_{self.module_name}_{self.stream_name}.db"
        
        # ─── EXTRACT-ONLY MODE (loops=0): Read best trial from DB → Retrain → Save JSON ───
        if loops == 0:
            logger.info(f"[Extract-Only] Đang đọc best trial từ DB: {db_path}")
            import hashlib
            try:
                import optuna
                all_trials = []
                for fold in folds:
                    try:
                        study = optuna.load_study(
                            study_name=f"wfo_{self.module_name}_{self.stream_name}_fold{fold.fold_id}",
                            storage=db_path,
                        )
                        completed = [t for t in study.trials if t.state.name == "COMPLETE"]
                        if completed:
                            best = max(completed, key=lambda t: t.user_attrs.get("net_pnl", t.value or -9e9))
                            all_trials.append((fold.fold_id, best))
                        del study
                    except Exception as e:
                        logger.warning(f"  [Extract-Only] Fold {fold.fold_id}: {e}")
                
                if not all_trials:
                    logger.warning("[Extract-Only] Không tìm thấy trial nào trong DB. Bỏ qua xuất JSON.")
                    return
                
                # Pick best trial across all folds
                fold_id, best_trial = max(all_trials, key=lambda x: x[1].user_attrs.get("net_pnl", x[1].value or -9e9))
                gene = best_trial.params
                gene_hash = hashlib.md5(json.dumps(gene, sort_keys=True).encode()).hexdigest()[:12]
                oos_pnl = best_trial.user_attrs.get("net_pnl", 0)
                logger.info(f"[Extract-Only] Best gene từ Fold {fold_id}: net_pnl={oos_pnl} | hash={gene_hash}")
                
                # Retrain on 100% data with best gene
                # BUG FIX: Reset self.model = None trước khi train để tránh Warm Start
                # cross-contamination giữa M1/M2/M3 (gây ra số giống nhau)
                self.model = None
                
                X_full, y_full = self.prepare_data(df_full, target_col)
                n_ev = max(30, len(X_full) // 10)
                original_get_hyperparams = self.get_hyperparams
                def overridden_extract_hp():
                    hp = original_get_hyperparams()
                    hp.update({
                        "max_depth": gene.get("max_depth"),
                        "learning_rate": gene.get("lr"),
                        "subsample": gene.get("sub"),
                        "colsample_bytree": gene.get("col"),
                        "reg_lambda": gene.get("lambda"),
                    })
                    return hp
                self.get_hyperparams = overridden_extract_hp
                try:
                    # Train trên 90% data đầu
                    self.train(X_full.iloc[:-n_ev], y_full.iloc[:-n_ev], X_full.iloc[-n_ev:], y_full.iloc[-n_ev:])
                finally:
                    self.get_hyperparams = original_get_hyperparams
                
                # BUG FIX: Chạy OOS backtest thực sự thay vì oos_log_dummy=[]
                # để Holdout 5-năm không bị hiện 0/0 trên Dashboard
                oos_log_real = []
                try:
                    thr_pct = gene.get("thr_pct", 85)
                    X_ev = X_full.iloc[-n_ev:]
                    y_ev = y_full.iloc[-n_ev:]
                    features = self.get_features(X_ev.columns.tolist())
                    X_ev_feat = X_ev[features].copy().astype(float)
                    
                    df_ev_meta = df_full.iloc[-n_ev:].copy()  # Giữ nguyên index gốc để HierarchicalWrapper.loc[] hoạt động đúng
                    
                    # BUG FIX A: Inject df context cho HierarchicalWrapper vì X_ev_feat đã mất index gốc
                    from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                    if isinstance(self.model, HierarchicalWrapper):
                        self.model.original_df = df_ev_meta
                        
                    proba = self.model.predict_proba(X_ev_feat)[:, 1]
                    threshold = float(np.percentile(proba, thr_pct))
                    allocated_mask = proba >= threshold
                    
                    dates_vals = df_ev_meta['date'].values if 'date' in df_ev_meta.columns else [""] * len(X_ev_feat)
                    if 'number' in df_ev_meta.columns:
                        num_vals = df_ev_meta['number'].values
                    elif 'number_3d' in df_ev_meta.columns:
                        num_vals = df_ev_meta['number_3d'].values
                    else:
                        num_vals = [0] * len(X_ev_feat)
                    
                    target_vals = df_ev_meta[target_col].values if target_col in df_ev_meta.columns else [0] * len(X_ev_feat)
                    
                    for i in range(len(X_ev_feat)):
                        allocated = bool(allocated_mask[i])
                        hit_count = 0
                        if allocated:
                            hit_count = int(target_vals[i])
                        hit = bool(hit_count > 0)
                        
                        pnl_val = int(hit_count * win_payout - cost) if allocated else 0
                        
                        oos_log_real.append({
                            "date": str(dates_vals[i]),
                            "number": int(num_vals[i]),
                            "allocated": allocated, 
                            "hit": hit,
                            "pnl": pnl_val
                        })
                    logger.info(f"[Extract-Only] OOS Backtest: {sum(r['allocated'] for r in oos_log_real)} trades, {sum(r['hit'] and r['allocated'] for r in oos_log_real)} hits")
                except Exception as e_oos:
                    logger.warning(f"[Extract-Only] Không thể chạy OOS backtest: {e_oos}")
                
                min_pnl = self.get_min_pnl_to_promote()
                if oos_pnl < min_pnl:
                    logger.warning(f"[Extract-Only] oos_pnl={oos_pnl} < min_pnl={min_pnl}. TỪ CHỐI phong Champion!")
                    return
                
                self._save_swarm_champion_with_audit(oos_pnl, oos_log_real, gene, df_full, len(folds), schema_hash, gene_hash=gene_hash)
                logger.info(f"[Extract-Only] ✅ Đã xuất JSON champion cho {self.module_name}_{self.stream_name}")
            except Exception as e:
                logger.error(f"[Extract-Only] Lỗi khi xuất JSON: {e}")
            return
        # ─── END EXTRACT-ONLY MODE ───────────────────────────────────────────────────────────
        
        # S44-3: Swarm Collect
        swarm_candidates = []
        val_preds_map = {}

        for fold in folds:
            logger.info(f"\n[WFO] Fold {fold.fold_id}/{len(folds)}: Train {fold.train_start}→{fold.train_end} | Val {fold.val_start}→{fold.val_end}")

            df_train = df_full.iloc[fold.train_idx].copy()
            df_val   = df_full.iloc[fold.val_idx].copy()

            n_inner_val = max(30, len(df_train) // 10)
            df_inner_train = df_train.iloc[:-n_inner_val]
            df_inner_val   = df_train.iloc[-n_inner_val:]

            # B6: fallback sang TPESampler nếu CemeteryAwareSampler chưa cài
            _CemeteryAwareSampler = None
            try:
                from src.strategy.evolutionary_gym import CemeteryAwareSampler as _CemeteryAwareSampler
            except ImportError:
                pass
            hub_seed = int(os.environ.get("HUB_RUN_SEED", 42))

            def optuna_objective(trial):
                streak_upper = 50 if "cb" in self.stream_name.lower() or "combo" in self.stream_name.lower() else 30
                
                params = {
                    "max_depth":        trial.suggest_int("max_depth", 2, 6),
                    "lr":               trial.suggest_float("lr", 0.01, 0.15, log=True),
                    "sub":              trial.suggest_float("sub", 0.6, 1.0),
                    "col":              trial.suggest_float("col", 0.6, 1.0),
                    "lambda":           trial.suggest_float("lambda", 0.5, 5.0),
                    "thr_pct":          trial.suggest_int("thr_pct", 0, 99),
                    "kelly_fraction":   trial.suggest_float("kelly_fraction",  0.01, 0.30, log=True),
                    "max_dd_limit":     trial.suggest_float("max_dd_limit",    0.15, 0.60),
                    "max_l_streak_limit": trial.suggest_int("max_l_streak_limit", 5, streak_upper),
                    "daily_penalty":    trial.suggest_float("daily_penalty",   1_000, 50_000, log=True),
                    "dd_penalty_mult":  trial.suggest_float("dd_penalty_mult", 0.5,  5.0),
                }
                
                if _CemeteryAwareSampler is not None and isinstance(trial.study.sampler, _CemeteryAwareSampler) and trial.study.sampler.dead_genes:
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
                    if not trial.study.sampler._is_safe(params, _space):
                        raise optuna.TrialPruned("Gene bị loại vì quá gần Nghĩa trang (Sudden Death Zone)!")

                inner_results = self._inner_cv(
                    df_inner_train, target_col, params,
                    cost=cost, win_payout=win_payout, n_inner=3,
                    return_detail=True
                )
                net_pnl = float(np.mean([r["net_pnl"] for r in inner_results]))
                fitness = float(np.mean([r["fitness"] for r in inner_results]))
                
                trial.set_user_attr("net_pnl", net_pnl)
                trial.set_user_attr("inner_win_rate", float(np.mean([r["win_rate"] for r in inner_results])))
                
                return fitness

            if _CemeteryAwareSampler is not None:
                _sampler = _CemeteryAwareSampler(stream_name=self.module_name + "_" + self.stream_name, seed=hub_seed + fold.fold_id)
            else:
                from optuna.samplers import TPESampler
                _sampler = TPESampler(seed=hub_seed + fold.fold_id)
                logger.warning("CemeteryAwareSampler không khả dụng, dùng TPESampler thông thường.")

            study = optuna.create_study(
                direction="maximize",
                study_name=f"wfo_{self.module_name}_{self.stream_name}_fold{fold.fold_id}",
                storage=db_path,
                load_if_exists=True,
                sampler=_sampler
            )
            existing_trials = len(study.trials)
            
            if _optuna_timeout_per_fold is not None:
                trials_to_run = 1000
            else:
                trials_to_run = max(20, _MAX_OPTUNA_TRIALS - existing_trials)
            if loops == 0:
                trials_to_run = 0
                logger.info(f"  [Extract-Only] Fold {fold.fold_id}: loops=0, skipping Optuna optimization.")

            if trials_to_run > 0:
                logger.info(f"  [Resume] Fold {fold.fold_id}: Chạy thêm tối đa {trials_to_run} trials...")
                if _optuna_timeout_per_fold is not None:
                    study.optimize(optuna_objective, timeout=_optuna_timeout_per_fold, n_trials=trials_to_run, n_jobs=1, show_progress_bar=False)
                else:
                    study.optimize(optuna_objective, n_trials=trials_to_run, n_jobs=1, show_progress_bar=False)
            
            # Thu thập Swarm Candidates
            SWARM_TOP_K = int(os.environ.get("SWARM_TOP_K", 5))
            fold_candidates = []
            positive_trials = [t for t in study.trials if t.state.name == "COMPLETE" and t.user_attrs.get("net_pnl", -999) > 0]
            positive_trials.sort(key=lambda t: t.user_attrs.get("net_pnl", 0), reverse=True)
            
            for t in positive_trials[:SWARM_TOP_K]:
                fold_candidates.append({
                    "params":   t.params,
                    "net_pnl":  t.user_attrs.get("net_pnl", 0),
                    "fold_id":  fold.fold_id,
                })
                
            if not fold_candidates:
                logger.warning(f"  [Swarm] Fold {fold.fold_id}: Không có gene nào net_pnl > 0. Dùng best_gene làm fallback.")
                try:
                    fold_candidates.append({"params": study.best_params, "net_pnl": 0, "fold_id": fold.fold_id})
                except ValueError:
                    logger.warning(f"  [Swarm] Fold {fold.fold_id}: Không có trial nào hoàn thành (tất cả bị prune). Bỏ qua fold.")
                
            del study
            import gc
            gc.collect()

            X_val, y_val_raw, val_kept_idx = self.prepare_data_with_index(df_val, target_col)
            
            if loops == 0:
                # Extract-only mode: skip OOS training per fold, read directly from DB
                logger.info(f"  [Extract-Only] Fold {fold.fold_id}: skipping OOS train, reading best params from DB.")
                continue
            
            for cand in fold_candidates:
                gene = cand["params"]
                original_get_hyperparams = self.get_hyperparams
                
                def overridden_get_hyperparams_fold():
                    hp = original_get_hyperparams()
                    hp.update({
                        "max_depth": gene.get("max_depth"),
                        "learning_rate": gene.get("lr"),
                        "subsample": gene.get("sub"),
                        "colsample_bytree": gene.get("col"),
                        "reg_lambda": gene.get("lambda"),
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
                
                from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                if isinstance(self.model, HierarchicalWrapper):
                    self.model.original_df = df_val  # Giữ nguyên index gốc (KHÔNG reset) để X_val.index match df_val.index
                    
                self.predict_proba_safe = getattr(self, "predict_proba_safe", lambda x: self.predict_proba(x))
                val_preds = self.predict_proba_safe(X_val)
                
                gene_key = f"{cand.get('fold_id', 'unknown')}:{json.dumps(gene, sort_keys=True)}"
                val_preds_map[gene_key] = val_preds
                
                _thr_pct = gene.get("thr_pct", gene.get("threshold_pct", 50))
                threshold = float(np.percentile(val_preds, _thr_pct))
                
                oos_log_gene = []
                
                # SPRINT 46: Bổ sung logic Combo cho OOS Evaluator
                if "combo" in self.stream_name.lower():
                    import math
                    n_combo = int(self.stream_name.replace("combo", ""))
                    
                    # Bước 1: Gom nhóm theo ngày để đếm số lượng bet và hit
                    daily_counts = {}
                    for pos, orig_idx in enumerate(val_kept_idx):
                        df_row = df_val.loc[orig_idx]
                        date_str = str(df_row.get("date", ""))
                        pred = float(val_preds[pos])
                        allocated = pred > threshold
                        hit = int(y_val_raw.loc[orig_idx]) > 0
                        
                        if date_str not in daily_counts:
                            daily_counts[date_str] = {"bets": 0, "hits": 0}
                        if allocated:
                            daily_counts[date_str]["bets"] += 1
                            if hit:
                                daily_counts[date_str]["hits"] += 1
                                
                    # Bước 2: Tạo log và phân bổ PnL
                    for pos, orig_idx in enumerate(val_kept_idx):
                        df_row = df_val.loc[orig_idx]
                        date_str = str(df_row.get("date", ""))
                        pred = float(val_preds[pos])
                        allocated = pred > threshold
                        hit = int(y_val_raw.loc[orig_idx]) > 0
                        
                        pnl = 0
                        if allocated:
                            d_bets = daily_counts[date_str]["bets"]
                            d_hits = daily_counts[date_str]["hits"]
                            
                            if d_bets >= n_combo:
                                possible_combos = math.comb(d_bets, n_combo)
                                winning_combos = math.comb(d_hits, n_combo) if d_hits >= n_combo else 0
                                day_cost = possible_combos * cost
                                day_revenue = winning_combos * win_payout
                                day_net = day_revenue - day_cost
                                # Chia đều PnL của ngày cho các con số được bet (để tính tổng vẫn đúng)
                                pnl = day_net / d_bets
                                
                        oos_log_gene.append({
                            "date":         date_str,
                            "number":       int(df_row.get("number", df_row.get("number_3d", 0))),
                            "fold_id":      fold.fold_id,
                            "proba":        round(pred, 6),
                            "threshold":    round(threshold, 6),
                            "allocated":    allocated,
                            "hit":          hit,
                            "pnl":          float(pnl),
                            "train_period": f"{fold.train_start}→{fold.train_end}",
                            "gene_used":    gene,
                        })
                else:
                    for pos, orig_idx in enumerate(val_kept_idx):
                        df_row    = df_val.loc[orig_idx]
                        pred      = float(val_preds[pos])
                        allocated = pred > threshold
                        hit_bool  = int(y_val_raw.loc[orig_idx]) > 0
                        
                        # Lấy số nháy thực tế nếu là luồng match
                        if "match" in self.stream_name.lower():
                            raw_hit_count = int(df_row.get(target_col, hit_bool))
                        else:
                            raw_hit_count = 1 if hit_bool else 0
                            
                        if allocated:
                            pnl = (win_payout * raw_hit_count) - cost
                        else:
                            pnl = 0
                            
                        oos_log_gene.append({
                            "date":         str(df_row.get("date", "")),
                            "number":       int(df_row.get("number", df_row.get("number_3d", 0))),
                            "fold_id":      fold.fold_id,
                            "proba":        round(pred, 6),
                            "threshold":    round(threshold, 6),
                            "allocated":    allocated,
                            "hit":          hit_bool,
                            "pnl":          int(pnl),
                            "train_period": f"{fold.train_start}→{fold.train_end}",
                            "gene_used":    gene,
                        })
                
                cand["oos_log"] = oos_log_gene
                swarm_candidates.append(cand)
                
            try:
                del df_train, df_val, X_tr, y_tr, X_inner_val, y_inner_val
                del X_val, y_val_raw, val_preds
            except NameError:
                pass
            gc.collect()

        # Diversity filter (S44-4)
        filtered_candidates = self._deduplicate_swarm(swarm_candidates, val_preds_map)
        
        # OOS Outer Gate loop (S44-5)
        champions_promoted = 0
        import hashlib
        cemetery_path = "cache/evolution_cemetery.jsonl"
        
        for cand in filtered_candidates:
            gene = cand["params"]
            oos_log_gene = cand["oos_log"]
            
            total_oos_pnl = sum(r["pnl"] for r in oos_log_gene)
            from src.config.gene_schema import INITIAL_BANKROLL
            bankroll = INITIAL_BANKROLL
            peak_bankroll = bankroll
            max_dd = 0
            current_l_streak = 0
            max_l_streak = 0
            
            for r in oos_log_gene:
                bankroll += r["pnl"]
                peak_bankroll = max(peak_bankroll, bankroll)
                current_dd = (peak_bankroll - bankroll) / peak_bankroll if peak_bankroll > 0 else 0
                max_dd = max(max_dd, current_dd)
                if r["allocated"]:
                    if r["hit"]:
                        current_l_streak = 0
                    else:
                        current_l_streak += 1
                        max_l_streak = max(max_l_streak, current_l_streak)
            
            limit_dd = gene.get("max_dd_limit", 1.0)
            limit_l_streak = gene.get("max_l_streak_limit", 1000)
            min_pnl = self.get_min_pnl_to_promote()
            
            if max_dd > limit_dd or max_l_streak > limit_l_streak or total_oos_pnl < min_pnl:
                fail_reason = "outer_gate_drawdown" if max_dd > limit_dd else ("outer_gate_lose_streak" if max_l_streak > limit_l_streak else "negative_pnl")
                param_str = json.dumps(gene, sort_keys=True)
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
                        "params":        gene,
                        "hash":          p_hash,
                        "timestamp":     str(pd.Timestamp.now()),
                    }
                    with open(cemetery_path, "a", encoding="utf-8") as _cf:
                        _cf.write(json.dumps(dead_record) + "\n")
                continue
                
            # Retrain on 100% data
            logger.info(f"🏆 Candidate passed Outer Gate (PnL: {total_oos_pnl:,}d, Streak: {max_l_streak}, DD: {max_dd:.1%}), Retrain 100% data...")
            X_full, y_full = self.prepare_data(df_full, target_col)
            n_ev = max(30, len(X_full) // 10)
            
            original_get_hyperparams = self.get_hyperparams
            def overridden_get_hyperparams_final():
                hp = original_get_hyperparams()
                hp.update({
                    "max_depth": gene.get("max_depth"),
                    "learning_rate": gene.get("lr"),
                    "subsample": gene.get("sub"),
                    "colsample_bytree": gene.get("col"),
                    "reg_lambda": gene.get("lambda"),
                })
                return hp
                
            self.get_hyperparams = overridden_get_hyperparams_final
            try:
                self.train(X_full.iloc[:-n_ev], y_full.iloc[:-n_ev],
                           X_full.iloc[-n_ev:], y_full.iloc[-n_ev:])
            finally:
                self.get_hyperparams = original_get_hyperparams
            
            param_str = json.dumps(gene, sort_keys=True)
            gene_hash = hashlib.md5(param_str.encode()).hexdigest()[:12]
            
            self._save_swarm_champion_with_audit(total_oos_pnl, oos_log_gene, gene, df_full, len(folds), schema_hash, gene_hash=gene_hash)
            champions_promoted += 1

        if champions_promoted == 0:
            logger.warning("⚠️ Không có Champion nào được promote. Tất cả gene đều thất bại ở Outer Gate.")
        else:
            # S44-10 marker
            try:
                marker_path = "cache/models/.new_champion_ready"
                marker_data = {
                    "stream": f"{self.module_name}_{self.stream_name}",
                    "promoted_count": champions_promoted,
                    "promoted_at": str(pd.Timestamp.now()),
                }
                with open(marker_path, "w", encoding="utf-8") as _mf:
                    json.dump(marker_data, _mf)
                logger.info(f"[HOT-SWAP] Signal written: {marker_path} → engine will trigger inference for {champions_promoted} champions.")
            except Exception as _me:
                logger.warning(f"[HOT-SWAP] Khong the ghi marker: {_me}")
                
        # S44-9: DS Artifact (Correlation Matrix)
        if len(filtered_candidates) > 1 and len(val_preds_map) > 1:
            try:
                keys = list(val_preds_map.keys())
                n = len(keys)
                corr_matrix = np.zeros((n, n))
                for i in range(n):
                    for j in range(n):
                        if len(val_preds_map[keys[i]]) > 1 and len(val_preds_map[keys[i]]) == len(val_preds_map[keys[j]]):
                            corr_matrix[i, j] = np.corrcoef(val_preds_map[keys[i]], val_preds_map[keys[j]])[0, 1]
                        else:
                            corr_matrix[i, j] = 1.0 if i == j else 0.0
                            
                matrix_list = corr_matrix.tolist()
                with open("models_champion/swarm_correlation_matrix.json", "w") as f:
                    json.dump({
                        "stream": f"{self.module_name}_{self.stream_name}",
                        "timestamp": str(pd.Timestamp.now()),
                        "matrix": matrix_list,
                        "genes": [json.loads(k.split(":", 1)[1]) if ":" in k else k for k in keys]
                    }, f, indent=2)
            except Exception as e:
                logger.warning(f"Failed to generate correlation matrix: {e}")

        logger.info(f"Hoàn thành chuỗi tiến hóa SWARM! Time: {(_time.time() - _wall_start)/60:.1f}m")
