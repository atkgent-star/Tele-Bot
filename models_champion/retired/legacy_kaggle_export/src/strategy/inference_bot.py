import os
import glob
import xgboost as xgb
import pandas as pd
from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.trainers.trainer_ensemble import EnsembleTrainer
from src.data.database import SessionLocal, RegionalAstroCache, DailyDraw
import json
import warnings
import sys
sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

def generate_signals(target_date="2026-05-30"):
    print(f"\n=======================================================")
    print(f"🤖 KÍCH HOẠT TRÍ TUỆ NHÂN TẠO - DỰ BÁO NGÀY {target_date}")
    print(f"=======================================================")
    
    # 1. TÌM KIẾM MÔ HÌNH VĨ ĐẠI NHẤT TRONG KHO
    model_files = glob.glob("models/xgb_ensemble_v2_win_*.json")
    if not model_files:
        print("❌ Không tìm thấy model nào. Hãy để máy học chạy thêm.")
        return
        
    best_file = max(model_files, key=lambda x: int(x.split('_win_')[1].replace('.json', '')))
    print(f"🧠 Đang nạp Bộ Não (Model tốt nhất): {best_file}")
    
    model = xgb.XGBClassifier()
    model.load_model(best_file)
    
    # 2. XÂY DỰNG DỮ LIỆU ĐỂ DỰ BÁO
    # Vì hàm cũ không trả về ngày tương lai (30/05), ta sẽ giả lập dữ liệu của 30/05
    # bằng cách lấy Thống kê của 29/05 + Vận lý của 30/05
    db = SessionLocal()
    trainer = EnsembleTrainer()
    
    # Lấy toàn bộ kết quả đến 29/05
    draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
    history_buffer = []
    for draw in draws:
        prizes = draw.get_all_prizes()
        daily_lo = []
        for p_list in prizes.values():
            for p in p_list:
                if len(p) >= 2:
                    daily_lo.append(p[-2:])
        history_buffer.append(daily_lo)

    all_numbers = [f"{i:02d}" for i in range(100)]
    stats_30 = {num: {"gan": 0, "max_gan": 1, "freq_7": 0} for num in all_numbers}

    for num in all_numbers:
        gan_val = 0
        max_gan = 1
        current_gan_tracking = 0
        for past_lo in history_buffer:
            if num in past_lo:
                if current_gan_tracking > max_gan:
                    max_gan = current_gan_tracking
                current_gan_tracking = 0
            else:
                current_gan_tracking += 1
                
        for past_lo in reversed(history_buffer):
            if num in past_lo:
                break
            gan_val += 1
            
        stats_30[num]["gan"] = gan_val
        stats_30[num]["max_gan"] = max(max_gan, gan_val)
        stats_30[num]["gan_ratio"] = gan_val / stats_30[num]["max_gan"]
        
        past_7 = history_buffer[-7:]
        for past_lo in past_7:
            if num in past_lo:
                stats_30[num]["freq_7"] += 1
                
    # Vận Lý 30/05 (FULL TỨ TRỤ + KỲ MÔN)
    astro = db.query(RegionalAstroCache).filter(RegionalAstroCache.date == target_date, RegionalAstroCache.region == "MB").first()
    if not astro:
        print(f"❌ Chưa có dữ liệu Vận Lý cho ngày {target_date}")
        return
        
    bazi = json.loads(astro.bazi_features)
    qimen = json.loads(astro.qimen_features)

    d_stem = bazi.get('day', '')[0] if len(bazi.get('day', '')) > 0 else 'Unknown'
    d_branch = bazi.get('day', '')[1] if len(bazi.get('day', '')) > 1 else 'Unknown'
    h_stem = bazi.get('hour', '')[0] if len(bazi.get('hour', '')) > 0 else 'Unknown'
    h_branch = bazi.get('hour', '')[1] if len(bazi.get('hour', '')) > 1 else 'Unknown'
    duty_door = qimen.get('zhiShiMen', 'Unknown')
    
    print(f"⏳ Tọa độ Không-Thời gian: Ngày {d_stem}{d_branch} | Giờ {h_stem}{h_branch} | Cửa {duty_door}")

    lucky_digits = trainer._get_lucky_digits(d_stem, d_branch, h_stem, h_branch, duty_door)
    print(f"🛡️ Lưới lọc Tương sinh: Chạm {lucky_digits}")
    
    # Bắt đầu Dự báo
    candidates = []
    
    # 1. Chỉ lấy những số vượt qua Vận Lý
    for num in all_numbers:
        h, t = num[0], num[1]
        if h in lucky_digits and t in lucky_digits:
            candidates.append(num)
            
    print(f"📊 Có {len(candidates)} con số đã lọt vào Mắt Xanh Vận Lý.")
    
    # 2. Tạo DataFrame cho Candidates để XGBoost đọc
    # Chúng ta phải tái tạo lại 1 dòng dữ liệu giống hệt quá trình huấn luyện
    fe = FeatureEngineer()
    df_raw = fe.build_dataset(region_code="MB")
    df_filtered = trainer.apply_vanly_filter(df_raw)
    
    X_raw = df_filtered.drop(columns=['date', 'lo_hits', 'lo_hits_next_3_days', 'is_de', 'number'])
    X = pd.get_dummies(X_raw)
    training_columns = X.columns
    
    # Tạo row dữ liệu giả lập cho ngày 30
    predictions = []
    for num in candidates:
        row = {
            "head": num[0],
            "tail": num[1],
            "sum_2": str((int(num[0]) + int(num[1])) % 10),
            "is_double": 1 if num[0] == num[1] else 0,
            
            "bazi_day_stem": d_stem,
            "bazi_day_branch": d_branch,
            "bazi_hour_stem": h_stem,
            "bazi_hour_branch": h_branch,
            "qimen_duty_door": duty_door,
            
            "gan": stats_30[num]["gan"],
            "max_gan": stats_30[num]["max_gan"],
            "gan_ratio": stats_30[num]["gan_ratio"],
            "freq_7": stats_30[num]["freq_7"]
        }
        
        # Chuyển đổi thành 1 dòng DataFrame
        row_df = pd.DataFrame([row])
        row_encoded = pd.get_dummies(row_df)
        
        # Căn chỉnh số lượng cột bằng với Training Columns
        final_row = pd.DataFrame(columns=training_columns)
        for col in row_encoded.columns:
            if col in training_columns:
                final_row.at[0, col] = row_encoded.at[0, col]
        
        # Điền số 0 cho các cột bị thiếu
        final_row = final_row.fillna(0)
        
        # Ép kiểu dữ liệu về float để XGBoost hiểu được
        final_row = final_row.astype(float)
        
        # Đưa cho XGBoost dự đoán
        prob = model.predict_proba(final_row)[0][1]
        predictions.append((num, prob, stats_30[num]))
        
    # Sắp xếp theo xác suất từ cao xuống thấp
    predictions.sort(key=lambda x: x[1], reverse=True)
    
    print(f"\n🎯 [TOP 5 BẠCH THỦ] ĐƯỢC AI KHUYẾN NGHỊ CAO NHẤT:")
    for i in range(5):
        if i >= len(predictions): break
        num, prob, stat = predictions[i]
        
        # Đánh giá rủi ro
        risk = "🟢 An toàn (Allocate mạnh)" if prob >= 0.5 else ("🟡 Cẩn trọng (Allocate lót)" if prob >= 0.3 else "🔴 Rủi ro cao")
        
        print(f"  TOP {i+1} | Số: {num} | Xác suất Nổ: {prob*100:.1f}%")
        print(f"          + Thống kê: Nhịp Gan {stat['gan']} ngày / Freq: {stat['freq_7']} nháy")
        print(f"          + Nhận định: {risk}")

if __name__ == "__main__":
    generate_signals()
