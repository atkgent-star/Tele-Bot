import sys
import os
import io
import pandas as pd
import math
from collections import defaultdict

# Đảm bảo Python nhận diện được thư mục gốc của Project
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from src.strategy.feature_engineer import FeatureEngineer

def nCr(n, r):
    if r > n: return 0
    return math.comb(n, r)

def run_advanced_backtest():
    print("⏳ Đang tải dữ liệu 10 năm từ Database (Mất khoảng 5-10s)...")
    fe = FeatureEngineer()
    # Sử dụng cache để tránh OOM
    df = fe.build_dataset(region_code="MB", use_cache=True)
    
    if df.empty:
        print("❌ Không có dữ liệu để Backtest.")
        return
        
    # Thêm cột Năm (Year) để chia Giai đoạn
    df['year'] = df['date'].astype(str).str[:4]
    years = sorted(df['year'].unique())
    
    # 1. BÓC TÁCH TỪNG CHIẾN LƯỢC NHỎ NHẤT (GRANULAR SIGNALS)
    # Khởi tạo các cờ hiệu M1
    df['m1_gan_only'] = (df['gan_ratio'] >= 0.95).astype(int)
    df['m1_freq_only'] = (df['freq_7'] >= 4).astype(int)
    
    # Tìm tất cả các cờ M2 (Từng user, từng phương pháp) và M3 (Từng Engine)
    m2_cols = [c for c in df.columns if c.startswith('m2_')]
    m3_cols = [c for c in df.columns if c.startswith('m3_')]
    
    strategies = ['m1_gan_only', 'm1_freq_only'] + m2_cols + m3_cols
    
    if not strategies:
        print("❌ Không tìm thấy tín hiệu M1/M2/M3 nào trong dataset.")
        return
        
    print(f"\n🚀 TÌM THẤY {len(strategies)} CHIẾN LƯỢC ĐỘC LẬP.")
    print(f"Bao gồm: {', '.join(strategies[:5])}... và các biến thể khác.")
    print("Đang tiến hành Backtest theo TỪNG NĂM...\n")
    
    variants = ["Match 2 (Intraday)", "Top 2 (Jackpot)"] # Giới hạn Match/Top 2 để báo cáo không bị quá tải
    
    # Cấu trúc lưu trữ: results[year][strategy][variant] = {bets, wins, balance}
    results = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: {"balance": 0, "bets": 0, "wins": 0})))
    
    dates = sorted(df['date'].unique())
    
    for date_str in dates:
        year = date_str[:4]
        day_data = df[df['date'] == date_str]
        
        for strat in strategies:
            if strat not in day_data.columns: continue
            
            # Rổ số do chiến lược `strat` chọn trong ngày hôm nay
            pool = day_data[day_data[strat] > 0]
            if pool.empty: continue
            
            # TÍNH PNL CHO Match & Top 2 CỦA CHIẾN LƯỢC NÀY
            for _, row in pool.iterrows():
                # --- Match 2 (Match) ---
                results[year][strat]["Match 2 (Intraday)"]["bets"] += 1
                results[year][strat]["Match 2 (Intraday)"]["balance"] -= 23000
                hits = row.get('match_2_hits', 0)
                if hits > 0:
                    results[year][strat]["Match 2 (Intraday)"]["wins"] += 1
                    results[year][strat]["Match 2 (Intraday)"]["balance"] += hits * 80000
                    
                # --- Top 2 (Top 2) ---
                results[year][strat]["Top 2 (Jackpot)"]["bets"] += 1
                results[year][strat]["Top 2 (Jackpot)"]["balance"] -= 10000
                is_top2 = row.get('is_top_2', 0)
                if is_top2 > 0:
                    results[year][strat]["Top 2 (Jackpot)"]["wins"] += 1
                    results[year][strat]["Top 2 (Jackpot)"]["balance"] += 700000

    # LƯU KẾT QUẢ RA FILE CSV ĐỂ NGƯỜI DÙNG DỄ FILTER/PHÂN TÍCH
    os.makedirs('docs/reports', exist_ok=True)
    report_path = 'docs/reports/advanced_backtest_by_year.csv'
    
    csv_data = []
    for year in years:
        for strat in strategies:
            row = {"Year": year, "Strategy": strat}
            has_data = False
            for var in variants:
                data = results[year][strat][var]
                bets = data["bets"]
                wins = data["wins"]
                pnl = data["balance"]
                win_rate = (wins / bets * 100) if bets > 0 else 0
                
                row[f"{var} Bets"] = bets
                row[f"{var} WinRate"] = round(win_rate, 2)
                row[f"{var} PnL"] = pnl
                
                if bets > 0: has_data = True
                
            if has_data:
                csv_data.append(row)
                
    out_df = pd.DataFrame(csv_data)
    out_df.to_csv(report_path, index=False, encoding='utf-8-sig')
    
    print("=" * 60)
    print(f"✅ Đã xuất Data thô ra file CSV: {report_path}")
    print("=" * 60)

    # ---------------------------------------------------------
    # THUẬT TOÁN TỔNG HỢP & PHÂN TÍCH CHUYÊN SÂU TỪ AI
    # ---------------------------------------------------------
    print("\n" + "🌟" * 25)
    print("🏆 BÁO CÁO PHÂN TÍCH TỔNG HỢP TỰ ĐỘNG TỪ HỆ THỐNG 🏆")
    print("🌟" * 25)
    
    if 'Match2 (Match) PnL' not in out_df.columns:
        print("Không đủ dữ liệu PnL để tổng hợp.")
        return
        
    # 1. Bảng xếp hạng Lợi nhuận All-Time (10 Năm) cho Match
    all_time_pnl_lo = out_df.groupby('Strategy')['Match2 (Match) PnL'].sum().sort_values(ascending=False)
    print("\n🥇 TOP CHIẾN LƯỢC LÃI NHẤT (Match 2 SỐ) TRONG 10 NĂM QUA:")
    for rank, (strat, pnl) in enumerate(all_time_pnl_lo.head(3).items(), 1):
        print(f"  {rank}. {strat}: {'+ ' if pnl > 0 else ''}{pnl:,} VND")
        
    # 1.1 Bảng xếp hạng Lợi nhuận All-Time (10 Năm) cho Top 2
    if 'Top2 (Top 2) PnL' in out_df.columns:
        all_time_pnl_de = out_df.groupby('Strategy')['Top2 (Top 2) PnL'].sum().sort_values(ascending=False)
        print("\n👑 TOP CHIẾN LƯỢC LÃI NHẤT (Top 2 - ĐẶC BIỆT) TRONG 10 NĂM QUA:")
        for rank, (strat, pnl) in enumerate(all_time_pnl_de.head(3).items(), 1):
            print(f"  {rank}. {strat}: {'+ ' if pnl > 0 else ''}{pnl:,} VND")
        
    # 2. Phân tích chi tiết M2 (Cá nhân / Tập thể)
    print("\n👥 ĐÁNH GIÁ HIỆU QUẢ CỦA M2 (VẬN LÝ CÁ NHÂN):")
    m2_df = out_df[out_df['Strategy'].str.startswith('m2_')]
    if not m2_df.empty:
        m2_pnl = m2_df.groupby('Strategy')[['Match2 (Match) PnL', 'Top2 (Top 2) PnL']].sum()
        m2_pnl['Total'] = m2_pnl['Match2 (Match) PnL'] + m2_pnl['Top2 (Top 2) PnL']
        m2_pnl = m2_pnl.sort_values('Total', ascending=False)
        for strat, row in m2_pnl.iterrows():
            total = row['Total']
            print(f"  - {strat}: {'+ ' if total > 0 else ''}{total:,} VND (Match: {row['Match2 (Match) PnL']:,} | Top 2: {row['Top2 (Top 2) PnL']:,})")
    else:
        print("  (Chưa có dữ liệu M2 / Hoặc chưa có User nào Hit tín hiệu)")

    # 3. Phân tích chi tiết M3 (Các Engine Tâm Linh)
    print("\n🔮 ĐÁNH GIÁ HIỆU QUẢ CỦA TỪNG ENGINE M3:")
    m3_df = out_df[out_df['Strategy'].str.startswith('m3_')]
    if not m3_df.empty:
        m3_pnl = m3_df.groupby('Strategy')[['Match2 (Match) PnL', 'Top2 (Top 2) PnL']].sum()
        m3_pnl['Total'] = m3_pnl['Match2 (Match) PnL'] + m3_pnl['Top2 (Top 2) PnL']
        m3_pnl = m3_pnl.sort_values('Total', ascending=False)
        for strat, row in m3_pnl.iterrows():
            total = row['Total']
            print(f"  - {strat}: {'+ ' if total > 0 else ''}{total:,} VND (Match: {row['Match2 (Match) PnL']:,} | Top 2: {row['Top2 (Top 2) PnL']:,})")
    else:
        print("  (Chưa có dữ liệu M3 / Cần chạy batch engine để sinh dữ liệu)")
        
    # 4. Phát hiện điểm gãy chu kỳ (Regime Shift)
    print("\n⚠️ KIỂM ĐỊNH SỨC CHỐNG CHỊU CHU KỲ (MONTE CARLO - RANDOM 3-MONTH BLOCKS):")
    print("   (Lấy ngẫu nhiên 30 chu kỳ 3 tháng bất kỳ trong 10 năm để test độ ổn định)")
    import random
    
    dates_list = sorted(df['date'].unique())
    if len(dates_list) > 90:
        # Chọn ngẫu nhiên 30 ngày bắt đầu (đảm bảo còn dư 90 ngày phía sau)
        max_start_idx = len(dates_list) - 90
        random.seed(42) 
        random_start_indices = [random.randint(0, max_start_idx) for _ in range(30)]
        
        robustness_scores = {strat: {"win_blocks": 0, "total_pnl": 0} for strat in strategies}
        
        for idx, start_idx in enumerate(random_start_indices, 1):
            block_dates = set(dates_list[start_idx : start_idx + 90]) # 90 ngày = 3 tháng
            block_df = df[df['date'].isin(block_dates)]
            
            for strat in strategies:
                if strat not in block_df.columns: continue
                pool = block_df[block_df[strat] > 0]
                if pool.empty: continue
                
                block_bets = len(pool)
                # Tính Match
                block_lo_hits = pool['match_2_hits'].sum()
                block_lo_pnl = (block_lo_hits * 80000) - (block_bets * 23000)
                # Tính Top 2
                block_de_hits = pool['is_top_2'].sum()
                block_de_pnl = (block_de_hits * 700000) - (block_bets * 10000)
                
                block_total_pnl = block_lo_pnl + block_de_pnl
                
                robustness_scores[strat]["total_pnl"] += block_total_pnl
                if block_total_pnl > 0:
                    robustness_scores[strat]["win_blocks"] += 1
                    
        print("\n🛡️ TOP CHIẾN LƯỢC BỀN BỈ NHẤT (SỐNG SÓT QUA NHIỀU CHU KỲ 3 THÁNG NHẤT):")
        sorted_robustness = sorted(robustness_scores.items(), key=lambda x: (x[1]["win_blocks"], x[1]["total_pnl"]), reverse=True)
        
        for rank, (strat, score) in enumerate(sorted_robustness[:5], 1):
            win_rate = score["win_blocks"] / 30 * 100
            print(f"  {rank}. {strat}: CÓ LÃI ở {score['win_blocks']}/30 chu kỳ ({win_rate:.0f}%) | Tổng PnL Monte Carlo (Match+Top 2): {'+' if score['total_pnl']>0 else ''}{score['total_pnl']:,} VND")
            
        print("\n📉 TOP CHIẾN LƯỢC YẾU shadow VÍA NHẤT (DỄ GÃY KHI THỊ TRƯỜNG BIẾN ĐỘNG 3 THÁNG):")
        for rank, (strat, score) in enumerate(sorted_robustness[-3:], 1):
            win_rate = score["win_blocks"] / 30 * 100
            print(f"  - {strat}: CHỈ CÓ LÃI ở {score['win_blocks']}/30 chu kỳ ({win_rate:.0f}%) | Tổng PnL Monte Carlo: {score['total_pnl']:,} VND")
            
    else:
        print("  - Dữ liệu ít hơn 3 tháng, không đủ cơ sở để test chu kỳ bằng Random Blocks.")
    
    print("\n" + "=" * 60)

if __name__ == "__main__":
    run_advanced_backtest()
