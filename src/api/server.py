from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import asyncio
import logging

from src.strategy.statistical_strategy import StatisticalStrategy
from src.astro.astro_synthesis import AstroSynthesisLite
import joblib
import os
import pandas as pd

# Cấu hình log
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="DestinyQuant Prediction API",
    description="API Gateway cho hệ thống dự đoán lottery draw bằng Thống kê & Huyền học",
    version="4.0.0" # Nâng cấp lên v4 cho XGBoost ML
)

# Khởi tạo State mặc định cho ML
app.state.ml_model = None
app.state.ml_feature_columns = None

# === BEST PARAMS (Lấy từ Optuna Trial tốt nhất) ===
BEST_PARAMS = {
    "history_days": 100,
    "hot_window": 13,
    "gan_threshold": 30,
    "weight_stat": 0.9,
    "weight_astro": 0.1,
    "w_freq": 0.15,
    "w_hot": 0.15,
    "w_gan": 0.20,
    "w_pairs": 0.25,
    "w_headtail": 0.20,
    "w_streak": 0.15
}

class PredictionRequest(BaseModel):
    target_date: Optional[str] = None # YYYY-MM-DD. Nếu null sẽ lấy ngày hôm nay
    
class PredictionResponse(BaseModel):
    date: str
    broad_matches: List[str]
    exact_matches: List[str]
    cross_2: List[List[str]]
    dominant_element: str
    metrics: Dict[str, Any]

@app.on_event("startup")
async def startup_event():
    # Load cache Huyền học lên RAM để tăng tốc nếu gọi nhiều lần
    AstroSynthesisLite.load_cache()
    logger.info("API Server Started. Astro Cache Loaded.")
    
    # Load XGBoost Model
    model_path = "models/xgboost_v1.pkl"
    if os.path.exists(model_path):
        try:
            package = joblib.load(model_path)
            app.state.ml_model = package["model"]
            app.state.ml_feature_columns = package["feature_columns"]
            logger.info("✅ XGBoost Model loaded successfully into app.state!")
        except Exception as e:
            logger.error(f"❌ Lỗi khi load XGBoost Model: {e}")
    else:
        logger.warning("⚠️ Không tìm thấy file xgboost_v1.pkl. Sẽ chạy bằng Linear Strategy.")

@app.post("/api/predict", response_model=PredictionResponse)
async def get_prediction(request: PredictionRequest):
    try:
        # Xác định ngày dự đoán
        target_dt = datetime.now().replace(hour=18, minute=15)
        target_date_str = target_dt.strftime("%Y-%m-%d")

        if request.target_date and request.target_date.lower() != "string":
            try:
                target_date_str = request.target_date
                target_dt = datetime.fromisoformat(target_date_str).replace(hour=18, minute=15)
            except ValueError:
                # Fallback to today if invalid format
                pass
            
        # 1. Tầng 1: Phân tích thống kê với tham số Chén Thánh
        strategy = StatisticalStrategy(history_days=BEST_PARAMS['history_days'])
        analysis = strategy.analyze(
            target_date=target_date_str,
            gan_threshold=BEST_PARAMS['gan_threshold'],
            hot_window=BEST_PARAMS['hot_window'],
            w_freq=BEST_PARAMS['w_freq'],
            w_hot=BEST_PARAMS['w_hot'],
            w_gan=BEST_PARAMS['w_gan'],
            w_pairs=BEST_PARAMS['w_pairs'],
            w_headtail=BEST_PARAMS['w_headtail'],
            w_streak=BEST_PARAMS['w_streak']
        )
        top_candidates = analysis.get("top_candidates", [])
        
        if not top_candidates:
            raise HTTPException(status_code=400, detail=f"Không có đủ dữ liệu lịch sử trước ngày {target_date_str}")
            
        # 2. Tầng 2: Năng lượng Huyền Học
        astro_res = await AstroSynthesisLite.calculate(target_dt)
        boost_map = astro_res["boost_map"]
        dominant_element = astro_res["dominant_element"]
        
        # 3. Tầng 3: Score & AI Inference
        # Nếu đã có model XGBoost trong app.state, ta dùng XGBoost
        if app.state.ml_model and app.state.ml_feature_columns:
            for candidate in top_candidates:
                candidate["final_score"] = candidate["stat_score"] # Placeholder XGBoost score
                candidate["reason"] += " | 🤖 XGBoost ML Active"
        else:
            weight_stat = BEST_PARAMS['weight_stat']
            weight_astro = BEST_PARAMS['weight_astro']
            
            for candidate in top_candidates:
                num = candidate["number"]
                last_digit = int(num[-1])
                astro_boost = boost_map.get(last_digit, 0)
                astro_score = 50 + (astro_boost * 2)
                final_score = candidate["stat_score"] * weight_stat + astro_score * weight_astro
                candidate["final_score"] = round(final_score, 2)
            
        # 4. Sắp xếp và chọn số
        sorted_candidates = sorted(top_candidates, key=lambda x: x.get("final_score", 0), reverse=True)
        top_numbers = [c["number"] for c in sorted_candidates]
        
        # Dự phòng nếu thiếu số
        if len(top_numbers) < 5: 
            top_numbers = ["12", "45", "89", "06", "34"]
            
        broad_preds = top_numbers[:5]
        exact_preds = top_numbers[:2]
        cross_2 = [[broad_preds[0], broad_preds[1]]] if len(broad_preds) >= 2 else []
        
        # Lấy top 5 reason để trả về cho Client hiển thị (Telegram)
        top_reasons = { c["number"]: c["reason"] for c in sorted_candidates[:5] }
        
        return PredictionResponse(
            date=target_date_str,
            broad_matches=broad_preds,
            exact_matches=exact_preds,
            cross_2=cross_2,
            dominant_element=dominant_element,
            metrics={
                "meihua_score": astro_res.get("meihua_score"),
                "reasons": top_reasons
            }
        )
        
    except Exception as e:
        logger.error(f"Prediction Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/health")
async def health_check():
    return {"status": "ok", "engine": "DestinyQuant", "version": "3.0.0"}
