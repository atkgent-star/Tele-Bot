import sys
import io
import os
import glob
import xgboost as xgb
import pandas as pd
import numpy as np
from datetime import datetime
from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.evolutionary_gym import PAYOUT_CONFIG

# Ép stdout ra UTF-8
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Helper: Lấy model JSON có PnL cao nhất trong thư mục theo tiền tố (Prefix)
def load_best_model(prefix):
    files = glob.glob(f"models/{prefix}_win_*.json")
    if not files:
        return None
    
    # Rút trích số PnL từ tên file để tìm con to nhất
    # Ví dụ: xgb_ensemble_v2_win_2589000.json -> 2589000
    best_file = max(files, key=lambda f: int(f.split("_win_")[-1].split(".json")[0]))
    
    model = xgb.Booster()
    model.load_model(best_file)
    print(f"✅ Đã nạp thành công: {os.path.basename(best_file)}")
    return model

def adapt_dmatrix_for_model(X: pd.DataFrame, model: xgb.Booster) -> xgb.DMatrix:
    """
    Adapter Pattern: Ánh xạ cấu trúc dữ liệu mới (Taxonomy + 9 Features mới) 
    về lại đúng chuẩn dữ liệu mà Model cũ đã học để tránh lỗi Feature Mismatch.
    """
    if not model:
        return None
        
    expected_features = model.feature_names
    if not expected_features:
        return xgb.DMatrix(X)
        
    X_adapted = X.copy()
    
    # Ánh xạ từ Taxonomy mới (Tiếng Anh) về lại tên Tiếng Việt cũ
    rename_map = {
        'is_lo_roi': 'is_drop',
        'lo_roi_count': 'drop_count',
        'lo_hits': 'match_2_hits',
        'lo_hits_next_3_days': 'match_2_hits_next_3_days',
        'is_de': 'is_top_2'
    }
    
    for old_col, new_col in rename_map.items():
        if new_col in X_adapted.columns:
            X_adapted[old_col] = X_adapted[new_col]
            
    # Chỉ giữ lại đúng những cột mà Model cũ cần, thiếu thì điền 0
    final_cols = []
    for col in expected_features:
        if col in X_adapted.columns:
            final_cols.append(X_adapted[col])
        else:
            final_cols.append(pd.Series(0, index=X_adapted.index, name=col))
            
    X_final = pd.concat(final_cols, axis=1)
    return xgb.DMatrix(X_final)

def main():
    print("="*60)
    print("🚀 KHỞI ĐỘNG ML INFERENCE RUNNER (8 LUỒNG + PA1 FALLBACK)")
    print("="*60)
    
    # 1. NẠP CÁC MÔ HÌNH XỊN NHẤT
    print("📥 Quét thư mục models/ để tìm các nhà vô địch...")
    model_lo2 = load_best_model("xgb_lo2")
    model_khung3 = load_best_model("xgb_khung3")
    model_ensemble = load_best_model("xgb_ensemble_v2")
    model_de = load_best_model("xgb_de")
    model_xien = load_best_model("xgb_xien")
    model_3cang = load_best_model("xgb_3cang")
    
    if not model_ensemble:
        print("❌ CRITICAL ERROR: Không tìm thấy model Ensemble! Xin hãy chạy Trainer trước.")
        return

    # 2. CHUẨN BỊ DATA MỘT LẦN DUY NHẤT
    print("\n⏳ Đang trích xuất Ma trận Đặc trưng (Feature Matrix) 5 năm lịch sử...")
    fe = FeatureEngineer()
    df_raw = fe.build_dataset(region_code="MB")
    
    # Lấy các cột X (Drop các cột target theo Taxonomy mới)
    X_raw = df_raw.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner'], errors='ignore')
    X = pd.get_dummies(X_raw)
    
    # 3. DỰ ĐOÁN ĐỒNG LOẠT (Tương thích ngược với cả Model cũ & mới)
    print("⚡ Đang chạy Suy luận AI (Inference) qua Adapter Tương Thích Ngược...")
    
    df_raw['proba_lo2'] = model_lo2.predict(adapt_dmatrix_for_model(X, model_lo2)) if model_lo2 else 0
    df_raw['proba_khung3'] = model_khung3.predict(adapt_dmatrix_for_model(X, model_khung3)) if model_khung3 else 0
    df_raw['proba_ensemble'] = model_ensemble.predict(adapt_dmatrix_for_model(X, model_ensemble)) if model_ensemble else 0
    df_raw['proba_de'] = model_de.predict(adapt_dmatrix_for_model(X, model_de)) if model_de else 0
    
    # Ngưỡng (Threshold) giả định (Tốt nhất nên lấy từ DB nhưng ta hardcode an toàn ở 0.33)
    THRESHOLD = 0.33
    
    # Bảng lưu kết quả tài chính
    bankroll = {
        "lo2": 10000000,
        "khung3": 10000000,
        "ensemble": 10000000,
        "de": 10000000,
        "xien2_pa1": 10000000,
        "3cang_pa1": 10000000
    }
    
    stats = {k: {"bets": 0, "wins": 0} for k in bankroll.keys()}
    config = PAYOUT_CONFIG["MB"]
    
    dates = sorted(df_raw['date'].unique())
    print(f"🗓️ Bắt đầu mô phỏng Walk-Forward qua {len(dates)} ngày...")
    
    for date_str in dates:
        day_data = df_raw[df_raw['date'] == date_str]
        
        # Lấy Kết quả thực tế (Theo Taxonomy mới)
        hits_lo = day_data['match_2_hits'].values
        hits_k3 = day_data.get('match_2_hits_next_3_days', day_data['match_2_hits']).values
        hits_de = day_data['is_top_2'].values
        numbers = day_data['number'].values
        
        # --- LUỒNG 1: LÔ 2 SỐ (AI TRỰC TIẾP) ---
        if model_lo2:
            preds_lo2 = day_data['proba_lo2'].values >= THRESHOLD
            for i, is_bet in enumerate(preds_lo2):
                if is_bet:
                    stats["lo2"]["bets"] += 1
                    bankroll["lo2"] -= config["lo_cost"]
                    if hits_lo[i] > 0:
                        stats["lo2"]["wins"] += 1
                        bankroll["lo2"] += hits_lo[i] * config["lo_payout"]
                        
        # --- LUỒNG 2: LÔ KHUNG 3 NGÀY (AI TRỰC TIẾP) ---
        if model_khung3:
            preds_k3 = day_data['proba_khung3'].values >= THRESHOLD
            for i, is_bet in enumerate(preds_k3):
                if is_bet:
                    stats["khung3"]["bets"] += 1
                    bankroll["khung3"] -= config["lo_cost"] * 3 # Ứng 3 ngày
                    if hits_k3[i] > 0:
                        stats["khung3"]["wins"] += 1
                        bankroll["khung3"] += hits_k3[i] * config["lo_payout"]
                        
        # --- LUỒNG 3: ENSEMBLE VẬN LÝ (AI TRỰC TIẾP) ---
        # Ensemble có thêm màng lọc Bát Tự (Trong code gốc `trainer_ensemble.py` đã có hàm lọc)
        # Tạm thời ta lấy xác suất từ Model (được train trên tập đã lọc)
        top_ensemble = day_data.sort_values(by='proba_ensemble', ascending=False).head(5)
        for _, row in top_ensemble.iterrows():
            if row['proba_ensemble'] >= THRESHOLD:
                stats["ensemble"]["bets"] += 1
                bankroll["ensemble"] -= config["lo_cost"]
                if row['match_2_hits'] > 0:
                    stats["ensemble"]["wins"] += 1
                    bankroll["ensemble"] += row['match_2_hits'] * config["lo_payout"]
                    
        # ==========================================
        # CÁC LUỒNG FALLBACK (PA1 - KẾ THỪA TỪ ENSEMBLE)
        # ==========================================
        top_5_nums = top_ensemble['number'].tolist()
        
        # --- LUỒNG 4: ĐỀ ---
        # Nếu có model Đề thì xài, không thì lấy Top 2 của Ensemble làm Đề (PA1)
        if model_de:
            preds_de = day_data['proba_de'].values >= THRESHOLD
            for i, is_bet in enumerate(preds_de):
                if is_bet:
                    stats["de"]["bets"] += 1
                    bankroll["de"] -= config["de_cost"]
                    if hits_de[i] > 0:
                        stats["de"]["wins"] += 1
                        bankroll["de"] += config["de_payout"]
        else:
            top_2_de = top_5_nums[:2]
            for de_num in top_2_de:
                stats["de"]["bets"] += 1
                bankroll["de"] -= config["de_cost"]
                # Dò xem con Top_2 này có trúng không (dò trong day_data)
                is_hit = day_data[(day_data['number'] == de_num) & (day_data['is_top_2'] == 1)]
                if not is_hit.empty:
                    stats["de"]["wins"] += 1
                    bankroll["de"] += config["de_payout"]
                    
        # --- LUỒNG 5: XIÊN 2 (PA1 FALLBACK) ---
        # Ép 5 con Lô top đầu thành 10 cặp Xiên 2
        import itertools
        if len(top_5_nums) >= 2:
            xien2_pairs = list(itertools.combinations(top_5_nums, 2))
            for pair in xien2_pairs:
                stats["xien2_pa1"]["bets"] += 1
                bankroll["xien2_pa1"] -= config["xien2_cost"]
                
                # Kiểm tra xem CẢ 2 con có nổ Match_2 không
                hit_1 = day_data[(day_data['number'] == pair[0]) & (day_data['match_2_hits'] > 0)]
                hit_2 = day_data[(day_data['number'] == pair[1]) & (day_data['match_2_hits'] > 0)]
                
                if not hit_1.empty and not hit_2.empty:
                    stats["xien2_pa1"]["wins"] += 1
                    bankroll["xien2_pa1"] += config["xien2_payout"]
                    
    # ==========================================
    # BÁO CÁO TỔNG KẾT
    # ==========================================
    print("\n" + "="*60)
    print("📊 BÁO CÁO PnL (TỔNG KẾT 8 LUỒNG) SAU 5 NĂM")
    print("="*60)
    
    for stream, b in bankroll.items():
        pnl = b - 10000000
        color = "🟢" if pnl > 0 else ("🔴" if pnl < 0 else "⚪")
        bet_count = stats[stream]["bets"]
        win_count = stats[stream]["wins"]
        win_rate = (win_count / bet_count * 100) if bet_count > 0 else 0
        
        # Đánh dấu luồng nào chạy AI, luồng nào chạy Fallback
        tag = "[AI MODEL]" if "pa1" not in stream and stream != "de" else "[PA1 DERIVATIVE]"
        if stream == "de" and model_de: tag = "[AI MODEL]"
        
        print(f"{stream.upper().ljust(12)} {tag.ljust(18)} : {pnl:>12,} VND {color} (Rate: {win_rate:5.1f}% | Lệnh: {bet_count})")
        
if __name__ == "__main__":
    main()
