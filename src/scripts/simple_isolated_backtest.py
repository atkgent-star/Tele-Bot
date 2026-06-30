import sys
import os
import pandas as pd
import math

# Đảm bảo Python nhận diện được thư mục gốc của Project
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.strategy.feature_engineer import FeatureEngineer

def nCr(n, r):
    if r > n: return 0
    return math.comb(n, r)

def run_isolated_backtest():
    print("⏳ Đang tải dữ liệu 10 năm từ Database (Mất khoảng 5-10s)...")
    fe = FeatureEngineer()
    df = fe.build_dataset(region_code="MB")
    
    dates = sorted(df['date'].unique())
    
    # FeatureEngineer tự động bóc các tín hiệu M2 và M3 thành các cột có tiền tố m2_ và m3_
    m2_cols = [c for c in df.columns if c.startswith('m2_')]
    m3_cols = [c for c in df.columns if c.startswith('m3_')]
    
    # Trackers for each variant
    modules = ["M1_Only", "M2_Only", "M3_Only", "M1_M2_M3_Combined"]
    variants = ["Match 2 (Intraday)", "Top 2 (Jackpot)", "Combo 2", "Combo3 (Combo 3)"]
    
    results = {m: {v: {"balance": 10000000, "bets": 0, "wins": 0} for v in variants} for m in modules}
    
    print("\n🚀 BẮT ĐẦU BACKTEST TÁCH RỜI TỪNG MODULE & BIẾN THỂ (10 NĂM LỊCH SỬ)")
    print("⚠️ Lưu ý: Match 3 (Top 3) và Top 3 (3 Center Digit) chưa hỗ trợ hiển thị vì FeatureEngineer hiện tại chỉ tracking 100 số 2D (00-99).")
    print("-" * 70)
    
    for date_str in dates:
        day_data = df[df['date'] == date_str]
        if day_data.empty: continue
        
        # LỌC MODULE 1: THỐNG KÊ (Gan chạm đỉnh hoặc Nhịp rơi cực nóng)
        m1_pool = day_data[(day_data['gan_ratio'] >= 0.95) | (day_data['freq_7'] >= 4)]
        
        # LỌC MODULE 2: VẬN LÝ CÁ NHÂN (Bát Tự, Kỳ Môn)
        if m2_cols:
            m2_pool = day_data[day_data[m2_cols].sum(axis=1) > 0]
        else:
            m2_pool = pd.DataFrame()
            
        # LỌC MODULE 3: VẬN LÝ TỰ HỒI QUY (Lấy giải ĐB T-1 phân tích)
        if m3_cols:
            m3_pool = day_data[day_data[m3_cols].sum(axis=1) > 0]
        else:
            m3_pool = pd.DataFrame()
            
        # GIAO THOA (Combined): Con số được M1 chọn VÀ (M2 hoặc M3) cũng chọn
        combined_pool = pd.DataFrame()
        if not m1_pool.empty:
            m2_m3_union = pd.concat([m2_pool, m3_pool]).drop_duplicates(subset=['number']) if not m2_pool.empty or not m3_pool.empty else pd.DataFrame()
            if not m2_m3_union.empty:
                combined_pool = pd.merge(m1_pool, m2_m3_union, how='inner', on='number')
            
        # TÍNH PNL CHO TỪNG NHÓM
        pools = [
            ("M1_Only", m1_pool), 
            ("M2_Only", m2_pool), 
            ("M3_Only", m3_pool), 
            ("M1_M2_M3_Combined", combined_pool)
        ]
        
        for mod_key, pool in pools:
            if pool.empty: continue
            
            # --- 1. Match 2 (Match) ---
            # Vốn 23k/điểm, Hit 80k/nháy
            for _, row in pool.iterrows():
                results[mod_key]["Match 2 (Intraday)"]["bets"] += 1
                results[mod_key]["Match 2 (Intraday)"]["balance"] -= 23000
                hits = row.get('match_2_hits', 0)
                if hits > 0:
                    results[mod_key]["Match 2 (Intraday)"]["wins"] += 1
                    results[mod_key]["Match 2 (Intraday)"]["balance"] += hits * 80000
                    
            # --- 2. Top 2 (Top 2) ---
            # Vốn 10k/số, Hit 700k
            for _, row in pool.iterrows():
                results[mod_key]["Top 2 (Jackpot)"]["bets"] += 1
                results[mod_key]["Top 2 (Jackpot)"]["balance"] -= 10000
                is_top2 = row.get('is_top_2', 0)
                if is_top2 > 0:
                    results[mod_key]["Top 2 (Jackpot)"]["wins"] += 1
                    results[mod_key]["Top 2 (Jackpot)"]["balance"] += 700000
                    
            # --- 3. Combo 2 (Combo 2) ---
            # Vốn 10k/cặp, Hit 160k (MB)
            N = len(pool)
            K = sum(pool['match_2_hits'] > 0) # Số lượng con số Hit Match
            
            c2_bets = nCr(N, 2)
            if c2_bets > 0:
                results[mod_key]["Combo 2"]["bets"] += c2_bets
                results[mod_key]["Combo 2"]["balance"] -= c2_bets * 10000
                c2_wins = nCr(K, 2)
                if c2_wins > 0:
                    results[mod_key]["Combo 2"]["wins"] += c2_wins
                    results[mod_key]["Combo 2"]["balance"] += c2_wins * 160000
                    
            # --- 4. Combo 3 (Combo 3) ---
            # Vốn 10k/bộ 3, Hit 650k (MB)
            c3_bets = nCr(N, 3)
            if c3_bets > 0:
                results[mod_key]["Combo3 (Combo 3)"]["bets"] += c3_bets
                results[mod_key]["Combo3 (Combo 3)"]["balance"] -= c3_bets * 10000
                c3_wins = nCr(K, 3)
                if c3_wins > 0:
                    results[mod_key]["Combo3 (Combo 3)"]["wins"] += c3_wins
                    results[mod_key]["Combo3 (Combo 3)"]["balance"] += c3_wins * 650000

    # IN BÁO CÁO
    for mod_key in modules:
        print(f"\n{'='*50}")
        print(f"📊 MODULE: {mod_key}")
        print(f"{'='*50}")
        for var_key in variants:
            data = results[mod_key][var_key]
            if data["bets"] == 0:
                print(f"  🔹 {var_key}: (Chưa có dữ liệu/Tín hiệu)")
                continue
                
            pnl = data["balance"] - 10000000
            win_rate = (data["wins"] / data["bets"] * 100)
            
            print(f"  🔹 {var_key}:")
            print(f"     - Số lệnh: {data['bets']:,} | Thắng: {data['wins']:,} ({win_rate:.2f}%)")
            if pnl >= 0:
                print(f"     - PnL: +{pnl:,} VND 📈")
            else:
                print(f"     - PnL: {pnl:,} VND 📉")

if __name__ == "__main__":
    run_isolated_backtest()
