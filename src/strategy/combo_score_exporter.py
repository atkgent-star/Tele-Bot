import os
import glob
import joblib
import pandas as pd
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
        # Ưu tiên load file JSON trước, sau đó là PKL
        files = glob.glob("models_champion/*_win_*.json") + glob.glob("models_champion/*_win_*.pkl")
        # Lọc bỏ các file threshold
        files = [f for f in files if not f.endswith("_threshold.json")]
        
        valid_streams = ["match2", "top2", "match3", "top3"]
        base_models = []
        for f in files:
            filename = os.path.basename(f)
            # ví dụ: MB_m1_match2_win_1234.json
            for st in valid_streams:
                if f"_{st}_" in filename:
                    base_models.append(f)
                    break
        return base_models

    def export_historical_scores(self) -> pd.DataFrame:
        """
        Dùng các mô hình Layer 1 để predict xác suất trên toàn bộ lịch sử.
        Mỗi mô hình sẽ tạo ra 1 cột feature cho Layer 2.
        """
        logger.info(f"Bắt đầu export scores cho {self.region}")
        
        # 1. Lấy Full Dataset
        df_full = self.fe.build_dataset(region_code=self.region, use_cache=True)
        if df_full.empty:
            logger.error("Dataset rỗng.")
            return pd.DataFrame()
            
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
                
        # factorize
        import pandas as pd
        for col in X_infer.columns:
            if not pd.api.types.is_numeric_dtype(X_infer[col]):
                X_infer[col] = pd.factorize(X_infer[col])[0].astype(float)
                
        # 2. Score với từng model
        for model_path in base_models:
            # Lấy tên cột (ví dụ: m1_match2)
            parts = os.path.basename(model_path).split('_win_')
            col_name = parts[0].replace("MB_", "").replace("MN_", "").replace("MT_", "")
            
            logger.info(f"Đang scoring với model: {col_name} ({model_path})")
            try:
                if model_path.endswith(".json"):
                    import xgboost as xgb
                    model = xgb.Booster()
                    model.load_model(model_path)
                    
                    # Chuyển đổi DataFrame sang DMatrix để dự báo
                    dmatrix = xgb.DMatrix(X_infer)
                    preds = model.predict(dmatrix)
                else:
                    model = joblib.load(model_path)
                    # Get model features if available
                    feats = getattr(model, "feature_names_in_", None)
                    if feats is not None:
                        available_feats = [f for f in feats if f in X_infer.columns]
                        X_input = X_infer[available_feats]
                    else:
                        X_input = X_infer
                    preds = model.predict_proba(X_input)[:, 1]
                    
                score_df[f"score_{col_name}"] = preds
            except Exception as e:
                logger.error(f"Lỗi scoring model {model_path}: {e}")
                
        # Bắt lỗi nếu vẫn không có cột score_ nào (tránh crash empty slice)
        score_cols = [c for c in score_df.columns if c.startswith("score_")]
        if not score_cols:
            logger.error("Không export được bất kỳ score nào. Kiểm tra lại model loading.")
            return pd.DataFrame()

        # 3. Save to Parquet
        out_path = os.path.join(self.cache_dir, "scores_history.parquet")
        score_df.to_parquet(out_path, index=False)
        logger.info(f"Đã lưu ma trận scores Layer 1: {out_path} ({len(score_df)} rows, {len(score_df.columns)} cols)")
        
        return score_df

if __name__ == "__main__":
    exporter = ComboScoreExporter()
    exporter.export_historical_scores()
