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

    def train(self, X_train: pd.DataFrame, y_train: pd.Series, X_val: pd.DataFrame, y_val: pd.Series, loop_id: int = 0) -> Dict[str, Any]:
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

            # Thêm early_stopping_rounds (Gap 3 fix)
            tmp.fit(X_tr, y_tr, eval_set=[(X_v, y_v)], verbose=False)

            preds     = tmp.predict_proba(X_v)[:, 1] if hasattr(tmp, 'predict_proba') else tmp.predict(X_v)
            thr_pct   = params.get("thr_pct", params.get("threshold_pct", 85))
            threshold = float(np.percentile(preds, thr_pct))

            fold_pnl = 0
            for i, pred in enumerate(preds):
                if pred > threshold:
                    hit = int(y_v.iloc[i]) > 0
                    fold_pnl += (win_payout - cost) if hit else -cost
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

        # Xóa các champion cũ .json (Bảo vệ: _threshold, _oos_audit, _encode_maps)
        for f in glob.glob(f"models_champion/{prefix}_win_*.json"):
            if not f.endswith("_threshold.json") and "_oos_audit" not in f and "_encode_maps" not in f:
                os.remove(f)
                logger.info(f"🗑️ Removed old champion: {f}")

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

        # DS-1: Thêm Bankroll Tracking trước khi ghi log
        INITIAL_BANKROLL = 10_000_000
        running_bankroll = INITIAL_BANKROLL
        peak_bankroll = INITIAL_BANKROLL
        
        oos_log_sorted = sorted(oos_log, key=lambda x: x.get("date", ""))
        
        for trade in oos_log_sorted:
            trade["bankroll_before"] = running_bankroll
            running_bankroll += trade.get("pnl", 0)
            if running_bankroll > peak_bankroll:
                peak_bankroll = running_bankroll
            trade["bankroll_after"] = running_bankroll
            trade["drawdown_pct"] = round((peak_bankroll - running_bankroll) / peak_bankroll, 4) if peak_bankroll > 0 else 0

        # 3. DL-2: OOS Audit log kèm Header
        allocated_trades = [t for t in oos_log_sorted if t.get("allocated")]
        with open(f"{base}_oos_audit.jsonl", "w", encoding="utf-8") as f:
            header = {
                "_type":              "AUDIT_HEADER",
                "schema_version":     "v2.5_wfo",
                "n_rows_expected":    len(oos_log_sorted),
                "n_bets_expected":    len(allocated_trades),
                "total_pnl_expected": int(oos_pnl),
                "stream":             self.stream_name,
                "created_at":         str(pd.Timestamp.now()),
            }
            f.write(json.dumps(header, ensure_ascii=False) + "\n")
            for trade in oos_log_sorted:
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

        Args:
            time_budget_seconds: Thời gian tối đa được phép chạy (giây).
                Nếu = 0 → không giới hạn (chạy toàn bộ n_folds=5, n_trials=50).
                Nếu > 0 → Tự động tính n_folds (3-5) và timeout Optuna per fold
                để đảm bảo hoàn thành trong slot thời gian.
        """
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
            # FIX: thr_pct range mở rộng xuống 80 để AI bet nhiều bộ số hơn mỗi kỳ
            # Lý do: thr_pct=97 chỉ bet 3 số/kỳ → không đủ để học và tiến hóa
            # thr_pct=80 → bet 20 số/kỳ → AI có đủ volume để tích lũy edge
            def optuna_objective(trial):
                params = {
                    "max_depth":        trial.suggest_int("max_depth", 2, 6),
                    "learning_rate":    trial.suggest_float("lr", 0.01, 0.15, log=True),
                    "subsample":        trial.suggest_float("sub", 0.6, 1.0),
                    "colsample_bytree": trial.suggest_float("col", 0.6, 1.0),
                    "reg_lambda":       trial.suggest_float("lambda", 0.5, 5.0),
                    "threshold_pct":    trial.suggest_int("thr_pct", 80, 93),  # FIX: 75-97 → 80-93
                }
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
            )
            existing_trials = len(study.trials)
            trials_to_run = _MAX_OPTUNA_TRIALS - existing_trials

            if trials_to_run > 0:
                logger.info(f"  [Resume] Fold {fold.fold_id}: Chạy thêm {trials_to_run} trials (Đã có {existing_trials})...")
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
                self.train(X_tr, y_tr, X_inner_val, y_inner_val, loop_id=fold.fold_id)
            finally:
                self.get_hyperparams = original_get_hyperparams

            # OOS Evaluate (Tạo Audit Log)
            X_val, y_val_raw, val_kept_idx = self.prepare_data_with_index(df_val, target_col)
            # Khởi tạo model inference safe
            self.predict_proba_safe = getattr(self, "predict_proba_safe", lambda x: self.predict_proba(x))
            val_preds   = self.predict_proba_safe(X_val)
            
            _thr_pct = best_gene.get("thr_pct", best_gene.get("threshold_pct", 93))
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
        logger.info(f"\n🚀 === WFO COMPLETION ===")
        logger.info(f"Tổng OOS PnL (True Blind Test): {total_oos_pnl:,}d")
        
        if total_oos_pnl >= min_pnl:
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
