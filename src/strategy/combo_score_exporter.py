import os
import glob
import joblib
import pandas as pd
import json
import numpy as np
from typing import List

import logging
from src.strategy.feature_engineer import FeatureEngineer
logger = logging.getLogger("combo_score_exporter")
logger.setLevel(logging.INFO)

class ComboScoreExporter:
    def __init__(self, region: str = "MB"):
        self.region = region
        self.cache_dir = "cache/combo_scores"
        os.makedirs(self.cache_dir, exist_ok=True)
        self.fe = FeatureEngineer()
        
    def _find_base_models(self) -> List[str]:
        """Tìm tất cả các file champion models của Layer 1 dùng ModelRegistry SSoT hoặc fallback quét thư mục."""
        base_models = []
        try:
            from src.mlops.model_registry import ModelRegistry
            registry = ModelRegistry()
            modules = ["m1", "m2", "m3", "m4"]
            streams = ["match2", "top2", "match3", "top3"]
            import itertools
            for mod, st in itertools.product(modules, streams):
                path = registry.get_best_model_path(mod, st)
                if path and os.path.exists(path):
                    if not any(path.endswith(ext) for ext in [
                        ".jsonl", ".db", "_preprocessing.json", "_activation.json",
                        "_oos_audit.jsonl", "_pca_encoder.pkl", "_encode_maps.json", "_threshold.json"
                    ]):
                        if path not in base_models:
                            base_models.append(path)
        except Exception as e:
            logger.warning(f"ModelRegistry query failed: {e}")

        if base_models:
            return base_models

        # Fallback quét thư mục models_champion
        files = []
        for ext in ["*.json", "*.joblib", "*.ubj", "*.pkl"]:
            files.extend(glob.glob(os.path.join("models_champion", f"*_win_{ext}")))
            files.extend(glob.glob(os.path.join("models_champion", f"*{ext}")))
        
        # Lọc bỏ các file metadata và fallback macro_only
        exclude_exts = [
            "_threshold.json", "_encode_maps.json", "_golden.json", "_strategy.json", "_pnl_report.json",
            "_audit.json", "_xai_importance.json", "_calibration.json", "_equity_curve.json", "_pca_encoder.pkl",
            "_oos_audit.jsonl", "_preprocessing.json", "_activation.json"
        ]
        files = [f for f in set(files) if not any(f.endswith(ext) or ext in f for ext in exclude_exts) and "macro_only" not in f]
        
        valid_streams = ["match2", "top2", "match3", "top3"]
        best_models = {}
        
        for f in files:
            filename = os.path.basename(f)
            # ví dụ: MB_m1_match2_win_1234.json
            for st in valid_streams:
                if f"_{st}_" in filename:
                    try:
                        # Extract col_name (e.g. 'm1_match2')
                        parts = filename.split('_win_')
                        col_name = parts[0].replace("MB_", "").replace("MN_", "").replace("MT_", "")
                        # Extract PnL
                        pnl = int(parts[1].split(".")[0].split("_")[0]) if len(parts) > 1 else 0
                        
                        if col_name not in best_models or pnl > best_models[col_name][1]:
                            best_models[col_name] = (f, pnl)
                    except Exception:
                        pass
                    break
                    
        return [f for f, _ in best_models.values()]

    def export_historical_scores(self, start_date: str = None, days: int = None, infer_date: str = None) -> pd.DataFrame:
        """
        Dùng các mô hình Layer 1 để predict xác suất trên lịch sử.
        Mỗi mô hình sẽ tạo ra 1 cột feature cho Layer 2.
        
        Hỗ trợ start_date hoặc days tùy chỉnh, không cố định lookback.
        """
        logger.info(f"Bắt đầu export scores cho {self.region} (start_date={start_date}, days={days}, infer_date={infer_date})")
        
        # 1. Lấy Full Dataset
        import datetime
        if start_date is None:
            lookback_days = days if days is not None else 600
            start_date = (datetime.date.today() - datetime.timedelta(days=lookback_days)).isoformat()
            
        df_full = self.fe.build_dataset(region_code=self.region, start_date=start_date, use_cache=True, mode="all")
        if df_full.empty:
            logger.error("Dataset rỗng.")
            return pd.DataFrame()

        # Bổ sung 100 số của ngày inference nếu được yêu cầu
        if infer_date and (df_full.empty or infer_date not in df_full["date"].values):
            try:
                infer_dt = datetime.datetime.strptime(infer_date, "%Y-%m-%d")
                infer_lookback = (infer_dt - datetime.timedelta(days=35)).strftime("%Y-%m-%d")
                df_infer = self.fe.build_dataset(
                    region_code=self.region,
                    start_date=infer_lookback,
                    mode="inference",
                    forced_inference_date=infer_date,
                    use_cache=True
                )
                if df_infer is not None and not df_infer.empty:
                    df_infer_today = df_infer[df_infer["date"] == infer_date]
                    if not df_infer_today.empty:
                        df_full = pd.concat([df_full, df_infer_today], ignore_index=True)
                        logger.info(f"✅ Đã bổ sung 100 số của ngày inference {infer_date} vào L1 score dataset.")
            except Exception as _ie:
                logger.warning(f"⚠️ Không thể bổ sung inference row cho {infer_date}: {_ie}")
            
        base_models = self._find_base_models()
        if not base_models:
            logger.warning("Không tìm thấy model Layer 1 nào trong cache/models/ *_latest.pkl")
            return pd.DataFrame()
            
        # DataFrame lưu score, bắt đầu với date và number
        score_df = df_full[["date", "number"]].copy()
        
        # Xử lý categorical cols để predict
        X_infer = df_full.drop(columns=["date"], errors="ignore").copy()
        # Bỏ các cột target nếu có
        targets = ["match_2_hits", "is_top_2", "match_3_hits", "is_top_3", "combo_2_hits", "combo_3_hits"]
        for t in targets:
            if t in X_infer.columns:
                X_infer = X_infer.drop(columns=[t])
                
        # FIX: Không dùng pd.get_dummies() vì tạo one-hot schema khác với training (XGBoost dùng LabelEncoded numeric)
        # Giữ nguyên DataFrame gốc để apply encode_maps per-model (Keep original DF to apply model-specific encode_maps)

        # 2. Score với từng model
        for model_path in base_models:
            # Lấy tên cột (ví dụ: m1_match2)
            parts = os.path.basename(model_path).split('_win_')
            col_name = parts[0].replace("MB_", "").replace("MN_", "").replace("MT_", "")
            
            logger.info(f"Đang scoring với model: {col_name} ({model_path})")
            try:
                # Chuẩn bị DataFrame inference riêng cho model này (Prepare isolated infer DF for model)
                X_model_infer = X_infer.copy()

                # Áp dụng encode_maps nếu có file tương ứng (Apply model-specific label encodings)
                base_model_no_ext = os.path.splitext(model_path)[0]
                encode_map_path = f"{base_model_no_ext}_encode_maps.json"
                if os.path.exists(encode_map_path):
                    try:
                        with open(encode_map_path, "r", encoding="utf-8") as _f:
                            _encode_maps = json.load(_f)
                        for _col, _mapping in _encode_maps.items():
                            if _col in X_model_infer.columns:
                                X_model_infer[_col] = X_model_infer[_col].astype(str).map(_mapping).fillna(0).astype(float)
                    except Exception as _em_err:
                        logger.warning(f"Không thể áp dụng encode_maps cho {col_name}: {_em_err}")

                # Chuyển đổi các cột object/category còn lại sang float numeric, fillna(0.0)
                for _col in X_model_infer.columns:
                    if not pd.api.types.is_numeric_dtype(X_model_infer[_col]):
                        X_model_infer[_col] = pd.to_numeric(X_model_infer[_col], errors='coerce').fillna(0.0)

                # Sibling PCA Encoder loading (REC-33 / BUG-13 / F2-01 Schema Check)
                pca_path = f"{base_model_no_ext}_pca_encoder.pkl"
                if os.path.exists(pca_path):
                    try:
                        pca = joblib.load(pca_path)
                        if hasattr(pca, "transform"):
                            pca_feature_names = getattr(pca, "feature_names_in_", None)
                            if pca_feature_names is not None:
                                X_pca_df = X_model_infer.reindex(columns=list(pca_feature_names), fill_value=0.0)
                                X_num = X_pca_df.apply(pd.to_numeric, errors="coerce").fillna(0.0).values
                            else:
                                num_cols = [c for c in X_model_infer.columns if pd.api.types.is_numeric_dtype(X_model_infer[c])]
                                X_num = X_model_infer[num_cols].values
                            expected_n = getattr(pca, "n_features_in_", None)
                            if expected_n is not None and X_num.shape[1] != int(expected_n):
                                logger.warning(
                                    f"[COMBO-PCA-SCHEMA-MISMATCH] {col_name}: expected {expected_n} dims, got {X_num.shape[1]}; skipping PCA."
                                )
                            else:
                                pca_feats = pca.transform(X_num)
                                if hasattr(pca_feats, "shape"):
                                    n_dims = pca_feats.shape[1] if len(pca_feats.shape) > 1 else 1
                                    for dim_idx in range(n_dims):
                                        col_dim = f"pca_dim_{dim_idx}"
                                        X_model_infer[col_dim] = pca_feats[:, dim_idx] if len(pca_feats.shape) > 1 else pca_feats
                    except Exception as _pca_err:
                        logger.warning(f"Không thể nạp sibling PCA encoder cho {col_name}: {_pca_err}")

                if model_path.endswith(".json"):
                    import xgboost as xgb
                    model = xgb.Booster()
                    model.load_model(model_path)
                    
                    # Đọc feature names nếu có lưu
                    feats = model.feature_names
                    if feats is not None:
                        X_input = X_model_infer.reindex(columns=feats, fill_value=0.0)
                    else:
                        X_input = X_model_infer
                        
                    # Chuyển đổi DataFrame sang DMatrix để dự báo
                    print(f"    -> [DEBUG] Creating DMatrix for {col_name}...")
                    dmatrix = xgb.DMatrix(X_input)
                    print(f"    -> [DEBUG] Predicting with XGBoost for {col_name}...")
                    preds = model.predict(dmatrix)
                    print(f"    -> [DEBUG] DONE Predicting for {col_name}!")
                else:
                    # Nếu là file .pkl hoặc .joblib
                    try:
                        from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                        model = HierarchicalWrapper.load_bundle(model_path)
                    except Exception:
                        model = joblib.load(model_path)
                        
                    # Get model features if available
                    feats = getattr(model, "feature_names_in_", None)
                    if feats is not None:
                        X_input = X_model_infer.reindex(columns=feats, fill_value=0.0)
                    else:
                        X_input = X_model_infer
                        
                    # BUG GAP FIX: Inject context cho HierarchicalWrapper trong Combo Exporter
                    if hasattr(model, 'set_predict_context') and 'number' in df_full.columns:
                        model.set_predict_context(df_full['number'].values.astype(int))
                        
                    print(f"    -> [DEBUG] Predicting with PKL/joblib model for {col_name}...")
                    if hasattr(model, "predict_proba"):
                        preds = model.predict_proba(X_input)
                        if getattr(preds, "ndim", 1) > 1 and preds.shape[1] > 1:
                            preds = preds[:, 1]
                    else:
                        preds = model.predict(X_input)
                    print(f"    -> [DEBUG] DONE Predicting for {col_name}!")
                    
                preds = np.asarray(preds, dtype=float).ravel()
                pred_std = float(np.std(preds))
                if len(preds) > 1 and pred_std < 0.005:
                    logger.warning(
                        f"[COMBO-SCORE-COLLAPSE] Variance of predictions for {col_name} collapsed: std={pred_std:.4f} < 0.005 — rejecting flat score column"
                    )
                    continue

                score_df[f"score_{col_name}"] = preds
            except Exception as e:
                logger.error(f"Lỗi scoring model {model_path}: {e}")
                
        # Bắt lỗi nếu vẫn không có cột score_ nào (tránh crash empty slice)
        score_cols = [c for c in score_df.columns if c.startswith("score_")]
        if not score_cols:
            logger.error("Không export được bất kỳ score nào. Kiểm tra lại model loading.")
            return pd.DataFrame()

        # 3. Save to Parquet
        print("    -> [DEBUG] Preparing to save Parquet...")
        out_path = os.path.join(self.cache_dir, "scores_history.parquet")
        try:
            print(f"    -> [DEBUG] Calling to_parquet on score_df ({score_df.shape})...")
            # Ép kiểu dữ liệu để cắt đứt liên kết bộ nhớ C++ của XGBoost
            for c in score_df.columns:
                if c.startswith("score_"):
                    score_df[c] = score_df[c].astype('float64')
                    
            # Thử lưu bằng fastparquet để tránh lỗi segfault của pyarrow
            try:
                score_df.to_parquet(out_path, index=False, engine="fastparquet")
            except Exception:
                score_df.to_parquet(out_path, index=False, engine="pyarrow")
                
            print("    -> [DEBUG] to_parquet SUCCESS!")
        except Exception as e:
            print(f"    -> [DEBUG] to_parquet FAILED: {e}")
            raise
            
        logger.info(f"Đã lưu ma trận scores Layer 1: {out_path} ({len(score_df)} rows, {len(score_df.columns)} cols)")
        print("    -> [DEBUG] Exiting export_historical_scores normally")
        return score_df

if __name__ == "__main__":
    exporter = ComboScoreExporter()
    exporter.export_historical_scores()
