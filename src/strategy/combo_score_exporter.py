import os
import glob
import joblib
import pandas as pd
import json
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
        """Tìm tất cả các file champion models của Layer 1 trong models_champion."""
        files = glob.glob("models_champion/*_win_*.json") + glob.glob("models_champion/*_win_*.pkl")
        
        # Lọc bỏ các file metadata và fallback macro_only
        exclude_exts = [
            "_threshold.json", "_encode_maps.json", "_golden.json", "_strategy.json", "_pnl_report.json",
            "_audit.json", "_xai_importance.json", "_calibration.json", "_equity_curve.json", "_pca_encoder.pkl", "_oos_audit.jsonl"
        ]
        files = [f for f in files if not any(f.endswith(ext) or ext in f for ext in exclude_exts) and "macro_only" not in f]
        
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
                        pnl = int(parts[1].split(".")[0].split("_")[0])
                        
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
            lookback_days = days if days is not None else 180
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
                encode_map_path = model_path.replace(".json", "_encode_maps.json")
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
                    if X_model_infer[_col].dtype == object or str(X_model_infer[_col].dtype) == 'category':
                        X_model_infer[_col] = pd.to_numeric(X_model_infer[_col], errors='coerce').fillna(0.0)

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
                    # Nếu là file .pkl, khả năng cao là HierarchicalWrapper (chứa bundle dict)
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
                        
                    print(f"    -> [DEBUG] Predicting with PKL model for {col_name}...")
                    preds = model.predict_proba(X_input)[:, 1]
                    print(f"    -> [DEBUG] DONE Predicting for {col_name}!")
                    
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
