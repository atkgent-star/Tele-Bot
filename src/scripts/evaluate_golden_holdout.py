import sys
import io
import os

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import glob
import json
import logging
from datetime import datetime, timedelta
import pandas as pd
import xgboost as xgb

from src.strategy.feature_engineer import FeatureEngineer
from src.data.database import SessionLocal, DailyDraw

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

def evaluate_all_champions():
    logger.info("🚀 Bắt đầu đánh giá Golden Holdout (Live Trade) cho các Champion Models...")
    
    # 1. Lấy danh sách champion
    champions = glob.glob("models_champion/MB_*_win_*.json")
    champions = [c for c in champions if "_threshold" not in c and "_oos_audit" not in c and "_golden" not in c]
    
    if not champions:
        logger.warning("Không tìm thấy Champion Models nào.")
        return

    # 2. Xác định ngày Live Trade (15 ngày qua)
    db = SessionLocal()
    try:
        draws = db.query(DailyDraw).order_by(DailyDraw.date.desc()).limit(16).all()
        if not draws:
            logger.warning("Không có dữ liệu DailyDraw.")
            return
        draws = draws[::-1] # Cũ đến mới
        start_date = draws[0].date
        end_date = draws[-1].date
    finally:
        db.close()
        
    logger.info(f"📅 Vùng mù (Blind Trade) cần đánh giá: {start_date} -> {end_date}")

    # 3. Build Feature Matrix cho vùng mù
    fe = FeatureEngineer()
    # Dùng use_cache=False để đảm bảo lấy data mới nhất
    df_features = fe.build_dataset(region_code="MB", use_cache=False)
    df_blind = df_features[(df_features['date'] >= start_date) & (df_features['date'] <= end_date)].copy()
    
    if df_blind.empty:
        logger.warning("Không có feature data trong vùng mù.")
        return
        
    dates_in_blind = sorted(df_blind['date'].unique().tolist())
    logger.info(f"Nạp thành công {len(dates_in_blind)} ngày feature data.")

    from src.strategy.evolutionary_gym import get_payout_config
    payouts = get_payout_config("MB", "offline")

    # 4. Duyệt qua từng Champion và đánh giá
    for path in champions:
        logger.info(f"\n🔍 Đánh giá: {os.path.basename(path)}")
        
        # Lấy threshold
        threshold_path = path.replace(".json", "_threshold.json")
        threshold_pct = 0.85
        if os.path.exists(threshold_path):
            try:
                with open(threshold_path, "r", encoding="utf-8") as f:
                    th_data = json.load(f)
                    threshold_pct = th_data.get("threshold_pct", 0.85)
                    # Normalize: file lưu dạng phần trăm (97) → quantile cần tỷ lệ (0.97)
                    if threshold_pct > 1:
                        threshold_pct = threshold_pct / 100.0
            except:
                pass
                
        # Phân tích Taxonomy
        name = os.path.basename(path).lower()
        if "match2" in name: 
            stream = "match2"
            prob_col = "match_2_hits"
        elif "top2" in name: 
            stream = "top2"
            prob_col = "is_top_3"
        elif "combo2" in name:
            stream = "combo2"
            prob_col = "combo_2_hits"
        else:
            stream = "match2"
            prob_col = "match_2_hits"
            
        reward = payouts.get(f"{stream}_payout", 0)
        cost = payouts.get(f"{stream}_cost", 0)
        
        # Load Model
        try:
            booster = xgb.Booster()
            booster.load_model(path)
        except Exception as e:
            logger.error(f"Lỗi nạp mô hình: {e}")
            continue
            
        # Predict
        drop_cols = ['date', 'number', 'match_2_hits', 'match_3_hits', 'is_top_3', 'combo_2_hits', 'combo_3_hits']
        X = df_blind.drop(columns=[c for c in drop_cols if c in df_blind.columns])
        
        # Check encoding map
        encode_map_path = os.path.join(os.path.dirname(path), "_encode_maps.json")
        if os.path.exists(encode_map_path):
            with open(encode_map_path, 'r', encoding='utf-8') as f:
                encode_maps = json.load(f)
            for col, mapping in encode_maps.items():
                if col in X.columns:
                    X[col] = X[col].map(mapping).fillna(-1).astype(int)
                    
        # Căn chỉnh Feature: Đảm bảo bộ dữ liệu có ĐÚNG và ĐỦ các cột mà Model cần
        expected_cols = booster.feature_names
        if expected_cols:
            if 'year' in expected_cols and 'year' not in X.columns:
                if 'date' in df_blind.columns:
                    X['year'] = pd.to_datetime(df_blind['date']).dt.year.astype('int16')
                else:
                    X['year'] = 2026
            
            # Thêm các cột model cần nhưng X chưa có
            for col in expected_cols:
                if col not in X.columns:
                    X[col] = 0
            
            # Cắt bỏ các cột thừa và giữ đúng thứ tự
            X = X[expected_cols]
                    
        # Đảm bảo TẤT CẢ các cột dạng chữ còn sót lại đều được ép sang Category cho XGBoost
        for col in X.columns:
            if X[col].dtype == 'object' or X[col].dtype.name in ['string', 'str']:
                X[col] = X[col].astype('category')
                    
        dmatrix = xgb.DMatrix(X, enable_categorical=True)
        probas = booster.predict(dmatrix)
        df_blind['proba'] = probas
        
        total_pnl = 0
        total_bets = 0
        total_wins = 0
        
        # Đánh giá từng ngày
        for current_date in dates_in_blind:
            df_day = df_blind[df_blind['date'] == current_date]
            if df_day.empty: continue
            
            # Tính ngưỡng threshold
            series_prob = df_day['proba']
            th_value = series_prob.quantile(threshold_pct)
            signals = df_day[df_day['proba'] >= th_value]
            
            for _, row in signals.iterrows():
                num = str(row['number']).zfill(2)
                
                # Check hit 
                is_hit = False
                hits_count = 0
                if prob_col in df_day.columns:
                    hits_count = row[prob_col]
                    is_hit = hits_count > 0
                
                total_bets += 1
                if is_hit:
                    total_wins += 1
                    total_pnl += (reward * hits_count) - cost
                else:
                    total_pnl -= cost
                    
        # Lưu kết quả Golden Holdout
        win_rate = round((total_wins / max(1, total_bets)) * 100, 2)
        golden_stats = {
            "pnl": total_pnl,
            "n_bets": total_bets,
            "n_wins": total_wins,
            "win_rate": win_rate,
            "date_range": f"{start_date} → {end_date}"
        }
        
        out_path = path.replace(".json", "_golden.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(golden_stats, f, indent=4, ensure_ascii=False)
            
        logger.info(f"   => PnL: {total_pnl:,} | Win Rate: {win_rate}% | Bets: {total_bets}")
        
    logger.info("✅ Hoàn tất đánh giá Golden Holdout.")

if __name__ == "__main__":
    evaluate_all_champions()
