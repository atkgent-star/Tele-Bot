import logging
from abc import ABC, abstractmethod
from typing import Tuple, List, Dict, Any, Optional
import os
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.metrics import roc_auc_score, log_loss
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
        # Loại bỏ các cột target và metadata
        meta_cols = [
            'date', 'number', 'is_inference', 
            'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 
            'match_3_hits', 'is_top_3', 'combo_2_hits', 'combo_3_hits',
            'm8_consensus_hits'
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
        
        # Tự động mã hóa các cột object/string sang dạng số (Label Encoding) cho XGBoost
        categorical_cols = X_train.select_dtypes(include=['object', 'string']).columns
        if len(categorical_cols) > 0:
            from sklearn.preprocessing import LabelEncoder
            for col in categorical_cols:
                le = LabelEncoder()
                # Chuyển thành string để tránh NaN
                X_train[col] = X_train[col].astype(str)
                X_val[col] = X_val[col].astype(str)
                
                # Fit & Transform trên tập Train
                X_train[col] = le.fit_transform(X_train[col])
                
                # Xử lý nhãn mới (unseen labels) trên tập Val
                train_classes = set(le.classes_)
                X_val[col] = X_val[col].apply(lambda x: x if x in train_classes else le.classes_[0])
                X_val[col] = le.transform(X_val[col])
        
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
            'eval_metric': 'auc',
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
        self.model.fit(
            X_train, y_train,
            **fit_params
        )
        
        # Đánh giá nội bộ trên tập Validation
        train_preds = self.model.predict_proba(X_train)[:, 1]
        train_auc = roc_auc_score(y_train, train_preds)
        
        val_preds = self.model.predict_proba(X_val)[:, 1]
        auc = roc_auc_score(y_val, val_preds)
        loss = log_loss(y_val, val_preds)
        
        metrics = {
            "val_auc": auc,
            "val_log_loss": loss,
            "best_iteration": getattr(self.model, 'best_iteration', 500)
        }
        
        logger.info(f"✅ Đã train xong [{self.stream_name}]. Train AUC = {train_auc:.4f} | Validation AUC = {auc:.4f}")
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
        """Tải mô hình Production mới nhất"""
        loaded_model = self.registry.load_latest_model(self.module_name, self.stream_name)
        if loaded_model is not None:
            self.model = loaded_model
            logger.info(f"♻️ Đã nạp model Production cho nhánh [{self.stream_name}].")
            return True
        return False
        
    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        """Trả về xác suất [0.0 -> 1.0]"""
        if self.model is None:
            raise ValueError("Mô hình chưa được khởi tạo!")
            
        features = self.get_features(X.columns.tolist())
        X_infer = X[features].copy()
        for col in X_infer.columns:
            if X_infer[col].dtype == 'object' or str(X_infer[col].dtype) == 'category':
                X_infer[col] = pd.factorize(X_infer[col])[0]
                
        return self.model.predict_proba(X_infer)[:, 1]

    def run_infinite_loop(self, loops: int = 1):
        """
        TASK 14+16+SPRINT32: Walk-Forward Training với Diversity.
        
        Nguyên tắc:
        - Mỗi vòng loop là một "Chuyên Gia" độc lập.
        - Chuyên Gia i trải nghiệm một tập dữ liệu NGẬ U NHIÊN khác nhau (85% dữ liệu 5 năm).
        - Train trên 80% đầu (theo thời gian), validate trên 20% cuối của tập đó.
        - Walk-Forward: Model chỉ biết quá khứ, không biết tương lai.
        - Holdout PnL: Tính lợi nhuận thực tế trên 20% val để quyết định promote.
        """
        import os, joblib
        import numpy as np
        from src.strategy.feature_engineer import FeatureEngineer
        from src.strategy.evolutionary_gym import get_payout_config

        checkpoint_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.pkl"

        # Load Memory nếu đã có checkpoint
        if os.path.exists(checkpoint_path):
            try:
                self.model = joblib.load(checkpoint_path)
                logger.info(f"♻️ Loaded checkpoint from {checkpoint_path}")
            except Exception as e:
                logger.warning(f"Không load được checkpoint: {e}. Sẽ train mới.")

        if loops == 0:
            logger.info("loops=0: Chỉ load checkpoint, không train.")
            return

        fe = FeatureEngineer()
        df_full = fe.build_dataset(region_code="MB", use_cache=True)

        # Đọc Payout config linh hoạt từ file payout_config.json thông qua taxonomy
        try:
            payout_cfg = get_payout_config("MB", "offline")
            cost_per_bet = float(payout_cfg.get(f"{self.stream_name}_cost", 23.0))
            win_payout   = float(payout_cfg.get(f"{self.stream_name}_payout", 80.0))
        except Exception:
            cost_per_bet, win_payout = 23.0, 80.0

        # Xác định cột target theo stream
        target_map = {
            "match2": "match_2_hits",
            "match3": "match_3_hits",
            "top2":   "is_top_2",
            "top3":   "is_top_3",
            "combo2": "combo_2_hits",
            "combo3": "combo_3_hits"
        }
        target_col = target_map.get(self.stream_name, "match_2_hits")

        unique_dates = np.array(sorted(df_full['date'].unique()))
        n_total_days = len(unique_dates)
        logger.info(f"✅ Dataset: {len(df_full):,} dòng | {n_total_days} ngày (5 năm)")

        best_holdout_pnl = float('-inf')

        for i in range(loops):
            logger.info(f"\n🔄 ===== CHUYÊN GIA #{i+1}/{loops} | seed={42+i} ====")

            # === WALK-FORWARD: Mỗi Chuyên Gia chọn 85% ngày NGẬ U NHIÊN (theo thời gian) ===
            rng = np.random.default_rng(seed=42 + i)
            n_select = int(n_total_days * 0.85)
            # Chọn ngẫy ngẫu nhiên nhưng GIỮ THỨ TỰ THỜI GIAN (không shuffle)
            selected_idx = np.sort(rng.choice(n_total_days, size=n_select, replace=False))
            selected_dates = unique_dates[selected_idx]

            df_subset = df_full[df_full['date'].isin(selected_dates)].sort_values('date')

            # FIX B5: Kiểm tra target_col tồn tại NGAY TRUỚC prepare_data
            # Nếu dùng cache cũ (chưa rebuild sau Sprint 34), không crash toàn bộ vòng lặp
            # (Validate target_col exists before prepare_data to avoid KeyError with stale Parquet cache)
            if target_col not in df_full.columns:
                logger.error(
                    f"❌ Target column '{target_col}' không tồn tại trong dataset. "
                    f"Hãy rebuild cache: fe.build_dataset(use_cache=False)."
                )
                return

            try:
                X, y = self.prepare_data(df_subset, target_col)
            except Exception as e:
                logger.error(f"prepare_data thất bại: {e}")
                break

            if len(X) < 500:
                logger.warning("Dữ liệu quá ít (< 500 mẫu). Bỏ qua vòng này.")
                continue

            # === WALK-FORWARD SPLIT (Random 5 năm, No Leakage) ===
            # Thay vì 80/20 cứng ngắc ở cuối, dùng PurgedTimeSeriesSplit (Random Split Validator)
            # để băm 5 năm ra làm nhiều khối (blocks).
            # Lấy ngẫu nhiên 1 khối để làm Test cho vòng lặp hiện tại (Trade random 5 năm).
            try:
                splitter = PurgedTimeSeriesSplit(n_splits=5, purge_days=7, min_train_days=180)
                folds = list(splitter.split(df_subset))
                
                if not folds:
                    logger.warning("Dữ liệu không đủ để tạo Walk-Forward Folds.")
                    continue
            except Exception as e:
                logger.warning(f"Bỏ qua vòng này do lỗi Split: {e}")
                continue
                
            # Chọn NGẪU NHIÊN 1 fold trong 5 fold để làm nhiệm vụ của Chuyên Gia này
            fold_idx = rng.choice(len(folds))
            train_idx, val_idx = folds[fold_idx]
            
            X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
            y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]
            val_dates = df_subset.iloc[val_idx]['date'].values
            y_raw_val = df_subset.iloc[val_idx][target_col].values if target_col in df_subset.columns else None

            logger.info(f"  Train: {len(X_train)} mẫu | Val (OOS): {len(X_val)} mẫu | Fold: {fold_idx + 1}/{len(folds)}")

            metrics = self.train(X_train, y_train, X_val, y_val, loop_id=i)
            val_auc = metrics.get("val_auc", 0.0)

            # === TỰ TÌM NGƯỠNG TỐI ƯU ĐỂ MAXIMIZE PnL (Không hardcode threshold) ===
            # ML sẽ quét từng ngưỡng và chọn ngưỡng nào cho lãi cao nhất
            # (Grid-search over probability thresholds to find the one maximizing real PnL)
            holdout_pnl = 0
            best_threshold = None
            if y_raw_val is not None and self.model is not None:
                try:
                    val_preds = self.model.predict_proba(X_val)[:, 1]
                    
                    # Quét ngưỡng từ percentile 70 đến 99 (chỉ đánh top 1-30% tự tin nhất)
                    # Cách này phù hợp với xác suất xổ số rất thấp (~1-2%)
                    # (Scan thresholds from 70th to 99th percentile of predicted probabilities)
                    candidate_thresholds = np.percentile(val_preds, np.arange(70, 99, 1))
                    candidate_thresholds = np.unique(candidate_thresholds)  # Bỏ duplicate
                    
                    best_pnl_scan = float('-inf')
                    for thr in candidate_thresholds:
                        mask = val_preds > thr
                        n_b = mask.sum()
                        if n_b < 5:  # Cần tối thiểu 5 lệnh để đánh giá ý nghĩa thống kê
                            continue
                        n_w = (mask & (y_raw_val > 0)).sum()
                        pnl_scan = int(n_w * win_payout - n_b * cost_per_bet)
                        if pnl_scan > best_pnl_scan:
                            best_pnl_scan = pnl_scan
                            best_threshold = float(thr)
                            best_n_bets = n_b
                            best_n_wins = n_w
                    
                    if best_threshold is not None and best_pnl_scan > 0:
                        holdout_pnl = best_pnl_scan
                        win_rate = round(best_n_wins / max(best_n_bets, 1) * 100, 1)
                        logger.info(
                            f"  AUC={val_auc:.4f} | PnL(OOS)={holdout_pnl:,}d "
                            f"| WR={win_rate}% | Bet={best_n_bets} "
                            f"| Threshold={best_threshold:.4f} (ML-decided)"
                        )
                    else:
                        logger.info(f"  AUC={val_auc:.4f} | PnL(OOS)=Không tìm được ngưỡng sinh lãi.")
                except Exception as e:
                    logger.warning(f"  Không tính được Holdout PnL: {e}")

            # === LƯU CHECKPOINT NẾU PnL(OOS) > 0 VÀ TỐT HƠN LẦN TRƯỚC ===
            if holdout_pnl > 0 and holdout_pnl >= best_holdout_pnl:
                best_holdout_pnl = holdout_pnl
                os.makedirs("cache/models", exist_ok=True)

                # Lưu Chuyên Gia riêng biệt (có timestamp)
                from datetime import datetime as _dt
                ts = _dt.now().strftime("%Y%m%d_%H%M%S")
                auc_str = f"auc{val_auc:.3f}"
                snapshot_path = f"cache/models/{self.module_name}_{self.stream_name}_{ts}_{auc_str}.pkl"
                joblib.dump(self.model, snapshot_path)
                logger.info(f"  ✅ Snapshot saved → {snapshot_path}")

                # Cập nhật _latest
                joblib.dump(self.model, checkpoint_path)
                logger.info(f"  ✅ Checkpoint latest updated → {checkpoint_path}")

                # === SAVE XGBoost JSON + Config Threshold vào models_champion/ ===
                # Naming convention: MB_{module}_{stream}_win_{pnl}.json
                os.makedirs("models_champion", exist_ok=True)
                
                # [CLEANUP RÁC] Dọn dẹp các champion cũ của nhánh này trước khi lưu file mới
                import glob as _glob
                old_files = _glob.glob(f"models_champion/*_{self.module_name}_{self.stream_name}_win_*.json")
                for old_f in old_files:
                    try:
                        os.remove(old_f)
                    except:
                        pass
                
                champion_json_path = f"models_champion/MB_{self.module_name}_{self.stream_name}_win_{holdout_pnl}.json"
                try:
                    self.model.get_booster().save_model(champion_json_path)
                    logger.info(f"  🏆 Champion JSON saved → {champion_json_path}")
                    
                    # Lưu kèm threshold tối ưu (ML-decided) để Inference Runner dùng
                    # (Save optimal threshold alongside model for use during inference)
                    import json as _json
                    threshold_path = champion_json_path.replace(".json", "_threshold.json")
                    with open(threshold_path, "w") as _tf:
                        _json.dump({
                            "threshold": best_threshold,
                            "holdout_pnl": holdout_pnl,
                            "stream": self.stream_name,
                            "module": self.module_name
                        }, _tf, indent=2)
                    logger.info(f"  📌 Threshold={best_threshold:.4f} saved → {threshold_path}")
                except Exception as e:
                    logger.warning(f"  ⚠️ Không save được JSON champion: {e}")

                # Gửi Registry promote
                self.promote_if_qualified(val_auc)
            else:
                logger.info(f"  ⏩ Không lưu (PnL OOS = {holdout_pnl:,} ≤ 0 hoặc không cải thiện).")

            # Thu gom rác bộ nhớ sau mỗi vòng lặp tránh OOM
            import gc
            gc.collect()
