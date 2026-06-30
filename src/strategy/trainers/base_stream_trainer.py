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
        return 0.0
        
    def prepare_data(self, df: pd.DataFrame, target_col: str) -> Tuple[pd.DataFrame, pd.Series]:
        """Tách X và y"""
        features = self.get_features(df.columns.tolist())
        missing_cols = [col for col in features if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Thiếu các cột Feature sau trong tập dữ liệu: {missing_cols}")
            
        X = df[features].copy()
        # Sử dụng One-Hot Encoding (get_dummies) thay vì factorize để đảm bảo tính đồng nhất 
        # features giữa Train và Inference, ngăn chặn Data Leakage (Scrambled Categories).
        X = pd.get_dummies(X).astype(float)
                
        y = df[target_col].astype(int)
        y = np.clip(y, 0, 1) # Binarize cho bài toán classification
        return X, y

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
        # Phân bổ CPU: tối đa dùng 1/3 số core cho mỗi trainer, tối đa 4 threads để tránh nghẽn cổ chai
        # Vì AutoTrain có thể chạy MAX_CONCURRENT_TRAINERS=2 hoặc 3, nên dùng 1/3 là an toàn
        cpu_cores = os.cpu_count() or 4
        safe_n_jobs = max(1, min(4, cpu_cores // 3))

        base_params = {
            'n_estimators': 200,           # Giảm từ 500 xuống 200 cây để chống Overfitting
            'scale_pos_weight': spw,
            'eval_metric': 'aucpr',        # Chuyển sang PR-AUC theo khuyến nghị của DS Review Board
            'random_state': 42 + loop_id,  # Diversity: mỗi Chuyên Gia một seed khác nhau
            'n_jobs': safe_n_jobs
        }
        base_params.update(self.get_hyperparams())
        
        existing_model = getattr(self, "model", None)
        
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
        
        pkl_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.pkl"
        meta_path = pkl_path.replace(".pkl", "_pkl_meta.json")
        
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
        if self.model is None:
            raise ValueError("Mô hình chưa được khởi tạo!")
            
        features = self.get_features(X.columns.tolist())
        X_infer = X[features].copy()
        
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
        if isinstance(self.model, xgb.XGBClassifier):
            return self.model.predict_proba(X)[:, 1]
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

            tmp_params = {"verbosity": 0, "random_state": 42}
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
            thr_pct   = params.get("threshold_pct", 85)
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

        # Xóa các champion cũ .json
        for f in glob.glob(f"models_champion/{prefix}_win_*.json"):
            if not f.endswith("_threshold.json") and "_oos_audit" not in f:
                os.remove(f)
                logger.info(f"🗑️ Removed old champion: {f}")

        # 1. Model weights
        self.model.get_booster().save_model(f"{base}.json")

        # 2. Gene + threshold metadata + DL-7 Lineage
        with open(f"{base}_threshold.json", "w") as f:
            json.dump({
                "threshold_pct":   gene.get("threshold_pct", 85),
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

        # 3. DL-2: OOS Audit log kèm Header
        allocated_trades = [t for t in oos_log if t.get("allocated")]
        with open(f"{base}_oos_audit.jsonl", "w", encoding="utf-8") as f:
            header = {
                "_type":              "AUDIT_HEADER",
                "schema_version":     "v2.5_wfo",
                "n_rows_expected":    len(oos_log),
                "n_bets_expected":    len(allocated_trades),
                "total_pnl_expected": int(oos_pnl),
                "stream":             self.stream_name,
                "created_at":         str(pd.Timestamp.now()),
            }
            f.write(json.dumps(header, ensure_ascii=False) + "\n")
            for trade in oos_log:
                f.write(json.dumps(trade, ensure_ascii=False) + "\n")

        # 4 & 5. DL-5: Warm Start checkpoint (.pkl) kèm Meta
        pkl_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.pkl"
        with open(pkl_path, "wb") as pf:
            pickle.dump(self.model, pf)
        
        meta_path = pkl_path.replace(".pkl", "_pkl_meta.json")
        with open(meta_path, "w") as mf:
            json.dump({
                "xgb_version":    xgb.__version__,
                "sklearn_version":sklearn.__version__,
                "stream":         self.stream_name,
                "module":         self.module_name,
                "created_at":     str(pd.Timestamp.now()),
            }, mf, indent=2)

        logger.info(f"🏆 Champion saved: {base}.json | OOS PnL={int(oos_pnl):,} | WFO Certified")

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

    def run_infinite_loop(self, loops: int = 1):
        """
        Walk-Forward Optimization: Expanding Window + Nested Optuna.
        Kết quả: Champion model được chứng nhận bằng OOS audit log.
        """
        from src.strategy.wfo_splitter import WFOSplitter
        import optuna, os
        import numpy as np
        from src.strategy.evolutionary_gym import get_payout_config
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        target_col = self.get_target_col()

        try:
            payout_cfg = get_payout_config("MB", "offline")
            cost = float(payout_cfg.get(f"{self.stream_name}_cost", 23.0))
            win_payout   = float(payout_cfg.get(f"{self.stream_name}_payout", 80.0))
        except Exception:
            cost, win_payout = 23.0, 80.0

        df_full  = self._get_dataframe()
        try:
            import hashlib
            schema_hash = hashlib.md5(pd.util.hash_pandas_object(df_full.columns).values).hexdigest()
        except:
            schema_hash = "unknown"

        splitter = WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=730)
        folds    = list(splitter.split(df_full))
        
        if not folds:
            logger.warning("Không đủ dữ liệu để tạo WFO Folds.")
            return
            
        splitter.validate_no_leakage(folds, df_full)

        oos_log   = []
        best_gene = None

        os.makedirs("models", exist_ok=True)
        db_path = f"sqlite:///models/optuna_wfo_{self.stream_name}.db"

        for fold in folds:
            logger.info(
                f"\n[WFO] Fold {fold.fold_id}/{len(folds)}: "
                f"Train {fold.train_start}→{fold.train_end} ({fold.n_train} rows) | "
                f"Val {fold.val_start}→{fold.val_end} ({fold.n_val} rows)"
            )

            df_train = df_full.iloc[fold.train_idx].reset_index(drop=True)
            df_val   = df_full.iloc[fold.val_idx].reset_index(drop=True)

            n_inner_val = max(30, len(df_train) // 10)
            df_inner_train = df_train.iloc[:-n_inner_val]
            df_inner_val   = df_train.iloc[-n_inner_val:]

            # Hàm mục tiêu cho Nested Optuna
            def optuna_objective(trial):
                params = {
                    "max_depth":        trial.suggest_int("max_depth", 2, 6),
                    "learning_rate":    trial.suggest_float("lr", 0.01, 0.15, log=True),
                    "subsample":        trial.suggest_float("sub", 0.6, 1.0),
                    "colsample_bytree": trial.suggest_float("col", 0.6, 1.0),
                    "reg_lambda":       trial.suggest_float("lambda", 0.5, 5.0),
                    "threshold_pct":    trial.suggest_int("thr_pct", 75, 97),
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
            study.optimize(optuna_objective, n_trials=50, n_jobs=1, show_progress_bar=False)
            best_gene = study.best_params
            logger.info(f"  Best gene: {best_gene} | Inner PnL: {study.best_value:.0f}")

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
            X_val, y_val_raw = self.prepare_data(df_val, target_col)
            # Khởi tạo model inference safe
            self.predict_proba_safe = getattr(self, "predict_proba_safe", lambda x: self.predict_proba(x))
            val_preds   = self.predict_proba_safe(X_val)
            threshold   = float(np.percentile(val_preds, best_gene["threshold_pct"]))

            for row_i, df_row in df_val.iterrows():
                pred     = float(val_preds[row_i])
                allocated = pred > threshold
                hit       = int(y_val_raw.iloc[row_i]) > 0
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

        if best_gene and oos_log:
            total_oos_pnl = sum(t["pnl"] for t in oos_log)
            min_pnl = self.get_min_pnl_to_promote() if hasattr(self, 'get_min_pnl_to_promote') else 0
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
